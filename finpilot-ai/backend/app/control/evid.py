"""Etat des PREUVES (`kn_evidence`, `document`) et identification des travaux qui s'y appuient (LOT E ; LOT G : version FIXEE).

Chaque travail qui cite une preuve conserve la VERSION utilisee (`ic_evidence_pin` : identifiant, empreinte metier, SHA du document,
champs metier) ; elle est fixee a la citation et JAMAIS modifiee par une sauvegarde ordinaire du travail. Une modification n'est reconnue
comme examinee que par un REEXAMEN EXPLICITE et motive (`reexamine`). Une preuve supprimee ou inaccessible ne peut pas etre reconfirmee comme
disponible. Aucune conclusion historique n'est modifiee ni supprimee ; aucun effet automatique. Le contenu binaire d'un ancien document
n'est pas conserve : seule son empreinte (SHA-256 du fichier) l'est."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import event, insert, inspect, select
from sqlalchemy.orm import Session

from app.control import hashing
from app.core.errors import ConflictError, ValidationFailure
from app.persistence.control_models import IcControl, IcQciAnswer
from app.persistence.knowledge_models import KnEvidence
from app.persistence.lotc_models import IcAssessment, IcException, IcResult, IcTest
from app.persistence.lotd_models import IcAuthDelegation, IcAuthRule
from app.persistence.lote_models import IcItAccount, IcItDependency, IcItInterface, IcItRecord
from app.persistence.lotf_models import IcFinding, IcFindingLink
from app.persistence.lotg_models import IcEvidencePin, IcEvidenceReview, IcEvidenceVersion
from app.persistence.models import AuditEngagement, Document
from app.planning import common as cm

STATE_LABELS = {"ok": "Disponible", "removed": "Preuve supprimée", "inaccessible": "Preuve devenue inaccessible (document archivé ou introuvable)", "modified": "Preuve modifiée depuis la version utilisée par le travail (réexamen explicite requis)"}
HOLDERS: list[tuple[str, Any, str]] = [
    ("assessment", IcAssessment, "Appréciation"), ("result", IcResult, "Résultat de test"), ("exception", IcException, "Exception"), ("auth_rule", IcAuthRule, "Règle d'autorisation"),
    ("auth_delegation", IcAuthDelegation, "Délégation"), ("it_account", IcItAccount, "Compte informatique"), ("it_record", IcItRecord, "Enregistrement informatique"), ("it_interface", IcItInterface, "Interface"), ("finding", IcFinding, "Constat"),
    ("qci_answer", IcQciAnswer, "Réponse QCI"), ("finding_link", IcFindingLink, "Association de constat"), ("control", IcControl, "Contrôle"),
]  # fmt: skip
KIND_OF_TABLE = {m.__tablename__: k for k, m, _ in HOLDERS}
DECISIONS = {"maintained": "Conclusion maintenue (justification)", "to_modify": "Conclusion à modifier", "more_work": "Travaux complémentaires nécessaires", "unusable": "Preuve devenue inutilisable", "postponed": "Réexamen reporté"}
VERSION_KINDS = {"initial": "Version initiale", "content": "Contenu modifié", "document": "Document remplacé", "metadata": "Métadonnées seules", "removed": "Suppression logique", "inaccessible": "Inaccessible", "restored": "Rétablie"}
FIELD_LABELS = {"title": "Titre", "description": "Description", "evidence_date": "Date de la preuve", "source_person": "Source (personne)", "document_id": "Document", "document_version": "Version du document", "page_ref": "Page / référence", "limits": "Limites", "status": "Statut", "source_type": "Type de source"}
# A l'approbation, un travail dont le fondement probant change repasse « a revoir » lorsque le reexamen l'exige.
REVIEW_REOPEN = {"assessment": ({"reviewed", "in_review"}, "to_review"), "finding": ({"reviewed"}, "to_review"), "control": ({"validated"}, "reopened")}


def _aw(d: datetime | None) -> datetime | None:
    return d if d is None or d.tzinfo else d.replace(tzinfo=UTC)


def business_fields(ev: KnEvidence) -> dict[str, Any]:
    """Champs METIER d'une preuve (une modification administrative n'en change pas le contenu probant)."""
    return {"title": ev.title, "description": ev.description, "evidence_date": str(ev.evidence_date) if ev.evidence_date else None, "source_person": ev.source_person, "document_id": ev.document_id, "document_version": ev.document_version,
            "page_ref": ev.page_ref, "limits": ev.limits, "status": ev.status, "source_type": ev.source_type}  # fmt: skip


def _legacy_business(ev: KnEvidence) -> list[Any]:
    return [ev.title, ev.description, ev.evidence_date, ev.source_person, ev.document_id, ev.document_version, ev.page_ref, ev.limits, ev.status, ev.source_type]


def business_fp(ev: KnEvidence) -> str:
    """Empreinte SHA-256 du contenu metier (nouvelles fixations)."""
    return hashing.sha256(business_fields(ev))


def admin_fp(ev: KnEvidence) -> str:
    return hashing.sha256([ev.collector, ev.links, ev.theme_keys])


def same_business(stored: str | None, ev: KnEvidence) -> bool:
    """Compare une empreinte enregistree (SHA-256 ou SHA-1 historique) a l'etat courant : l'ancienne verification est conservee."""
    return bool(stored) and (hashing.sha256(business_fields(ev)) == stored if len(stored or "") == 64 else hashing.sha1_legacy(_legacy_business(ev)) == stored)


def same_admin(stored: str | None, ev: KnEvidence) -> bool:
    return bool(stored) and hashing.matches(stored, [ev.collector, ev.links, ev.theme_keys])


def _doc_sha(session: Session, ev: KnEvidence) -> str | None:
    d = session.get(Document, ev.document_id) if ev.document_id else None
    return d.sha256 if d is not None else None


def _last_versions(session: Session, e: AuditEngagement) -> dict[str, IcEvidenceVersion]:
    last: dict[str, IcEvidenceVersion] = {}
    for v in session.scalars(select(IcEvidenceVersion).where(IcEvidenceVersion.engagement_id == e.id).order_by(IcEvidenceVersion.evidence_id, IcEvidenceVersion.seq)):
        last[v.evidence_id] = v
    return last


def _kind(last: Any, ev: KnEvidence, st: str, sha: str | None) -> str | None:
    """Nature du changement entre la derniere version journalisee (`last` : objet portant kind, business_fp, admin_fp, doc_sha ou None) et l'etat courant."""
    if last is None:
        return "initial" if st == "ok" else st
    if st in {"removed", "inaccessible"}:
        return st if last.kind != st else None
    if last.kind in {"removed", "inaccessible"}:
        return "restored"
    if sha != last.doc_sha:
        return "document"
    if not same_business(last.business_fp, ev):
        return "content"
    if not same_admin(last.admin_fp, ev):
        return "metadata"
    return None


