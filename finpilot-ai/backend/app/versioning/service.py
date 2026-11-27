"""Versionnement des donnees d'un dossier et statut de fraicheur des analyses.

Principes :
- une *version* est la photographie des imports ACTIFS (status `committed`) + des regles de calcul ;
- son identite (`fingerprint`) depend des CONTENUS (SHA-256 des fichiers, options de normalisation) et
  des REGLES (referentiel, mapping, version du moteur), jamais d'un horodatage ;
- les lignes d'un import remplace ou supprime logiquement ne sont jamais effacees : une version
  historique reste donc recalculable ; si ce n'est plus le cas, l'analyse est « non reproductible » ;
- une analyse garde pour toujours la version sous laquelle elle a ete produite (aucun resultat
  historique n'est modifie).
"""

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.accounting.chart import get_mapping
from app.core.errors import NotFoundError
from app.persistence.models import (
    AccountingEntry,
    AnalysisRun,
    DataVersion,
    ImportBatch,
    Organization,
    SourceFile,
    TrialBalance,
)

# A incrementer quand la LOGIQUE de calcul (moteur, enquete) change : toute analyse produite avec une
# autre version du moteur est reputee obsolete (invalidation conservatrice).
ENGINE_RULES_VERSION = "2026.1"
OPTION_KEYS = ("mapping", "default_currency", "default_period")

RunStatusName = Literal["current", "partially_impacted", "obsolete", "non_reproducible"]


def get_org(session: Session, org_id: str) -> Organization:
    org = session.get(Organization, org_id)
    if org is None:
        raise NotFoundError("Organisation introuvable.")
    return org


# ---------- imports actifs ----------

def active_batches(session: Session, org_id: str) -> list[ImportBatch]:
    return list(session.scalars(select(ImportBatch).where(
        ImportBatch.organization_id == org_id, ImportBatch.status == "committed"
    ).order_by(ImportBatch.committed_at, ImportBatch.id)))


def active_batch_ids(session: Session, org_id: str) -> set[str]:
    return {b.id for b in active_batches(session, org_id)}


def ensure_batch_meta(session: Session, b: ImportBatch) -> None:
    """Complete (sans rien supprimer) les metadonnees des imports anterieurs a la migration 0003."""
    if b.periods is not None and b.row_count is not None:
        return
    if b.kind == "journal":
        dates = session.scalars(select(AccountingEntry.entry_date).where(
            AccountingEntry.batch_id == b.id).distinct())
        b.periods = sorted({f"{d:%Y-%m}" for d in dates})
        b.row_count = session.scalar(select(func.count()).select_from(AccountingEntry).where(
            AccountingEntry.batch_id == b.id)) or 0
        currencies = sorted(set(session.scalars(select(AccountingEntry.currency).where(
            AccountingEntry.batch_id == b.id).distinct())))
    else:
        b.periods = sorted(set(session.scalars(select(TrialBalance.period).where(
            TrialBalance.batch_id == b.id).distinct())))
        b.row_count = session.scalar(select(func.count()).select_from(TrialBalance).where(
            TrialBalance.batch_id == b.id)) or 0
        currencies = sorted(set(session.scalars(select(TrialBalance.currency).where(
            TrialBalance.batch_id == b.id).distinct())))
    opts = dict(b.import_options or {})
    if "mapping" not in opts:
        opts["mapping"] = b.column_mapping or {}
    opts["derived"] = {"currencies": currencies}
    b.import_options = opts
    session.flush()


def _options_core(b: ImportBatch) -> dict[str, Any]:
    opts = b.import_options or {}
    core = {k: opts.get(k) for k in OPTION_KEYS}
    if core.get("mapping") is None:
        core["mapping"] = b.column_mapping or {}
    return core


