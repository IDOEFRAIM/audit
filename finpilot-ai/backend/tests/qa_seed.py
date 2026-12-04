"""Prépare, sur une instance QA ISOLÉE (port 8011), le dossier client « déjà existant » : organisation + balances N-1/N +
journal importés (jeu d'essai fictif). La mission et toute la planification sont ensuite saisies dans l'interface."""
import sys

import httpx

from tests.conftest import Importer
from tests.planning_scenario import load_dataset

base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8011"
c = httpx.Client(base_url=base, timeout=120)
org = c.post("/api/organizations", json={"name": "Négoce Sahel Distribution (fictif, QA)"}).json()["id"]
c.patch(f"/api/organizations/{org}", json={"chart_of_accounts": "SYSCOHADA"})
load_dataset(c, org, Importer(c, org))
print(org)
