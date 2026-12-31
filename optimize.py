"""Ordonnancement des escales et arbitrage vitesse / consommation / horaires (OR-Tools CP-SAT)."""
from dataclasses import dataclass
from ortools.sat.python import cp_model
from .model import metrics, allowed_speeds, service_speed, CO2_PER_T
from .routing import ctx_map, route, DEFAULT_W

DAY, START = 1440, 18 * 60   # départ du 1er port à 18h00 (minutes depuis minuit du jour 0)
SCALE = 100_000
PRESETS = {
    "Équilibré": {"cost": 1.0, "em": 0.5, "time": 0.5, "punct": 1.0, "comfort": 1.0, "risk": 1.0},
    "Éco":       {"cost": 3.0, "em": 2.0, "time": 0.1, "punct": 0.5, "comfort": 0.3, "risk": 0.5},
    "Rapide":    {"cost": 0.3, "em": 0.1, "time": 4.0, "punct": 0.1, "comfort": 0.3, "risk": 0.5},
    "Confort":   {"cost": 0.5, "em": 0.3, "time": 0.3, "punct": 1.0, "comfort": 3.0, "risk": 2.0},
}

@dataclass
class Problem:
    ship: dict; stops: list; ctxs: list; opts: list; p: dict; horizon: int

def build_problem(store, ship_id, stop_ids, wx, carbon=80.0, tol_early=300, tol_late=180,
                  max_delay=180, min_stay=360, stay=600, ctxs=None):
    ship = store.ship(ship_id); ctxs = ctxs or ctx_map(store, ship_id, wx)
    ok = {p["id"] for p in store.compatible_ports(ship_id)}
    bad = [s for s in stop_ids if s not in ok]
    if bad: raise ValueError(f"Ports incompatibles avec le navire : {', '.join(bad)}")
    by_pair = {(c["leg"]["src"], c["leg"]["dst"]): c for c in ctxs.values()}
    stops, lctx = [{"port": stop_ids[0], "kind": "call"}], []
    for a, b in zip(stop_ids, stop_ids[1:]):
        if (a, b) in by_pair: seq, mids = [by_pair[(a, b)]], []
        else:
            r = route(store, ship_id, wx, a, b, None, carbon, k=1, ctxs=ctxs)[0]
            seq, mids = [ctxs[l] for l in r["legs"]], r["path"][1:-1]
        for i, c in enumerate(seq):
            lctx.append(c)
            stops.append({"port": mids[i] if i < len(mids) else b, "kind": "waypoint" if i < len(mids) else "call"})
    t = START; stops[0].update(tgt_arr=START, tgt_dep=START)
    for j, c in enumerate(lctx):
        dur = metrics(ship, c, service_speed(ship, c))["minutes"]; st = stops[j + 1]
        if st["kind"] == "call":
            T = t + dur; T += (480 - T) % DAY            # prochaine arrivée à 08h00
            last = j + 1 == len(lctx)
            st.update(tgt_arr=T, tgt_dep=T if last else T + stay); t = st["tgt_dep"]
        else:
            t += dur; st.update(tgt_arr=t, tgt_dep=t)
    opts = [[metrics(ship, c, v, carbon) for v in allowed_speeds(ship, c)] for c in lctx]
    p = dict(carbon=carbon, tol_early=tol_early, tol_late=tol_late, max_delay=max_delay, min_stay=min_stay)
    return Problem(ship, stops, lctx, opts, p, t + 10 * DAY)

def _idle(pr, j, wait):
    """Attente au mouillage (charge hôtelière seule) : tonnes de carburant, CO2, coût."""
    f = pr.ship["hotel_t_h"] * wait / 60; co2 = f * CO2_PER_T
    return f, co2, f * pr.ctxs[j]["price"], co2 * pr.p["carbon"]

