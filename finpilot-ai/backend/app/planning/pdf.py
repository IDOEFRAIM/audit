"""Dossier de planification (PDF) : réutilise le moteur PDF existant. Distingue brouillon, planification en revue et
planification validée ; reflète exactement la version des données utilisée. Aucune conclusion d'audit : ce n'est ni
un rapport d'audit ni une opinion sur les états financiers.

Protection contre l'injection de formules : un PDF n'exécute rien ; les exports tabulaires éventuels doivent préfixer
toute cellule commençant par = + - @ (voir `safe_cell`)."""

from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.format import fmt_decimal
from app.imports.service import get_org
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanVersion
from app.planning import common as cm
from app.planning import library as lib
from app.planning import lifecycle as lc
from app.planning import objectives as ob
from app.planning import risks as rk
from app.planning import scope as sc
from app.planning import tasks as tk
from app.planning import team as tm
from app.planning import validation as val
from app.reports.draft import _render_blocks
from app.reports.pdf import _clean, _styles

Block = dict[str, Any]
DISCLAIMER = (
    "Dossier de planification produit par FinPilot AI, outil d'aide à l'audit. Les calculs sont déterministes ; les "
    "propositions de l'outil sont des suggestions à valider, et les décisions, évaluations et validations sont celles "
    "saisies par les intervenants (déclaratives : l'application locale n'authentifie pas les utilisateurs). Ce "
    "document n'est ni un rapport d'audit, ni une opinion sur les états financiers, et n'affirme aucune conformité "
    "(ISA, SYSCOHADA). Les bibliothèques de cycles, objectifs et travaux sont des choix de conception non validés "
    "par un professionnel."
)