def sync(session: Session, e: AuditEngagement, author: str = "système") -> int:
    """Journal des versions de preuves : initiale, contenu, document remplace, metadonnees seules, suppression, inaccessibilite,
    restauration. Idempotent ; ne modifie aucune preuve ni aucun travail. Requetes groupees (volume). Les anciennes lignes SHA-1 sont comparees
    avec l'algorithme d'origine (aucune fausse « modification » due au changement d'algorithme). Les ecritures de preuves passant par
    l'application sont deja journalisees a chaque enregistrement (`journal_after_flush`) ; cette synchronisation rattrape le reste
    (document archive, anciennes donnees)."""
    n = 0
    lasts = _last_versions(session, e)
    evs = list(session.scalars(select(KnEvidence).where(KnEvidence.engagement_id == e.id)))
    docs = {d.id: d for d in session.scalars(select(Document).where(Document.id.in_({x.document_id for x in evs if x.document_id})))}
    for ev in evs:
        last = lasts.get(ev.id)
        st = "removed" if ev.removed_at is not None else ("inaccessible" if ev.document_id and (docs.get(ev.document_id) is None or docs[ev.document_id].status != "active") else "ok")
        doc = docs.get(ev.document_id) if ev.document_id else None
        sha = doc.sha256 if doc is not None else None
        kind = _kind(last, ev, st, sha)
        if kind:
            session.add(IcEvidenceVersion(engagement_id=e.id, evidence_id=ev.id, seq=(last.seq + 1) if last else 1, business_fp=business_fp(ev), admin_fp=admin_fp(ev), doc_sha=sha, kind=kind, fields=business_fields(ev), detected_at=datetime.now(UTC), created_by=author))
            n += 1
    if n:
        session.commit()
    return n


