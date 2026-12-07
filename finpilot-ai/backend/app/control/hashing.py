"""Empreintes deterministes de l'etape III (LOT G, correctifs).

- NOUVEAUX mecanismes de fixation (preuves, instantanes de cloture, contrat de transmission vers l'etape IV, empreintes de cycle) : SHA-256
  (64 caracteres hexadecimaux) sur une serialisation canonique (cles triees, separateurs compacts, UTF-8 sans echappement ASCII).
- ANCIENNES empreintes : SHA-1 tronque a 40 caracteres (serialisation d'origine). Elles ne sont ni reecrites ni recalculees en SHA-256 ;
  leur verification historique est conservee : l'algorithme est deduit de la longueur de l'empreinte enregistree.

Une empreinte seule detecte une modification ACCIDENTELLE ou non declaree ; elle n'est PAS une signature electronique et ne protege pas
contre une alteration malveillante par une personne qui peut aussi recalculer l'empreinte (voir STEP3_PROVENANCE_AND_VERSIONING.md)."""

import hashlib
import json
from typing import Any


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, default=str, ensure_ascii=False, separators=(",", ":"))


def sha256(obj: Any) -> str:
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def sha1_legacy(obj: Any) -> str:
    """Serialisation et algorithme d'origine (LOT G initial) : conserves uniquement pour VERIFIER d'anciennes empreintes."""
    return hashlib.sha1(json.dumps(obj, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()[:40]  # noqa: S324


def algo_of(stored: str | None) -> str:
    return "sha256" if stored and len(stored) == 64 else ("sha1" if stored and len(stored) == 40 else "inconnu")


def matches(stored: str | None, obj: Any) -> bool:
    """Verifie une empreinte enregistree avec l'algorithme d'origine (deduit de sa longueur)."""
    if not stored:
        return False
    return sha256(obj) == stored if len(stored) == 64 else sha1_legacy(obj) == stored
