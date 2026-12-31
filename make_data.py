"""Génère les jeux de données CSV (valeurs PÉDAGOGIQUES, à remplacer par des données réelles)."""
import csv, math, pathlib
D = pathlib.Path(__file__).resolve().parent.parent / "data"; D.mkdir(exist_ok=True)

def w(name, header, rows):
    with open(D / name, "w", newline="", encoding="utf-8") as f:
        cw = csv.writer(f); cw.writerow(header); cw.writerows(rows)

def hav_nm(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2-la1)/2)**2 + math.cos(la1)*math.cos(la2)*math.sin((lo2-lo1)/2)**2
    return 2*3440.065*math.asin(math.sqrt(h))

ports = [("TUN","Tunis – La Goulette","Tunisie",36.82,10.30,10.0,330),
 ("PMI","Palma de Majorque","Espagne",39.56,2.63,11.0,350),
 ("BCN","Barcelone","Espagne",41.35,2.17,14.0,360),
 ("MRS","Marseille","France",43.30,5.35,14.0,340),
 ("GOA","Gênes","Italie",44.40,8.92,13.0,350),
 ("CVV","Civitavecchia (Rome)","Italie",42.09,11.79,12.0,340),
 ("NAP","Naples","Italie",40.84,14.27,11.0,340),
 ("MLA","La Valette","Malte",35.90,14.52,14.0,360),
 ("MES","Messine","Italie",38.19,15.56,9.0,300),
 ("POR","Portofino","Italie",44.30,9.21,4.5,120)]
w("ports.csv", ["id","name","country","lat","lon","max_draft_m","max_loa_m"], ports)

w("ships.csv", ["id","name","loa_m","draft_m","vmin_kn","vmax_kn","vservice_kn","k_fuel","hotel_t_h","passengers"],
  [("MAJ","Méditerranée Majestic",294,8.2,10,22,19,0.00086,0.90,3000),
   ("MIS","Mistral Star",215,6.5,9,21,18,0.00052,0.50,1500),
   ("AZU","Azur Explorer",110,4.0,8,16,13,0.00012,0.08,300)])

w("zones.csv", ["id","name","lat","lon","hs_m","wind_kn","risk"],
  [("SIC","Canal de Sicile",36.0,12.5,1.3,17,0.50),("TYR","Mer Tyrrhénienne",40.0,12.5,1.1,14,0.35),
   ("LIG","Mer Ligure",43.6,8.7,1.0,13,0.40),("GDL","Golfe du Lion",42.8,4.5,1.6,20,0.70),
   ("BAL","Baléares",39.3,3.0,1.0,14,0.35),("MES","Détroit de Messine",38.2,15.6,0.6,12,0.50)])

OPEN = "SIC;TYR;LIG;GDL;BAL"
w("regulations.csv", ["id","name","kind","value","portion","threshold","source","applies_to"],
  [("R_SECA","Zone d'émissions de soufre – Méditerranée (0,10 % S)","fuel_sulphur",0.10,1.0,0,"MARPOL Annexe VI (à vérifier)",OPEN+";MES"),
   ("R_MES","Limitation de vitesse – Détroit de Messine","speed_limit",10,0.35,0,"Exemple pédagogique","MES"),
   ("R_PEL","Recommandation de vitesse – sanctuaire Pelagos","speed_limit",13,0.30,0,"Exemple pédagogique","LIG"),
   ("R_HW","Plafond de vitesse par mauvais temps (houle ≥ seuil)","heavy_weather_cap",12,1.0,4.0,"Consigne interne (exemple)",OPEN)])

legs = [("TUN","MLA","SIC"),("TUN","NAP","SIC;TYR"),("TUN","CVV","SIC;TYR"),("TUN","PMI","BAL"),
 ("MLA","NAP","SIC;TYR"),("MLA","MES","SIC;MES"),("MES","NAP","MES;TYR"),("NAP","CVV","TYR"),
 ("CVV","GOA","TYR;LIG"),("GOA","MRS","LIG;GDL"),("MRS","BCN","GDL"),("BCN","PMI","BAL"),
 ("PMI","MRS","BAL;GDL"),("CVV","MRS","TYR;LIG;GDL"),("CVV","BCN","TYR;BAL"),("NAP","PMI","TYR;BAL"),
 ("GOA","POR","LIG"),("POR","MRS","LIG;GDL")]
P = {p[0]: (p[3], p[4]) for p in ports}
rows = []
for a, b, z in legs:
    d = round(hav_nm(P[a], P[b]) * 1.10, 1)
    rows += [(f"{a}-{b}", a, b, d, z), (f"{b}-{a}", b, a, d, z)]
w("legs.csv", ["id","src","dst","dist_nm","zones"], rows)

w("routes.csv", ["id","name","stops"],
  [("RT1","Méditerranée occidentale (7 escales)","TUN;PMI;BCN;MRS;GOA;CVV;NAP;TUN"),
   ("RT2","Italie – Malte (5 escales)","TUN;MLA;MES;NAP;CVV;TUN"),
   ("RT3","Riviera (petit navire)","GOA;POR;MRS;GOA")])
print("données écrites dans", D)
