"""Populations de tests (LOT C) : documentation, import (CSV, journal comptable importe, saisie manuelle), controles de qualite.

- aucune seconde base comptable : la population issue du journal est LUE par reference a la version de donnees ;
- une population importee n'est JAMAIS consideree comme exhaustive : l'auditeur documente ses verifications de completude ;
- les montants sont des `Decimal` ; une valeur non interpretable est conservee comme absente (jamais remplacee par zero) ;
- les doublons sont CONSERVES et signales (jamais supprimes silencieusement) ; les lignes ecartees a l'import restent visibles."""

import csv
import hashlib
import io
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.core.errors import ConflictError, ValidationFailure
from app.persistence.lotc_models import IcPopItem, IcPopulation
from app.persistence.models import AuditEngagement
from app.planning import common as cm
from app.versioning import service as versions

SOURCE_KINDS = {
    "journal": "Journal comptable importé", "csv": "Fichier CSV / Excel importé", "manual": "Population documentée manuellement",
    "system_extract": "Extrait de système informatique", "other": "Autre source documentée",
}  # fmt: skip
VERIFY_STATES = {"unverified": "Non vérifiée", "verified": "Vérifiée par l'auditeur", "rejected": "Écartée"}
LIMIT_NOTE = (
    "Une population importée n'est pas automatiquement exhaustive ni adéquate : la complétude et l'adéquation relèvent d'une vérification "
    "documentée de l'auditeur. Les contrôles de qualité ci-dessous sont des constats techniques, pas des conclusions."
)
EDITABLE = [
    "title",
    "description",
    "source_label",
    "period_from",
    "period_to",
    "inclusion",
    "exclusion",
    "unit",
    "declared_count",
    "required_fields",
    "limits",
    "currency",
]
MAX_ITEMS = 50_000


def _iso(d: Any) -> str | None:
    return d.isoformat() if d else None


def parse_date(v: Any) -> date | None:
    s = str(v or "").strip()
    if not s:
        return None
    try:
        if len(s) == 10 and s[4] == "-":
            return date.fromisoformat(s)
        if len(s) == 10 and s[2] in "/-." and s[5] in "/-.":
            return date(int(s[6:]), int(s[3:5]), int(s[:2]))
    except ValueError:
        return None
    return None


def parse_amount(v: Any) -> Decimal | None:
    s = str(v if v is not None else "").strip().replace(" ", "").replace(" ", "")
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def _pop(session: Session, e: AuditEngagement, pid: str) -> IcPopulation:
    p: IcPopulation = cm.get_row(session, IcPopulation, pid, e, "Population")
    if p.removed_at is not None:
        raise ValidationFailure("Population retirée.")
    return p


def items_of(session: Session, e: AuditEngagement, pid: str) -> list[IcPopItem]:
    return list(
        session.scalars(
            select(IcPopItem)
            .where(
                IcPopItem.engagement_id == e.id,
                IcPopItem.population_id == pid,
                IcPopItem.removed_at.is_(None),
            )
            .order_by(IcPopItem.seq)
        )
    )


def item_dicts(rows: list[IcPopItem]) -> list[dict[str, Any]]:
    return [
        {
            "ref": r.ref,
            "seq": r.seq,
            "date": _iso(r.item_date),
            "amount": str(r.amount) if r.amount is not None else None,
            "data": r.data or {},
        }
        for r in rows
    ]


def fingerprint(rows: list[IcPopItem]) -> str:
    h = hashlib.sha256()
    for r in rows:
        h.update(f"{r.seq}|{r.ref}|{r.item_date}|{r.amount}|{sorted((r.data or {}).items())};".encode())
    return h.hexdigest()[:16]


