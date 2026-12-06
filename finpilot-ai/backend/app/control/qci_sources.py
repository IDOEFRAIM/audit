"""Sources de l'etape II mobilisees par le QCI : resolution d'une source (empreinte, version, libelle), panneau de connaissances
d'une question et alertes de changement. Rien n'est ressaisi : tout est lu dans les objets existants. Aucune reponse Oui / Non
n'est deduite : les informations sont presentees par nature (prevu, declare, observe, documente, corrobore, contradictoire,
inconnu) et la reponse appartient a l'auditeur.

Les empreintes ignorent la disposition graphique (x, y, dimensions) : un simple deplacement n'invalide aucune reponse."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.control.sources import fp
from app.knowledge import service as ks
from app.persistence.control_models import IcCandidate, IcControl, IcQciAnswer, IcQciItem, IcQciThemeLink
from app.persistence.knowledge_models import (
    KnActor,
    KnEvidence,
    KnInterview,
    KnItem,
    KnObservation,
    KnProcedure,
    KnProcess,
    KnResponsibility,
    KnRiskLink,
    KnSystem,
)
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanRisk

GRAPHIC = {"x", "y", "width", "height", "w", "h", "position", "selected", "dragging", "measured"}
AUTH_THEMES = {"A4", "B2", "B5", "B9", "C1", "D3", "E2", "E7", "I5"}
RESP_THEMES = {"A2", "A5", "D1"}
KINDS = {
    "interview": "Entretien", "observation": "Observation", "procedure": "Procédure", "rule": "Règle interne", "process_node": "Cartographie",
    "evidence": "Preuve", "system": "Système d'information", "delegation": "Délégation", "responsibility": "Responsabilité",
    "control": "Contrôle consolidé", "risk": "Risque", "item": "Point de suivi", "qci_answer": "Réponse du QCI", "population": "Population",
}  # fmt: skip
BASIS_ORDER = ["planned", "declared", "observed", "documented", "corroborated", "contradictory"]
BASIS_LABEL = {
    "planned": "Prévu", "declared": "Déclaré", "observed": "Observé", "documented": "Documenté", "corroborated": "Corroboré",
    "contradictory": "Contradictoire", "unknown": "Inconnu",
}  # fmt: skip


def _cut(t: Any, n: int = 360) -> str:
    s = " ".join(str(t or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _node_clean(n: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in n.items() if k not in GRAPHIC}


def _ref(
    kind: str, rid: str, ref: str, version: Any, label: str, text: str, fingerprint: str
) -> dict[str, Any]:
    return {
        "kind": kind,
        "id": rid,
        "ref": ref,
        "version": str(version or ""),
        "label": _cut(label, 200),
        "text": _cut(text, 600),
        "fingerprint": fingerprint,
    }


def resolve(
    session: Session, e: AuditEngagement, kind: str, rid: str, ref: str = ""
) -> dict[str, Any] | None:
    """Etat COURANT d'une source (None si elle n'existe plus ou n'appartient pas a la mission)."""

    def live(model: Any) -> Any:
        r = session.get(model, rid)
        return (
            r
            if r is not None and r.engagement_id == e.id and getattr(r, "removed_at", None) is None
            else None
        )

    if kind == "interview":
        r = live(KnInterview)
        q = next((x for x in (r.questions if r else []) if x.get("id") == ref), None)
        if r is None or q is None:
            return None
        return _ref(kind, rid, ref, r.updated_at.isoformat() if r.updated_at else "", f"{r.title} › {q.get('text')}", q.get("answer") or "(sans réponse)",
                    fp(q.get("answer"), q.get("status"), q.get("answered_by"), repr(sorted((q.get("structured") or {}).items()))))  # fmt: skip
    if kind == "observation":
        r = live(KnObservation)
        if r is None:
            return None
        return _ref(kind, rid, "", r.updated_at.isoformat() if r.updated_at else "", r.title, r.observed_practice or "",
                    fp(r.declared_practice, r.observed_practice, r.expected_practice, r.comparison, r.limits, repr(r.controls_observed), repr(r.exceptions)))  # fmt: skip
    if kind == "procedure":
        r = live(KnProcedure)
        if r is None:
            return None
        return _ref(kind, rid, "", r.version or "", f"{r.title} (v{r.version})", "; ".join(str(s.get("activity")) for s in r.steps or []),
                    fp(r.version, r.status, repr(r.steps), repr(r.rules)))  # fmt: skip
    if kind == "rule":
        r = live(KnProcedure)
        rule = (
            (r.rules or [])[int(ref)]
            if r is not None and ref.isdigit() and int(ref) < len(r.rules or [])
            else None
        )
        if r is None or rule is None:
            return None
        return _ref(
            kind,
            rid,
            ref,
            r.version or "",
            f"{r.title} › règle {int(ref) + 1}",
            rule.get("text") or rule.get("value") or "",
            fp(repr(sorted(rule.items()))),
        )
    if kind == "process_node":
        r = live(KnProcess)
        n = next((x for x in (r.nodes if r else []) if x.get("id") == ref), None)
        if r is None or n is None:
            return None
        return _ref(
            kind,
            rid,
            ref,
            f"v{r.version}",
            f"{r.title} › {n.get('label')}",
            "; ".join(n.get("controls") or []) or str(n.get("label")),
            fp(repr(sorted(_node_clean(n).items()))),
        )
    if kind == "evidence":
        r = live(KnEvidence)
        if r is None:
            return None
        return _ref(
            kind,
            rid,
            "",
            r.document_version or "",
            r.title,
            r.description or "",
            fp(r.title, r.status, r.document_id, r.document_version, r.limits, r.evidence_date),
        )
    if kind == "system":
        r = live(KnSystem)
        if r is None:
            return None
        return _ref(
            kind,
            rid,
            "",
            r.updated_at.isoformat() if r.updated_at else "",
            r.name,
            r.function or "",
            fp(
                r.name,
                r.kind,
                repr(r.controls),
                r.access_management,
                r.backups,
                r.logging,
                r.change_procedure,
                repr(r.user_profiles),
            ),
        )
    if kind == "delegation":
        r = live(KnActor)
        d = (
            (r.delegations or [])[int(ref)]
            if r is not None and ref.isdigit() and int(ref) < len(r.delegations or [])
            else None
        )
        if r is None or d is None:
            return None
        return _ref(
            kind,
            rid,
            ref,
            "",
            f"{r.name} › délégation",
            f"{d.get('to')} : {d.get('scope')}",
            fp(repr(sorted(d.items()))),
        )
    if kind == "responsibility":
        r = live(KnResponsibility)
        if r is None:
            return None
        return _ref(
            kind,
            rid,
            "",
            "",
            f"{r.activity}",
            r.activity,
            fp(r.actor_id, r.activity, r.category, r.basis, r.valid_from, r.valid_to, repr(r.shared_with)),
        )
    if kind == "control":
        r = live(IcControl)
        if r is None:
            return None
        return _ref(kind, rid, "", f"v{r.version}", r.title, r.description or "", fp(r.version, r.title))
    if kind == "risk":
        r = session.get(PlanRisk, rid)
        if r is None or r.engagement_id != e.id:
            return None
        return _ref(
            kind,
            rid,
            "",
            r.status,
            r.title,
            r.description or "",
            fp(r.title, r.status, repr(r.assertions), r.cycle_key),
        )
    if kind == "qci_answer":
        a = session.get(IcQciAnswer, rid)
        if a is None or a.engagement_id != e.id or a.removed_at is not None:
            return None
        q = session.get(IcQciItem, a.item_id)
        return _ref(
            kind,
            rid,
            "",
            f"v{a.item_version}",
            f"Question {q.code if q else '?'} — {q.question if q else ''}",
            f"{a.value} / {a.basis or '—'} : {a.observation or ''}",
            fp(a.value, a.basis, a.flag, a.item_version, len(a.history or []), a.observation),
        )
    if kind == "population":
        from app.persistence.lotc_models import IcPopulation

        pp = session.get(IcPopulation, rid)
        if pp is None or pp.engagement_id != e.id or pp.removed_at is not None:
            return None
        return _ref(
            kind,
            rid,
            "",
            f"v{pp.version}",
            pp.title,
            pp.description or "",
            fp(pp.fingerprint, pp.version, pp.title, pp.verification_state),
        )
    if kind == "item":
        r = live(KnItem)
        if r is None:
            return None
        return _ref(
            kind, rid, "", r.status, r.title, r.detail or "", fp(r.title, r.status, r.resolution, r.detail)
        )
    return None