def _version_out(v: IcEvidenceVersion) -> dict[str, Any]:
    return {"seq": v.seq, "kind": v.kind, "label": VERSION_KINDS[v.kind], "detected_at": v.detected_at.isoformat(), "business_fp": v.business_fp, "algo": hashing.algo_of(v.business_fp), "doc_sha": v.doc_sha, "fields_kept": v.fields is not None}


def histories(session: Session, e: AuditEngagement) -> dict[str, list[dict[str, Any]]]:
    """Historique des versions de TOUTES les preuves de la mission (une synchronisation, une requete)."""
    sync(session, e)
    out: dict[str, list[dict[str, Any]]] = {}
    for v in session.scalars(select(IcEvidenceVersion).where(IcEvidenceVersion.engagement_id == e.id).order_by(IcEvidenceVersion.evidence_id, IcEvidenceVersion.seq)):
        out.setdefault(v.evidence_id, []).append(_version_out(v))
    return out


def history(session: Session, e: AuditEngagement, evidence_id: str) -> list[dict[str, Any]]:
    return histories(session, e).get(evidence_id, [])


# ------------------------------------------------------------------ versions FIXEES par les travaux
def _fix_now(session: Session, ev: KnEvidence) -> dict[str, Any]:
    """Etat courant a fixer : empreinte, SHA du document, champs metier, rang dans le journal (seulement s'il correspond a l'etat courant)."""
    last = session.scalars(select(IcEvidenceVersion).where(IcEvidenceVersion.evidence_id == ev.id).order_by(IcEvidenceVersion.seq.desc())).first()
    seq = last.seq if last is not None and same_business(last.business_fp, ev) else None
    return {"fp": business_fp(ev), "doc_sha": _doc_sha(session, ev), "fields": business_fields(ev), "seq": seq}


def _pin_rows(session: Session, e: AuditEngagement) -> dict[tuple[str, str, str], IcEvidencePin]:
    return {(p.holder_kind, p.holder_id, p.evidence_id): p for p in session.scalars(select(IcEvidencePin).where(IcEvidencePin.engagement_id == e.id))}


def ensure_pins(session: Session, e: AuditEngagement) -> int:
    """Reprise des references ANTERIEURES au suivi des versions : version epinglee = version connue la plus proche de la creation du travail
    (`basis = inferred`). Limite documentee : un etat anterieur a la premiere observation (journal) est inconnu ; l'inference est
    CONSERVATRICE (jamais fondee sur la derniere sauvegarde du travail, donc une sauvegarde ne peut pas acquitter)."""
    sync(session, e)
    pins = _pin_rows(session, e)
    vers: dict[str, list[IcEvidenceVersion]] = {}
    for v in session.scalars(select(IcEvidenceVersion).where(IcEvidenceVersion.engagement_id == e.id).order_by(IcEvidenceVersion.evidence_id, IcEvidenceVersion.seq)):
        vers.setdefault(v.evidence_id, []).append(v)
    n = 0
    for h in holders_of(session, e):
        row = h["row"]
        for eid in h["evidence_ids"]:
            if (h["table"], row.id, eid) in pins or eid not in vers:
                continue
            usable = [v for v in vers[eid] if v.kind not in {"removed", "inaccessible"}]
            created = _aw(row.created_at)
            before = [v for v in usable if created is not None and _aw(v.detected_at) is not None and _aw(v.detected_at) <= created]  # type: ignore[operator]
            v = (before[-1] if before else usable[0]) if usable else vers[eid][0]
            session.add(IcEvidencePin(engagement_id=e.id, holder_kind=h["table"], holder_id=row.id, evidence_id=eid, fp=v.business_fp, doc_sha=v.doc_sha, seq=v.seq, fields=v.fields, basis="inferred", pinned_at=datetime.now(UTC), created_by="système"))
            n += 1
    if n:
        session.commit()
    return n


