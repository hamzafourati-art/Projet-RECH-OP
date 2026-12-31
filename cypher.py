"""Requêtes Cypher du projet (schéma : Ship, Port, Regulation, WeatherZone, Route, Leg)."""
UKC = 0.5  # marge sous quille (m) exigée en plus du tirant d'eau

CONSTRAINTS = [f"CREATE CONSTRAINT {l.lower()}_id IF NOT EXISTS FOR (n:{l}) REQUIRE n.id IS UNIQUE"
               for l in ("Ship","Port","Regulation","WeatherZone","Route","Leg")]

LOAD = {
 "ships": "UNWIND $rows AS r MERGE (s:Ship {id:r.id}) SET s += r",
 "ports": "UNWIND $rows AS r MERGE (p:Port {id:r.id}) SET p += r",
 "zones": "UNWIND $rows AS r MERGE (z:WeatherZone {id:r.id}) SET z += r",
 "regs":  "UNWIND $rows AS r MERGE (g:Regulation {id:r.id}) SET g += r{.id,.name,.kind,.value,.portion,.threshold,.source} "
          "WITH g, r UNWIND r.targets AS t MATCH (z:WeatherZone {id:t}) MERGE (g)-[:APPLIES_TO]->(z)",
 "legs":  "UNWIND $rows AS r MERGE (l:Leg {id:r.id}) SET l.dist_nm = r.dist_nm "
          "WITH l, r MATCH (a:Port {id:r.src}), (b:Port {id:r.dst}) "
          "MERGE (l)-[:DEPARTS_FROM]->(a) MERGE (l)-[:ARRIVES_AT]->(b) "
          "WITH l, r UNWIND r.zones AS zid MATCH (z:WeatherZone {id:zid}) MERGE (l)-[:CROSSES]->(z)",
 "subject": "MATCH (s:Ship), (g:Regulation) MERGE (s)-[:SUBJECT_TO]->(g)",
 "routes": "UNWIND $rows AS r MERGE (t:Route {id:r.id}) SET t.name = r.name "
           "WITH t, r UNWIND range(0, size(r.stops)-2) AS i "
           "MATCH (l:Leg {id: r.stops[i] + '-' + r.stops[i+1]}) MERGE (t)-[:HAS_LEG {seq:i}]->(l)",
}

Q_SHIPS   = "MATCH (s:Ship) RETURN s{.*} AS s ORDER BY s.name"
Q_PORTS   = "MATCH (p:Port) RETURN p{.*} AS p ORDER BY p.name"
Q_ZONES   = "MATCH (z:WeatherZone) RETURN z{.*} AS z"
Q_LEGS    = ("MATCH (l:Leg)-[:DEPARTS_FROM]->(a:Port), (l)-[:ARRIVES_AT]->(b:Port) "
             "OPTIONAL MATCH (l)-[:CROSSES]->(z:WeatherZone) "
             "WITH l, a, b, collect(z.id) AS zones "
             "RETURN l.id AS id, a.id AS src, b.id AS dst, l.dist_nm AS dist_nm, zones")
Q_REGS    = ("MATCH (g:Regulation) OPTIONAL MATCH (g)-[:APPLIES_TO]->(z:WeatherZone) "
             "RETURN g{.*} AS g, collect(z.id) AS targets")
Q_ROUTES  = ("MATCH (t:Route)-[h:HAS_LEG]->(l:Leg)-[:DEPARTS_FROM]->(a:Port), (l)-[:ARRIVES_AT]->(b:Port) "
             "WITH t, h, a, b ORDER BY t.id, h.seq "
             "WITH t, collect(a.id) AS srcs, collect(b.id) AS dsts "
             "RETURN t.id AS id, t.name AS name, srcs + [last(dsts)] AS stops")
# Contraintes : ports compatibles avec les caractéristiques techniques du navire
Q_COMPAT  = ("MATCH (s:Ship {id:$ship}), (p:Port) "
             "WHERE p.max_draft_m >= s.draft_m + $ukc AND p.max_loa_m >= s.loa_m "
             "RETURN p{.*} AS p ORDER BY p.name")
# Contraintes : règlements applicables à un navire sur un tronçon donné
Q_LEGREGS = ("MATCH (:Ship {id:$ship})-[:SUBJECT_TO]->(g:Regulation)-[:APPLIES_TO]->(z:WeatherZone)"
             "<-[:CROSSES]-(l:Leg {id:$leg}) "
             "RETURN g{.*} AS g, collect(DISTINCT z.id) AS zones")
# Zones sensibles traversées par une route
Q_SENSITIVE = ("MATCH (:Route {id:$route})-[:HAS_LEG]->(l:Leg)-[:CROSSES]->(z:WeatherZone) "
               "WHERE z.hs_m >= $hs OR z.risk >= $risk "
               "RETURN z.name AS zone, z.hs_m AS hs_m, z.risk AS risk, collect(DISTINCT l.id) AS troncons")
