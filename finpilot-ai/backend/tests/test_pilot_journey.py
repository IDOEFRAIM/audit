"""Parcours pilote complet (pilot/journey.py) sur les deux dossiers synthétiques, avec comparaison aux
attendus calculés indépendamment (fixtures/pilot/expected.json)."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pilot"))
import datasets  # noqa: E402
import journey  # noqa: E402


def test_expected_file_is_up_to_date() -> None:
    """expected.json doit correspondre à la génération indépendante (pas de dérive manuelle)."""
    import json

    current = json.loads((datasets.OUT / "expected.json").read_text(encoding="utf-8"))
    assert current == json.loads(json.dumps(datasets.build_expected()))


def test_full_pilot_journey(client: TestClient, tmp_path: Path) -> None:
    rep = journey.run_all(client, tmp_path)
    assert not rep.failed, rep.failed
    assert len(rep.checks) == 51
    assert (tmp_path / "rapport_A_boutique_soleil.pdf").stat().st_size > 2000
    assert (tmp_path / "rapport_B_atelier_lumiere.pdf").stat().st_size > 2000
