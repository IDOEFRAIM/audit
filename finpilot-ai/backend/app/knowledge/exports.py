"""Etape II : exports du dossier de prise de connaissance (PDF et Excel), sur les moteurs existants.

Chaque export porte l'etat et la version identifiables du dossier, signale les elements non valides, respecte le filtre de
cycle, cite la provenance (sources, preuves) et n'affirme aucune conclusion de controle interne ni conformite normative.
Textes neutralises contre l'injection de formules (Excel) ; nombres exportes comme nombres. Rien n'est « complete » :
une information absente est exportee comme « Non renseigne (inconnu) ».
"""

import io
from datetime import UTC, datetime
from typing import Any

import openpyxl
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy.orm import Session

from app.imports.service import get_org
from app.knowledge import contract as ct
from app.knowledge import diagram as dg
from app.knowledge import graph as gr
from app.knowledge import reference as ref
from app.knowledge import review as rv
from app.knowledge import risks as kr
from app.knowledge import service as ks
from app.persistence.knowledge_models import (
    KnActor,
    KnEvidence,
    KnInterview,
    KnItem,
    KnObservation,
    KnProcedure,
    KnProcess,
)
from app.persistence.models import AuditEngagement
from app.planning import library as lib
from app.planning import xlsx_export as xl
from app.planning.pdf import _t, _tbl
from app.reports.draft import _render_blocks
from app.reports.pdf import _clean, _styles

Block = dict[str, Any]
DISCLAIMER = (
    "Dossier de prise de connaissance produit par FinPilot AI, outil d'aide à l'audit. Il structure et consolide les "
    "informations recueillies (déclarées, observées, documentées) ; il ne conclut ni sur l'efficacité du contrôle "
    "interne (étape III) ni sur le niveau de risque, et n'affirme aucune conformité normative (ISA, SYSCOHADA). Les "
    "modèles de questions et de processus sont des choix de conception non validés par un professionnel ; les "
    "validations sont déclaratives (l'application n'authentifie pas les utilisateurs)."
)
LEVELS = lib.LEVELS
KIND_FR = {
    "direction": "Direction",
    "department": "Département",
    "service": "Service",
    "function": "Fonction",
    "person": "Personne",
}
ROLE_FR = {
    "manager": "Responsable",
    "executor": "Exécutant",
    "both": "Responsable et exécutant",
    "unknown": "Non précisé",
}
IV_FR = {"planned": "Prévu", "held": "Tenu", "reviewed": "Revu", "cancelled": "Annulé"}
ITEM_FR = {
    "open": "Ouvert",
    "in_progress": "En cours",
    "resolved": "Clos (décision documentée)",
    "dropped": "Abandonné (motivé)",
}
SHEET_FR = {"filled": "Renseigné", "unknown": "Inconnu", "not_applicable": "Non applicable"}
ORIGIN_FR = {"planned": "Prévu", "declared": "Déclaré", "observed": "Observé"}
OUTCOME_FR = {"match": "Concordance", "gap": "Écart", "unknown": "Inconnu"}
RECON_FR = {"same": "même risque", "related": "risque lié", "distinct": "risque distinct"}
RESERVE_FR = {
    "structural_warnings": "Avertissements de cartographie",
    "unconfirmed_template_activities": "Activités de modèle non confirmées",
    "open_to_deepen": "Points à approfondir ouverts",
    "open_contradictions": "Contradictions ouvertes",
    "open_doc_requests": "Demandes documentaires ouvertes",
    "open_todo": "Observations ou procédures à réaliser",
    "risk_signals_open": "Signaux de risque ouverts",
    "plan_revisions_open": "Révisions de planification ouvertes",
    "update_requests_open": "Actualisations demandées",
    "risk_proposals_to_examine": "Propositions de risque à examiner",
    "divergences": "Divergences ou concordances partielles",
    "documents_not_in_checklist": "Documents demandés hors checklist",
    "sheet_fields_missing": "Champs de la fiche inconnus",
    "themes_not_filled": "Thèmes du référentiel non renseignés",
}


def _yes(v: Any) -> str:
    return "—" if v in (None, "", [], {}) else (", ".join(map(str, v)) if isinstance(v, list) else str(v))


def _dt(v: Any) -> str:
    """Date lisible (jj/mm/aaaa [hh:mm]) ; une valeur absente reste « — »."""
    if not v:
        return "—"
    s = str(v)
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return s
    return d.strftime("%d/%m/%Y %H:%M") if "T" in s else d.strftime("%d/%m/%Y")


def _titles(session: Session, e: AuditEngagement) -> dict[tuple[str, str], str]:
    out: dict[tuple[str, str], str] = {}
    for kind, model in (
        ("interview", KnInterview),
        ("observation", KnObservation),
        ("procedure", KnProcedure),
        ("evidence", KnEvidence),
        ("process", KnProcess),
        ("item", KnItem),
    ):
        for r in ks.live(session, model, e):
            out[(kind, r.id)] = r.title
    return out


