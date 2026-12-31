"""Vérification de conformité réglementaire et alertes météo."""
from .optimize import DAY

def weather_alerts(wx, hs_warn=3.0, hs_danger=4.5, wind_warn=30.0):
    out = []
    for zid, z in wx.items():
        if z["hs"] >= hs_danger: out.append({"niveau": "Danger", "zone": z["name"], "message": f"Houle {z['hs']:.1f} m (≥ {hs_danger} m)"})
        elif z["hs"] >= hs_warn: out.append({"niveau": "Attention", "zone": z["name"], "message": f"Houle {z['hs']:.1f} m (≥ {hs_warn} m)"})
        if z["wind"] >= wind_warn: out.append({"niveau": "Attention", "zone": z["name"], "message": f"Vent {z['wind']:.0f} nœuds (≥ {wind_warn:.0f})"})
    return out

def check_plan(store, pr, plan, label="Plan"):
    """Liste des contrôles : ports, vitesses plafonnées, limitations locales, fenêtres horaires, carburant."""
    ship = pr.ship; ok = {p["id"] for p in store.compatible_ports(ship["id"])}; out = []
    for s in pr.stops:
        out.append({"statut": "OK" if s["port"] in ok else "VIOLATION", "type": "Port",
                    "objet": s["port"], "détail": "Tirant d'eau et longueur compatibles" if s["port"] in ok else "Incompatible avec le navire"})
    for c, l in zip(pr.ctxs, plan["legs"]):
        lid = c["leg"]["id"]
        if l["v"] > c["cap"]:
            out.append({"statut": "VIOLATION", "type": "Vitesse", "objet": lid, "détail": f"{l['v']} nd > plafond météo {c['cap']:.0f} nd"})
        for r in c["regs"]:
            if r["kind"] == "speed_limit":
                out.append({"statut": "INFO", "type": "Limitation locale", "objet": lid,
                            "détail": f"{r['name']} : {r['value']:.0f} nd sur {r['portion']*100:.0f} % du tronçon (appliqué)"})
            if r["kind"] == "fuel_sulphur":
                out.append({"statut": "INFO", "type": "Carburant", "objet": lid, "détail": f"Soufre ≤ {r['value']} % : gazole marin (MGO)"}); break
    for i, s in enumerate(plan["stops"]):
        if s["kind"] == "call" and i > 0:
            d = s["arr"] - s["tgt_arr"]
            bad = d < -pr.p["tol_early"] or d > pr.p["tol_late"]
            out.append({"statut": "VIOLATION" if bad else "OK", "type": "Horaire", "objet": s["port"],
                        "détail": f"Arrivée {'+' if d>=0 else ''}{d:.0f} min vs cible (fenêtre −{pr.p['tol_early']}/+{pr.p['tol_late']})"})
    return out