def compute_quality(p: IcPopulation, rows: list[IcPopItem]) -> dict[str, Any]:
    refs: dict[str, int] = {}
    for r in rows:
        refs[r.ref] = refs.get(r.ref, 0) + 1
    dup = sorted(k for k, n in refs.items() if n > 1)
    no_date = [r.ref for r in rows if r.item_date is None]
    out_of = [
        r.ref
        for r in rows
        if r.item_date
        and ((p.period_from and r.item_date < p.period_from) or (p.period_to and r.item_date > p.period_to))
    ]
    miss: dict[str, int] = {}
    for f in p.required_fields or []:
        n = sum(
            1
            for r in rows
            if (r.data or {}).get(f) in (None, "")
            and not (f == "amount" and r.amount is not None)
            and not (f == "date" and r.item_date is not None)
        )
        if n:
            miss[f] = n
    q = {
        "count": len(rows), "declared_count": p.declared_count, "count_matches_declared": None if p.declared_count is None else p.declared_count == len(rows),
        "duplicate_refs": dup[:50], "duplicate_count": len(dup), "missing_date": len(no_date), "out_of_period": len(out_of), "out_of_period_refs": out_of[:20],
        "missing_required": miss, "uninterpretable": sum(1 for r in rows if (r.data or {}).get("_amount_raw") not in (None, "") and r.amount is None),
        "excluded_rows": len(p.excluded_rows or []), "currency": p.currency,
    }  # fmt: skip
    flags = []
    if q["count_matches_declared"] is False:
        flags.append(f"Effectif importé ({len(rows)}) différent de l'effectif déclaré ({p.declared_count}).")
    if dup:
        flags.append(f"{len(dup)} identifiant(s) dupliqué(s) (conservés, à analyser).")
    if no_date:
        flags.append(f"{len(no_date)} élément(s) sans date valide.")
    if out_of:
        flags.append(f"{len(out_of)} élément(s) hors de la période de la population.")
    if miss:
        flags.append(
            "Champs obligatoires manquants : " + ", ".join(f"{k} ({n})" for k, n in miss.items()) + "."
        )
    if q["uninterpretable"]:
        flags.append(f"{q['uninterpretable']} montant(s) non interprétable(s) (conservés comme absents).")
    if q["excluded_rows"]:
        flags.append(f"{q['excluded_rows']} ligne(s) écartée(s) à l'import (visibles).")
    q["flags"], q["clean"] = flags, not flags
    return q


def _refresh(
    session: Session, e: AuditEngagement, p: IcPopulation, author: str, action: str, why: str | None = None
) -> None:
    rows = items_of(session, e, p.id)
    new_fp = fingerprint(rows)
    p.quality = compute_quality(p, rows)
    if p.fingerprint != new_fp:
        if p.fingerprint is not None:
            p.version += 1
            p.history = [
                *p.history,
                {
                    "at": cm.now().isoformat(),
                    "by": author,
                    "action": action,
                    "from": p.fingerprint,
                    "to": new_fp,
                    "count": len(rows),
                    "note": why,
                },
            ]
            if p.verification_state == "verified":
                p.verification_state = "unverified"
                p.verification_note = "Vérification à refaire : population modifiée après vérification."
        p.fingerprint = new_fp
    p.fields = sorted({k for r in rows for k in (r.data or {}) if not k.startswith("_")})


def out(
    session: Session, e: AuditEngagement, p: IcPopulation, with_items: bool = False, limit: int = 200
) -> dict[str, Any]:
    rows = items_of(session, e, p.id)
    cur = versions.current_version(session, e.organization_id)
    alerts = []
    if p.source_kind == "journal" and p.data_version_id and cur and p.data_version_id != cur.id:
        alerts.append(
            "Les données comptables ont changé depuis la construction de cette population (version de données différente)."
        )
    if fingerprint(rows) != p.fingerprint:
        alerts.append("Les éléments ne correspondent plus à l'empreinte enregistrée.")
    d = {
        "id": p.id, "title": p.title, "description": p.description, "source_kind": p.source_kind, "source_kind_label": SOURCE_KINDS.get(p.source_kind), "source_label": p.source_label,
        "data_version_id": p.data_version_id, "period_from": _iso(p.period_from), "period_to": _iso(p.period_to), "inclusion": p.inclusion, "exclusion": p.exclusion, "unit": p.unit,
        "declared_count": p.declared_count, "required_fields": p.required_fields, "fields": p.fields, "currency": p.currency, "count": len(rows), "quality": p.quality,
        "excluded_rows": p.excluded_rows, "verification_state": p.verification_state, "verification_label": VERIFY_STATES.get(p.verification_state), "verification_note": p.verification_note,
        "verified_by": p.verified_by, "fingerprint": p.fingerprint, "limits": p.limits, "version": p.version, "history": p.history, "alerts": alerts, "note": LIMIT_NOTE,
    }  # fmt: skip
    if with_items:
        d["items"] = item_dicts(rows[:limit])
        d["items_truncated"] = len(rows) > limit
    return d


