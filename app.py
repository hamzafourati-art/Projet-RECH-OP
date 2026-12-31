"""Tableau de bord d'aide à la navigation maritime (Streamlit) – graphe Neo4j + recherche opérationnelle."""
import datetime as dt
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from navmar import cypher as Q
from navmar.store import get_store
from navmar.model import weather, speed_options
from navmar.routing import ctx_map, route, DEFAULT_W
from navmar.optimize import build_problem, solve, baseline, sweep, PRESETS, START, DAY
from navmar.compliance import weather_alerts, check_plan

st.set_page_config(page_title="Aide à la navigation – paquebot", page_icon="🚢", layout="wide")
BASE = dt.datetime(2027, 6, 6)  # jour 0 (date indicative)

@st.cache_resource
def store_():
    return get_store()

store, store_msg = store_()
ships = {s["id"]: s for s in store.ships()}; ports = {p["id"]: p for p in store.ports()}
zones = store.zones(); routes = {r["id"]: r for r in store.routes()}

def fmt_t(m): t = BASE + dt.timedelta(minutes=int(m)); return t.strftime("%a %d/%m %H:%M")

# ------------------------------------------------------------------ Barre latérale
with st.sidebar:
    st.title("🚢 Navigation")
    (st.success if store.connected_neo4j else st.info)(store_msg)
    ship_id = st.selectbox("Navire", list(ships), format_func=lambda i: ships[i]["name"])
    ship = ships[ship_id]
    compat = {p["id"] for p in store.compatible_ports(ship_id)}
    st.subheader("Itinéraire")
    rt = st.selectbox("Itinéraire prédéfini", ["(personnalisé)"] + list(routes), format_func=lambda i: i if i[0] != "R" else routes[i]["name"])
    default_stops = routes[rt]["stops"] if rt in routes else ["TUN", "PMI", "BCN"]
    stops = st.multiselect("Escales (dans l'ordre de sélection)", list(ports), default=default_stops,
                           format_func=lambda i: f"{ports[i]['name']}" + ("" if i in compat else " ⛔"))
    st.caption("⛔ = port incompatible avec le navire (tirant d'eau / longueur).")
    st.subheader("Météo")
    sev = st.slider("Sévérité globale", 0.3, 3.0, 1.0, 0.1, help="1 = situation climatologique moyenne")
    over = {}
    with st.expander("Surcharger une zone"):
        for z in zones:
            base_hs = min(8.0, max(0.2, z["hs_m"] * sev))
            if st.checkbox(f"Forcer {z['name']}", key=f"o_{z['id']}"):
                over[z["id"]] = {"hs": st.slider("Houle (m)", 0.2, 8.0, float(round(base_hs, 1)), 0.1, key=f"h_{z['id']}"),
                                 "wind": st.slider("Vent (nœuds)", 0.0, 60.0, float(round(z["wind_kn"], 0)), 1.0, key=f"w_{z['id']}")}
    st.subheader("Optimisation")
    preset = st.selectbox("Profil", list(PRESETS) + ["Personnalisé"])
    w = dict(PRESETS.get(preset, PRESETS["Équilibré"]))
    if preset == "Personnalisé":
        labels = {"cost": "Coût carburant", "em": "Émissions CO₂", "time": "Durée", "punct": "Ponctualité", "comfort": "Confort", "risk": "Sécurité"}
        for k, lab in labels.items(): w[k] = st.slider(lab, 0.0, 4.0, 1.0, 0.1, key=f"w_{k}")
    carbon = st.number_input("Prix du carbone (€/tCO₂)", 0.0, 500.0, 80.0, 5.0)
    with st.expander("Contraintes d'horaires"):
        tol_early = st.slider("Avance max. à l'arrivée (min)", 0, 480, 300, 30)
        tol_late = st.slider("Retard max. à l'arrivée (min)", 0, 480, 180, 30)
        max_delay = st.slider("Retard max. au départ (min)", 0, 480, 180, 30)
        min_stay = st.slider("Durée min. d'escale (min)", 60, 720, 360, 30)

wx = weather(zones, sev, over)

# ------------------------------------------------------------------ Calculs
st.title("Tableau de bord d'aide à la navigation maritime")
st.caption(f"{ship['name']} · {ship['loa_m']:.0f} m · tirant d'eau {ship['draft_m']} m · {ship['passengers']:.0f} passagers · "
           f"vitesse {ship['vmin_kn']:.0f}–{ship['vmax_kn']:.0f} nœuds (service {ship['vservice_kn']:.0f})")
bad = [s for s in stops if s not in compat]
if len(stops) < 2: st.warning("Sélectionnez au moins deux escales."); st.stop()
if bad: st.error("Ports incompatibles avec ce navire : " + ", ".join(ports[b]["name"] for b in bad)); st.stop()

