"""Génère les trois dossiers de DÉMONSTRATION (données entièrement FICTIVES, reproductibles) dans fixtures/demo/.
Usage (WSL, depuis finpilot-ai/) : ~/.venvs/finpilot/bin/python demo/make_fixtures.py"""

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402

from tests.qual_data import commercial, industrial  # noqa: E402

OUT = ROOT / "fixtures" / "demo"
FICTIF = "DONNÉES ENTIÈREMENT FICTIVES — jeu de démonstration FinPilot. Toute ressemblance avec une entreprise réelle est fortuite."


def bal_csv(period: str, rows: list[tuple[str, int, int, int, int, int, int]]) -> str:
    head = "Compte;Libellé;Débit ouverture;Crédit ouverture;Mouvement débit;Mouvement crédit;Solde débiteur;Solde créditeur;Période;Devise"
    return "\n".join([head, *[f"{a};{a};0;0;0;0;{sd};{sc};{period};XOF" for a, _, _, _, _, sd, sc in rows]]) + "\n"


def letter(path: Path, company: str, year: int) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(60, 780, "LETTRE DE MISSION (FICTIVE)")
    c.setFont("Helvetica", 10)
    y = 750
    for line in [
        FICTIF[:95], FICTIF[95:], "", f"Entité : {company}", f"Objet : audit des états financiers de l'exercice clos le 31/12/{year}",
        "Référentiel : SYSCOHADA (fictif)", "Honoraires : fictifs — Délai de remise du dossier de planification : voir contraintes.md",
        "Équipe : voir equipe.json", "", "Ce document est un support de démonstration : il ne contient aucun engagement réel.",
    ]:
        c.drawString(60, y, line)
        y -= 16
    c.save()


def write(ds, folder: Path, company: str, sector: str, intro: str, team: list[dict], constraints: str, extra_docs: dict[str, str], revised=None, steps="") -> None:
    folder.mkdir(parents=True, exist_ok=True)
    n1, n = ds.balances()
    (folder / "balance_n1_2023.csv").write_text(bal_csv("2023-12", n1), encoding="utf-8")
    (folder / "balance_n_2024.csv").write_text(bal_csv("2024-12", n), encoding="utf-8")
    (folder / "journal_2024.csv").write_bytes(ds.journal_csv())
    (folder / "presentation_entreprise.md").write_text(f"# {company} (FICTIVE)\n\n> {FICTIF}\n\nSecteur : {sector}\n\n{intro}\n", encoding="utf-8")
    (folder / "organisation.md").write_text(
        f"# Organisation de {company} (fictive)\n\n> {FICTIF}\n\n- Gérant / directeur général : M. A. Fictif\n- Directrice administrative et financière : Mme B. Fictive\n"
        "- Comptable principal : M. C. Fictif (comptabilité tenue sur un logiciel local)\n- Aucun auditeur interne ; contrôle interne peu formalisé.\n", encoding="utf-8")
    (folder / "equipe.json").write_text(json.dumps(team, ensure_ascii=False, indent=1), encoding="utf-8")
    (folder / "contraintes.md").write_text(f"# Contraintes temporelles (fictives)\n\n> {FICTIF}\n\n{constraints}\n", encoding="utf-8")
    docs = folder / "documents_complementaires"
    docs.mkdir(exist_ok=True)
    for name, body in extra_docs.items():
        (docs / name).write_text(f"> {FICTIF}\n\n{body}\n", encoding="utf-8")
    letter(folder / "lettre_de_mission_fictive.pdf", company, 2024)
    if revised is not None:
        (folder / "journal_2024_revise.csv").write_bytes(revised.journal_csv())
        rn1, rn = revised.balances()
        (folder / "balance_n_2024_revisee.csv").write_text(bal_csv("2024-12", rn), encoding="utf-8")
    (folder / "PRISE_EN_MAIN.md").write_text(steps, encoding="utf-8")


TEAM = [
    {"name": "Awa Traoré (fictive)", "role": "partner", "experience": "expert", "skills": ["ventes", "achats", "paie", "fiscalité", "stocks", "immobilisations", "écritures comptables", "trésorerie", "capitaux propres", "emprunts", "tiers", "financier", "provisions", "autres produits"], "verified": ["ventes", "achats"], "unavailability": []},
    {"name": "Koffi Mensah (fictif)", "role": "senior", "experience": "senior", "skills": ["ventes", "achats", "stocks", "trésorerie", "paie"], "verified": ["ventes"], "unavailability": []},
    {"name": "Mariam Sy (fictive)", "role": "junior", "experience": "confirmed", "skills": ["ventes", "achats"], "verified": [], "unavailability": []},
]