def _check(f: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in f.items() if k in EDITABLE}
    for k in ("period_from", "period_to"):
        if k in out and out[k] is not None:
            out[k] = out[k] if isinstance(out[k], date) else parse_date(out[k])
            if out[k] is None:
                raise ValidationFailure("Date de période invalide.")
    if out.get("period_from") and out.get("period_to") and out["period_to"] < out["period_from"]:
        raise ValidationFailure("La fin de période précède le début.")
    if (
        "declared_count" in out
        and out["declared_count"] is not None
        and (
            not isinstance(out["declared_count"], int)
            or isinstance(out["declared_count"], bool)
            or out["declared_count"] < 0
        )
    ):
        raise ValidationFailure("Effectif déclaré : entier positif ou nul attendu.")
    if "required_fields" in out:
        out["required_fields"] = [str(x) for x in (out["required_fields"] or [])]
    if "title" in out:
        out["title"] = cm.clean(out["title"], "Intitulé", 3)[:300]
    return out


def create(session: Session, e: AuditEngagement, author: str, **f: Any) -> IcPopulation:
    svc.ensure_open(e)
    kind = f.get("source_kind", "manual")
    if kind not in SOURCE_KINDS:
        raise ValidationFailure("Source de population inconnue.")
    c = _check(f)
    c["title"] = cm.clean(c.get("title"), "Intitulé", 3)[:300]
    p = IcPopulation(
        engagement_id=e.id,
        source_kind=kind,
        created_by=author,
        history=[],
        excluded_rows=[],
        quality={},
        **{k: v for k, v in c.items() if k != "title"},
        title=c["title"],
    )
    session.add(p)
    session.flush()
    if f.get("items"):
        _add_items(session, e, p, f["items"])
    _refresh(session, e, p, author, "create")
    cm.record(session, e, "ic_population", p.id, "create", None, {"title": p.title, "source": kind}, author)
    session.commit()
    return p


def _add_items(session: Session, e: AuditEngagement, p: IcPopulation, raw: Any) -> tuple[int, int]:
    if not isinstance(raw, list):
        raise ValidationFailure("Éléments : liste attendue.")
    start = (
        session.scalars(
            select(IcPopItem.seq).where(IcPopItem.population_id == p.id).order_by(IcPopItem.seq.desc())
        ).first()
        or 0
    )
    if start + len(raw) > MAX_ITEMS:
        raise ValidationFailure(f"Population trop volumineuse (maximum {MAX_ITEMS} éléments).")
    added = rejected = 0
    for x in raw:
        ref = str((x or {}).get("ref") or "").strip() if isinstance(x, dict) else ""
        if not ref:
            rejected += 1
            p.excluded_rows = [
                *p.excluded_rows,
                {"reason": "identifiant manquant", "row": x if isinstance(x, dict) else str(x)},
            ][:500]
            continue
        data = dict(x.get("data") or {}) if isinstance(x.get("data"), dict) else {}
        for k, v in x.items():
            if k not in {"ref", "date", "amount", "data"}:
                data[str(k)] = v
        amount = parse_amount(x.get("amount")) if x.get("amount") not in (None, "") else None
        if x.get("amount") not in (None, "") and amount is None:
            data["_amount_raw"] = str(x.get("amount"))
        dt = parse_date(x.get("date")) if x.get("date") not in (None, "") else None
        if x.get("date") not in (None, "") and dt is None:
            data["_date_raw"] = str(x.get("date"))
        start += 1
        session.add(
            IcPopItem(
                engagement_id=e.id,
                population_id=p.id,
                seq=start,
                ref=ref,
                item_date=dt,
                amount=amount,
                data=data,
            )
        )
        added += 1
    session.flush()
    return added, rejected