ctxs = ctx_map(store, ship_id, wx)
try:
    pr = build_problem(store, ship_id, stops, wx, carbon, tol_early, tol_late, max_delay, min_stay, ctxs=ctxs)
except Exception as e:
    st.error(f"Itinéraire impossible : {e}"); st.stop()
base = baseline(pr)
plan = solve(pr, w)
if plan["status"] not in ("OPTIMAL", "FEASIBLE"):
    st.error("Aucun plan faisable avec ces contraintes d'horaires (statut : " + plan["status"] + "). "
             "Élargissez les tolérances ou changez d'itinéraire."); st.stop()
T, B = plan["totals"], base["totals"]

def color(c): return "#2e8b57" if c >= 75 else "#e0a030" if c >= 55 else "#c0392b"

def map_fig(legs, stop_list):
    fig = go.Figure()
    for l in legs:
        a, b = ports[l["src"]], ports[l["dst"]]
        fig.add_trace(go.Scattermap(lat=[a["lat"], b["lat"]], lon=[a["lon"], b["lon"]], mode="lines",
                      line=dict(width=4, color=color(l["comfort"])), hoverinfo="text", showlegend=False,
                      text=f"{a['name']} → {b['name']}<br>{l['dist_nm']:.0f} nm · {l['v']} nd · confort {l['comfort']:.0f}"))
    fig.add_trace(go.Scattermap(lat=[ports[s]["lat"] for s in stop_list], lon=[ports[s]["lon"] for s in stop_list],
                  mode="markers+text", marker=dict(size=11, color="#1F2A44"), text=[ports[s]["name"].split(" –")[0] for s in stop_list],
                  textposition="top right", showlegend=False, hoverinfo="skip"))
    zz = [(z, wx[z["id"]]) for z in zones]
    fig.add_trace(go.Scattermap(lat=[z["lat"] for z, _ in zz], lon=[z["lon"] for z, _ in zz], mode="markers",
                  marker=dict(size=[10 + 7 * v["hs"] for _, v in zz], color=[v["hs"] for _, v in zz], colorscale="YlOrRd", cmin=0, cmax=5, opacity=0.45),
                  hoverinfo="text", showlegend=False, text=[f"{z['name']}<br>houle {v['hs']:.1f} m · vent {v['wind']:.0f} nd" for z, v in zz]))
    fig.update_layout(map=dict(style="open-street-map", center=dict(lat=40.0, lon=9.5), zoom=4.1), margin=dict(l=0, r=0, t=0, b=0), height=470)
    return fig

tabs = st.tabs(["Vue d'ensemble", "Plan optimisé", "Graphe & contraintes", "Routage météo-optimal", "Scénarios", "Conformité", "Cypher"])

# ------------------------------------------------------------------ 1. Vue d'ensemble
with tabs[0]:
    k = st.columns(5)
    k[0].metric("Coût carburant + carbone", f"{T['cost_eur']/1000:,.0f} k€", f"{(T['cost_eur']/B['cost_eur']-1)*100:+.0f} % vs référence", delta_color="inverse")
    k[1].metric("Carburant", f"{T['fuel_t']:,.0f} t", f"{(T['fuel_t']/B['fuel_t']-1)*100:+.0f} %", delta_color="inverse")
    k[2].metric("Émissions CO₂", f"{T['co2_t']:,.0f} t", f"{(T['co2_t']/B['co2_t']-1)*100:+.0f} %", delta_color="inverse")
    k[3].metric("Confort moyen", f"{T['comfort']:.0f} / 100", f"{T['comfort']-B['comfort']:+.1f}")
    k[4].metric("Ponctualité (écart cumulé)", f"{T['punct_min']:.0f} min", f"{T['punct_min']-B['punct_min']:+.0f} min", delta_color="inverse")
    st.caption("Référence = vitesse de service constante, départs à l'heure, attente en mer si arrivée avancée.")
    c1, c2 = st.columns([3, 1])
    c1.plotly_chart(map_fig(plan["legs"], [s["port"] for s in plan["stops"] if s["kind"] == "call"]), width='stretch')
    with c2:
        st.subheader("Alertes")
        al = weather_alerts(wx)
        if not al: st.success("Aucune alerte météo.")
        for a in al: (st.error if a["niveau"] == "Danger" else st.warning)(f"**{a['zone']}** – {a['message']}")
        for c in pr.ctxs:
            if c["cap"] < 99: st.warning(f"Plafond {c['cap']:.0f} nd sur {c['leg']['id']} (mauvais temps)")
        st.caption("Carte : trait = confort du tronçon (vert → rouge) ; disques = houle par zone.")

