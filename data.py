import csv
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
NUM = {"ports": ("lat","lon","max_draft_m","max_loa_m"),
       "ships": ("loa_m","draft_m","vmin_kn","vmax_kn","vservice_kn","k_fuel","hotel_t_h","passengers"),
       "zones": ("lat","lon","hs_m","wind_kn","risk"),
       "regulations": ("value","portion","threshold"),
       "legs": ("dist_nm",)}

def _read(name):
    with open(DATA / f"{name}.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in NUM.get(name, ()):
            r[k] = float(r[k])
    return rows

def load_all():
    d = {n: _read(n) for n in ("ports","ships","zones","regulations","legs","routes")}
    for l in d["legs"]: l["zones"] = [z for z in l["zones"].split(";") if z]
    for r in d["regulations"]: r["targets"] = r.pop("applies_to").split(";")
    for r in d["routes"]: r["stops"] = r["stops"].split(";")
    return d