def append_items(session: Session, e: AuditEngagement, pid: str, author: str, items: Any) -> dict[str, Any]:
    svc.ensure_open(e)
    p = _pop(session, e, pid)
    a, r = _add_items(session, e, p, items)
    _refresh(session, e, p, author, "append", f"{a} ajouté(s), {r} écarté(s)")
    cm.record(session, e, "ic_population", p.id, "append", None, {"added": a, "rejected": r}, author)
    session.commit()
    return {"added": a, "rejected": r, "population": out(session, e, p)}


def import_csv(
    session: Session, e: AuditEngagement, pid: str, author: str, text: str, mapping: dict[str, str]
) -> dict[str, Any]:
    """Import d'un CSV (separateur `;`, `,` ou tabulation detecte). `mapping` : colonnes `ref` (obligatoire), `date`, `amount` ; les
    autres colonnes alimentent les champs de verification. Les doublons sont conserves ; les lignes sans identifiant sont ecartees
    et listees."""
    svc.ensure_open(e)
    p = _pop(session, e, pid)
    if not text.strip():
        raise ValidationFailure("Fichier vide.")
    head = text.splitlines()[0]
    delim = max([";", ",", "\t"], key=head.count)
    rows = list(csv.DictReader(io.StringIO(text), delimiter=delim))
    if not rows:
        raise ValidationFailure("Aucune ligne de données.")
    cols = set(rows[0].keys())
    ref_col = mapping.get("ref")
    if not ref_col or ref_col not in cols:
        raise ValidationFailure("Colonne de l'identifiant introuvable : " + (ref_col or "non indiquée") + ".")
    for k in ("date", "amount"):
        if mapping.get(k) and mapping[k] not in cols:
            raise ValidationFailure(f"Colonne « {mapping[k]} » introuvable.")
    mapped = {v for v in mapping.values() if v}
    raw = []
    for r in rows:
        item: dict[str, Any] = {
            "ref": r.get(ref_col),
            "date": r.get(mapping.get("date") or "") if mapping.get("date") else None,
            "amount": r.get(mapping.get("amount") or "") if mapping.get("amount") else None,
        }
        item["data"] = {k: v for k, v in r.items() if k and k not in mapped}
        raw.append(item)
    a, rej = _add_items(session, e, p, raw)
    p.source_kind = p.source_kind if p.source_kind != "manual" else "csv"
    _refresh(session, e, p, author, "import_csv", f"{a} importé(s), {rej} écarté(s)")
    cm.record(session, e, "ic_population", p.id, "import_csv", None, {"added": a, "rejected": rej}, author)
    session.commit()
    return {"added": a, "rejected": rej, "population": out(session, e, p)}


def from_journal(session: Session, e: AuditEngagement, author: str, **f: Any) -> IcPopulation:
    """Population construite a partir du journal comptable de la version COURANTE des donnees (lecture, aucune copie comptable
    hors identifiants, dates, montants et champs utiles). Unite : ecriture ou ligne."""
    svc.ensure_open(e)
    unit = f.get("journal_unit", "entry")
    if unit not in {"entry", "line"}:
        raise ValidationFailure("Unité du journal inconnue (écriture ou ligne).")
    prefixes = [str(x) for x in (f.get("account_prefixes") or [])]
    jcodes = [str(x) for x in (f.get("journal_codes") or [])]
    lines, ver = svc.load_lines(session, e.organization_id, e)
    sel = [
        ln
        for ln in lines
        if (not prefixes or any(ln.account_code.startswith(x) for x in prefixes))
        and (not jcodes or (ln.journal_code or "") in jcodes)
    ]
    if not sel:
        raise ValidationFailure("Aucune ligne du journal ne correspond aux critères.")
    items: list[dict[str, Any]] = []
    if unit == "entry":
        by: dict[str, list[Any]] = {}
        for ln in sel:
            by.setdefault(ln.entry_id, []).append(ln)
        for eid, ls in by.items():
            items.append(
                {
                    "ref": eid,
                    "date": ls[0].entry_date.isoformat(),
                    "amount": str(sum((x.debit for x in ls), Decimal(0))),
                    "data": {
                        "accounts": ",".join(sorted({x.account_code for x in ls})),
                        "journal": ls[0].journal_code or "",
                        "description": ls[0].description or "",
                        "lines": len(ls),
                    },
                }
            )
    else:
        for ln in sel:
            items.append(
                {
                    "ref": f"{ln.entry_id}#{ln.source_row}",
                    "date": ln.entry_date.isoformat(),
                    "amount": str(ln.amount),
                    "data": {
                        "entry_id": ln.entry_id,
                        "account": ln.account_code,
                        "journal": ln.journal_code or "",
                        "description": ln.description or "",
                        "debit": str(ln.debit),
                        "credit": str(ln.credit),
                    },
                }
            )
    p = IcPopulation(
        engagement_id=e.id, title=cm.clean(f.get("title"), "Intitulé", 3)[:300], description=f.get("description"), source_kind="journal", data_version_id=ver.id, created_by=author, history=[], excluded_rows=[], quality={},
        source_label=f"Journal comptable, version de données {ver.id[:8]}, comptes {','.join(prefixes) or 'tous'}", period_from=e.date_from, period_to=e.date_to, unit="écriture" if unit == "entry" else "ligne d'écriture",
        inclusion=f.get("inclusion") or f"Écritures du journal de la mission (comptes {', '.join(prefixes) or 'tous'}).", exclusion=f.get("exclusion"), currency=e.currency, required_fields=["amount", "date"],
        declared_count=f.get("declared_count"), limits=f.get("limits"),
    )  # fmt: skip
    session.add(p)
    session.flush()
    _add_items(session, e, p, items)
    _refresh(session, e, p, author, "create")
    cm.record(
        session,
        e,
        "ic_population",
        p.id,
        "from_journal",
        None,
        {"count": len(items), "data_version": ver.id},
        author,
    )
    session.commit()
    return p