# ------------------------------------------------------------------ 2. Plan optimisé
with tabs[1]:
    rows = []
    for l, c in zip(plan["legs"], pr.ctxs):
        rows.append({"Tronçon": f"{ports[l['src']]['name'].split(' –')[0]} → {ports[l['dst']]['name'].split(' –')[0]}",
                     "Distance (nm)": round(l["dist_nm"]), "Vitesse (nd)": l["v"], "Mer (h)": round(l["hours"], 1),
                     "Attente (h)": round(l["wait_min"] / 60, 1), "Départ": fmt_t(l["t_dep"]), "Arrivée": fmt_t(l["t_arr"]),
                     "Carburant (t)": round(l["fuel_t"], 1), "CO₂ (t)": round(l["co2_t"], 0), "Confort": round(l["comfort"]),
                     "Risque": round(l["risk"], 2), "Houle (m)": round(c["hs"], 1)})
    st.dataframe(pd.DataFrame(rows), width='stretch', hide_index=True)
    g = []
    for i, s in enumerate(plan["stops"]):
        if s["kind"] == "call" and 0 < i < len(plan["stops"]) - 1:
            g.append({"Tâche": ports[s["port"]]["name"].split(" –")[0], "Début": BASE + dt.timedelta(minutes=s["arr"]), "Fin": BASE + dt.timedelta(minutes=s["dep"]), "Type": "Escale"})
    for l in plan["legs"]:
        g.append({"Tâche": "En mer", "Début": BASE + dt.timedelta(minutes=l["t_dep"]), "Fin": BASE + dt.timedelta(minutes=l["t_dep"] + l["minutes"]), "Type": f"Navigation ({l['v']} nd)"})
        if l["wait_min"] > 0:
            g.append({"Tâche": "En mer", "Début": BASE + dt.timedelta(minutes=l["t_dep"] + l["minutes"]), "Fin": BASE + dt.timedelta(minutes=l["t_arr"]), "Type": "Attente"})
    fig = px.timeline(pd.DataFrame(g), x_start="Début", x_end="Fin", y="Tâche", color="Type", height=380)
    fig.update_yaxes(autorange="reversed"); st.plotly_chart(fig, width='stretch')
    st.caption("Chaque escale a une arrivée cible (08h00) et un départ cible ; le solveur CP-SAT choisit la vitesse de chaque tronçon et les horaires réels dans les fenêtres autorisées.")

# ------------------------------------------------------------------ 3. Graphe & contraintes
with tabs[2]:
    a, b = st.columns(2)
    with a:
        st.subheader("Ports compatibles avec le navire")
        st.dataframe(pd.DataFrame([{"Port": p["name"], "Pays": p["country"], "Tirant d'eau max (m)": p["max_draft_m"], "LOA max (m)": p["max_loa_m"],
                     "Compatible": p["id"] in compat} for p in ports.values()]), hide_index=True, width='stretch')
        st.caption(f"Règle : tirant d'eau port ≥ {ship['draft_m']} m + {Q.UKC} m de marge, et longueur port ≥ {ship['loa_m']:.0f} m.")
    with b:
        st.subheader("Règlements applicables sur l'itinéraire")
        seen = {}
        for c in pr.ctxs:
            for r in c["regs"]: seen.setdefault(r["id"], {"Règlement": r["name"], "Type": r["kind"], "Valeur": r["value"], "Tronçons": []})["Tronçons"].append(c["leg"]["id"])
        for v in seen.values(): v["Tronçons"] = ", ".join(v["Tronçons"])
        st.dataframe(pd.DataFrame(list(seen.values())), hide_index=True, width='stretch')
        st.caption("Valeurs de limitation = exemples pédagogiques à remplacer par les textes en vigueur.")
    st.subheader("Zones météo (état courant)")
    st.dataframe(pd.DataFrame([{"Zone": v["name"], "Houle (m)": round(v["hs"], 1), "Vent (nd)": round(v["wind"]), "Risque de base": v["risk"]} for v in wx.values()]), hide_index=True, width='stretch')

# ------------------------------------------------------------------ 4. Routage
with tabs[3]:
    c = st.columns(3)
    o = c[0].selectbox("Origine", sorted(compat), index=0, format_func=lambda i: ports[i]["name"])
    d = c[1].selectbox("Destination", sorted(compat), index=min(3, len(compat) - 1), format_func=lambda i: ports[i]["name"])
    kk = c[2].slider("Nombre d'itinéraires", 1, 5, 3)
    if o == d: st.info("Choisissez deux ports différents.")
    else:
        res = route(store, ship_id, wx, o, d, w, carbon, k=kk, ctxs=ctxs)
        st.dataframe(pd.DataFrame([{"Rang": i + 1, "Itinéraire": " → ".join(r["path"]), "Distance (nm)": round(r["dist_nm"]), "Durée (h)": round(r["hours"], 1),
                     "Carburant (t)": round(r["fuel_t"]), "CO₂ (t)": round(r["co2_t"]), "Coût (k€)": round(r["cost_eur"] / 1000), "Confort": round(r["comfort"]),
                     "Risque max": round(r["risk_max"], 2), "Score": round(r["score"], 2)} for i, r in enumerate(res)]), hide_index=True, width='stretch')
        st.caption("Plus court chemin pondéré (NetworkX, Dijkstra / chemins simples) sur le sous-graphe des ports compatibles ; poids = profil d'optimisation choisi, vitesse de service.")
        lg = [{**{"src": ctxs[l]["leg"]["src"], "dst": ctxs[l]["leg"]["dst"], "dist_nm": ctxs[l]["leg"]["dist_nm"], "v": 0, "comfort": 80}} for l in res[0]["legs"]]
        st.plotly_chart(map_fig(lg, res[0]["path"]), width='stretch')