def _src(titles: dict[tuple[str, str], str], s: dict[str, Any]) -> str:
    lab = {
        "interview": "Entretien",
        "observation": "Observation",
        "procedure": "Procédure",
        "evidence": "Preuve",
        "process": "Processus",
        "item": "Point de suivi",
    }.get(str(s.get("kind")), str(s.get("kind")))
    return f"{lab} : {titles.get((str(s.get('kind')), str(s.get('id'))), 'élément supprimé ou introuvable')}"


def _data(session: Session, e: AuditEngagement, cycle: str | None) -> dict[str, Any]:
    """Données du dossier (filtrées par cycle si demandé), partagées par le PDF et l'Excel."""
    ok = (lambda c: True) if not cycle else (lambda c: c == cycle)  # noqa: E731
    cont = ct.step3_contract(session, e)
    doss = gr.dossier(session, e)
    titles = _titles(session, e)
    actors = ks.actors(session, e)["actors"]
    names = {a["id"]: a["name"] for a in actors}
    pcs = [p for p in cont["processes"] if ok(p["cycle_key"])]
    pids = {p["id"] for p in pcs}
    procs = [p for p in ks.procedures(session, e) if ok(p.get("cycle_key"))]
    items = [i for i in ks.items(session, e) if ok(i.get("cycle_key"))]
    reg = kr.register(session, e)
    risks = [r for r in reg["risks"] if (not cycle or r["cycle_key"] == cycle)]
    rtitle = {r["id"]: r["title"] for r in reg["risks"]}
    risk_detail = []
    for r in risks:
        ln = r["link"] or {}
        risk_detail.append(
            {
                "risk": r["title"],
                "sources": [_src(titles, s) for s in ln.get("sources", [])],
                "controls": [
                    f"{ORIGIN_FR.get(c.get('origin', ''), c.get('origin'))} : {c.get('text')}"
                    for c in ln.get("controls", [])
                ],
                "reconciliations": [
                    f"{RECON_FR.get(x.get('decision', ''), x.get('decision'))} avec « {rtitle.get(x.get('other_risk_id'), '?')} » — {x.get('justification')} ({x.get('by')}, {_dt(x.get('at'))})"
                    for x in ln.get("reconciliations", [])
                ],
                "follow_up": ln.get("follow_up", []),
            }
        )
    node_sources = []
    for p in pcs:
        for n in p["nodes"]:
            refs = [_src(titles, {"kind": "evidence", "id": x}) for x in n.get("evidence_ids") or []]
            refs += [_src(titles, s) for s in n.get("source_refs") or []]
            refs += [_src(titles, {"kind": "procedure", "id": x}) for x in n.get("procedure_ids") or []]
            node_sources.append(
                {"process": p["title"], "activity": n["label"], "status": n["status"], "sources": refs}
            )
    return {
        "state": rv.state(session, e),
        "dossier": doss,
        "sheet": ks.sheet(session, e),
        "actors": actors,
        "names": names,
        "titles": titles,
        "interviews": [
            i for i in ks.interviews(session, e) if not cycle or cycle in (i.get("cycle_keys") or [])
        ],
        "observations": [o for o in ks.observations(session, e) if ok(o.get("cycle_key"))],
        "procedures": procs,
        "rules": [
            {
                "procedure": p["title"],
                "kind": ks.RULE_KINDS_FR.get(r.get("kind", ""), r.get("kind")),
                "text": r.get("text"),
                "value": r.get("value"),
                "source": r.get("source"),
            }
            for p in procs
            for r in p.get("rules") or []
        ],
        "matrix_lines": [{"procedure": p["title"], **m} for p in procs for m in p.get("matrix") or []],
        "processes": pcs,
        "node_sources": node_sources,
        "controls": [c for c in cont["controls_identified"] if not cycle or c.get("process_id") in pids],
        "matrix": [m for m in cont["responsibility_matrix"] if m["process_id"] in pids],
        "divergences": doss["divergences"],
        "risks": risks,
        "risk_detail": risk_detail,
        "items": items,
        "contradictions": [
            {
                "title": i["title"],
                "status": i["status"],
                "statements": [
                    f"{_src(titles, s)} — « {s.get('statement') or 'déclaration non recopiée'} »"
                    for s in i.get("sources", [])
                ],
                "resolution": i.get("resolution"),
            }
            for i in items
            if i["kind"] == "contradiction"
        ],
        "evidence": ks.evidences(session, e),
        "reserves": rv.reserves(session, e),
        "cycle": cycle,
    }