def main() -> None:
    a = commercial(seed=101)
    write(a, OUT / "A_commerciale", "Sahel Négoce Distribution", "Négoce de produits de grande consommation (XOF)",
          "PME de négoce : ventes à crédit, stocks de marchandises, une ligne de crédit bancaire. Situations plantées : une pièce saisie deux fois, une grosse vente le 30/12, une rupture de numérotation, un compte d'attente, une banque créditrice.",
          TEAM, "- Clôture : 31/12/2024 ; échéance du dossier de planification : 28/02/2025 ; début des travaux : 02/01/2025.\n- Jours fériés à renseigner : 01/01/2025.",
          {"balance_agee_clients.md": "# Balance âgée clients (extrait fictif)\n\n| Client | Solde | > 90 jours |\n|---|---|---|\n| Client Alpha | 42 000 000 | 0 |\n| Client Beta | 31 500 000 | 12 000 000 |\n",
           "releve_bancaire_decembre.md": "# Relevé bancaire de décembre (fictif)\n\nSolde de clôture fictif : voir balance (compte 521000).\n"},
          steps="# Démonstration A — Sahel Négoce Distribution\n\nVoir `docs/audit/PLANNING_DEMO_GUIDE.md`. Mode rapide : mission préconfigurée et validée (v1) ; mode complet : importer les 3 fichiers CSV, créer la mission (exercice 2024, seuil provisoire 5 000 000 XOF).\n")
    b = industrial(seed=202)
    write(b, OUT / "B_industrielle", "Atelier Industriel du Fleuve", "Fabrication de produits manufacturés (XOF)",
          "Industrie : matières premières, stocks de matières et de produits finis, lignes de production (immobilisations), emprunts bancaires. Variations plantées : nouvel emprunt, forte hausse du stock de matières, nouvelle ligne de production.",
          TEAM, "- Clôture : 31/12/2024 ; échéance : 14/03/2025 (délai plus serré en cas de revue) ; début des travaux : 06/01/2025.",
          {"tableau_immobilisations.md": "# Tableau des immobilisations (extrait fictif)\n\nLigne de production 2 mise en service en septembre 2024 (voir journal EQ-2024-0001).\n",
           "etat_des_stocks.md": "# État des stocks (extrait fictif)\n\nInventaire physique prévu le 31/12/2024.\n"},
          steps="# Démonstration B — Atelier Industriel du Fleuve\n\nMode rapide : mission préconfigurée jusqu'à l'analyse préliminaire et aux propositions de risques (à examiner) ; mode complet : importer les fichiers et créer la mission.\n")
    c1 = commercial(seed=303)
    c2 = commercial(seed=303)
    for i, d in enumerate((date(2024, 11, 4), date(2024, 11, 12), date(2024, 12, 9))):
        c2.add(f"VT-2024-{26 + i:04d}", d, [("411000", 55_000_000), ("701000", -55_000_000)], "Facture complémentaire (révision)")
    team_c = [dict(t) for t in TEAM]
    team_c[0] = {**team_c[0], "unavailability": [{"from": "2025-01-13", "to": "2025-01-24", "reason": "Congés (fictifs) — indisponibilité à déclarer lors de la révision"}]}
    write(c1, OUT / "C_revision", "Comptoir du Golfe", "Négoce — mission DÉJÀ planifiée à réviser",
          "Mission planifiée et validée (v1). Événements à traiter lors de la révision : nouvelle balance et journal complémentaire (fichiers *_revise*), indisponibilité de l'associé du 13 au 24/01/2025, échéance ramenée au 31/01/2025, seuil de signification abaissé.",
          team_c, "- Échéance initiale : 28/02/2025 ; échéance révisée : 31/01/2025.\n- Indisponibilité de l'associé : 13/01 → 24/01/2025.",
          {"note_de_revision.md": "# Note de révision (fictive)\n\nLa direction transmet une facturation complémentaire de novembre-décembre et demande un dossier plus tôt.\n"},
          revised=c2,
          steps="# Démonstration C — Révision de planification\n\nMode rapide : v1 validée ; ouvrir une révision justifiée, importer `journal_2024_revise.csv` (remplacement), déclarer l'indisponibilité, réduire l'échéance, relancer l'analyse, constater les conflits.\n")
    print("Dossiers de démonstration écrits dans", OUT)


if __name__ == "__main__":
    main()
