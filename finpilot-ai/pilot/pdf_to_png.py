"""Contrôle visuel : convertit des PDF en PNG (nécessite pymupdf, installé hors du projet si besoin).
Usage : PYTHONPATH=<dossier pymupdf> python pilot/pdf_to_png.py <sortie> <pdf>...
"""

import sys
from pathlib import Path

import pymupdf

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
for f in sys.argv[2:]:
    doc = pymupdf.open(f)
    for i, page in enumerate(doc, 1):
        page.get_pixmap(dpi=80).save(str(out / f"{Path(f).stem}_p{i}.png"))
    print(f, len(doc), "pages")
