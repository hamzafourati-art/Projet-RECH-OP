"""Exporte le jeu de données du projet (CSV + Excel + dictionnaire) et les résultats d'optimisation."""
import sys, shutil, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
import pandas as pd
from navmar.store import MemoryStore
from navmar.model import weather
from navmar.optimize import build_problem, solve, baseline, PRESETS, START
from navmar.data import DATA

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "dataset_navmar"); OUT.mkdir(parents=True, exist_ok=True)
DICO = [
 ("ports.csv","id","Code du port"),("ports.csv","name","Nom du port"),("ports.csv","country","Pays"),("ports.csv","lat/lon","Coordonnées (degrés décimaux)"),
 ("ports.csv","max_draft_m","Tirant d'eau maximal admis (m)"),("ports.csv","max_loa_m","Longueur hors-tout maximale admise (m)"),
 ("ships.csv","id / name","Code et nom du navire"),("ships.csv","loa_m / draft_m","Longueur (m) / tirant d'eau (m)"),
 ("ships.csv","vmin_kn / vmax_kn / vservice_kn","Vitesses minimale, maximale, de service (nœuds)"),
 ("ships.csv","k_fuel","Coefficient de propulsion : carburant (t/h) = k · v³ · facteur météo"),("ships.csv","hotel_t_h","Charge hôtelière (t de carburant par heure)"),("ships.csv","passengers","Capacité passagers"),
 ("zones.csv","id / name / lat / lon","Zone météo (code, nom, centre)"),("zones.csv","hs_m","Hauteur significative de houle moyenne (m)"),
 ("zones.csv","wind_kn","Vent moyen (nœuds)"),("zones.csv","risk","Indice de risque de base (0–1)"),
 ("regulations.csv","kind","speed_limit | fuel_sulphur | heavy_weather_cap"),("regulations.csv","value","Limite de vitesse (nd), teneur en soufre (%) ou plafond (nd)"),
 ("regulations.csv","portion","Part du tronçon concernée (0–1)"),("regulations.csv","threshold","Seuil de houle (m) pour heavy_weather_cap"),
 ("regulations.csv","source / applies_to","Référence du texte / zones concernées (séparées par ;)"),
 ("legs.csv","id / src / dst","Tronçon orienté et ses ports de départ / d'arrivée"),("legs.csv","dist_nm","Distance estimée (milles nautiques) = orthodromie × 1,10"),("legs.csv","zones","Zones météo traversées (séparées par ;)"),
 ("routes.csv","id / name / stops","Itinéraire prédéfini : escales dans l'ordre (séparées par ;)"),
 ("plan_*.csv","v, hours, wait_min, fuel_t, co2_t, comfort, risk","Résultat par tronçon : vitesse (nd), heures de mer, attente (min), carburant, CO2, confort (0–100), risque (0–1)"),
 ("comparaison_profils.csv","*","Totaux par profil d'optimisation (coût €, carburant t, CO2 t, durée h, confort, risque, écart horaire min)"),
]
NOTE = ("DONNÉES PÉDAGOGIQUES : toutes les valeurs (ports, navires, météo, règlements, distances) sont des ordres de grandeur "
        "construits pour le projet, pas des mesures. À remplacer par des données réelles (AIS, météo, textes en vigueur).")

for f in DATA.glob("*.csv"): shutil.copy(f, OUT / f.name)
s = MemoryStore(); pr = build_problem(s, "MAJ", s.routes()[0]["stops"], weather(s.zones(), 1.0))
plans = {"reference": baseline(pr), **{n.lower().replace("é", "e"): solve(pr, w) for n, w in PRESETS.items()}}
cmp_rows = []
for n, p in plans.items():
    rows = [{"tronçon": l["leg_id"], "dist_nm": l["dist_nm"], "v_nd": l["v"], "heures_mer": round(l["hours"], 2), "attente_min": l["wait_min"],
             "depart_min": l["t_dep"], "arrivee_min": l["t_arr"], "carburant_t": round(l["fuel_t"], 2), "co2_t": round(l["co2_t"], 2),
             "confort": round(l["comfort"], 1), "risque": round(l["risk"], 3)} for l in p["legs"]]
    pd.DataFrame(rows).to_csv(OUT / f"plan_RT1_{n}.csv", index=False)
    t = p["totals"]; cmp_rows.append({"profil": n, **{k: round(t[k], 2) for k in ("cost_eur","fuel_t","co2_t","duration_h","comfort","risk_max","punct_min","wait_h")}})
cmp = pd.DataFrame(cmp_rows); cmp.to_csv(OUT / "comparaison_profils.csv", index=False)
dico = pd.DataFrame(DICO, columns=["fichier", "colonne", "description"]); dico.to_csv(OUT / "dictionnaire_donnees.csv", index=False)
(OUT / "LISEZ-MOI.txt").write_text(f"{NOTE}\n\nItinéraire des plans : RT1 (TUN→PMI→BCN→MRS→GOA→CVV→NAP→TUN), navire MAJ, météo moyenne, 1er départ à 18h00 (minute {START}).\nTemps en minutes depuis minuit du jour 0.\n", encoding="utf-8")
with pd.ExcelWriter(OUT / "dataset_navmar.xlsx") as xw:
    for f in sorted(OUT.glob("*.csv")): pd.read_csv(f).to_excel(xw, sheet_name=f.stem[:31], index=False)
with zipfile.ZipFile(OUT.with_suffix(".zip"), "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(OUT.iterdir()): z.write(f, f"dataset_navmar/{f.name}")
print("OK", OUT.with_suffix(".zip"), sorted(p.name for p in OUT.iterdir()))