def _differs(session: Session, pin: IcEvidencePin, ev: KnEvidence) -> bool:
    return not same_business(pin.fp, ev) or (pin.doc_sha or None) != (_doc_sha(session, ev) or None)


def differences(pin: IcEvidencePin | None, ev: KnEvidence | None, session: Session) -> list[dict[str, Any]]:
    """Differences constatees entre la version utilisee et la version courante. Les valeurs anterieures ne sont listees que si elles ont ete
    conservees (`fields`) ; sinon la difference est signalee sans pretendre restituer l'ancien contenu."""
    if pin is None or ev is None:
        return []
    cur = business_fields(ev)
    out: list[dict[str, Any]] = []
    if pin.fields:
        for k, label in FIELD_LABELS.items():
            if pin.fields.get(k) != cur.get(k):
                out.append({"field": k, "label": label, "before": pin.fields.get(k), "after": cur.get(k)})
    elif not same_business(pin.fp, ev):
        out.append({"field": None, "label": "Contenu métier", "before": None, "after": None, "note": "Valeurs antérieures non conservées (version fixée avant le suivi des champs) : seule l'empreinte atteste la différence."})
    if (pin.doc_sha or None) != (_doc_sha(session, ev) or None):
        out.append({"field": "document", "label": "Document (empreinte du fichier)", "before": pin.doc_sha, "after": _doc_sha(session, ev), "note": "Le contenu binaire de l'ancien document n'est pas conservé ; seul son SHA-256 l'est."})
    return out


def journal_after_flush(session: Session, flush_context: Any) -> None:
    """Journalise CHAQUE enregistrement de preuve passant par l'application (creation, modification, suppression logique) : plusieurs
    modifications successives donnent plusieurs versions, sans attendre une synchronisation."""
    evs = [o for o in list(session.new) + list(session.dirty) if isinstance(o, KnEvidence) and o.id is not None]
    if not evs:
        return
    conn = session.connection()
    for ev in evs:
        row = conn.execute(select(IcEvidenceVersion.seq, IcEvidenceVersion.kind, IcEvidenceVersion.business_fp, IcEvidenceVersion.admin_fp, IcEvidenceVersion.doc_sha).where(IcEvidenceVersion.evidence_id == ev.id).order_by(IcEvidenceVersion.seq.desc())).first()
        doc = session.get(Document, ev.document_id) if ev.document_id else None
        st = "removed" if ev.removed_at is not None else ("inaccessible" if ev.document_id and (doc is None or doc.status != "active") else "ok")
        sha = doc.sha256 if doc is not None else None
        kind = _kind(row, ev, st, sha)
        if kind:
            conn.execute(insert(IcEvidenceVersion).values(engagement_id=ev.engagement_id, evidence_id=ev.id, seq=(row.seq + 1) if row else 1, business_fp=business_fp(ev), admin_fp=admin_fp(ev), doc_sha=sha, kind=kind, fields=business_fields(ev), detected_at=datetime.now(UTC), created_by=str(getattr(ev, "created_by", "") or "")))


