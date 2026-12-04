"""Cache en mémoire des calculs coûteux de la planification (lecture du journal, agrégats, analyse préliminaire).

Règle d'exactitude : une entrée n'est valable que pour la combinaison EXACTE de ses dépendances : version des données
(`DataVersion.id`, qui change à chaque import, remplacement ou suppression), mission (période, devise), paramètres et
périmètre qui influencent le résultat (clé fournie par l'appelant). Aucun cache n'est jamais servi après un changement de
version ou de paramètre. Un seul processus : le cache est perdu au redémarrage et n'est pas partagé entre processus
(aucune garantie multi-processus ; sans conséquence sur l'exactitude, seulement sur la vitesse)."""

import copy
import threading
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from app.persistence.models import AuditEngagement
from app.versioning import service as versions

MAX_ENTRIES = 24
_lock = threading.Lock()
_store: OrderedDict[tuple[Any, ...], Any] = OrderedDict()
stats = {"hits": 0, "misses": 0}
enabled = True  # désactivable pour mesurer l'apport du cache (benchmark) ; jamais désactivé en production


def data_key(session: Session, e: AuditEngagement) -> tuple[Any, ...]:
    """Dépendances de données d'une mission : version courante, mission, période et devise."""
    ver = versions.current_version(session, e.organization_id)
    return (e.organization_id, ver.id if ver else None, e.id, str(e.date_from), str(e.date_to), e.currency)


def cached(key: tuple[Any, ...], compute: Callable[[], Any], *, copy_result: bool = True) -> Any:
    if not enabled:
        return compute()
    with _lock:
        if key in _store:
            _store.move_to_end(key)
            stats["hits"] += 1
            v = _store[key]
            return copy.deepcopy(v) if copy_result else v
    value = compute()
    with _lock:
        stats["misses"] += 1
        _store[key] = copy.deepcopy(value) if copy_result else value
        while len(_store) > MAX_ENTRIES:
            _store.popitem(last=False)
    return value


def clear() -> None:
    with _lock:
        _store.clear()
        stats["hits"] = stats["misses"] = 0
