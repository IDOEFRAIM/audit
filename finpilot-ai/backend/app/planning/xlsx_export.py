"""Export Excel du dossier de planification (openpyxl, déjà utilisé par l'export des pièces demandées).

- Montants et heures sont exportés comme NOMBRES (format d'affichage séparé), jamais comme texte.
- Tout texte issu des données ou saisi par un utilisateur est écrit comme TEXTE (type de cellule « chaîne ») et préfixé
  d'une apostrophe s'il commence par = + - @ (injection de formules neutralisée).
- La feuille « Sources et versions » identifie la mission, la version de planification, la version des données et les
  réglages ; c'est un instantané de l'état courant (une planification validée porte sa version)."""

import io
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanAuditor
from app.planning import common as cm
from app.planning import coverage as cv
from app.planning import library as lib
from app.planning import lifecycle as lc
from app.planning import objectives as ob
from app.planning import risks as rk
from app.planning import scope as sc
from app.planning import tasks as tk
from app.planning import team as tm
from app.planning import validation as val

DANGEROUS = ("=", "+", "-", "@", "\t", "\r")
HEAD_FILL = PatternFill("solid", fgColor="E2E8F0")
MONEY = "#,##0.00"
HOURS = "0.00"


def safe_text(v: str) -> str:
    """Neutralise l'injection de formules : un texte commençant par = + - @ est préfixé d'une apostrophe."""
    return "'" + v if v[:1] in DANGEROUS else v


def _cell(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, bool):
        return "oui" if v else "non"
    if isinstance(v, int | float):
        return v
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, date | datetime):
        return v.isoformat()
    if isinstance(v, list | tuple | set):
        return safe_text(", ".join(str(x) for x in v))
    return safe_text(str(v))


class Sheet:
    def __init__(self, wb: openpyxl.Workbook, title: str, header: list[str], widths: list[int]) -> None:
        self.ws = wb.create_sheet(title[:31])
        self.ws.append(header)
        for c in self.ws[1]:
            c.font = Font(bold=True)
            c.fill = HEAD_FILL
        self.ws.freeze_panes = "A2"
        for i, w in enumerate(widths, 1):
            self.ws.column_dimensions[get_column_letter(i)].width = w

    def add(self, row: list[Any], fmt: dict[int, str] | None = None) -> None:
        self.ws.append([_cell(v) for v in row])
        r = self.ws.max_row
        for c in self.ws[r]:
            if isinstance(c.value, str):
                c.data_type = "s"  # jamais interprété comme formule
                c.alignment = Alignment(wrap_text=True, vertical="top")
            else:
                c.alignment = Alignment(vertical="top")
        for col, f in (fmt or {}).items():
            self.ws.cell(r, col).number_format = f


