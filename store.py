"""Accès au graphe de connaissances : Neo4j (réel) ou mémoire (secours, mêmes résultats)."""
import os
from . import cypher as Q
from .data import load_all

class MemoryStore:
    name = "Mémoire (CSV, équivalent du graphe)"
    connected_neo4j = False
    def __init__(self):
        self._d = load_all()
        self._ships = {s["id"]: s for s in self._d["ships"]}
    def ships(self): return list(self._d["ships"])
    def ship(self, sid): return self._ships[sid]
    def ports(self): return list(self._d["ports"])
    def zones(self): return list(self._d["zones"])
    def legs(self): return list(self._d["legs"])
    def regulations(self): return list(self._d["regulations"])
    def routes(self): return list(self._d["routes"])
    def compatible_ports(self, sid):
        s = self._ships[sid]
        return [p for p in self._d["ports"] if p["max_draft_m"] >= s["draft_m"] + Q.UKC and p["max_loa_m"] >= s["loa_m"]]
    def leg_regulations(self, sid, leg_id):
        leg = next(l for l in self._d["legs"] if l["id"] == leg_id)
        out = []
        for r in self._d["regulations"]:
            zs = [z for z in leg["zones"] if z in r["targets"]]
            if zs: out.append({**r, "zones": zs})
        return out
    def run(self, query, **params): return None  # Cypher libre indisponible hors Neo4j

class Neo4jStore:
    name = "Neo4j"
    connected_neo4j = True
    def __init__(self, uri, user, password, database=None):
        from neo4j import GraphDatabase
        self._drv = GraphDatabase.driver(uri, auth=(user, password))
        self._drv.verify_connectivity()
        self._db = database
        self._cache = {}
    def run(self, query, **params):
        with self._drv.session(database=self._db) as s:
            return [r.data() for r in s.run(query, **params)]
    def _once(self, key, fn):
        if key not in self._cache: self._cache[key] = fn()
        return self._cache[key]
    def ships(self): return self._once("ships", lambda: [r["s"] for r in self.run(Q.Q_SHIPS)])
    def ship(self, sid): return next(s for s in self.ships() if s["id"] == sid)
    def ports(self): return self._once("ports", lambda: [r["p"] for r in self.run(Q.Q_PORTS)])
    def zones(self): return self._once("zones", lambda: [r["z"] for r in self.run(Q.Q_ZONES)])
    def legs(self): return self._once("legs", lambda: self.run(Q.Q_LEGS))
    def regulations(self):
        return self._once("regs", lambda: [{**r["g"], "targets": r["targets"]} for r in self.run(Q.Q_REGS)])
    def routes(self): return self._once("routes", lambda: self.run(Q.Q_ROUTES))
    def compatible_ports(self, sid): return [r["p"] for r in self.run(Q.Q_COMPAT, ship=sid, ukc=Q.UKC)]
    def leg_regulations(self, sid, leg_id):
        return [{**r["g"], "zones": r["zones"]} for r in self.run(Q.Q_LEGREGS, ship=sid, leg=leg_id)]

def get_store():
    """Neo4j si NEO4J_URI est défini et joignable, sinon mémoire. Retourne (store, message)."""
    uri = os.getenv("NEO4J_URI")
    if uri:
        try:
            st = Neo4jStore(uri, os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD", "neo4j"),
                            os.getenv("NEO4J_DATABASE"))
            return st, f"Connecté à Neo4j ({uri})"
        except Exception as e:  # noqa
            return MemoryStore(), f"Neo4j indisponible ({type(e).__name__}) – mode mémoire"
    return MemoryStore(), "NEO4J_URI non défini – mode mémoire (mêmes données, mêmes résultats)"
