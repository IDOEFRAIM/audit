"""Génère une facture FICTIVE (PDF avec couche texte) pour démontrer la gestion documentaire du pilote.

Elle correspond à la pièce D02 du dossier B (Atelier Lumière, 20/02/2024, 350 000 XOF, compte 624000).
Usage : python pilot/make_invoice.py  → fixtures/pilot/facture_fictive_D02.pdf
"""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parents[1] / "fixtures" / "pilot" / "facture_fictive_D02.pdf"
LINES = [
    "DOCUMENT FICTIF - DEMONSTRATION",
    "Transports Rapides SARL (fictif)",
    "NIF : 0000000X",
    "FACTURE N° TR-2024-0220",
    "Date : 20/02/2024",
    "Client : Atelier Lumière SA (fictif)",
    "Transport de matériel - février 2024",
    "Total HT : 296 610",
    "TVA 18 % : 53 390",
    "Total TTC : 350 000",
]


def main() -> None:
    c = canvas.Canvas(str(OUT), pagesize=A4)
    y = 800
    for ln in LINES:
        c.drawString(72, y, ln)
        y -= 22
    c.save()
    print(OUT)


if __name__ == "__main__":
    main()