def _totals(pr, chosen, arr, dep):
    hrs = sum(m["hours"] for m in chosen)
    idle = [_idle(pr, j, arr[j + 1] - dep[j] - m["minutes"]) for j, m in enumerate(chosen)]
    calls = [i for i, s in enumerate(pr.stops) if s["kind"] == "call" and i > 0]
    return {"fuel_t": sum(m["fuel_t"] for m in chosen) + sum(i[0] for i in idle),
            "co2_t": sum(m["co2_t"] for m in chosen) + sum(i[1] for i in idle),
            "fuel_cost": sum(m["fuel_cost"] for m in chosen) + sum(i[2] for i in idle),
            "carbon_cost": sum(m["carbon_cost"] for m in chosen) + sum(i[3] for i in idle),
            "cost_eur": sum(m["fuel_cost"] + m["carbon_cost"] for m in chosen) + sum(i[2] + i[3] for i in idle),
            "wait_h": sum(arr[j + 1] - dep[j] - m["minutes"] for j, m in enumerate(chosen)) / 60,
            "duration_h": (arr[-1] - START) / 60, "sea_h": hrs,
            "punct_min": sum(abs(arr[i] - pr.stops[i]["tgt_arr"]) for i in calls),
            "comfort": (sum(m["comfort"] * m["hours"] for m in chosen)
                        + sum(max(0.0, 100 - 9.8 * pr.ctxs[j]["hs"]) * (arr[j + 1] - dep[j] - m["minutes"]) / 60
                              for j, m in enumerate(chosen)))
                       / (hrs + sum(arr[j + 1] - dep[j] - m["minutes"] for j, m in enumerate(chosen)) / 60),
            "risk_max": max(m["risk"] for m in chosen), "risk_mean": sum(m["risk"] for m in chosen) / len(chosen),
            "dist_nm": sum(c["leg"]["dist_nm"] for c in pr.ctxs)}

def _assemble(pr, chosen, arr, dep, status, obj=None):
    legs = [{**m, "leg_id": c["leg"]["id"], "src": c["leg"]["src"], "dst": c["leg"]["dst"], "dist_nm": c["leg"]["dist_nm"],
             "t_dep": dep[j], "t_arr": arr[j + 1], "wait_min": arr[j + 1] - dep[j] - m["minutes"]} for j, (c, m) in enumerate(zip(pr.ctxs, chosen))]
    stops = [{**s, "arr": arr[i], "dep": dep[i]} for i, s in enumerate(pr.stops)]
    return {"status": status, "objective": obj, "stops": stops, "legs": legs, "totals": _totals(pr, chosen, arr, dep)}

def baseline(pr):
    """Référence sans optimisation : vitesse de service partout, départs à l'heure prévue."""
    chosen = [min(o, key=lambda m: abs(m["v"] - pr.ship["vservice_kn"])) for o in pr.opts]
    n = len(pr.stops); arr, dep = [START], [START]
    for j, m in enumerate(chosen):
        a = dep[j] + m["minutes"]; s = pr.stops[j + 1]
        if s["kind"] == "call": a = max(a, s["tgt_arr"])
        arr.append(a)
        if j + 1 < n - 1:
            dep.append(max(s["tgt_dep"], a + pr.p["min_stay"]) if s["kind"] == "call" else a)
        else: dep.append(a)
    return _assemble(pr, chosen, arr, dep, "BASELINE")