def _numbered(parts: list[tuple[str, list[Block]]], start: int = 2) -> list[tuple[str, list[Block]]]:
    return [(f"{start + i}. {t}", b) for i, (t, b) in enumerate(parts)]


def sections(session: Session, e: AuditEngagement, cycle: str | None = None) -> list[tuple[str, list[Block]]]:
    d = _data(session, e, cycle)
    parts: list[tuple[str, list[Block]]] = []
    labels = {c["key"]: c["label"] for c in lib.CYCLES}
    names: dict[str, str] = d["names"]
    parts.append(
        (
            "Connaissance générale de l'entité",
            [
                _tbl(
                    ["Information", "Valeur", "Origine"],
                    [
                        [
                            f["label"],
                            f["value"] or "Non renseigné (inconnu)",
                            {"planning": "Planification", "step2": "Prise de connaissance"}.get(
                                f["origin"] or "", "—"
                            ),
                        ]
                        for f in d["sheet"]["fields"]
                    ],
                    [55, 85, 30],
                )
            ],
        )
    )
    parts.append(
        (
            "Organisation et responsabilités",
            [
                _tbl(
                    ["Acteur", "Nature", "Rôle", "Responsabilités déclarées", "Délégations déclarées"],
                    [
                        [
                            a["name"],
                            KIND_FR.get(a["kind"], a["kind"]),
                            ROLE_FR.get(a["role"], a["role"]),
                            _yes(a.get("responsibilities")),
                            _yes(
                                [f"{x.get('to', '?')} : {x.get('scope')}" for x in a.get("delegations") or []]
                            ),
                        ]
                        for a in d["actors"]
                    ],
                    [42, 22, 22, 42, 42],
                )
                if d["actors"]
                else _t("Aucun acteur enregistré."),
                _t(
                    "Les délégations sont celles déclarées par l'entité : elles ne sont ni vérifiées ni assorties d'un plafond supposé.",
                    "small",
                ),
            ],
        )
    )
    parts.append(
        (
            "Entretiens réalisés",
            [
                _tbl(
                    ["Entretien", "Interlocuteur", "Date", "Statut", "Réponses", "Documents demandés"],
                    [
                        [
                            i["title"],
                            names.get(i.get("interviewee_id") or "", "—"),
                            _dt(i.get("actual_date") or i.get("planned_date")),
                            IV_FR.get(i["status"], i["status"]),
                            f"{sum(1 for q in i.get('questions', []) if q.get('answer'))}/{len(i.get('questions', []))}",
                            _yes(i.get("documents_requested")),
                        ]
                        for i in d["interviews"]
                    ],
                    [50, 26, 20, 14, 14, 46],
                )
                if d["interviews"]
                else _t("Aucun entretien enregistré."),
                _t(
                    "Les réponses sont déclaratives : une déclaration n'établit pas l'efficacité d'un contrôle.",
                    "small",
                ),
            ],
        )
    )
    parts.append(
        (
            "Observations documentées",
            [
                _tbl(
                    ["Observation", "Cycle", "Comparaison", "Observé", "Limites"],
                    [
                        [
                            o["title"],
                            labels.get(o.get("cycle_key") or "", "—"),
                            ks.COMPARISONS.get(o["comparison"], o["comparison"]),
                            _yes(o.get("observed_practice")),
                            _yes(o.get("limits")),
                        ]
                        for o in d["observations"]
                    ],
                    [38, 26, 24, 46, 36],
                )
                if d["observations"]
                else _t("Aucune observation enregistrée."),
                _t("Une observation ponctuelle ne se généralise pas à l'ensemble des transactions.", "small"),
            ],
        )
    )
    proc_blocks: list[Block] = [
        _tbl(
            ["Procédure", "Cycle", "Statut", "Version", "Manuel", "Étapes", "Versions archivées"],
            [
                [
                    p["title"],
                    labels.get(p.get("cycle_key") or "", "—"),
                    p["status_label"],
                    _yes(p.get("version")),
                    _yes(p.get("manual_ref")),
                    str(len(p.get("steps") or [])),
                    str(len(p.get("history") or [])),
                ]
                for p in d["procedures"]
            ],
            [46, 28, 28, 14, 22, 12, 20],
        )
        if d["procedures"]
        else _t("Aucune procédure enregistrée."),
        _t("L'absence de manuel n'implique pas l'absence de contrôle.", "small"),
    ]
    if d["rules"]:
        proc_blocks += [
            _t("Règles de l'entité (avec leur source ; aucun seuil ni fréquence n'est supposé)", "h3"),
            _tbl(
                ["Procédure", "Type", "Règle", "Valeur", "Source"],
                [[r["procedure"], r["kind"], r["text"], _yes(r["value"]), r["source"]] for r in d["rules"]],
                [38, 26, 50, 20, 36],
            ),
        ]
    if d["matrix_lines"]:
        proc_blocks += [
            _t("Comparaison procédure / pratique (écarts préliminaires, non conclusifs)", "h3"),
            _tbl(
                ["Procédure", "Critère", "Déclaré", "Observé", "Issue", "Vérification future"],
                [
                    [
                        m["procedure"],
                        m.get("criterion"),
                        _yes(m.get("declared")),
                        _yes(m.get("observed")),
                        OUTCOME_FR.get(m.get("outcome", ""), m.get("outcome")),
                        _yes(m.get("future_check")),
                    ]
                    for m in d["matrix_lines"]
                ],
                [32, 36, 30, 30, 16, 26],
            ),
        ]
    parts.append(("Procédures", proc_blocks))
    blocks: list[Block] = []
    for p in d["processes"]:
        by_id = {n["id"]: n for n in p["nodes"]}
        lane = {ln["id"]: ln["label"] for ln in p["lanes"]}
        srcs = {x["activity"]: x["sources"] for x in d["node_sources"] if x["process"] == p["title"]}
        blocks.append(
            _t(
                f"{p['title']} — version {p['version']} — "
                + ("VALIDÉE par l'auditeur" if p["status"] == "validated" else "NON VALIDÉE (brouillon)")
                + f" — {p['structural_errors']} erreur(s) structurelle(s)",
                "h3",
            )
        )
        for i, drw in enumerate(dg.drawings(p), 1):
            blocks.append({"type": "drawing", "drawing": drw})
            blocks.append(
                _t(
                    f"Diagramme (segment {i}) — gris : activité de modèle non confirmée ; bleu : déclaré ; vert : observé ; jaune : validé.",
                    "small",
                )
            )
        blocks.append(
            _tbl(
                [
                    "#",
                    "Activité",
                    "Couloir",
                    "Responsabilité",
                    "Statut",
                    "Contrôle identifié",
                    "Successeur (condition)",
                    "Sources",
                ],
                [
                    [
                        str(i),
                        n["label"],
                        lane.get(n.get("lane_id") or "", "—"),
                        ref.RESPONSIBILITY_CATEGORIES.get(n.get("category") or "", "—"),
                        gr.NODE_STATUSES.get(n["status"], n["status"]),
                        _yes(n.get("controls")),
                        _yes(
                            [
                                by_id[x["target"]]["label"] + (f" [{x['label']}]" if x.get("label") else "")
                                for x in p["edges"]
                                if x["source"] == n["id"] and x["target"] in by_id
                            ]
                        ),
                        _yes(srcs.get(n["label"])),
                    ]
                    for i, n in enumerate(p["nodes"], 1)
                ],
                [10, 30, 18, 26, 18, 26, 26, 20],
            )
        )
    parts.append(
        (
            "Cartographies des processus (vue tabulaire du modèle unique)",
            blocks or [_t("Aucune cartographie enregistrée.")],
        )
    )
    parts.append(
        (
            "Contradictions entre déclarations (conservées, non arbitrées)",
            [
                _tbl(
                    ["Objet", "Statut", "Déclarations conservées", "Décision documentée"],
                    [
                        [
                            c["title"],
                            ITEM_FR.get(c["status"], c["status"]),
                            "\n".join(c["statements"]),
                            _yes(c["resolution"]),
                        ]
                        for c in d["contradictions"]
                    ],
                    [34, 22, 80, 40],
                )
            ]
            if d["contradictions"]
            else [_t("Aucune contradiction enregistrée.")],
        )
    )
    parts.append(
        (
            "Divergences et limites des investigations",
            [
                _tbl(
                    ["Observation", "Déclaré", "Observé", "Point pour l'étape III"],
                    [
                        [
                            _yes(x.get("title")),
                            _yes(x.get("declared")),
                            _yes(x.get("observed")),
                            _yes(x.get("note")),
                        ]
                        for x in d["divergences"]
                    ],
                    [40, 50, 50, 35],
                )
                if d["divergences"]
                else _t("Aucune divergence enregistrée."),
                _t(
                    "Informations de la fiche restant inconnues : " + ", ".join(d["dossier"]["gaps"]) + "."
                    if d["dossier"]["gaps"]
                    else "Aucune lacune détectée par les règles.",
                    "small",
                ),
            ],
        )
    )
    risk_blocks: list[Block] = []
    if d["risks"]:
        risk_blocks.append(
            _tbl(
                ["Risque", "Cycle", "Niveau", "Étape", "Sources"],
                [
                    [
                        r["title"],
                        labels.get(r["cycle_key"] or "", "—"),
                        LEVELS.get(r["inherent_level"], r["inherent_level"]),
                        r["stage_label"],
                        str(len((r["link"] or {}).get("sources", []))),
                    ]
                    for r in d["risks"]
                ],
                [70, 30, 25, 30, 15],
            )
        )
        risk_blocks.append(
            _tbl(
                ["Risque", "Provenance (sources)", "Contrôles identifiés (non évalués)", "Rapprochements"],
                [
                    [x["risk"], _yes(x["sources"]), _yes(x["controls"]), _yes(x["reconciliations"])]
                    for x in d["risk_detail"]
                ],
                [38, 46, 40, 46],
            )
        )
    else:
        risk_blocks.append(_t("Aucun risque enregistré."))
    risk_blocks.append(
        _t(
            "« Non évalué » signifie que l'auditeur n'a pas apprécié le risque ; aucune appréciation ni risque résiduel n'est inventé.",
            "small",
        )
    )
    parts.append(("Risques identifiés (registre unique)", risk_blocks))
    open_items = [i for i in d["items"] if i["status"] in {"open", "in_progress"}]
    parts.append(
        (
            "Informations et points restant à traiter",
            [
                _tbl(
                    ["Type", "Point", "Statut"],
                    [
                        [
                            ks.ITEM_KINDS.get(i["kind"], i["kind"]),
                            i["title"],
                            ITEM_FR.get(i["status"], i["status"]),
                        ]
                        for i in open_items
                    ],
                    [55, 100, 20],
                )
            ]
            if open_items
            else [_t("Aucun point ouvert.")],
        )
    )
    parts.append(
        (
            "Preuves et références",
            [
                _tbl(
                    ["Preuve", "Type", "Statut", "Source", "Références", "Limites"],
                    [
                        [
                            x["title"],
                            ref.SOURCE_TYPES.get(x["source_type"], x["source_type"]),
                            ref.EVIDENCE_STATUSES.get(x["status"], x["status"]),
                            _yes(x.get("source_person")),
                            _yes(x.get("page_ref")),
                            _yes(x.get("limits")),
                        ]
                        for x in d["evidence"]
                    ],
                    [44, 26, 20, 24, 20, 40],
                )
                if d["evidence"]
                else _t("Aucune preuve enregistrée.")
            ],
        )
    )
    res = d["reserves"]
    parts.append(
        (
            "Réserves, limites et investigations non réalisées",
            [
                _tbl(
                    ["Élément", "Nombre"],
                    [[RESERVE_FR.get(k, k), str(v)] for k, v in res["counts"].items() if v],
                    [120, 30],
                )
                if any(res["counts"].values())
                else _t("Aucune réserve détectée par les règles."),
                _t(
                    "Ces éléments ne sont pas des conclusions : ils restent à traiter ou à accepter par une décision documentée de l'auditeur (section suivante).",
                    "small",
                ),
            ],
        )
    )
    st = d["state"]
    parts.append(
        (
            "Revue et validation",
            [
                _tbl(
                    ["Élément", "Valeur"],
                    [
                        ["État", st["label"]],
                        ["Version validée", str(st["version"]) if st["version"] else "aucune"],
                        ["Préparé par", _yes(st["prepared_by"])],
                        ["Validé par", _yes(st["validated_by"])],
                        ["Date de validation", _dt(st["validated_at"])],
                        ["Décision sur les réserves", _yes(st["decision"])],
                        [
                            "Modifié depuis la validation",
                            "OUI : " + ", ".join(st["changed_modules"]) if st["needs_review"] else "non",
                        ],
                        ["Empreinte du contenu", st["fingerprint"]],
                    ],
                    [55, 115],
                )
            ],
        )
    )
    return _numbered(parts)


