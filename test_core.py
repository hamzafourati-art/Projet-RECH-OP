import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pytest
from navmar.store import MemoryStore
from navmar.model import weather
from navmar.routing import route, ctx_map
from navmar.optimize import build_problem, solve, baseline, PRESETS
from navmar.compliance import check_plan

S = MemoryStore(); RT1 = S.routes()[0]["stops"]

def test_ports_compatibles():
    assert "POR" not in {p["id"] for p in S.compatible_ports("MAJ")}
    assert "POR" in {p["id"] for p in S.compatible_ports("AZU")}

def test_reglements_troncon():
    kinds = {r["kind"] for r in S.leg_regulations("MAJ", "MES-NAP")}
    assert {"speed_limit", "fuel_sulphur"} <= kinds

def test_port_incompatible_refuse():
    with pytest.raises(ValueError): build_problem(S, "MAJ", ["GOA", "POR", "MRS"], weather(S.zones()))

def test_plan_faisable_et_conforme():
    pr = build_problem(S, "MAJ", RT1, weather(S.zones())); plan = solve(pr, PRESETS["Équilibré"])
    assert plan["status"] == "OPTIMAL"
    assert not [c for c in check_plan(S, pr, plan) if c["statut"] == "VIOLATION"]

def test_optimisation_meilleure_que_reference():
    pr = build_problem(S, "MAJ", RT1, weather(S.zones()))
    assert solve(pr, PRESETS["Éco"])["totals"]["cost_eur"] < baseline(pr)["totals"]["cost_eur"]

def test_poids_cout_reduit_carburant():
    pr = build_problem(S, "MAJ", RT1, weather(S.zones()))
    eco = solve(pr, {**PRESETS["Éco"], "cost": 5.0, "comfort": 0.0, "risk": 0.0})["totals"]["fuel_t"]
    conf = solve(pr, {**PRESETS["Confort"], "cost": 0.0, "em": 0.0})["totals"]["fuel_t"]
    assert eco <= conf

def test_plafond_mauvais_temps():
    wx = weather(S.zones(), 3.0); pr = build_problem(S, "MAJ", RT1, wx)
    plan = solve(pr, PRESETS["Équilibré"])
    assert all(l["v"] <= c["cap"] for l, c in zip(plan["legs"], pr.ctxs))

def test_routage_evite_port_incompatible():
    res = route(S, "MAJ", weather(S.zones()), "GOA", "MRS", k=3)
    assert all("POR" not in r["path"] for r in res)
