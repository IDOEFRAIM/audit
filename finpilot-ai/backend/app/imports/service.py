"""Orchestration des imports : stage (fichier conserve) -> validate -> commit."""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from app.accounting.quality import (
    UNSUPPORTED_CHECKS,
    QualityAlert,
    check_balance,
    check_journal,
)
from app.core.config import Settings
from app.core.errors import ConflictError, NotFoundError, PayloadTooLarge, ValidationFailure
from app.imports.normalize import (
    BalanceRow,
    InvalidRow,
    JournalRow,
    normalize_balance,
    normalize_journal,
)
from app.imports.reader import ParsedTable, read_table
from app.imports.schema import (
    ImportKind,
    check_mapping,
    fields_for,
    missing_required,
    suggest_mapping,
)
from app.persistence.models import (
    Account,
    AccountingAnomaly,
    AccountingEntry,
    ImportBatch,
    Organization,
    SourceFile,
    TrialBalance,
)
from app.schemas.imports import CommitResult, ImportOptions, ImportReport, StagedImport
from app.versioning import service as versions

ALLOWED_EXT = {".csv", ".xlsx"}
MAX_ROWS = 200_000
PREVIEW_ROWS = 20
INVALID_SAMPLE_LIMIT = 200


def get_org(session: Session, org_id: str) -> Organization:
    org = session.get(Organization, org_id)
    if org is None:
        raise NotFoundError("Organisation introuvable.")
    return org


def get_batch(session: Session, org_id: str, batch_id: str) -> ImportBatch:
    batch = session.get(ImportBatch, batch_id)
    if batch is None or batch.organization_id != org_id:  # controle d'appartenance
        raise NotFoundError("Import introuvable.")
    return batch


def _resolve_stored(settings: Settings, rel: str) -> Path:
    base = settings.upload_dir.resolve()
    p = (settings.data_dir / rel).resolve()
    if not p.is_relative_to(base):  # anti path traversal
        raise ValidationFailure("Chemin de fichier invalide.")
    return p


def _load(settings: Settings, batch: ImportBatch) -> ParsedTable:
    sf = batch.source_file
    path = _resolve_stored(settings, sf.stored_path)
    return read_table(path, path.suffix.lower(), MAX_ROWS)


