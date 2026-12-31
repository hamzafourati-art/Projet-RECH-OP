"""Démo en ligne de commande : plan optimisé vs référence pour l'itinéraire RT1 (sans Neo4j)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from navmar.store import get_store
from navmar.model import weather
from navmar.optimize import build_problem, solve, baseline, PRESETS

store, msg = get_store(); print(msg)
pr = build_problem(store, "MAJ", store.routes()[0]["stops"], weather(store.zones(), 1.0))
b = baseline(pr)["totals"]
print(f"{'Profil':<12}{'Coût k€':>9}{'Carb. t':>9}{'CO2 t':>8}{'Durée h':>9}{'Confort':>9}")
print(f"{'Référence':<12}{b['cost_eur']/1e3:>9.0f}{b['fuel_t']:>9.0f}{b['co2_t']:>8.0f}{b['duration_h']:>9.0f}{b['comfort']:>9.1f}")
for n, w in PRESETS.items():
    t = solve(pr, w)["totals"]
    print(f"{n:<12}{t['cost_eur']/1e3:>9.0f}{t['fuel_t']:>9.0f}{t['co2_t']:>8.0f}{t['duration_h']:>9.0f}{t['comfort']:>9.1f}")