def update(session: Session, e: AuditEngagement, pid: str, author: str, **f: Any) -> IcPopulation:
    svc.ensure_open(e)
    p = _pop(session, e, pid)
    c = _check(f)
    changes = {k: v for k, v in c.items() if getattr(p, k) != v}
    if changes:
        p.history = [
            *p.history,
            {
                "at": cm.now().isoformat(),
                "by": author,
                "action": "update",
                "changes": {k: {"old": str(getattr(p, k)), "new": str(v)} for k, v in changes.items()},
            },
        ]
        for k, v in changes.items():
            setattr(p, k, v)
        _refresh(session, e, p, author, "update")
        cm.record(session, e, "ic_population", p.id, "update", None, {"changed": sorted(changes)}, author)
        session.commit()
    return p


def verify(
    session: Session, e: AuditEngagement, pid: str, author: str, state: str, note: str | None
) -> IcPopulation:
    """Verification de la completude et de l'adequation par l'auditeur : documentee, jamais presumee."""
    svc.ensure_open(e)
    p = _pop(session, e, pid)
    if state not in VERIFY_STATES:
        raise ValidationFailure("État de vérification inconnu.")
    if state != "unverified":
        cm.clean(note, "Description des vérifications de complétude et d'adéquation", 15)
    if state == "verified" and not p.quality.get("count"):
        raise ConflictError("Population vide : vérification impossible.")
    p.verification_state, p.verification_note, p.verified_by, p.verified_at = state, note, author, cm.now()
    p.history = [
        *p.history,
        {"at": cm.now().isoformat(), "by": author, "action": "verify", "state": state, "note": note},
    ]
    cm.record(session, e, "ic_population", p.id, "verify", None, {"state": state}, author, justification=note)
    session.commit()
    return p


def remove(session: Session, e: AuditEngagement, pid: str, author: str, in_use: bool) -> None:
    svc.ensure_open(e)
    p = _pop(session, e, pid)
    if in_use:
        raise ConflictError("Population utilisée par un test : elle ne peut pas être retirée.")
    p.removed_at = cm.now()
    cm.record(session, e, "ic_population", p.id, "remove", {"title": p.title}, None, author)
    session.commit()


def get(session: Session, e: AuditEngagement, pid: str) -> IcPopulation:
    return _pop(session, e, pid)


def listing(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    rows = session.scalars(
        select(IcPopulation)
        .where(IcPopulation.engagement_id == e.id, IcPopulation.removed_at.is_(None))
        .order_by(IcPopulation.created_at)
    )
    return [out(session, e, p) for p in rows]
