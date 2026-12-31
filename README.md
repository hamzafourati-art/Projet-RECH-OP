# Aide à la navigation d'un paquebot – graphe de connaissances + recherche opérationnelle

Tableau de bord interactif (Streamlit) qui combine :
- un **graphe de connaissances Neo4j** : `Ship, Port, Regulation, WeatherZone, Route, Leg` reliés par
  `DEPARTS_FROM, ARRIVES_AT, CROSSES, SUBJECT_TO, APPLIES_TO, HAS_LEG` ;
- des **modèles de recherche opérationnelle** : routage météo-optimal (NetworkX), ordonnancement des escales et
  arbitrage vitesse / consommation / horaires (OR-Tools CP-SAT), vérification de conformité ;
- un **tableau de bord** : fiche navire, carte, indicateurs, alertes, plan horaire, scénarios et frontière de Pareto.

## Lancer (2 minutes)
```bash
pip install -r requirements.txt
streamlit run app.py          # mode mémoire : mêmes données que le graphe, sans Neo4j
python scripts/demo.py        # démo console
pytest -q                     # 8 tests
python scripts/export_dataset.py   # exporte CSV + Excel + dictionnaire + résultats
```

## Avec Neo4j
```bash
docker compose up -d                      # Neo4j sur bolt://localhost:7687 (neo4j / navmar-pass)
export NEO4J_URI=bolt://localhost:7687 NEO4J_USER=neo4j NEO4J_PASSWORD=navmar-pass
python scripts/load_neo4j.py --reset      # crée contraintes, nœuds et relations
streamlit run app.py                      # la barre latérale indique « Connecté à Neo4j »
```
Les requêtes Cypher sont dans `navmar/cypher.py` (onglet « Cypher » du tableau de bord).
> Le mode Neo4j n'a pas pu être exécuté contre un serveur réel pendant le développement (seul le mode mémoire est testé) :
> si une requête échoue, corrigez-la dans `cypher.py` et signalez-le.

## Structure
```
app.py                  tableau de bord
navmar/store.py         accès au graphe (Neo4j ou mémoire)   navmar/cypher.py   schéma + requêtes
navmar/model.py         consommation, durée, CO2, confort, risque, météo
navmar/routing.py       routage multi-critères (NetworkX)     navmar/optimize.py CP-SAT, référence, Pareto
navmar/compliance.py    conformité et alertes                 data/*.csv         données pédagogiques
```

## Modèle (résumé)
- Consommation d'un tronçon : `(k·v³·(1+0,08·Hs²) + charge hôtelière) × durée`, limitations locales appliquées sur une fraction du tronçon,
  plafond de vitesse si houle ≥ seuil, attente au mouillage = charge hôtelière seule.
- Objectif : `min Σ poids × critère normalisé` (coût carburant+carbone, CO₂, durée, ponctualité, confort, risque)
  sous contraintes : ports compatibles, fenêtres d'arrivée, durée minimale d'escale, retard de départ maximal, plafonds de vitesse.
- Référence de comparaison : vitesse de service constante, départs à l'heure.

## ⚠️ Données
Tous les chiffres (ports, navires, météo, limitations, prix du carburant, prix du carbone) sont **pédagogiques**.
Pour une validation réelle : remplacez les CSV de `data/` (ou `scripts/make_data.py`) par des données AIS, météo (ex. Copernicus/ECMWF)
et textes réglementaires en vigueur, puis rechargez Neo4j.
