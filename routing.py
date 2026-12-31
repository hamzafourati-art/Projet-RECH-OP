"""Routage multi-critères sur le graphe des ports compatibles (NetworkX)."""
from itertools import islice
import networkx as nx
from .model import metrics, service_speed, leg_context

DEFAULT_W = {"cost": 1.0, "em": 0.5, "time": 0.5, "punct": 1.0, "comfort": 1.0, "risk": 1.0}

def ctx_map(store, ship_id, wx):
    """Contexte de chaque tronçon pour un navire (règlements lus dans le graphe, météo fournie)."""
    cache = store.__dict__.setdefault("_regcache", {})
    out = {}
    for l in store.legs():
        key = (ship_id, l["id"])
        if key not in cache: cache[key] = store.leg_regulations(ship_id, l["id"])
        out[l["id"]] = leg_context(l, cache[key], wx)
    return out

def _mean(xs): xs = list(xs); return sum(xs) / len(xs)

def route(store, ship_id, wx, origin, dest, weights=None, carbon=0.0, k=3, ctxs=None):
    """Meilleurs itinéraires origine → destination (k chemins simples), à la vitesse de service admissible."""
    w = {**DEFAULT_W, **(weights or {})}
    ship = store.ship(ship_id); ctxs = ctxs or ctx_map(store, ship_id, wx)
    ok = {p["id"] for p in store.compatible_ports(ship_id)}
    if origin not in ok or dest not in ok:
        raise ValueError("Port d'origine ou de destination incompatible avec le navire")
    base = {lid: metrics(ship, c, service_speed(ship, c), carbon) for lid, c in ctxs.items()}
    ref = {k_: max(1e-9, _mean(m[k_] for m in base.values())) for k_ in ("fuel_cost","co2_t","hours","discomfort_h","risk")}
    ref["fuel_cost"] = max(1e-9, _mean(m["fuel_cost"] + m["carbon_cost"] for m in base.values()))
    G = nx.DiGraph()
    for lid, c in ctxs.items():
        a, b = c["leg"]["src"], c["leg"]["dst"]
        if a in ok and b in ok:
            m = base[lid]
            cost = (w["cost"] * (m["fuel_cost"] + m["carbon_cost"]) / ref["fuel_cost"] + w["em"] * m["co2_t"] / ref["co2_t"]
                    + w["time"] * m["hours"] / ref["hours"] + w["comfort"] * m["discomfort_h"] / ref["discomfort_h"]
                    + w["risk"] * m["risk"] / ref["risk"])
            G.add_edge(a, b, leg=lid, w=cost + 1e-6)
    res = []
    for path in islice(nx.shortest_simple_paths(G, origin, dest, weight="w"), k):
        lids = [G[a][b]["leg"] for a, b in zip(path, path[1:])]
        ms = [base[l] for l in lids]
        hrs = sum(m["hours"] for m in ms)
        res.append({"path": path, "legs": lids, "score": sum(G[a][b]["w"] for a, b in zip(path, path[1:])),
                    "dist_nm": sum(ctxs[l]["leg"]["dist_nm"] for l in lids), "hours": hrs,
                    "fuel_t": sum(m["fuel_t"] for m in ms), "co2_t": sum(m["co2_t"] for m in ms),
                    "cost_eur": sum(m["fuel_cost"] + m["carbon_cost"] for m in ms),
                    "comfort": sum(m["comfort"] * m["hours"] for m in ms) / hrs,
                    "risk_max": max(m["risk"] for m in ms)})
    return res