def _hash(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def batch_key(entry: dict[str, Any]) -> str:
    """Identite d'un import dans une version : contenu du fichier + options + type."""
    return f"{entry['kind']}:{entry['sha256']}:{entry['options_hash']}"


def _rules(org: Organization) -> dict[str, Any]:
    mapping = get_mapping(org.chart_of_accounts)
    rules: dict[str, Any] = {
        "chart": org.chart_of_accounts,
        "mapping_hash": _hash(mapping.model_dump(mode="json")) if mapping else None,
        "engine": ENGINE_RULES_VERSION,
    }
    if org.balance_classification:  # presente seulement si declaree : les versions existantes ne changent pas
        # copie complete : chaque version garde la classification en vigueur (reproduction historique fidele)
        rules["classification"] = org.balance_classification
    return rules


def snapshot(session: Session, org: Organization) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    batches = active_batches(session, org.id)
    snaps: list[dict[str, Any]] = []
    for b in batches:
        ensure_batch_meta(session, b)
        sf = session.scalar(select(SourceFile).where(SourceFile.batch_id == b.id))
        core = _options_core(b)
        snaps.append({
            "batch_id": b.id, "original_name": sf.original_name if sf else "?",
            "sha256": sf.sha256 if sf else "?", "kind": b.kind, "mode": b.mode,
            "periods": list(b.periods or []), "row_count": b.row_count or 0,
            "currencies": list((b.import_options or {}).get("derived", {}).get("currencies", [])),
            "options_hash": _hash(core), "mapping": core.get("mapping") or {},
            "committed_at": b.committed_at.isoformat() if b.committed_at else None,
        })
    return snaps, _rules(org)


def fingerprint_of(snaps: list[dict[str, Any]], rules: dict[str, Any]) -> str:
    return _hash({"batches": sorted(batch_key(s) for s in snaps), "rules": rules})


# ---------- versions ----------

def latest_version(session: Session, org_id: str) -> DataVersion | None:
    return session.scalar(select(DataVersion).where(DataVersion.organization_id == org_id)
                          .order_by(DataVersion.number.desc()).limit(1))


def ensure_version(session: Session, org_id: str, action: str, change: dict[str, Any] | None = None
                   ) -> tuple[DataVersion | None, bool]:
    """Version courante des donnees. Cree une nouvelle version SEULEMENT si l'empreinte (donnees +
    regles) a change. Ne fait qu'un `flush` : l'appelant commit, ce qui rend la creation d'une version
    atomique avec l'operation qui l'a provoquee (jamais de version partielle).
    Retourne (version, creee) ; (None, False) pour un dossier encore vide et sans historique."""
    org = get_org(session, org_id)
    snaps, rules = snapshot(session, org)
    fp = fingerprint_of(snaps, rules)
    last = latest_version(session, org_id)
    if last is None and not snaps:
        return None, False
    if last is not None and last.fingerprint == fp:
        return last, False
    periods = sorted({p for s in snaps for p in s["periods"]})
    currencies = sorted({c for s in snaps for c in s["currencies"]})
    v = DataVersion(
        organization_id=org_id, number=(last.number + 1) if last else 1, fingerprint=fp,
        rules_version=ENGINE_RULES_VERSION, chart_of_accounts=org.chart_of_accounts,
        parent_version_id=last.id if last else None, action=action if last else "initial",
        change={**(change or {}), "rules": rules}, batches=snaps, periods=periods, currencies=currencies)
    session.add(v)
    session.flush()
    return v, True


def current_version(session: Session, org_id: str) -> DataVersion | None:
    """Version courante (creee a la volee pour un dossier anterieur au versionnement) ; None tant que
    le dossier n'a aucune donnee."""
    v, _ = ensure_version(session, org_id, "initial")
    return v


def get_version(session: Session, org_id: str, version_id: str) -> DataVersion:
    v = session.get(DataVersion, version_id)
    if v is None or v.organization_id != org_id:
        raise NotFoundError("Version de données introuvable.")
    return v


def batch_ids_for(session: Session, org_id: str, version_id: str | None) -> set[str]:
    """Imports servant au calcul : ceux de la version demandee, sinon les imports actifs."""
    if version_id is None:
        return active_batch_ids(session, org_id)
    v = get_version(session, org_id, version_id)
    return {s["batch_id"] for s in v.batches}


def version_ref(v: DataVersion) -> dict[str, Any]:
    return {"id": v.id, "number": v.number, "fingerprint": v.fingerprint[:16],
            "created_at": v.created_at.isoformat()}


def reproducibility(session: Session, v: DataVersion) -> tuple[bool, list[str]]:
    """Une version est reproductible si toutes les lignes de ses imports sont encore conservees."""
    missing: list[str] = []
    for s in v.batches:
        model = AccountingEntry if s["kind"] == "journal" else TrialBalance
        n = session.scalar(select(func.count()).select_from(model).where(
            model.batch_id == s["batch_id"])) or 0
        if n < s["row_count"]:
            missing.append(s["original_name"])
    return not missing, missing


# ---------- comparaison de versions ----------

def diff_versions(old: DataVersion, new: DataVersion) -> dict[str, Any]:
    ok = {batch_key(s): s for s in old.batches}
    nk = {batch_key(s): s for s in new.batches}
    added = [nk[k] for k in nk if k not in ok]
    removed = [ok[k] for k in ok if k not in nk]
    rules_old, rules_new = old.change.get("rules", {}), new.change.get("rules", {})
    return {
        "from_version": version_ref(old), "to_version": version_ref(new),
        "added_imports": [_brief(s) for s in added], "removed_imports": [_brief(s) for s in removed],
        "periods_added": sorted(set(new.periods) - set(old.periods)),
        "periods_removed": sorted(set(old.periods) - set(new.periods)),
        "rules_changed": rules_old != rules_new,
        "rules_changes": sorted(k for k in set(rules_old) | set(rules_new)
                                if rules_old.get(k) != rules_new.get(k)),
        "identical": old.fingerprint == new.fingerprint,
    }


def _brief(s: dict[str, Any]) -> dict[str, Any]:
    return {"batch_id": s["batch_id"], "original_name": s["original_name"], "kind": s["kind"],
            "periods": s["periods"], "mode": s.get("mode", "add"), "sha256": s["sha256"][:16]}


# ---------- fraicheur des analyses ----------

@dataclass
class RunStatus:
    status: RunStatusName
    reason: str
    run_version: dict[str, Any]
    current_version: dict[str, Any]
    changed_imports: list[dict[str, Any]] = field(default_factory=list)


def relevant_periods(run: AnalysisRun) -> set[str] | None:
    """Periodes dont depend l'analyse ; None = toutes (toute modification la rend obsolete)."""
    p = run.params
    if run.kind == "diagnostic":
        chosen = {str(x) for x in (p.get("periods") or [])}
        return chosen or None  # periodes choisies ; None = « toutes » : toute modification la rend obsolete
    if run.kind == "investigation":
        found = {p.get("period_a"), p.get("period_b")} - {None}
        return {str(x) for x in found} or None
    ctx = (run.result or {}).get("context") or {}
    found = {ctx.get("period_a"), ctx.get("period_b")} - {None}
    return {str(x) for x in found} or None


def run_status(session: Session, run: AnalysisRun, current: DataVersion) -> RunStatus:
    old = session.get(DataVersion, run.data_version_id)
    if old is None:  # defensif : la FK l'interdit
        return RunStatus("non_reproducible", "Version des données introuvable.", {}, version_ref(current))
    ref_old, ref_cur = version_ref(old), version_ref(current)
    if old.id == current.id or old.fingerprint == current.fingerprint:
        return RunStatus("current", "Calculée sur la version actuelle des données.", ref_old, ref_cur)
    d = diff_versions(old, current)
    changed = d["added_imports"] + d["removed_imports"]
    ok, missing = reproducibility(session, old)
    if not ok:
        return RunStatus("non_reproducible",
                         "Données historiques absentes (" + ", ".join(missing) + ") : résultat consultable "
                         "mais non recalculable.", ref_old, ref_cur, changed)
    if run.engine_version != ENGINE_RULES_VERSION or d["rules_changed"]:
        return RunStatus("obsolete", "Les règles de calcul ou le référentiel ont changé depuis "
                         "cette analyse.",
                         ref_old, ref_cur, changed)
    periods = relevant_periods(run)
    if periods is None:
        return RunStatus("obsolete", "Analyse portant sur l'ensemble des données, modifiées depuis "
                         "(invalidation conservatrice).", ref_old, ref_cur, changed)
    hit = [c for c in changed if set(c["periods"]) & periods]
    if hit:
        return RunStatus("obsolete", "Des imports couvrant les périodes analysées ("
                         + ", ".join(sorted(periods)) + ") ont changé.", ref_old, ref_cur, changed)
    return RunStatus("partially_impacted", "Les données ont changé, mais pas sur les périodes analysées "
                     "(" + ", ".join(sorted(periods)) + ") ; vérifier avant de s'y fier.",
                     ref_old, ref_cur, changed)