def render_pdf(session: Session, org_id: str, e: AuditEngagement, cycle: str | None = None) -> bytes:
    org = get_org(session, org_id)
    st = rv.state(session, e)
    sty = _styles()
    buf = io.BytesIO()
    foot = f"{st['label']} · empreinte {st['fingerprint']}" + (f" · cycle {cycle}" if cycle else "")

    def footer(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.drawString(18 * mm, 10 * mm, _clean(foot)[:150])
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Prise de connaissance — {e.title}"[:100],
        author="FinPilot AI",
    )
    el: list[Any] = [
        Spacer(1, 40),
        Paragraph(_clean("Dossier de prise de connaissance de l'entité et des risques"), sty["title"]),
        Paragraph(_clean(e.title), sty["h2"]),
        Paragraph(_clean(org.company_name or org.name), sty["body"]),
        Paragraph(_clean(f"Exercice {e.date_from} → {e.date_to} · devise {e.currency}"), sty["body"]),
        Spacer(1, 10),
        Paragraph(_clean(st["label"]), sty["h2"]),
        Paragraph(
            _clean(
                f"Version du dossier : v{st['version']} (empreinte {st['fingerprint']})"
                + (f" · filtre cycle : {cycle}" if cycle else "")
                + f" · généré le {datetime.now(UTC):%d/%m/%Y %H:%M} UTC"
            ),
            sty["small"],
        ),
        Spacer(1, 6),
        Paragraph(_clean(DISCLAIMER), sty["small"]),
        Spacer(1, 8),
        Paragraph(_clean("1. Conventions du document"), sty["h2"]),
        Paragraph(
            _clean(
                "Déclaré = dit par un interlocuteur ; observé = constaté par l'auditeur ; documenté = appuyé par une pièce ; "
                "corroboré = confirmé par plusieurs sources. Un élément « non validé » reste à revoir. Une information "
                "absente n'est jamais une réponse négative."
            ),
            sty["body"],
        ),
    ]
    if st["status"] != "validated" or st["needs_review"]:
        el.append(
            Paragraph(_clean("ATTENTION : dossier non validé ou modifié depuis sa validation."), sty["h2"])
        )
    for title, blocks in sections(session, e, cycle):
        el.append(Paragraph(_clean(title), sty["h2"]))
        pending: list[Block] = []
        for blk in blocks:  # les diagrammes sont des flowables reportlab directs
            if blk.get("type") == "drawing":
                el += _render_blocks(pending, sty)
                pending = []
                el.append(blk["drawing"])
            else:
                pending.append(blk)
        el += _render_blocks(pending, sty)
    doc.build(el, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def build_xlsx(session: Session, e: AuditEngagement, cycle: str | None = None) -> bytes:
    d = _data(session, e, cycle)
    labels = {c["key"]: c["label"] for c in lib.CYCLES}
    names: dict[str, str] = d["names"]
    wb = openpyxl.Workbook()
    default = wb.active
    if default is not None:
        wb.remove(default)
    st = d["state"]
    s = xl.Sheet(wb, "Sources et versions", ["Élément", "Valeur"], [34, 80])
    for k, v in [
        ("Mission", e.title),
        ("Exercice", f"{e.date_from} → {e.date_to}"),
        ("État du dossier", st["label"]),
        ("Version validée", st["version"]),
        ("Empreinte du contenu", st["fingerprint"]),
        ("Préparé par", st["prepared_by"]),
        ("Validé par", st["validated_by"]),
        ("Date de validation", _dt(st["validated_at"])),
        ("Décision sur les réserves", st["decision"]),
        ("Modifié depuis la validation", ", ".join(st["changed_modules"]) if st["needs_review"] else "non"),
        ("Filtre de cycle", cycle or "aucun"),
        ("Généré le (UTC)", f"{datetime.now(UTC):%Y-%m-%d %H:%M}"),
        ("Avertissement", DISCLAIMER),
    ]:
        s.add([k, v])
    s = xl.Sheet(wb, "Réserves", ["Élément", "Nombre"], [50, 12])
    for k, v in d["reserves"]["counts"].items():
        s.add([RESERVE_FR.get(k, k), v])
    s = xl.Sheet(wb, "Fiche entité", ["Information", "Valeur", "Statut", "Origine"], [38, 70, 16, 22])
    for f in d["sheet"]["fields"]:
        s.add(
            [
                f["label"],
                f["value"] or "Non renseigné (inconnu)",
                SHEET_FR.get(f["status"], f["status"]),
                f["origin"],
            ]
        )
    s = xl.Sheet(
        wb,
        "Organisation",
        ["Acteur", "Nature", "Rôle", "Responsabilités", "Délégations déclarées", "Cycles"],
        [34, 14, 22, 44, 44, 30],
    )
    for a in d["actors"]:
        s.add(
            [
                a["name"],
                KIND_FR.get(a["kind"], a["kind"]),
                ROLE_FR.get(a["role"], a["role"]),
                a.get("responsibilities"),
                [f"{x.get('to', '?')} : {x.get('scope')}" for x in a.get("delegations") or []],
                [labels.get(c, c) for c in a.get("cycle_keys") or []],
            ]
        )
    s = xl.Sheet(
        wb,
        "Entretiens",
        [
            "Entretien",
            "Interlocuteur",
            "Date",
            "Statut",
            "Cycles",
            "Questions",
            "Répondues",
            "Documents demandés",
        ],
        [44, 26, 14, 12, 26, 12, 12, 44],
    )
    for i in d["interviews"]:
        qs = i.get("questions") or []
        s.add(
            [
                i["title"],
                names.get(i.get("interviewee_id") or "", ""),
                _dt(i.get("actual_date") or i.get("planned_date")),
                IV_FR.get(i["status"], i["status"]),
                [labels.get(c, c) for c in i.get("cycle_keys") or []],
                len(qs),
                sum(1 for q in qs if q.get("answer")),
                i.get("documents_requested"),
            ]
        )
    s = xl.Sheet(
        wb,
        "Observations",
        ["Observation", "Cycle", "Attendu", "Déclaré", "Observé", "Comparaison", "Limites"],
        [40, 22, 36, 36, 40, 20, 30],
    )
    for o in d["observations"]:
        s.add(
            [
                o["title"],
                labels.get(o.get("cycle_key") or "", ""),
                o.get("expected_practice"),
                o.get("declared_practice"),
                o.get("observed_practice"),
                ks.COMPARISONS.get(o["comparison"]),
                o.get("limits"),
            ]
        )
    s = xl.Sheet(
        wb,
        "Procédures",
        ["Procédure", "Cycle", "Statut", "Version", "Manuel", "Étapes", "Règles", "Versions archivées"],
        [44, 22, 22, 10, 22, 10, 10, 16],
    )
    for p in d["procedures"]:
        s.add(
            [
                p["title"],
                labels.get(p.get("cycle_key") or "", ""),
                p["status_label"],
                p.get("version"),
                p.get("manual_ref"),
                len(p.get("steps") or []),
                len(p.get("rules") or []),
                len(p.get("history") or []),
            ]
        )
    s = xl.Sheet(
        wb, "Règles de l'entité", ["Procédure", "Type", "Règle", "Valeur", "Source"], [40, 26, 56, 20, 36]
    )
    for r in d["rules"]:
        s.add([r["procedure"], r["kind"], r["text"], r["value"], r["source"]])
    s = xl.Sheet(
        wb,
        "Procédure-pratique",
        [
            "Procédure",
            "Critère",
            "Déclaré",
            "Observé",
            "Issue",
            "Explication",
            "Conséquence potentielle",
            "Vérification future",
            "Source",
        ],
        [34, 40, 30, 30, 14, 36, 30, 34, 24],
    )
    for m in d["matrix_lines"]:
        s.add(
            [
                m["procedure"],
                m.get("criterion"),
                m.get("declared"),
                m.get("observed"),
                OUTCOME_FR.get(m.get("outcome", ""), m.get("outcome")),
                m.get("explanation"),
                m.get("consequence"),
                m.get("future_check"),
                m.get("source"),
            ]
        )
    s = xl.Sheet(
        wb,
        "Activités et responsabilités",
        [
            "Processus",
            "Version",
            "Validation",
            "Activité",
            "Acteur",
            "Responsabilité",
            "Statut de l'activité",
        ],
        [34, 9, 16, 40, 26, 22, 18],
    )
    pinfo = {p["id"]: p for p in d["processes"]}
    for m in d["matrix"]:
        p = pinfo[m["process_id"]]
        s.add(
            [
                p["title"],
                p["version"],
                "validée" if p["status"] == "validated" else "non validée",
                m["activity"],
                m["actor"],
                ref.RESPONSIBILITY_CATEGORIES.get(m["category"]),
                gr.NODE_STATUSES.get(m["node_status"]),
            ]
        )
    s = xl.Sheet(
        wb,
        "Provenance des activités",
        ["Processus", "Activité", "Statut", "Sources et preuves"],
        [34, 40, 18, 90],
    )
    for x in d["node_sources"]:
        s.add(
            [
                x["process"],
                x["activity"],
                gr.NODE_STATUSES.get(x["status"], x["status"]),
                x["sources"] or "Aucune source documentée",
            ]
        )
    s = xl.Sheet(
        wb,
        "Contrôles identifiés",
        [
            "Origine",
            "Contrôle",
            "Activité",
            "Responsable déclaré",
            "Fréquence déclarée",
            "Preuve attendue",
            "Évalué",
        ],
        [14, 50, 34, 26, 20, 30, 16],
    )
    for c in d["controls"]:
        s.add(
            [
                ORIGIN_FR.get(c["origin"], c["origin"]),
                c["text"],
                c.get("activity"),
                c.get("declared_owner"),
                c.get("declared_frequency"),
                c.get("expected_evidence"),
                "non (étape III)",
            ]
        )
    s = xl.Sheet(
        wb,
        "Contradictions",
        ["Objet", "Statut", "Déclarations conservées", "Décision documentée"],
        [40, 24, 90, 60],
    )
    for c in d["contradictions"]:
        s.add([c["title"], ITEM_FR.get(c["status"], c["status"]), c["statements"], c["resolution"]])
    s = xl.Sheet(
        wb, "Divergences", ["Observation", "Déclaré", "Observé", "Point pour l'étape III"], [40, 50, 50, 40]
    )
    for x in d["divergences"]:
        s.add([x.get("title"), x.get("declared"), x.get("observed"), x.get("note")])
    s = xl.Sheet(
        wb,
        "Risques",
        [
            "Risque",
            "Cycle",
            "Étape",
            "Niveau inhérent",
            "Justification",
            "Provenance",
            "Contrôles identifiés",
            "Rapprochements",
        ],
        [50, 22, 22, 16, 50, 60, 50, 60],
    )
    detail = {x["risk"]: x for x in d["risk_detail"]}
    for r in d["risks"]:
        x = detail.get(r["title"], {})
        s.add(
            [
                r["title"],
                labels.get(r["cycle_key"] or "", ""),
                r["stage_label"],
                LEVELS.get(r["inherent_level"]),
                r.get("rationale"),
                x.get("sources"),
                x.get("controls"),
                x.get("reconciliations"),
            ]
        )
    s = xl.Sheet(
        wb,
        "Points de suivi",
        ["Type", "Point", "Statut", "Cycle", "Décision / résolution"],
        [34, 60, 24, 22, 60],
    )
    for i in d["items"]:
        s.add(
            [
                ks.ITEM_KINDS.get(i["kind"]),
                i["title"],
                ITEM_FR.get(i["status"], i["status"]),
                labels.get(i.get("cycle_key") or "", ""),
                i.get("resolution"),
            ]
        )
    s = xl.Sheet(
        wb,
        "Preuves",
        ["Preuve", "Type", "Statut", "Source", "Référence", "Limites", "Liens"],
        [50, 24, 16, 24, 24, 40, 10],
    )
    for x in d["evidence"]:
        s.add(
            [
                x["title"],
                ref.SOURCE_TYPES.get(x["source_type"]),
                ref.EVIDENCE_STATUSES.get(x["status"]),
                x.get("source_person"),
                x.get("page_ref"),
                x.get("limits"),
                len(x.get("links") or []),
            ]
        )
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def render_interview_minutes(session: Session, org_id: str, e: AuditEngagement, rid: str) -> bytes:
    """Compte rendu individuel d'un entretien : préparation, questions et déclarations, documents demandés, suites données.
    Les réponses sont des déclarations de l'interlocuteur (non vérifiées)."""
    org = get_org(session, org_id)
    iv = ks.get(session, KnInterview, rid, e, "Entretien")
    titles = _titles(session, e)
    names = {a.id: a.name for a in ks.live(session, KnActor, e)}
    sty = _styles()
    qs = iv.questions or []
    items = [i for i in ks.items(session, e) if any(s.get("id") == rid for s in i.get("sources") or [])]
    blocks: list[Block] = [
        _tbl(
            ["Élément", "Valeur"],
            [
                ["Interlocuteur", names.get(iv.interviewee_id or "", "—")],
                ["Fonction / service", _yes([x for x in (iv.function, iv.service) if x])],
                ["Participants", _yes(iv.participants)],
                ["Date prévue / réelle", f"{_dt(iv.planned_date)} / {_dt(iv.actual_date)}"],
                ["Statut", IV_FR.get(iv.status, iv.status)],
                ["Cycles", _yes([c["label"] for c in lib.CYCLES if c["key"] in (iv.cycle_keys or [])])],
                ["Objectif", _yes(iv.objective)],
                ["Documents demandés", _yes(iv.documents_requested)],
            ],
            [45, 125],
        ),
        _tbl(
            ["Question", "Thèmes", "Déclaration", "Répondant", "Contrôles déclarés", "Preuves"],
            [
                [
                    q.get("text"),
                    _yes(q.get("theme_keys")),
                    _yes(q.get("answer"))
                    if q.get("answer")
                    else "Non renseigné (aucune réponse ≠ réponse négative)",
                    _yes(q.get("answered_by")),
                    _yes((q.get("structured") or {}).get("controls_declared")),
                    _yes([titles.get(("evidence", x), "?") for x in q.get("evidence_ids") or []]),
                ]
                for q in qs
            ],
            [44, 14, 46, 18, 28, 20],
        ),
    ]
    follow = [
        [ks.ITEM_KINDS.get(i["kind"], i["kind"]), i["title"], ITEM_FR.get(i["status"], i["status"])]
        for i in items
    ]
    blocks.append(_t("Suites données à cet entretien", "h3"))
    blocks.append(
        _tbl(["Type", "Point", "Statut"], follow, [50, 100, 20])
        if follow
        else _t("Aucune suite enregistrée.")
    )
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Compte rendu — {iv.title}"[:100],
        author="FinPilot AI",
    )
    el: list[Any] = [
        Paragraph(_clean("Compte rendu d'entretien"), sty["title"]),
        Paragraph(_clean(iv.title), sty["h2"]),
        Paragraph(_clean(f"{org.company_name or org.name} · {e.title}"), sty["body"]),
        Paragraph(_clean(DISCLAIMER), sty["small"]),
        Spacer(1, 8),
    ]
    el += _render_blocks(blocks, sty)
    doc.build(el)
    return buf.getvalue()