def build(session: Session, org_id: str, e: AuditEngagement) -> bytes:
    h = cm.header(session, e)
    summ = lc.summary(session, e)
    ov = sc.scope_overview(session, e)
    cur = cm.current_version_id(session, e)
    labels = {c.key: c.label for c in sc.cycles(session, e)}
    wb = openpyxl.Workbook()
    first = wb.active
    assert first is not None
    wb.remove(first)

    sh = Sheet(wb, "Synthèse", ["Indicateur", "Valeur"], [46, 60])
    m = summ["mission"]
    for label, v in (
        ("Mission", m["title"]),
        ("Référence", m["reference"]),
        ("Responsable", m["responsible"]),
        ("Exercice", " → ".join(m["period"])),
        ("Devise", m["currency"]),
        ("Statut", m["status_label"]),
        ("Version de planification validée", m["version"]),
    ):
        sh.add([label, v])
    for k, label in (
        ("cycles_included", "Cycles inclus"),
        ("objectives_defined", "Objectifs définis"),
        ("objectives_validated", "Objectifs validés"),
        ("risks_to_examine", "Risques à examiner"),
        ("significant_risks_validated", "Risques significatifs validés"),
        ("tasks_planned", "Travaux planifiés"),
        ("tasks_unassigned", "Travaux non attribués"),
        ("calendar_conflicts", "Conflits de calendrier"),
        ("pending_decisions", "Décisions en attente"),
    ):
        sh.add([label, summ["figures"][k]])
    sh.add(["Budget horaire (h)", Decimal(summ["figures"]["budget_hours"])], {2: HOURS})
    c3 = summ["validation"]["counts"]
    sh.add(
        [
            "Erreurs bloquantes / avertissements / informations",
            f"{c3['error']} / {c3['warning']} / {c3['info']}",
        ]
    )

    sh = Sheet(wb, "Périmètre", ["Information", "Niveau", "Valeur"], [34, 16, 70])
    sh.add(["Nature de la mission", "", ov["engagement_type_label"]])
    sh.add(["Objectif général", "", h.general_objective])
    sh.add(["Échéance des travaux", "", ov["deadline"]])
    level = {"required": "indispensable", "recommended": "recommandé", "optional": "facultatif"}
    for f in ov["entity"]["fields"]:
        sh.add([f["label"], level[f["level"]], f["value"] or "non renseigné"])
    for d in ov["documents"]:
        sh.add(
            [
                f"Document : {d['kind_label']}",
                d["processing_status"],
                f"{d['name']} (v. {d['version'] or '—'})",
            ]
        )

    sh = Sheet(
        wb,
        "Cycles et comptes",
        ["Cycle", "Statut", "Justification", "Compte", "Libellé", "Solde N (D−C)"],
        [34, 16, 50, 12, 36, 18],
    )
    mapping = ov["mapping"]
    accounts = {c["key"]: c["accounts"] for c in mapping.get("cycles", [])}
    for c in ov["cycles"]:
        accs = accounts.get(c["key"], [])
        if not accs:
            sh.add([c["label"], c["status_label"], c["justification"], "", "", None])
        for a in accs:
            sh.add(
                [
                    c["label"],
                    c["status_label"],
                    c["justification"],
                    a["account"],
                    a["label"],
                    Decimal(a["closing_n"]),
                ],
                {6: MONEY},
            )
    for u in mapping.get("unmapped", []):
        sh.add(["Non rattaché", "", "", u["account"], u["label"], Decimal(u["closing_n"])], {6: MONEY})

    sh = Sheet(
        wb,
        "Objectifs et assertions",
        [
            "Cycle",
            "Objectif",
            "Assertions",
            "Priorité",
            "Statut",
            "Origine",
            "Couverture",
            "Justification / note",
        ],
        [28, 60, 36, 10, 12, 10, 18, 50],
    )
    objs = ob.objectives(session, e)
    for o in objs:
        sh.add(
            [
                labels.get(o.cycle_key or "", "Général"),
                o.title,
                ", ".join(lib.ASSERTIONS.get(a, a) for a in o.assertions),
                lib.PRIORITIES.get(o.priority, o.priority),
                lib.OBJ_STATUS.get(o.status, o.status),
                o.origin,
                o.coverage_status,
                o.coverage_note or o.justification,
            ]
        )

    sh = Sheet(
        wb,
        "Risques",
        [
            "Cycle",
            "Risque",
            "Catégorie",
            "RI",
            "RC",
            "RC provisoire",
            "Cible RND",
            "Significatif",
            "Statut",
            "Origine",
            "Fait observé",
            "Hypothèse (non démontrée)",
            "Réponse envisagée",
            "Informations manquantes",
        ],
        [24, 50, 24, 10, 10, 10, 10, 10, 10, 14, 60, 40, 50, 50],
    )
    risks = rk.risks(session, e)
    for r in risks:
        ro = rk.out(session, r, cur)
        sh.add(
            [
                labels.get(r.cycle_key or "", "États financiers"),
                r.title,
                ro["category_label"],
                lib.LEVELS[r.inherent_level],
                lib.LEVELS[r.control_level],
                ro["control_provisional"],
                lib.LEVELS[r.detection_level],
                r.significant,
                r.status,
                r.origin,
                r.fact,
                r.hypothesis,
                r.response,
                "; ".join(r.missing_info or []),
            ]
        )

    sh = Sheet(wb, "Seuils de signification", ["Élément", "Valeur", "Détail"], [40, 20, 80])
    mv = rk.materiality_view(session, e)
    if mv["plan"]:
        p = mv["plan"]
        bench = f"{mv['benchmark_labels'].get(p['benchmark'])} — {p.get('benchmark_source', '')}"
        sh.add(["Repère", Decimal(p["benchmark_value"]), bench], {2: MONEY})
        sh.add(
            [
                "Seuil de signification global",
                Decimal(p["overall"]),
                f"{p['pct']} % du repère ({p['decided_by']})",
            ],
            {2: MONEY},
        )
        sh.add(
            ["Seuil de travail", Decimal(p["performance"]), f"{p['performance_pct']} % du seuil global"],
            {2: MONEY},
        )
        sh.add(
            [
                "Anomalies manifestement négligeables",
                Decimal(p["trivial"]),
                f"{p['trivial_pct']} % du seuil global",
            ],
            {2: MONEY},
        )
        sh.add(["Justification", "", p["justification"]])
    else:
        sh.add(["Seuil non défini", "", "À choisir par l'auditeur"])
    for sp in mv["specific"]:
        sh.add([f"Seuil spécifique : {sp['label']}", Decimal(sp["amount"]), sp["justification"]], {2: MONEY})
    sh.add(["Note", "", mv["practice_note"]])

    tasks = tk.tasks(session, e, False)
    aud = {a.id: a.name for a in session.scalars(select(PlanAuditor))}
    sh = Sheet(
        wb,
        "Programme de travail",
        [
            "Tâche",
            "Cycles",
            "Étape",
            "Objectifs",
            "Risques",
            "Livrable",
            "Documents nécessaires",
            "Heures",
            "Base des heures",
            "Priorité",
            "Responsable",
            "Réviseur",
            "Revue requise",
        ],
        [60, 26, 18, 40, 40, 40, 40, 10, 14, 10, 24, 24, 12],
    )
    obj_t = {o.id: o.title for o in objs}
    risk_t = {r.id: r.title for r in risks}
    for t in tasks:
        sh.add(
            [
                t.title,
                [labels.get(k, k) for k in t.cycle_keys],
                lib.STEPS.get(t.step, t.step),
                [obj_t.get(i, i) for i in t.objective_ids],
                [risk_t.get(i, i) for i in t.risk_ids],
                t.deliverable,
                t.documents,
                t.hours,
                t.hours_basis,
                lib.PRIORITIES.get(t.priority, t.priority),
                aud.get(t.owner_id or "", ""),
                aud.get(t.reviewer_id or "", ""),
                t.review_required,
            ],
            {8: HOURS},
        )

    sh = Sheet(
        wb,
        "Calendrier",
        ["Tâche", "Début", "Fin", "Responsable", "Heures", "Dépend de"],
        [60, 12, 12, 24, 10, 60],
    )
    by = {t.id: t.title for t in tasks}
    for t in tasks:
        sh.add(
            [
                t.title,
                t.start_date,
                t.end_date,
                aud.get(t.owner_id or "", ""),
                t.hours,
                "; ".join(by.get(d, d) for d in t.depends_on),
            ],
            {5: HOURS},
        )

    sh = Sheet(
        wb,
        "Affectations",
        [
            "Intervenant",
            "Rôle",
            "Cycles attribués",
            "Tâches (responsable)",
            "Tâches (revue)",
            "Indépendance déclarée (déclarative)",
        ],
        [28, 30, 40, 12, 12, 30],
    )
    work = tm.workload(session, e)
    wl = {p["auditor_id"]: p for p in work["people"]}
    for mem in tm.members(session, e):
        mo = tm.member_out(session, mem, e)
        w = wl.get(mem.auditor_id, {})
        sh.add(
            [
                mo["name"],
                mo["role_label"],
                [labels.get(k, k) for k in mo["cycle_keys"]],
                w.get("tasks_count", 0),
                len(w.get("review_tasks", [])),
                "oui" if mo["independence_declared"] else "non",
            ]
        )

    sh = Sheet(
        wb,
        "Budget horaire",
        [
            "Intervenant",
            "Heures d'exécution",
            "Heures de revue",
            "Total planifié",
            "Disponible",
            "Restant",
            "Surcharge",
        ],
        [28, 18, 16, 16, 16, 16, 12],
    )
    for p in work["people"]:
        sh.add(
            [
                p["name"],
                Decimal(p["exec_hours"]),
                Decimal(p["review_hours"]),
                Decimal(p["planned_hours"]),
                Decimal(p["available_hours"]) if p["available_hours"] else None,
                Decimal(p["remaining_hours"]) if p["remaining_hours"] else None,
                p["overloaded"],
            ],
            {2: HOURS, 3: HOURS, 4: HOURS, 5: HOURS, 6: HOURS},
        )

    sh = Sheet(
        wb,
        "Couverture",
        ["Cycle", "Objectif", "Assertions", "État", "Risques liés", "Travaux", "Responsables"],
        [26, 56, 34, 26, 40, 60, 30],
    )
    cov = cv.matrix(session, e)
    for c in cov["cycles"]:
        for co in c["objectives"]:
            sh.add(
                [
                    c["label"],
                    co["title"],
                    co["assertion_labels"],
                    cov["states"][co["state"]],
                    [r["title"] for r in co["risks"]],
                    [t["title"] for t in co["tasks"]],
                    sorted({t["owner"] for t in co["tasks"] if t["owner"]}),
                ]
            )

    sh = Sheet(wb, "Informations manquantes", ["Type", "Constat"], [24, 110])
    for x in ov["missing"]:
        sh.add(["Périmètre", x])
    kinds = {"error": "Erreur bloquante", "warning": "Avertissement", "info": "Information"}
    for i in val.validate_planning(session, e)["issues"]:
        sh.add([kinds[i["severity"]], i["message"]])

    sh = Sheet(wb, "Sources et versions", ["Élément", "Valeur"], [44, 90])
    st = cm.settings(h)
    for k, v in (
        ("Mission (identifiant)", e.id),
        ("Version de planification validée", h.version_number),
        ("Statut de la planification", lib.MISSION_STATUSES.get(h.status, h.status)),
        ("Version des données comptables (identifiant)", cur),
        ("Généré le (UTC)", datetime.now(UTC).strftime("%d/%m/%Y %H:%M")),
        ("Seuil de variation retenu (%)", st["variation_threshold_pct"]),
        ("Seuil d'importance des cycles (%)", st["importance_weight_pct"]),
        ("Part d'heures de revue (hypothèse)", st["review_hours_ratio"]),
        ("Bibliothèques", lib.LIBRARY_NOTE),
        ("Auteurs et validations", cm.DECLARATIVE_NOTE),
        (
            "Nature du document",
            "Dossier de planification : ni rapport d'audit, ni opinion, aucune conformité affirmée.",
        ),
    ):
        sh.add([k, v])
    for ws in wb.worksheets:  # filtres de colonnes : exploitable par un auditeur (tri, filtre) sans manipulation
        if ws.max_row >= 2:
            ws.auto_filter.ref = ws.dimensions
        ws.sheet_view.zoomScale = 100
        # impression exploitable : paysage, une page de large, en-têtes répétés
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        ws.print_title_rows = "1:1"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