def source_alerts(session: Session, e: AuditEngagement, refs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Changements de source NON pris en compte : modifiee (empreinte differente), supprimee (introuvable)."""
    out = []
    for r in refs:
        cur = resolve(session, e, str(r.get("kind")), str(r.get("id")), str(r.get("ref") or ""))
        if cur is None:
            state = "deleted"
        elif cur["fingerprint"] != r.get("fingerprint"):
            state = "modified"
        else:
            continue
        out.append({
            "kind": r.get("kind"), "kind_label": KINDS.get(str(r.get("kind")), r.get("kind")), "id": r.get("id"), "ref": r.get("ref"), "state": state,
            "state_label": "Source supprimée" if state == "deleted" else "Source modifiée", "label": r.get("label"),
            "previous_text": r.get("text"), "current_text": cur["text"] if cur else None,
            "previous_version": r.get("version"), "current_version": cur["version"] if cur else None,
        })  # fmt: skip
    return out


# ------------------------------------------------------------------ themes des controles consolides
def control_themes(session: Session, e: AuditEngagement) -> dict[str, set[str]]:
    """Themes de l'etape II rattaches a chaque controle consolide, derives des origines (formulations liees) : lecture seule."""
    out: dict[str, set[str]] = {}
    procs = {p.id: p for p in ks.live(session, KnProcedure, e)}
    pcs = {p.id: p for p in ks.live(session, KnProcess, e)}
    ivs = {p.id: p for p in ks.live(session, KnInterview, e)}
    obs = {p.id: p for p in ks.live(session, KnObservation, e)}
    for c in session.scalars(
        select(IcCandidate).where(IcCandidate.engagement_id == e.id, IcCandidate.removed_at.is_(None))
    ):
        if not c.control_id:
            continue
        parts = c.source_key.split(":")
        keys: list[str] = []
        if c.kind == "process_node" and parts[1] in pcs:
            n = next((x for x in pcs[parts[1]].nodes or [] if x.get("id") == parts[2]), None)
            keys = list((n or {}).get("theme_keys") or [])
        elif c.kind == "procedure_step" and parts[1] in procs:
            s = next((x for x in procs[parts[1]].steps or [] if str(x.get("order")) == parts[2]), None)
            keys = list((s or {}).get("theme_keys") or [])
        elif c.kind == "interview" and parts[1] in ivs:
            q = next((x for x in ivs[parts[1]].questions or [] if x.get("id") == parts[2]), None)
            keys = list((q or {}).get("theme_keys") or [])
        elif c.kind == "observation" and parts[1] in obs:
            keys = list(obs[parts[1]].theme_keys or [])
        out.setdefault(c.control_id, set()).update(keys)
    return out


# ------------------------------------------------------------------ panneau de connaissances d'une question
def _entry(
    basis: str, kind: str, rid: str, ref: str, session: Session, e: AuditEngagement, **extra: Any
) -> dict[str, Any] | None:
    cur = resolve(session, e, kind, rid, ref)
    if cur is None:
        return None
    return {"basis": basis, "basis_label": BASIS_LABEL[basis], "kind": kind, "kind_label": KINDS[kind], "id": rid, "ref": ref, "label": cur["label"],
            "text": cur["text"], "version": cur["version"], "source_ref": cur, **extra}  # fmt: skip


def knowledge(session: Session, e: AuditEngagement, item: IcQciItem) -> dict[str, Any]:
    """Elements deja relies au theme de la question, groupes par nature. Reutilise les objets de l'etape II (aucune ressaisie)."""
    t = item.theme_key
    cycles = set(item.cycle_keys or [])
    by: dict[str, list[dict[str, Any]]] = {b: [] for b in BASIS_ORDER}

    def add(x: dict[str, Any] | None) -> None:
        if x is not None:
            by[x["basis"]].append(x)

    def hit(keys: Any, cyc: str | None = None) -> bool:
        if t:
            return t in (keys or [])
        return bool(cyc and cyc in cycles)

    for iv in ks.live(session, KnInterview, e):
        for q in iv.questions or []:
            if q.get("status") == "declared" and hit(q.get("theme_keys"), (iv.cycle_keys or [None])[0]):
                add(
                    _entry(
                        "declared",
                        "interview",
                        iv.id,
                        str(q.get("id")),
                        session,
                        e,
                        who=q.get("answered_by") or iv.function,
                        status="declared",
                        limits=None,
                    )
                )
    for ob in ks.live(session, KnObservation, e):
        if not hit(ob.theme_keys, ob.cycle_key):
            continue
        extra = {
            "status": ob.comparison,
            "who": None,
            "limits": ob.limits,
            "declared_practice": ob.declared_practice,
            "observed_practice": ob.observed_practice,
            "expected_practice": ob.expected_practice,
        }
        add(_entry("observed", "observation", ob.id, "", session, e, **extra))
        if ob.comparison in {"divergence", "partial"}:
            add(_entry("contradictory", "observation", ob.id, "", session, e, **extra))
        elif ob.comparison == "match" and (ob.observed_practice or "").strip():
            add(_entry("corroborated", "observation", ob.id, "", session, e, **extra))
    procs = [p for p in ks.live(session, KnProcedure, e) if hit(p.theme_keys, p.cycle_key)]
    for p in procs:
        add(_entry("planned", "procedure", p.id, "", session, e, status=p.status, limits=None))
        for i, _r in enumerate(p.rules or []):
            if t in AUTH_THEMES:
                add(_entry("planned", "rule", p.id, str(i), session, e, status=p.status, limits=None))
    for pc in ks.live(session, KnProcess, e):
        for n in pc.nodes or []:
            if hit(n.get("theme_keys"), pc.cycle_key if not t else None):
                basis = {"observed": "observed", "planned": "planned"}.get(n.get("status", ""), "declared")
                add(
                    _entry(
                        basis,
                        "process_node",
                        pc.id,
                        str(n.get("id")),
                        session,
                        e,
                        status=n.get("status"),
                        limits=None,
                    )
                )
    for ev in ks.live(session, KnEvidence, e):
        if not hit(ev.theme_keys):
            continue
        basis = (
            "corroborated"
            if ev.status == "corroborated"
            else "contradictory"
            if ev.status == "contradictory"
            else "documented"
            if (ev.document_id or ev.status == "documented")
            else {"observed": "observed"}.get(ev.status, "declared")
        )
        add(
            _entry(
                basis,
                "evidence",
                ev.id,
                "",
                session,
                e,
                status=ev.status,
                limits=ev.limits,
                document_id=ev.document_id,
            )
        )
    items: list[dict[str, Any]] = []
    for it in ks.live(session, KnItem, e):
        if hit(it.theme_keys, it.cycle_key):
            x = _entry(
                "contradictory"
                if (it.kind == "contradiction" and it.status in {"open", "in_progress"})
                else "planned",
                "item",
                it.id,
                "",
                session,
                e,
                status=it.status,
                limits=None,
                item_kind=it.kind,
            )
            if x:
                items.append(x)
                if it.kind == "contradiction" and it.status in {"open", "in_progress"}:
                    by["contradictory"].append(x)
    if t in AUTH_THEMES:
        for a in ks.live(session, KnActor, e):
            for i, _d in enumerate(a.delegations or []):
                add(
                    _entry("declared", "delegation", a.id, str(i), session, e, status="declared", limits=None)
                )
    if t in RESP_THEMES:
        for r in ks.live(session, KnResponsibility, e):
            if not cycles or r.cycle_key in cycles or not r.cycle_key:
                add(
                    _entry(
                        {"planned": "planned", "observed": "observed"}.get(r.basis, "declared"),
                        "responsibility",
                        r.id,
                        "",
                        session,
                        e,
                        status=r.basis,
                        limits=None,
                    )
                )
    systems = [
        x
        for x in (
            _entry("declared", "system", s.id, "", session, e, status="declared", limits=None)
            for s in ks.live(session, KnSystem, e)
            if cycles & set(s.cycle_keys or [])
        )
        if x
    ]
    risk_ids = {lk.risk_id for lk in ks.live(session, KnRiskLink, e) if t and t in (lk.theme_keys or [])}
    risks = []
    for r in session.scalars(
        select(PlanRisk).where(PlanRisk.engagement_id == e.id).order_by(PlanRisk.created_at)
    ):
        if r.status == "rejected":
            continue
        why = (
            "lié au thème (étape II)" if r.id in risk_ids else "même cycle" if r.cycle_key in cycles else None
        )
        if why:
            risks.append(
                {
                    "id": r.id,
                    "title": r.title,
                    "cycle_key": r.cycle_key,
                    "status": r.status,
                    "inherent_level": r.inherent_level,
                    "why": why,
                    "source_ref": resolve(session, e, "risk", r.id),
                }
            )
    themes_of = control_themes(session, e)
    controls = []
    for c in session.scalars(
        select(IcControl).where(
            IcControl.engagement_id == e.id,
            IcControl.removed_at.is_(None),
            IcControl.identification_status == "identified",
        )
    ):
        by_theme = bool(t and t in themes_of.get(c.id, set()))
        by_cycle = bool(cycles & set(c.cycle_keys or []))
        if by_theme or by_cycle:
            controls.append({"id": c.id, "title": c.title, "version": c.version, "review_state": c.review_state, "risk_ids": c.risk_ids, "objective_ids": c.objective_ids, "cycle_keys": c.cycle_keys,
                             "why": "lié au thème par ses origines" if by_theme else "même cycle", "suggested_strength": "theme" if by_theme else "cycle", "source_ref": resolve(session, e, "control", c.id)})  # fmt: skip
    controls.sort(key=lambda x: x["suggested_strength"] != "theme")
    # Elements de l'etape II NON etiquetes avec ce theme mais origines d'un controle consolide relie au theme : presentes avec leur voie
    # d'acces (aucune information n'est perdue lorsque l'etiquetage du theme est incomplet a l'etape II).
    seen = {(x["kind"], x["id"], x["ref"]) for es in by.values() for x in es}
    for ctl_row in [r for r in controls if r["suggested_strength"] == "theme"]:
        for cand in session.scalars(
            select(IcCandidate).where(
                IcCandidate.engagement_id == e.id,
                IcCandidate.control_id == ctl_row["id"],
                IcCandidate.removed_at.is_(None),
            )
        ):
            parts = cand.source_key.split(":")
            via = f"Contrôle consolidé « {ctl_row['title']} » (thème non renseigné sur cet élément à l'étape II)"
            if cand.kind == "observation":
                key = ("observation", parts[1], "")
                ob = session.get(KnObservation, parts[1])
                if key in seen or ob is None or ob.removed_at is not None:
                    continue
                seen.add(key)
                extra = {
                    "status": ob.comparison,
                    "who": None,
                    "limits": ob.limits,
                    "declared_practice": ob.declared_practice,
                    "observed_practice": ob.observed_practice,
                    "expected_practice": ob.expected_practice,
                    "via": via,
                }
                add(_entry("observed", "observation", ob.id, "", session, e, **extra))
                if ob.comparison in {"divergence", "partial"}:
                    add(_entry("contradictory", "observation", ob.id, "", session, e, **extra))
            elif (
                cand.kind == "interview"
                and len(parts) > 2
                and (("interview", parts[1], parts[2]) not in seen)
            ):
                seen.add(("interview", parts[1], parts[2]))
                add(
                    _entry(
                        "declared",
                        "interview",
                        parts[1],
                        parts[2],
                        session,
                        e,
                        status="declared",
                        limits=None,
                        who=None,
                        via=via,
                    )
                )
            elif cand.kind == "procedure_step" and ("procedure", parts[1], "") not in seen:
                seen.add(("procedure", parts[1], ""))
                add(
                    _entry(
                        "planned", "procedure", parts[1], "", session, e, status=None, limits=None, via=via
                    )
                )
            elif (
                cand.kind == "process_node"
                and len(parts) > 2
                and ("process_node", parts[1], parts[2]) not in seen
            ):
                seen.add(("process_node", parts[1], parts[2]))
                add(
                    _entry(
                        "declared",
                        "process_node",
                        parts[1],
                        parts[2],
                        session,
                        e,
                        status=None,
                        limits=None,
                        via=via,
                    )
                )
    # Elements associes au theme PAR L'AUDITEUR (association assistee) : donnees de l'etape III, l'etape II n'est pas modifiee.
    if t:
        for lk in session.scalars(
            select(IcQciThemeLink).where(
                IcQciThemeLink.engagement_id == e.id,
                IcQciThemeLink.theme_key == t,
                IcQciThemeLink.removed_at.is_(None),
            )
        ):
            key = (lk.kind, lk.source_id, lk.ref or "")
            if key in seen:
                continue
            seen.add(key)
            via = f"Associé au thème {t} par {lk.created_by} (étape II non modifiée)"
            if lk.kind == "observation":
                ob = session.get(KnObservation, lk.source_id)
                if ob is None or ob.removed_at is not None:
                    continue
                extra = {
                    "status": ob.comparison,
                    "who": None,
                    "limits": ob.limits,
                    "declared_practice": ob.declared_practice,
                    "observed_practice": ob.observed_practice,
                    "expected_practice": ob.expected_practice,
                    "via": via,
                    "theme_link_id": lk.id,
                }
                add(_entry("observed", "observation", ob.id, "", session, e, **extra))
                if ob.comparison in {"divergence", "partial"}:
                    add(_entry("contradictory", "observation", ob.id, "", session, e, **extra))
            else:
                basis = {
                    "interview": "declared",
                    "procedure": "planned",
                    "process_node": "declared",
                    "evidence": "documented",
                }.get(lk.kind, "declared")
                add(
                    _entry(
                        basis,
                        lk.kind,
                        lk.source_id,
                        lk.ref or "",
                        session,
                        e,
                        status=None,
                        limits=None,
                        via=via,
                        theme_link_id=lk.id,
                    )
                )
    unknown = []
    if not any(by[b] for b in ("planned", "declared", "observed", "documented", "corroborated")):
        unknown.append(
            "Aucune information de l'étape II n'est rattachée à ce thème : information inconnue (ce n'est pas une réponse « Non »)."
        )
    for ev in by["declared"] + by["documented"]:
        if ev.get("limits"):
            unknown.append(f"Limite signalée pour « {ev['label']} » : {ev['limits']}")
    return {
        "theme_key": t, "by_basis": by, "basis_labels": BASIS_LABEL, "items": items, "systems": systems, "risks": risks, "controls": controls, "unknown": unknown,
        "counts": {b: len(v) for b, v in by.items()},
        "note": "Informations déjà saisies à l'étape II, présentées par nature. FinPilot ne propose aucune réponse : la réponse, son fondement et sa justification appartiennent à l'auditeur.",
    }  # fmt: skip


def untagged(session: Session, e: AuditEngagement, item: IcQciItem) -> list[dict[str, Any]]:
    """Elements de l'etape II SANS theme, du meme cycle que la question, proposes a l'association par l'auditeur. Aucune
    classification automatique : la liste est une aide a la recherche, l'association est une decision."""
    cycles = set(item.cycle_keys or [])
    linked = {
        (lk.kind, lk.source_id, lk.ref or "")
        for lk in session.scalars(
            select(IcQciThemeLink).where(
                IcQciThemeLink.engagement_id == e.id,
                IcQciThemeLink.theme_key == (item.theme_key or ""),
                IcQciThemeLink.removed_at.is_(None),
            )
        )
    }
    out: list[dict[str, Any]] = []

    def add(kind: str, rid: str, ref: str) -> None:
        if (kind, rid, ref) in linked:
            return
        cur = resolve(session, e, kind, rid, ref)
        if cur:
            out.append(
                {
                    "kind": kind,
                    "kind_label": KINDS[kind],
                    "id": rid,
                    "ref": ref,
                    "label": cur["label"],
                    "text": cur["text"],
                }
            )

    for ob in ks.live(session, KnObservation, e):
        if not ob.theme_keys and (not cycles or ob.cycle_key in cycles):
            add("observation", ob.id, "")
    for pr in ks.live(session, KnProcedure, e):
        if not pr.theme_keys and (not cycles or pr.cycle_key in cycles):
            add("procedure", pr.id, "")
    for pc in ks.live(session, KnProcess, e):
        if cycles and pc.cycle_key not in cycles:
            continue
        for n in pc.nodes or []:
            if not n.get("theme_keys") and n.get("status") != "planned":
                add("process_node", pc.id, str(n.get("id")))
    for iv in ks.live(session, KnInterview, e):
        if cycles and not (cycles & set(iv.cycle_keys or [])):
            continue
        for q in iv.questions or []:
            if q.get("status") == "declared" and not q.get("theme_keys"):
                add("interview", iv.id, str(q.get("id")))
    for ev in ks.live(session, KnEvidence, e):
        if not ev.theme_keys:
            add("evidence", ev.id, "")
    return out