# ------------------------------------------------------------------ 5. Scénarios
with tabs[4]:
    st.subheader("Profils d'optimisation comparés")
    rows = [{"Profil": "Référence (sans optimisation)", **{k_: B[k_] for k_ in ("cost_eur", "fuel_t", "co2_t", "duration_h", "comfort", "risk_max", "punct_min")}}]
    sols = {}
    for n_, w_ in PRESETS.items():
        s_ = solve(pr, w_, 5.0); sols[n_] = s_
        if s_["totals"]: rows.append({"Profil": n_, **{k_: s_["totals"][k_] for k_ in ("cost_eur", "fuel_t", "co2_t", "duration_h", "comfort", "risk_max", "punct_min")}})
    df = pd.DataFrame(rows).rename(columns={"cost_eur": "Coût (€)", "fuel_t": "Carburant (t)", "co2_t": "CO₂ (t)", "duration_h": "Durée (h)", "comfort": "Confort", "risk_max": "Risque max", "punct_min": "Écart horaire (min)"})
    st.dataframe(df.round(1), hide_index=True, width='stretch')
    st.subheader("Frontière de compromis (Pareto)")
    pa, pb = st.columns(2)
    A = pa.selectbox("Profil λ = 1", list(PRESETS), index=1); Bn = pb.selectbox("Profil λ = 0", list(PRESETS), index=3)
    pts = sweep(pr, PRESETS[A], PRESETS[Bn], 9, 4.0)
    pf = pd.DataFrame([{"λ": round(l, 2), "Coût (k€)": s_["totals"]["cost_eur"] / 1000, "CO₂ (t)": s_["totals"]["co2_t"], "Confort": s_["totals"]["comfort"],
                        "Durée (h)": s_["totals"]["duration_h"]} for l, s_ in pts if s_["totals"]])
    ax = st.columns(2); xa = ax[0].selectbox("Axe X", ["Coût (k€)", "CO₂ (t)", "Durée (h)"], 0); ya = ax[1].selectbox("Axe Y", ["Confort", "Durée (h)", "CO₂ (t)"], 0)
    st.plotly_chart(px.scatter(pf, x=xa, y=ya, color="λ", text="λ", height=380).update_traces(textposition="top center", marker_size=12), width='stretch')

# ------------------------------------------------------------------ 6. Conformité
with tabs[5]:
    chk = pd.DataFrame(check_plan(store, pr, plan))
    nv = int((chk["statut"] == "VIOLATION").sum())
    (st.error if nv else st.success)(f"{nv} violation(s) – plan optimisé" if nv else "Plan conforme : ports, vitesses plafonnées et fenêtres horaires respectés.")
    st.dataframe(chk, hide_index=True, width='stretch')
    with st.expander("Contrôle de la référence (sans optimisation)"):
        cb = pd.DataFrame(check_plan(store, pr, base)); st.dataframe(cb[cb["statut"] != "INFO"], hide_index=True, width='stretch')

# ------------------------------------------------------------------ 7. Cypher
with tabs[6]:
    st.write("Requêtes qui alimentent le tableau de bord (paramètres : navire, tronçon, route).")
    for title, q, params in [("Ports compatibles", Q.Q_COMPAT, {"ship": ship_id, "ukc": Q.UKC}),
                             ("Règlements d'un tronçon", Q.Q_LEGREGS, {"ship": ship_id, "leg": pr.ctxs[0]["leg"]["id"]}),
                             ("Zones sensibles d'une route", Q.Q_SENSITIVE, {"route": "RT1", "hs": 1.5, "risk": 0.6})]:
        st.markdown(f"**{title}**"); st.code(q, language="cypher")
        if store.connected_neo4j:
            try: st.dataframe(pd.DataFrame(store.run(q, **params)), hide_index=True, width='stretch')
            except Exception as e: st.error(str(e))
    if not store.connected_neo4j: st.info("Définissez NEO4J_URI / NEO4J_USER / NEO4J_PASSWORD pour exécuter ces requêtes en direct.")