def stage_import(
    session: Session, settings: Settings, org_id: str, kind: ImportKind,
    filename: str, content: bytes,
) -> StagedImport:
    org = get_org(session, org_id)
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise ValidationFailure("Extension non prise en charge (.csv ou .xlsx uniquement).")
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise PayloadTooLarge(f"Fichier trop volumineux (maximum {settings.max_upload_mb} Mo).")
    if not content:
        raise ValidationFailure("Fichier vide.")

    rel = f"uploads/{org.id}/{uuid.uuid4().hex}{ext}"  # nom genere : jamais celui de l'utilisateur
    path = _resolve_stored(settings, rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    try:
        table = read_table(path, ext, MAX_ROWS)
    except Exception:
        path.unlink(missing_ok=True)  # rejet propre : rien n'est conserve
        raise

    sha = hashlib.sha256(content).hexdigest()
    dup = session.scalar(
        select(ImportBatch.id)
        .join(SourceFile, SourceFile.batch_id == ImportBatch.id)
        .where(ImportBatch.organization_id == org.id, SourceFile.sha256 == sha,
               ImportBatch.status == "committed")
    )
    batch = ImportBatch(organization_id=org.id, kind=kind, status="staged")
    session.add(batch)
    session.flush()
    session.add(SourceFile(batch_id=batch.id, original_name=Path(filename).name[:255],
                           stored_path=rel, sha256=sha, size_bytes=len(content)))
    session.commit()

    specs = fields_for(kind)
    return StagedImport(
        batch_id=batch.id, kind=kind, original_name=Path(filename).name[:255], sha256=sha,
        size_bytes=len(content), encoding=table.encoding, delimiter=table.delimiter,
        columns=table.columns, row_count=len(table.rows),
        preview=[v for _, v in table.rows[:PREVIEW_ROWS]],
        suggested_mapping=suggest_mapping(kind, table.columns),
        required_fields=[f.name for f in specs if f.required],
        optional_fields=[f.name for f in specs if not f.required],
        duplicate_of_batch=dup,
    )


@dataclass
class Analysis:
    report: ImportReport
    journal: list[JournalRow]
    balance: list[BalanceRow]
    invalid: list[InvalidRow]


def analyze(settings: Settings, batch: ImportBatch, opts: ImportOptions) -> Analysis:
    kind: ImportKind = batch.kind  # type: ignore[assignment]
    table = _load(settings, batch)
    check_mapping(kind, opts.mapping, table.columns)
    currency = opts.default_currency.upper() if opts.default_currency else None
    missing = missing_required(kind, opts.mapping, currency, opts.default_period)

    journal: list[JournalRow] = []
    balance: list[BalanceRow] = []
    invalid: list[InvalidRow] = []
    alerts: list[QualityAlert] = []
    if not missing:
        if kind == "journal":
            journal, invalid = normalize_journal(table, opts.mapping, currency)
            alerts = check_journal(journal, batch.id)
        else:
            balance, invalid = normalize_balance(table, opts.mapping, currency, opts.default_period)
            alerts = check_balance(balance, batch.id)

    reasons: list[str] = []
    if missing:
        reasons.append(f"Colonnes obligatoires non associées : {', '.join(missing)}")
    valid = len(journal) + len(balance)
    if not missing and valid == 0:
        reasons.append("Aucune ligne valide.")
    reasons += [a.description for a in alerts if a.blocking]
    report = ImportReport(
        batch_id=batch.id, kind=kind, total_rows=len(table.rows), valid_rows=valid,
        invalid_rows=len(invalid), invalid_row_samples=invalid[:INVALID_SAMPLE_LIMIT],
        missing_required=missing, alerts=alerts, checks_not_performed=UNSUPPORTED_CHECKS,
        can_commit=not reasons, blocking_reasons=reasons,
    )
    return Analysis(report, journal, balance, invalid)


def validate_import(
    session: Session, settings: Settings, org_id: str, batch_id: str, opts: ImportOptions
) -> ImportReport:
    batch = get_batch(session, org_id, batch_id)
    if batch.status != "staged":
        raise ValidationFailure("Cet import a déjà été traité.")
    result = analyze(settings, batch, opts)
    batch.column_mapping = opts.mapping
    batch.validation_report = result.report.model_dump(mode="json")
    session.commit()
    return result.report


def _new_periods(batch: ImportBatch, res: Analysis) -> list[str]:
    if batch.kind == "journal":
        return sorted({f"{j.entry_date:%Y-%m}" for j in res.journal})
    return sorted({b.period for b in res.balance})


def _options_core(opts: ImportOptions) -> dict[str, object]:
    return {"mapping": opts.mapping,
            "default_currency": opts.default_currency.upper() if opts.default_currency else None,
            "default_period": opts.default_period}


def _plan_mode(
    session: Session, batch: ImportBatch, org_id: str, new_periods: list[str], opts: ImportOptions,
    new_currencies: set[str],
) -> ImportBatch | None:
    """Applique la semantique explicite de versionnement. Retourne l'import remplace (replace/correct).
    Addition et remplacement ne se melangent jamais : une periode deja couverte n'est jamais ecrasee
    sans demande explicite."""
    actives = [b for b in versions.active_batches(session, org_id) if b.id != batch.id]
    for a in actives:
        versions.ensure_batch_meta(session, a)
    same_kind = [a for a in actives if a.kind == batch.kind]
    new_sha = session.scalar(select(SourceFile.sha256).where(SourceFile.batch_id == batch.id))

    def sha_of(b: ImportBatch) -> str | None:
        return session.scalar(select(SourceFile.sha256).where(SourceFile.batch_id == b.id))

    if opts.mode in ("replace", "correct"):
        if not opts.replaces_batch_id:
            raise ValidationFailure("Précisez l'import à remplacer (replaces_batch_id).")
        target = next((a for a in actives if a.id == opts.replaces_batch_id), None)
        if target is None:
            raise ValidationFailure("L'import à remplacer est introuvable ou n'est plus actif.")
        if target.kind != batch.kind:
            raise ValidationFailure("Un import ne peut remplacer qu'un import du même type.")
        if opts.mode == "correct" and not (opts.change_note or "").strip():
            raise ValidationFailure("Une correction exige une note expliquant la modification.")
        old_core = versions._options_core(target)
        if sha_of(target) == new_sha and old_core == _options_core(opts):
            raise ConflictError("Fichier et options identiques à l'import remplacé (même empreinte) : "
                                "aucun changement à enregistrer.")
        return target

    if opts.replaces_batch_id:
        raise ValidationFailure("replaces_batch_id n'est valable qu'avec les modes replace ou correct.")
    dup = next((a for a in same_kind if sha_of(a) == new_sha), None)
    if dup is not None:
        raise ConflictError("Ce fichier (même empreinte SHA-256) est déjà importé dans ce dossier.")
    if opts.mode == "complete":
        if batch.kind != "journal":
            raise ValidationFailure("Seul un journal peut être complété ; pour une balance, utilisez "
                                    "« remplacer » ou « corriger ».")
        return None
    def currencies_of(b: ImportBatch) -> set[str]:
        return set(((b.import_options or {}).get("derived") or {}).get("currencies", []))

    # Il y a conflit si les periodes ET les devises se recouvrent (jamais de melange de devises).
    clash = [(a, sorted(set(a.periods or []) & set(new_periods))) for a in same_kind
             if currencies_of(a) & new_currencies]
    clash = [(a, p) for a, p in clash if p]
    if clash:
        a, p = clash[0]
        name = session.scalar(select(SourceFile.original_name).where(SourceFile.batch_id == a.id))
        raise ConflictError(
            f"Période(s) {', '.join(p)} déjà couverte(s) par l'import « {name} ». Choisissez explicitement : "
            "« compléter » (ajouter des écritures), « remplacer » ou « corriger ».",
            details={"conflicting_batch_id": a.id, "periods": p})
    return None


def commit_import(
    session: Session, settings: Settings, org_id: str, batch_id: str, opts: ImportOptions
) -> CommitResult:
    batch = get_batch(session, org_id, batch_id)
    if get_org(session, org_id).status == "archived":
        raise ConflictError("Dossier archivé : désarchivez-le avant d'ajouter des données.")
    if batch.status != "staged":
        raise ValidationFailure("Cet import a déjà été traité.")
    res = analyze(settings, batch, opts)
    rep = res.report
    if not rep.can_commit:
        raise ValidationFailure("Import impossible : " + " ; ".join(rep.blocking_reasons),
                                details=rep.model_dump(mode="json"))
    if rep.invalid_rows and not opts.accept_invalid_rows:
        raise ValidationFailure(
            f"{rep.invalid_rows} ligne(s) invalide(s) : confirmez explicitement leur exclusion "
            "(accept_invalid_rows).", details=rep.model_dump(mode="json"))

    try:
        return _apply_commit(session, batch, res, opts)
    except BaseException:
        session.rollback()  # aucune version ni ligne partielle : tout ou rien
        raise


def _apply_commit(session: Session, batch: ImportBatch, res: Analysis, opts: ImportOptions) -> CommitResult:
    rep = res.report
    periods = _new_periods(batch, res)
    currencies = sorted({j.currency for j in res.journal} | {b.currency for b in res.balance})
    replaced = _plan_mode(session, batch, batch.organization_id, periods, opts, set(currencies))
    org_id_ = batch.organization_id
    labels: dict[str, str | None] = {}
    if batch.kind == "journal":
        for j in res.journal:
            labels.setdefault(j.account_code, j.account_label)
        session.execute(insert(AccountingEntry), [
            {"id": uuid.uuid4().hex, "organization_id": org_id_, "batch_id": batch.id,
             "entry_id": j.entry_id, "entry_date": j.entry_date, "account_code": j.account_code,
             "account_label": j.account_label, "description": j.description, "debit": j.debit,
             "credit": j.credit, "currency": j.currency, "journal_code": j.journal_code,
             "source_row": j.source_row} for j in res.journal])
    else:
        for b in res.balance:
            labels.setdefault(b.account_code, b.account_label)
        session.execute(insert(TrialBalance), [
            {"id": uuid.uuid4().hex, "organization_id": org_id_, "batch_id": batch.id,
             "account_code": b.account_code, "account_label": b.account_label, "period": b.period,
             "currency": b.currency, "opening_debit": b.opening_debit,
             "opening_credit": b.opening_credit, "movement_debit": b.movement_debit,
             "movement_credit": b.movement_credit, "closing_debit": b.closing_debit,
             "closing_credit": b.closing_credit, "source_row": b.source_row}
            for b in res.balance])

    existing = set(session.scalars(select(Account.code).where(Account.organization_id == org_id_)))
    session.add_all(Account(organization_id=org_id_, code=c, label=lb)
                    for c, lb in labels.items() if c not in existing)
    session.add_all(AccountingAnomaly(
        id=a.id, organization_id=org_id_, batch_id=batch.id, kind=a.kind, severity=a.severity,
        description=a.description, rule=a.rule, observed=a.observed, source_rows=a.source_rows,
        status=a.status) for a in rep.alerts)

    batch.status = "committed"
    batch.committed_at = datetime.now(UTC)
    batch.column_mapping = opts.mapping
    batch.validation_report = rep.model_dump(mode="json")
    batch.mode, batch.change_note = opts.mode, (opts.change_note or None)
    batch.replaces_batch_id = replaced.id if replaced else None
    batch.periods, batch.row_count = periods, rep.valid_rows
    batch.import_options = {**_options_core(opts), "accept_invalid_rows": opts.accept_invalid_rows,
                            "derived": {"currencies": currencies}}
    if replaced is not None:
        replaced.status, replaced.superseded_by_batch_id = "superseded", batch.id
    session.flush()
    name = session.scalar(select(SourceFile.original_name).where(SourceFile.batch_id == batch.id))
    action = opts.mode if opts.mode in ("replace", "correct") else "import"
    version, created = versions.ensure_version(session, org_id_, action, {
        "batch_id": batch.id, "original_name": name, "mode": opts.mode, "periods": periods,
        "replaces_batch_id": replaced.id if replaced else None, "note": opts.change_note})
    session.commit()  # import + version dans UNE transaction
    return CommitResult(report=rep, status="committed", imported_rows=rep.valid_rows,
                        skipped_invalid_rows=rep.invalid_rows,
                        data_version=versions.version_ref(version) if version else None,
                        version_created=created)


def delete_import(session: Session, org_id: str, batch_id: str) -> dict[str, object]:
    """Suppression LOGIQUE : l'import sort des calculs mais ses lignes sont conservees (les versions
    historiques restent reproductibles). Produit une nouvelle version des donnees."""
    batch = get_batch(session, org_id, batch_id)
    if get_org(session, org_id).status == "archived":
        raise ConflictError("Dossier archivé : désarchivez-le avant de modifier ses données.")
    if batch.status != "committed":
        raise ValidationFailure("Seul un import actif peut être supprimé logiquement.")
    try:
        batch.status, batch.deleted_at = "deleted", datetime.now(UTC)
        session.flush()
        name = session.scalar(select(SourceFile.original_name).where(SourceFile.batch_id == batch.id))
        version, created = versions.ensure_version(session, org_id, "delete", {
            "batch_id": batch.id, "original_name": name})
        session.commit()
    except BaseException:
        session.rollback()
        raise
    return {"status": "deleted", "data_version": versions.version_ref(version) if version else None,
            "version_created": created}