def pin_holders_after_flush(session: Session, flush_context: Any) -> None:
    """Fixe la version de preuve citee par un travail NOUVEAU ou lorsqu'une preuve est ajoutee a sa liste (jamais lors d'une sauvegarde
    ordinaire ; jamais en remplacement d'une fixation existante)."""
    journal_after_flush(session, flush_context)
    session.info.pop("evid_cache", None)
    todo: list[tuple[Any, set[str]]] = []
    for obj in list(session.new) + list(session.dirty):
        tn = getattr(obj, "__tablename__", None)
        if tn not in KIND_OF_TABLE or getattr(obj, "id", None) is None:
            continue
        ids = {str(i) for i in (getattr(obj, "evidence_ids", None) or [])}
        if not ids:
            continue
        if obj in session.new:
            todo.append((obj, ids))
        else:
            h = inspect(obj).attrs.evidence_ids.history
            if h.has_changes():
                old = {str(i) for i in (h.deleted[0] if h.deleted and h.deleted[0] else [])}
                todo.append((obj, ids - old))
    if not todo:
        return
    conn = session.connection()
    for obj, ids in todo:
        for eid in sorted(ids):
            ev = session.get(KnEvidence, eid)
            if ev is None or ev.engagement_id != obj.engagement_id:
                continue
            tn = obj.__tablename__
            if conn.execute(select(IcEvidencePin.id).where(IcEvidencePin.holder_kind == tn, IcEvidencePin.holder_id == obj.id, IcEvidencePin.evidence_id == eid)).first() is not None:
                continue
            fx = _fix_now(session, ev)
            conn.execute(insert(IcEvidencePin).values(engagement_id=obj.engagement_id, holder_kind=tn, holder_id=obj.id, evidence_id=eid, fp=fx["fp"], doc_sha=fx["doc_sha"], seq=fx["seq"], fields=fx["fields"], basis="cited", pinned_at=datetime.now(UTC), created_by=str(getattr(obj, "created_by", "") or "")))


def _clear_cache(session: Session, *_: Any) -> None:
    session.info.pop("evid_cache", None)


def install() -> None:
    """Branche la fixation des versions et le journal sur toutes les sessions (idempotent)."""
    if not event.contains(Session, "after_flush", pin_holders_after_flush):
        event.listen(Session, "after_flush", pin_holders_after_flush)
        event.listen(Session, "after_commit", _clear_cache)
        event.listen(Session, "after_rollback", _clear_cache)


def evidence_state(session: Session, ev: KnEvidence | None) -> str:
    if ev is None or ev.removed_at is not None:
        return "removed"
    if ev.document_id:
        d = session.get(Document, ev.document_id)
        if d is None or d.status != "active":
            return "inaccessible"
    return "ok"


