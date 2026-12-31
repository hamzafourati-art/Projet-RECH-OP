"""Modèle physique simplifié : météo, consommation, durée, émissions, confort, risque."""
import math

CO2_PER_T = 3.206          # t CO2 / t de carburant (gazole marin)
PRICE_MGO, PRICE_HFO = 780.0, 560.0   # €/t (hypothèses pédagogiques)

def weather(zones, severity=1.0, overrides=None):
    """Météo par zone = base × sévérité, avec surcharges manuelles {zone_id: {'hs':..,'wind':..}}."""
    wx = {}
    for z in zones:
        hs = min(8.0, max(0.2, z["hs_m"] * severity))
        wind = z["wind_kn"] * max(0.4, severity) ** 0.7
        wx[z["id"]] = {"hs": hs, "wind": wind, "risk": z["risk"], "name": z["name"]}
    for zid, o in (overrides or {}).items():
        if zid in wx: wx[zid].update(o)
    return wx

def speed_options(ship):
    return list(range(math.ceil(ship["vmin_kn"]), int(ship["vmax_kn"]) + 1))

def leg_context(leg, regs, wx):
    """Contexte d'un tronçon : météo agrégée, limitations réglementaires, plafond de vitesse, prix du carburant."""
    zs = [wx[z] for z in leg["zones"]]
    hs = [z["hs"] for z in zs]
    hs_leg = 0.5 * (sum(hs) / len(hs)) + 0.5 * max(hs)
    risk = max(z["risk"] * min(1.0, z["hs"] / 5 + z["wind"] / 60) for z in zs)
    lim_regs = [r for r in regs if r["kind"] == "speed_limit"]
    cap = 99.0
    for r in regs:
        if r["kind"] == "heavy_weather_cap" and any(wx[z]["hs"] >= r["threshold"] for z in r["zones"]):
            cap = min(cap, r["value"])
    return {"leg": leg, "hs": hs_leg, "hs_max": max(hs), "wind_max": max(z["wind"] for z in zs), "risk": risk,
            "f": max((r["portion"] for r in lim_regs), default=0.0),
            "lim": min((r["value"] for r in lim_regs), default=99.0),
            "cap": cap, "regs": regs,
            "price": PRICE_MGO if any(r["kind"] == "fuel_sulphur" for r in regs) else PRICE_HFO}

def metrics(ship, ctx, v, carbon=0.0):
    """Indicateurs d'un tronçon parcouru à la vitesse nominale v (nœuds)."""
    d = ctx["leg"]["dist_nm"]; veff = min(v, ctx["cap"]); f = ctx["f"]; vr = min(veff, ctx["lim"])
    hours = fuel = 0.0
    wf = 1 + 0.08 * ctx["hs"] ** 2
    for frac, sp in ((1 - f, veff), (f, vr)):
        if frac <= 0: continue
        h = d * frac / sp
        hours += h; fuel += (ship["k_fuel"] * sp ** 3 * wf + ship["hotel_t_h"]) * h
    co2 = CO2_PER_T * fuel
    comfort = max(0.0, min(100.0, 100 - 14 * ctx["hs"] * (0.7 + veff / 30)))
    risk = ctx["risk"] * (0.6 + 0.4 * veff / ship["vservice_kn"])
    return {"v": v, "v_eff": veff, "hours": hours, "minutes": max(1, round(hours * 60)), "fuel_t": fuel, "co2_t": co2,
            "fuel_cost": fuel * ctx["price"], "carbon_cost": co2 * carbon, "comfort": comfort, "risk": risk,
            "discomfort_h": hours * (100 - comfort) / 100}

def allowed_speeds(ship, ctx):
    """Vitesses admissibles : plafonnées par la réglementation météo (mauvais temps)."""
    return [v for v in speed_options(ship) if v <= ctx["cap"]] or [min(speed_options(ship))]

def service_speed(ship, ctx):
    opts = allowed_speeds(ship, ctx)
    return min(opts, key=lambda v: abs(v - ship["vservice_kn"]))
