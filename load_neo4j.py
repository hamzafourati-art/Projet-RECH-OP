"""Charge les CSV dans Neo4j (graphe de connaissances). Usage : python scripts/load_neo4j.py [--reset]"""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from neo4j import GraphDatabase
from navmar import cypher as Q
from navmar.data import load_all

uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
drv = GraphDatabase.driver(uri, auth=(os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD", "navmar-pass")))
d = load_all()
with drv.session(database=os.getenv("NEO4J_DATABASE")) as s:
    if "--reset" in sys.argv: s.run("MATCH (n) DETACH DELETE n")
    for c in Q.CONSTRAINTS: s.run(c)
    s.run(Q.LOAD["ships"], rows=d["ships"]); s.run(Q.LOAD["ports"], rows=d["ports"]); s.run(Q.LOAD["zones"], rows=d["zones"])
    s.run(Q.LOAD["regs"], rows=d["regulations"]); s.run(Q.LOAD["legs"], rows=d["legs"])
    s.run(Q.LOAD["subject"]); s.run(Q.LOAD["routes"], rows=d["routes"])
    n = s.run("MATCH (n) RETURN count(n) AS n").single()["n"]; r = s.run("MATCH ()-[r]->() RETURN count(r) AS r").single()["r"]
print(f"Graphe chargé dans {uri} : {n} nœuds, {r} relations")