def solve(pr, weights=None, time_limit=10.0):
    w = {**DEFAULT_W, **(weights or {})}; p = pr.p; n = len(pr.stops); H = pr.horizon
    ref_m = [min(o, key=lambda m: abs(m["v"] - pr.ship["vservice_kn"])) for o in pr.opts]
    ref = {"cost": sum(m["fuel_cost"] + m["carbon_cost"] for m in ref_m), "em": sum(m["co2_t"] for m in ref_m),
           "pen": sum(m["discomfort_h"] for m in ref_m), "risk": sum(m["risk"] for m in ref_m),
           "time": pr.stops[-1]["tgt_arr"] - START}
    ref = {k: max(1e-9, v) for k, v in ref.items()}
    calls = [i for i, s in enumerate(pr.stops) if s["kind"] == "call" and i > 0]
    m = cp_model.CpModel()
    arr = [m.NewIntVar(0, H, f"a{i}") for i in range(n)]; dep = [m.NewIntVar(0, H, f"d{i}") for i in range(n)]
    m.Add(arr[0] == START); m.Add(dep[0] >= START); m.Add(dep[0] <= START + p["max_delay"])
    for i in range(1, n):
        s = pr.stops[i]
        if s["kind"] == "call":
            m.Add(arr[i] >= s["tgt_arr"] - p["tol_early"]); m.Add(arr[i] <= s["tgt_arr"] + p["tol_late"])
            if i < n - 1:
                m.Add(dep[i] >= arr[i] + p["min_stay"]); m.Add(dep[i] <= s["tgt_dep"] + p["max_delay"])
            else: m.Add(dep[i] == arr[i])
        else: m.Add(dep[i] == arr[i])
    x, terms = [], []
    for j, opts in enumerate(pr.opts):
        xs = [m.NewBoolVar(f"x{j}_{k}") for k in range(len(opts))]; x.append(xs); m.AddExactlyOne(xs)
        wait = m.NewIntVar(0, 3 * DAY, f"w{j}")
        m.Add(arr[j + 1] == dep[j] + sum(xs[k] * o["minutes"] for k, o in enumerate(opts)) + wait)
        ic = pr.ship["hotel_t_h"] / 60 * (pr.ctxs[j]["price"] + pr.p["carbon"] * CO2_PER_T)
        ie = pr.ship["hotel_t_h"] / 60 * CO2_PER_T
        ip = min(1.0, 0.14 * 0.7 * pr.ctxs[j]["hs"]) / 60   # inconfort d'une minute d'attente en mer (houle)
        terms.append(round(SCALE * (w["cost"] * ic / ref["cost"] + w["em"] * ie / ref["em"]
                                    + w["comfort"] * ip / ref["pen"])) * wait)
        for k, o in enumerate(opts):
            c = (w["cost"] * (o["fuel_cost"] + o["carbon_cost"]) / ref["cost"] + w["em"] * o["co2_t"] / ref["em"]
                 + w["comfort"] * o["discomfort_h"] / ref["pen"] + w["risk"] * o["risk"] / ref["risk"])
            terms.append(round(SCALE * c) * xs[k])
    terms.append(round(SCALE * w["time"] / ref["time"]) * (arr[n - 1] - START))
    pc = round(SCALE * w["punct"] / 60 / max(1, len(calls)))
    for i in calls:
        diff = m.NewIntVar(-H, H, f"df{i}"); dev = m.NewIntVar(0, H, f"dv{i}")
        m.Add(diff == arr[i] - pr.stops[i]["tgt_arr"]); m.AddAbsEquality(dev, diff); terms.append(pc * dev)
    m.Minimize(sum(terms))
    sv = cp_model.CpSolver(); sv.parameters.max_time_in_seconds = time_limit; sv.parameters.num_workers = 4
    st = sv.Solve(m); name = sv.StatusName(st)
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE): return {"status": name, "stops": [], "legs": [], "totals": None}
    chosen = [opts[next(k for k, b in enumerate(xs) if sv.Value(b))] for opts, xs in zip(pr.opts, x)]
    return _assemble(pr, chosen, [sv.Value(a) for a in arr], [sv.Value(d) for d in dep], name, sv.ObjectiveValue() / SCALE)

def sweep(pr, wa, wb, n=9, time_limit=5.0):
    """Frontière de compromis : poids interpolés entre deux profils (λ=1 → wa, λ=0 → wb)."""
    out = []
    for i in range(n):
        lam = i / (n - 1)
        w = {k: lam * wa[k] + (1 - lam) * wb[k] for k in wa}
        out.append((lam, solve(pr, w, time_limit)))
    return out