def safe_cell(v: Any) -> str:
    """Neutralise l'injection de formules dans un export tableur."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in {"=", "+", "-", "@", "\t", "\r"} else s


ASSERT_ABBR = {
    "existence": "Exist.", "occurrence": "Réal.", "completeness": "Exh.", "accuracy": "Exact.", "valuation": "Éval.",
    "rights_obligations": "Droits", "cutoff": "Sép.", "classification": "Class.", "presentation": "Prés.",
}  # légende : X = au moins un objectif retenu sur l'assertion


def _t(text: str, style: str = "body") -> Block:
    return {"type": "text", "text": text, "style": style}


def _tbl(header: list[str], rows: list[list[str]], widths: list[float]) -> Block:
    return {"type": "table", "header": header, "rows": rows, "widths": widths}


def _m(v: str | Decimal | None) -> str:
    return "—" if v is None else fmt_decimal(Decimal(str(v)))


def state_label(status: str) -> str:
    return {"validated": "PLANIFICATION VALIDÉE", "in_review": "PLANIFICATION EN COURS DE REVUE"}.get(
        status, "BROUILLON — planification non validée"
    )


def sections(session: Session, e: AuditEngagement) -> list[tuple[str, list[Block]]]:
    h = cm.header(session, e)
    ov = sc.scope_overview(session, e)
    clabel = {c.key: c.label for c in sc.cycles(session, e)}
    cur = cm.current_version_id(session, e)
    out: list[tuple[str, list[Block]]] = []
    out.append(
        (
            "2. Identification de la mission",
            [
                _tbl(
                    ["Élément", "Valeur"],
                    [
                        ["Mission", e.title],
                        ["Référence", h.reference or "—"],
                        ["Période", f"{e.date_from} → {e.date_to}"],
                        ["Devise", e.currency],
                        ["Nature", ov["engagement_type_label"]],
                        ["Responsable", h.responsible or "—"],
                        ["Échéance des travaux", ov["deadline"] or "—"],
                        ["Statut", lib.MISSION_STATUSES.get(h.status, h.status)],
                        [
                            "Version de planification validée",
                            str(h.version_number) if h.version_number else "aucune",
                        ],
                    ],
                    [60, 110],
                )
            ],
        )
    )
    ent = ov["entity"]
    out.append(
        (
            "3. Présentation de l'entité auditée",
            [
                _tbl(
                    ["Information", "Valeur"],
                    [
                        [
                            f["label"],
                            f["value"]
                            or "Non renseigné" + (" (obligatoire)" if f["level"] == "required" else ""),
                        ]
                        for f in ent["fields"]
                    ],
                    [60, 110],
                )
            ],
        )
    )
    out.append(
        (
            "4. Nature et périmètre de la mission",
            [
                _t(f"Nature : {ov['engagement_type_label']}."),
                _t(h.general_objective or "Objectif général non renseigné."),
                *[_t(x, "small") for x in ov["limits"]],
            ],
        )
    )
    cyc_rows = [
        [
            c["label"],
            c["status_label"],
            (c["justification"] or "—"),
            c["decided_by"] or "—",
            c["exclusion_validated_by"] or "—",
        ]
        for c in ov["cycles"]
    ]
    out.append(
        (
            "5. Cycles inclus et exclus",
            [
                _tbl(
                    ["Cycle", "Statut", "Justification", "Décidé par", "Exclusion validée par"],
                    cyc_rows,
                    [44, 22, 56, 24, 24],
                )
                if cyc_rows
                else _t("Aucun cycle défini.")
            ],
        )
    )
    objs = ob.objectives(session, e)
    out.append(
        (
            "6. Objectifs généraux et spécifiques",
            [
                _t("Objectif général : " + (h.general_objective or "non renseigné")),
                _tbl(
                    ["Cycle", "Objectif", "Assertions", "Priorité", "Statut", "Source"],
                    [
                        [
                            clabel.get(o.cycle_key or "", "Général"),
                            o.title,
                            ", ".join(lib.ASSERTIONS.get(a, a) for a in o.assertions),
                            lib.PRIORITIES.get(o.priority, o.priority),
                            lib.OBJ_STATUS.get(o.status, o.status),
                            o.origin,
                        ]
                        for o in objs
                    ],
                    [22, 56, 40, 16, 18, 18],
                )
                if objs
                else _t("Aucun objectif défini."),
            ],
        )
    )
    mx = ob.matrix(session, e)
    out.append(
        (
            "7. Assertions concernées (matrice cycles–assertions)",
            [
                _tbl(
                    ["Cycle", *[ASSERT_ABBR.get(a["key"], a["label"]) for a in mx["assertions"]]],
                    [
                        [r["label"], *["X" if r["cells"][a["key"]] else "" for a in mx["assertions"]]]
                        for r in mx["rows"]
                    ],
                    [34, *[15] * len(mx["assertions"])],
                )
                if mx["rows"]
                else _t("Aucun cycle inclus."),
                _t("X : assertion retenue dans au moins un objectif du cycle.", "small"),
            ],
        )
    )
    stored = rk.stored_preliminary(session, e)
    pre: list[Block] = []
    if stored is None:
        pre.append(_t("Analyse financière préliminaire non réalisée."))
    else:
        pre += [
            _t(
                f"Analyse calculée par le moteur déterministe sur la version de données {stored['data_version_id']}"
                + (" — OBSOLÈTE (données modifiées depuis)." if stored["stale"] else "."),
                "small",
            )
        ]
        pre += [
            _tbl(
                ["Signal détecté (calculé par le moteur)", "Cycle", "Source"],
                [
                    [
                        s["title"],
                        s.get("cycle_label") or "global",
                        ", ".join(x.get("ref", "") for x in s["sources"][:2]),
                    ]
                    for s in stored["signals"]
                ],
                [96, 36, 38],
            )
            if stored["signals"]
            else _t("Aucun signal détecté.")
        ]
        pre += [
            _t(
                "Analyses non réalisées : "
                + "; ".join(f"{u['analysis']} ({u['reason']})" for u in stored["unavailable"]),
                "small",
            )
            if stored["unavailable"]
            else _t("")
        ]
        pre.append(_t(rk.SIGNAL_NOTE, "small"))
    out.append(("8. Analyse financière préliminaire", pre))
    mv = rk.materiality_view(session, e)
    plan = mv["plan"]
    mat: list[Block]
    if plan:
        mat = [
            _tbl(
                ["Élément", "Valeur", "Détail"],
                [
                    [
                        "Repère",
                        _m(plan["benchmark_value"]),
                        f"{mv['benchmark_labels'].get(plan['benchmark'])} — "
                        f"{plan.get('benchmark_source', '')}",
                    ],
                    ["Seuil de signification global", _m(plan["overall"]), f"{plan['pct']} % du repère"],
                    ["Seuil de travail", _m(plan["performance"]), f"{plan['performance_pct']} % du global"],
                    [
                        "Anomalies manifestement négligeables",
                        _m(plan["trivial"]),
                        f"{plan['trivial_pct']} % du global",
                    ],
                ],
                [56, 32, 82],
            ),
            _t(
                f"Décidé par {plan['decided_by']} le {str(plan.get('decided_at', ''))[:10]}. "
                f"Justification : {plan['justification']}",
                "small",
            ),
            _t(mv["practice_note"], "small"),
        ]
        mat += [
            _t(
                f"Seuil spécifique « {s['label']} » : {_m(s['amount'])} — {s['justification']} ({s['by']})",
                "small",
            )
            for s in mv["specific"]
        ]
    else:
        mat = [_t("Seuil de signification non défini.")]
    out.append(("9. Seuils de signification", mat))
    rows = [rk.out(session, r, cur) for r in rk.risks(session, e) if r.status != "rejected"]
    out.append(
        (
            "10. Registre des risques majeurs",
            [
                _tbl(
                    ["Cycle", "Risque", "RI", "RC", "Cible RND", "Significatif", "Statut"],
                    [
                        [
                            clabel.get(x["cycle_key"] or "", "Niveau états financiers"),
                            x["title"],
                            lib.LEVELS[x["inherent_level"]],
                            lib.LEVELS[x["control_level"]]
                            + (" (provisoire)" if x["control_provisional"] else ""),
                            lib.LEVELS[x["detection_level"]],
                            "oui" if x["significant"] else "non",
                            x["status"],
                        ]
                        for x in rows
                    ],
                    [22, 56, 16, 28, 18, 14, 16],
                )
                if rows
                else _t("Aucun risque enregistré."),
                _t(rk.RELATION_NOTE, "small"),
            ],
        )
    )
    open_risks = [r for r in rk.risks(session, e) if r.status in {"proposed", "provisional"}]
    out.append(
        (
            "10 bis. Risques non définitivement retenus",
            [
                _t(
                    "Propositions restant à examiner (« proposé ») et évaluations provisoires documentées (« provisoire ») : "
                    "ces éléments ne sont PAS des risques retenus ; ils figurent ici pour que rien ne soit ignoré silencieusement.",
                    "small",
                ),
                _tbl(
                    ["Cycle", "Risque", "Statut", "RI", "Justification"],
                    [
                        [clabel.get(r.cycle_key or "", "États financiers"), r.title,
                         "À examiner" if r.status == "proposed" else "Provisoire", lib.LEVELS.get(r.inherent_level, r.inherent_level),
                         r.rationale or "—"]
                        for r in open_risks
                    ],
                    [30, 56, 20, 16, 48],
                )
                if open_risks
                else _t("Aucune : toutes les propositions ont été retenues ou rejetées avec motif."),
            ],
        )
    )
    out.append(
        (
            "11. Réponses d'audit envisagées",
            [
                _tbl(
                    ["Risque", "Fait observé", "Hypothèse (non démontrée)", "Réponse envisagée"],
                    [
                        [
                            x["title"],
                            (x["fact"] or "—"),
                            (x["hypothesis"] or "—"),
                            (x["response"] or "—"),
                        ]
                        for x in rows
                    ],
                    [40, 50, 36, 44],
                )
                if rows
                else _t("Aucune réponse envisagée.")
            ],
        )
    )
    tasks = tk.tasks(session, e, False)
    out.append(
        (
            "12. Programme prévisionnel de travail",
            [
                _t(
                    "Travaux prévisionnels : aucun n'est réalisé. Heures marquées « hypothèse » = à confirmer.",
                    "small",
                ),
                _tbl(
                    ["Tâche", "Cycle", "Heures", "Base", "Responsable", "Réviseur"],
                    [
                        [
                            t.title,
                            ", ".join(clabel.get(k, k) for k in t.cycle_keys) or "transversal",
                            format(t.hours.normalize(), "f") if t.hours is not None else "—",
                            t.hours_basis,
                            _name(session, t.owner_id),
                            _name(session, t.reviewer_id),
                        ]
                        for t in tasks
                    ],
                    [62, 22, 14, 18, 30, 24],
                )
                if tasks
                else _t("Aucun travail planifié."),
            ],
        )
    )
    chk = tk.check(session, e)
    out.append(
        (
            "13. Calendrier",
            [
                _tbl(
                    ["Tâche", "Début", "Fin", "Après (dépendances)"],
                    [
                        [
                            t.title,
                            str(t.start_date or "—"),
                            str(t.end_date or "—"),
                            _deps(tasks, t),
                        ]
                        for t in tasks
                    ],
                    [72, 22, 22, 54],
                )
                if tasks
                else _t("Aucun calendrier."),
                _t(
                    "Faisabilité : "
                    + (
                        "aucun conflit bloquant." if chk["feasible"] else "des conflits bloquants subsistent."
                    ),
                    "small",
                ),
            ],
        )
    )
    team = [tm.member_out(session, m, e) for m in tm.members(session, e)]
    out.append(
        (
            "14. Équipe intervenante",
            [
                _tbl(
                    ["Nom", "Rôle", "Expérience", "Indépendance déclarée"],
                    [
                        [
                            m["name"],
                            m["role_label"],
                            m["experience"],
                            "oui (déclarative)" if m["independence_declared"] else "non déclarée",
                        ]
                        for m in team
                    ],
                    [50, 50, 26, 40],
                )
                if team
                else _t("Aucun intervenant."),
                _t(tm.INDEPENDENCE_NOTE, "small"),
            ],
        )
    )
    wl = tm.workload(session, e)
    out.append(
        (
            "15. Répartition des responsabilités",
            [
                _tbl(
                    ["Intervenant", "Cycles attribués", "Tâches", "Revues"],
                    [
                        [
                            p["name"],
                            ", ".join(p["cycles"]) or "—",
                            str(p["tasks_count"]),
                            str(len(p["review_tasks"])),
                        ]
                        for p in wl["people"]
                    ],
                    [50, 66, 24, 26],
                )
                if wl["people"]
                else _t("Aucune répartition.")
            ],
        )
    )
    out.append(
        (
            "16. Budget horaire",
            [
                _t(f"Budget horaire total : {chk['budget_hours']} h."),
                _tbl(
                    ["Intervenant", "Heures planifiées", "Heures disponibles", "Restant", "Surcharge"],
                    [
                        [
                            p["name"],
                            p["planned_hours"],
                            p["available_hours"] or "—",
                            p["remaining_hours"] or "—",
                            "oui" if p["overloaded"] else "non",
                        ]
                        for p in wl["people"]
                    ],
                    [50, 30, 32, 26, 28],
                )
                if wl["people"]
                else _t(""),
                _t(wl["note"], "small"),
            ],
        )
    )
    v = val.validate_planning(session, e)
    miss = lc.summary(session, e)
    out.append(
        (
            "17. Informations manquantes et limitations",
            [
                *[_t("• " + m) for m in miss["missing"]],
                *[_t("• " + m) for m in miss["limits"]],
                *(
                    [
                        _t(
                            f"• DEVISES : données hors {e.currency} exclues de toutes les analyses — montants par devise "
                            f"{fx_['amounts']} ; analyses non couvertes : {' ; '.join(fx_['affected'])}. "
                            + (f"Décision documentée par {fx_['decision']['by']} : {fx_['decision']['note']}" if fx_["decision"] else "Aucune décision documentée.")
                        )
                    ]
                    if (fx_ := sc.foreign_currency(session, e))["excluded"]
                    else []
                ),
                _t(lib.LIBRARY_NOTE, "small"),
            ],
        )
    )
    pend = [i for i in v["issues"] if i["code"] in {"decisions_pending", "proposal_obsolete"}]
    out.append(("18. Décisions en attente", [*[_t("• " + i["message"]) for i in pend]] or [_t("Aucune.")]))
    evs = [
        x
        for x in cm.events(session, e, 60)
        if x.action in {"validate", "open_revision", "submit_review", "request_corrections"}
    ]
    out.append(
        (
            "19. Historique de validation",
            [
                _tbl(
                    ["Date", "Action", "Auteur (déclaratif)", "Justification"],
                    [
                        [
                            x.created_at.strftime("%d/%m/%Y %H:%M"),
                            x.action,
                            x.author,
                            (x.justification or "—"),
                        ]
                        for x in evs
                    ],
                    [30, 32, 36, 72],
                )
                if evs
                else _t("Aucune validation enregistrée."),
                _t(cm.DECLARATIVE_NOTE, "small"),
            ],
        )
    )
    return out


def _deps(tasks: list[Any], t: Any) -> str:
    by = {x.id: x.title for x in tasks}
    names = [by[d] for d in t.depends_on if d in by]
    return ("; ".join(names[:2]) + (f" (+{len(names) - 2})" if len(names) > 2 else "")) if names else "—"


def _name(session: Session, auditor_id: str | None) -> str:
    if not auditor_id:
        return "—"
    from app.persistence.planning_models import PlanAuditor

    a = session.get(PlanAuditor, auditor_id)
    return a.name if a else "?"


def render(session: Session, org_id: str, e: AuditEngagement) -> bytes:
    org = get_org(session, org_id)
    h = cm.header(session, e)
    st = _styles()
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Planification — {e.title}"[:100],
        author="FinPilot AI",
    )
    state = state_label(h.status)
    last_ver = session.scalars(select(PlanVersion).where(PlanVersion.engagement_id == e.id).order_by(PlanVersion.number.desc())).first()
    if h.status == "validated" and last_ver is not None and (last_ver.snapshot or {}).get("preliminary"):
        state += " — PRÉLIMINAIRE (éléments ouverts, voir 10 bis)"
    cur = cm.current_version_id(session, e)
    from app.versioning import service as versions

    ver = versions.current_version(session, org_id)
    el: list[Any] = [
        Spacer(1, 40),
        Paragraph(_clean("Dossier de planification de mission"), st["title"]),
        Paragraph(_clean(e.title), st["h2"]),
        Paragraph(_clean(org.company_name or org.name), st["body"]),
        Paragraph(_clean(f"Exercice {e.date_from} → {e.date_to} · devise {e.currency}"), st["body"]),
        Spacer(1, 10),
        Paragraph(_clean(state), st["h2"]),
        Paragraph(
            _clean(
                f"Version du document : planification v{h.version_number or 0} (validée) · données comptables "
                f"V{ver.number if ver else '—'} (empreinte {str(cur)[:8] if cur else '—'}) · généré le "
                f"{datetime.now(UTC):%d/%m/%Y %H:%M} UTC"
            ),
            st["small"],
        ),
        Spacer(1, 6),
        Paragraph(_clean(DISCLAIMER), st["small"]),
        Spacer(1, 8),
        Paragraph(_clean("1. Conventions du document"), st["h2"]),
        Paragraph(
            _clean(
                "Brouillon = planification non soumise ; En cours de revue = soumise au responsable ; "
                "Validée = instantané figé et versionné."
            ),
            st["body"],
        ),
    ]
    for title, blocks in sections(session, e):
        el.append(Paragraph(_clean(title), st["h2"]))
        el += _render_blocks(blocks, st)
    el.append(Paragraph(_clean("20. Version du document"), st["h2"]))
    el.append(
        Paragraph(
            _clean(
                f"{state}. Ce PDF reflète les données de la version {cur or '—'} au moment de sa "
                "génération ; régénérez-le après toute modification."
            ),
            st["body"],
        )
    )

    def footer(c: Any, _doc: Any) -> None:
        c.saveState()
        c.setFont("Helvetica", 7)
        c.drawString(
            18 * mm, 10 * mm, f"FinPilot AI - planification - {state} - aide à l'audit, non certifié"
        )
        c.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {c.getPageNumber()}")
        c.restoreState()

    doc.build(el, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