def holders_of(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for kind, model, label in HOLDERS:
        for row in session.scalars(select(model).where(model.engagement_id == e.id)):
            ids = list(getattr(row, "evidence_ids", None) or [])
            if ids and getattr(row, "removed_at", None) is None:
                out.append({"kind": kind, "table": model.__tablename__, "label": label, "row": row, "evidence_ids": ids})
    return out


def latest_reviews(session: Session, e: AuditEngagement) -> dict[tuple[str, str, str], IcEvidenceReview]:
    out: dict[tuple[str, str, str], IcEvidenceReview] = {}
    for r in session.scalars(select(IcEvidenceReview).where(IcEvidenceReview.engagement_id == e.id).order_by(IcEvidenceReview.created_at, IcEvidenceReview.id)):
        out[(r.holder_kind, r.holder_id, r.evidence_id)] = r
    return out


def evidence_problems(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Version memorisee pour la session (invalidee a chaque ecriture) : evite de recalculer pour chaque travail affiche."""
    cache: dict[str, list[dict[str, Any]]] = session.info.setdefault("evid_cache", {})
    if e.id not in cache:
        cache[e.id] = _problems(session, e)
    return cache[e.id]


def _problems(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Un element par couple (travail, preuve) dont la preuve n'est plus disponible ou differe de la VERSION UTILISEE par le travail.
    La comparaison porte sur : version fixee par le travail, version courante, derniere decision explicite de reexamen. La date de derniere
    edition du travail n'intervient PLUS : une sauvegarde ordinaire n'acquitte jamais une alerte."""
    ensure_pins(session, e)
    evs = {x.id: x for x in session.scalars(select(KnEvidence).where(KnEvidence.engagement_id == e.id))}
    pins = _pin_rows(session, e)
    reviews = latest_reviews(session, e)
    problems: list[dict[str, Any]] = []
    for h in holders_of(session, e):
        row = h["row"]
        for eid in h["evidence_ids"]:
            ev = evs.get(eid)
            st = evidence_state(session, ev)
            pin = pins.get((h["table"], row.id, eid))
            if st == "ok" and ev is not None and pin is not None and _differs(session, pin, ev):
                st = "modified"
            if st != "ok":
                rv = reviews.get((h["table"], row.id, eid))
                last = {"decision": rv.decision, "label": DECISIONS[rv.decision], "at": rv.created_at.isoformat(), "author": rv.author, "needs_review": rv.needs_review} if rv is not None else None
                problems.append({"evidence_id": eid, "evidence": ev.title if ev else "(preuve supprimée)", "state": st, "state_label": STATE_LABELS[st], "holder_kind": h["kind"], "holder_table": h["table"], "holder_label": h["label"], "holder_id": row.id,
                                 "pinned_seq": pin.seq if pin else None, "pin_basis": pin.basis if pin else None, "last_review": last})  # fmt: skip
    return problems


def review_out(r: IcEvidenceReview) -> dict[str, Any]:
    return {"id": r.id, "holder_kind": KIND_OF_TABLE.get(r.holder_kind, r.holder_kind), "holder_id": r.holder_id, "evidence_id": r.evidence_id, "from_version": {"fp": r.from_fp, "seq": r.from_seq, "algo": hashing.algo_of(r.from_fp)}, "to_version": {"fp": r.to_fp, "seq": r.to_seq, "algo": hashing.algo_of(r.to_fp)},
            "state_at_review": r.state_at_review, "differences": r.differences, "impacted": r.impacted, "impact_text": r.impact_text, "decision": r.decision, "decision_label": DECISIONS[r.decision], "justification": r.justification, "needs_review": r.needs_review,
            "author": r.author, "at": r.created_at.isoformat()}  # fmt: skip


def reexamine(session: Session, e: AuditEngagement, author: str, holder_kind: str, holder_id: str, evidence_id: str, decision: str, justification: str | None, impact: str | None, needs_review: bool) -> dict[str, Any]:
    """REEXAMEN explicite d'une preuve modifiee, supprimee ou inaccessible par UN travail. N'efface aucune conclusion, ne modifie aucun
    resultat ; « conclusion maintenue » met a jour la version fixee (jamais pour une preuve supprimee ou inaccessible)."""
    from app.audit import service as svc

    svc.ensure_open(e)
    spec = next(((k, m, lbl) for k, m, lbl in HOLDERS if k == holder_kind), None)
    if spec is None:
        raise ValidationFailure("Type de travail inconnu pour un réexamen.")
    if decision not in DECISIONS:
        raise ValidationFailure("Décision de réexamen inconnue : " + ", ".join(DECISIONS) + ".")
    why = cm.clean(justification, "Justification du réexamen", 15)
    imp = cm.clean(impact, "Impact apprécié", 10)
    holder = cm.get_row(session, spec[1], holder_id, e, spec[2])
    if evidence_id not in (getattr(holder, "evidence_ids", None) or []):
        raise ValidationFailure("Ce travail ne cite pas cette preuve.")
    probs = evidence_problems(session, e)
    mine = [p for p in probs if p["holder_kind"] == holder_kind and p["holder_id"] == holder_id and p["evidence_id"] == evidence_id]
    if not mine:
        raise ConflictError("Aucune modification, suppression ou inaccessibilité à réexaminer pour ce travail : une sauvegarde ordinaire ne crée ni n'acquitte d'alerte.")
    state = mine[0]["state"]
    if decision == "maintained" and state in {"removed", "inaccessible"}:
        raise ConflictError("Une preuve supprimée ou inaccessible ne peut pas être reconfirmée comme disponible : choisissez travaux complémentaires, conclusion à modifier, preuve inutilisable ou report.")
    ev = session.get(KnEvidence, evidence_id)
    pins = _pin_rows(session, e)
    pin = pins.get((holder.__tablename__, holder_id, evidence_id))
    diffs = differences(pin, ev, session) if state == "modified" else []
    cur: dict[str, Any] = _fix_now(session, ev) if ev is not None and state == "modified" else {"fp": pin.fp if pin else "", "doc_sha": pin.doc_sha if pin else None, "seq": pin.seq if pin else None, "fields": None}
    rv = IcEvidenceReview(engagement_id=e.id, holder_kind=holder.__tablename__, holder_id=holder_id, evidence_id=evidence_id, from_fp=pin.fp if pin else "", to_fp=cur["fp"], from_seq=pin.seq if pin else None, to_seq=cur["seq"], state_at_review=state, differences=diffs,
                          impacted=impacts(session, e, [p for p in probs if p["evidence_id"] == evidence_id]), impact_text=imp, decision=decision, justification=why, needs_review=bool(needs_review), author=author, created_by=author)  # fmt: skip
    session.add(rv)
    if decision == "maintained" and pin is not None and state == "modified":
        pin.fp, pin.doc_sha, pin.seq, pin.fields, pin.basis, pin.pinned_at = cur["fp"], cur["doc_sha"], cur["seq"], cur["fields"], "reexamined", datetime.now(UTC)
    reopen = REVIEW_REOPEN.get(holder_kind)
    if needs_review and reopen is not None and getattr(holder, "review_state", None) in reopen[0]:
        holder.review_state = reopen[1]
    cm.record(session, e, "ic_evidence_review", rv.id, "reexamine", None, {"holder": holder_kind, "decision": decision, "state": state}, author, justification=why)
    session.commit()
    return review_out(rv)


def acknowledge_reconfirmation(session: Session, e: AuditEngagement, kind: str, holder_id: str, author: str, note: str) -> int:
    """Pont avec les reconfirmations EXPLICITES et motivees deja existantes (appreciations, regles, reponses QCI) : une reconfirmation
    motivee d'un travail vaut reexamen « conclusion maintenue » pour les preuves MODIFIEES qu'il cite (ligne de reexamen conservee, version
    fixee actualisee, nouvelle revue exigee par la reconfirmation). Les preuves supprimees ou inaccessibles ne sont jamais reconfirmees.
    N'effectue aucun commit : l'appelant valide la transaction."""
    spec = next((m for k, m, _ in HOLDERS if k == kind), None)
    if spec is None:
        return 0
    probs = [p for p in evidence_problems(session, e) if p["holder_kind"] == kind and p["holder_id"] == holder_id and p["state"] == "modified"]
    if not probs:
        return 0
    pins = _pin_rows(session, e)
    n = 0
    for p in probs:
        ev = session.get(KnEvidence, p["evidence_id"])
        pin = pins.get((p["holder_table"], holder_id, p["evidence_id"]))
        if ev is None or pin is None:
            continue
        cur = _fix_now(session, ev)
        session.add(IcEvidenceReview(engagement_id=e.id, holder_kind=p["holder_table"], holder_id=holder_id, evidence_id=p["evidence_id"], from_fp=pin.fp, to_fp=cur["fp"], from_seq=pin.seq, to_seq=cur["seq"], state_at_review="modified", differences=differences(pin, ev, session),
                              impacted={}, impact_text="Reconfirmation explicite et motivée du travail (opération de reconfirmation).", decision="maintained", justification=note, needs_review=True, author=author, created_by=author))  # fmt: skip
        pin.fp, pin.doc_sha, pin.seq, pin.fields, pin.basis, pin.pinned_at = cur["fp"], cur["doc_sha"], cur["seq"], cur["fields"], "reexamined", datetime.now(UTC)
        n += 1
    session.info.pop("evid_cache", None)
    return n


def reviews(session: Session, e: AuditEngagement, evidence_id: str | None = None, holder_id: str | None = None) -> list[dict[str, Any]]:
    q = select(IcEvidenceReview).where(IcEvidenceReview.engagement_id == e.id).order_by(IcEvidenceReview.created_at, IcEvidenceReview.id)
    return [review_out(r) for r in session.scalars(q) if (not evidence_id or r.evidence_id == evidence_id) and (not holder_id or r.holder_id == holder_id)]


def refs_of(session: Session, e: AuditEngagement, ids: list[str]) -> list[dict[str, Any]]:
    """References de preuves figees dans un instantane (communication, rapport, cloture) : identifiant, titre, empreinte et SHA du document
    a la date de l'instantane. Les valeurs de l'ancien document ne sont pas conservees."""
    sync(session, e)
    lasts = _last_versions(session, e)
    out: list[dict[str, Any]] = []
    for i in ids:
        ev = session.get(KnEvidence, i)
        if ev is None or ev.engagement_id != e.id:
            out.append({"id": i, "title": None, "fp": None, "doc_sha": None, "seq": None, "state": "removed"})
            continue
        lv = lasts.get(i)
        out.append({"id": i, "title": ev.title, "fp": business_fp(ev), "doc_sha": _doc_sha(session, ev), "seq": lv.seq if lv is not None and same_business(lv.business_fp, ev) else None, "state": evidence_state(session, ev)})
    return out


def impacts(session: Session, e: AuditEngagement, problems: list[dict[str, Any]]) -> dict[str, Any]:
    """Travaux concernes : appreciations, tests, resultats, exceptions, dependances, conclusions potentiellement a revoir."""
    by = {k: sorted({p["holder_id"] for p in problems if p["holder_kind"] == k}) for k in ("assessment", "result", "exception", "auth_rule", "auth_delegation", "it_account", "it_record", "it_interface", "finding", "qci_answer", "finding_link", "control")}
    results = [session.get(IcResult, i) for i in by["result"]]
    test_ids = sorted({r.test_id for r in results if r is not None} | {x.test_id for x in (session.get(IcException, i) for i in by["exception"]) if x is not None})
    tests = [session.get(IcTest, t) for t in test_ids]
    assessments = [session.get(IcAssessment, i) for i in by["assessment"]]
    recs = [session.get(IcItRecord, i) for i in by["it_record"]]
    control_ids = {t.control_id for t in tests if t is not None} | {a.control_id for a in assessments if a is not None and a.control_id} | {c for r in recs if r is not None for c in r.control_ids or []}
    deps = [d for d in session.scalars(select(IcItDependency).where(IcItDependency.engagement_id == e.id, IcItDependency.removed_at.is_(None))) if d.control_id in control_ids]
    conclusions = [{"test_id": t.id, "test": t.title, "conclusion": t.conclusion} for t in tests if t is not None and t.conclusion != "not_concluded"] + [
        {"assessment_id": a.id, "kind": a.kind, "result": a.result} for a in assessments if a is not None and a.result not in {"not_assessed", "not_verified"}
    ]
    ctl = {c.id: c.title for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id))}
    return {
        "assessments": [{"id": a.id, "kind": a.kind, "title": a.title, "result": a.result} for a in assessments if a is not None], "tests": [{"id": t.id, "title": t.title} for t in tests if t is not None], "results": by["result"], "exceptions": by["exception"],
        "findings": [{"id": i} for i in by["finding"]], "dependencies": [{"id": d.id, "control": ctl.get(d.control_id), "domain": d.domain, "state": d.state} for d in deps], "controls": [{"id": c, "title": ctl.get(c)} for c in sorted(control_ids)], "other": {k: by[k] for k in ("auth_rule", "auth_delegation", "it_account", "it_record", "it_interface", "finding", "qci_answer", "finding_link", "control") if by[k]},
        "conclusions_to_review": conclusions,
    }  # fmt: skip


def alerts(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Alertes de preuves : lecture seule ; aucune conclusion n'est modifiee ni supprimee, aucune reference historique n'est effacee."""
    probs = evidence_problems(session, e)
    out = []
    for eid in sorted({p["evidence_id"] for p in probs}):
        mine = [p for p in probs if p["evidence_id"] == eid]
        out.append({"kind": "evidence", "evidence_id": eid, "evidence": mine[0]["evidence"], "state": mine[0]["state"], "state_label": mine[0]["state_label"], "holders": [{"kind": p["holder_kind"], "label": p["holder_label"], "id": p["holder_id"]} for p in mine],
                    "impacted": impacts(session, e, mine), "request": "Demande de réexamen : aucune conclusion historique n'est supprimée ni modifiée, aucun niveau de risque n'est changé.", "automatic_effects": "aucun"})  # fmt: skip
    return out


def stale_reasons_for(session: Session, e: AuditEngagement, kind: str, row_id: str) -> list[str]:
    return [f"{p['state_label']} : « {p['evidence']} »" for p in evidence_problems(session, e) if p["holder_kind"] == kind and p["holder_id"] == row_id]
