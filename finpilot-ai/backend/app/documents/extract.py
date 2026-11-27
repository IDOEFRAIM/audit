"""Extraction déterministe du contenu des pièces justificatives. Aucun LLM.

- Type réel détecté par la signature du fichier (jamais par l'extension seule).
- PDF : couche texte via pypdf. Image ou PDF sans texte : OCR SEULEMENT si le binaire `tesseract` est présent
  sur la machine (aucun téléchargement) ; sinon l'extraction est « OCR indisponible », jamais inventée.
  Un PDF scanné est d'abord converti en images par `pdftoppm` (poppler-utils), puis passé à tesseract.
- Champs candidats (dates, montants, totaux HT / TVA / TTC, numéro, identifiants fiscaux) : des PROPOSITIONS
  à vérifier ; seules les métadonnées confirmées par l'utilisateur font foi.
"""

import re
import shutil
import subprocess  # noqa: S404 - appel local à tesseract, arguments maîtrisés
import tempfile
from datetime import date
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from typing import Any

MAX_PAGES = 50
MAX_TEXT = 100_000
MIN_TEXT = 20  # en dessous : PDF considéré comme scanné
OCR_TIMEOUT_S = 60
SCAN_MAX_PAGES = 10  # PDF scannés : l'OCR est lent, on borne le nombre de pages lues

SIGNATURES: list[tuple[bytes, str, str]] = [
    (b"%PDF-", "application/pdf", ".pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
    (b"\xff\xd8\xff", "image/jpeg", ".jpg"),
    (b"II*\x00", "image/tiff", ".tif"),
    (b"MM\x00*", "image/tiff", ".tif"),
]


def sniff(content: bytes) -> tuple[str, str] | None:
    """(type MIME, extension) d'après la signature ; None si le format n'est pas accepté."""
    for sig, mime, ext in SIGNATURES:
        if content.startswith(sig):
            return mime, ext
    return None


def ocr_available() -> bool:
    return shutil.which("tesseract") is not None


def pdf_render_available() -> bool:
    """Conversion PDF -> images (pdftoppm, paquet poppler-utils) ET OCR : nécessaires aux PDF scannés."""
    return shutil.which("pdftoppm") is not None and ocr_available()


def _render_pdf_pages(content: bytes) -> list[bytes]:
    """Rend les premières pages du PDF en PNG (200 dpi) avec pdftoppm ; aucun téléchargement."""
    exe = shutil.which("pdftoppm")
    if exe is None:
        raise RuntimeError("pdftoppm absent")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "doc.pdf"
        src.write_bytes(content)
        res = subprocess.run(  # noqa: S603 - binaire local, chemin résolu, pas de shell
            [exe, "-r", "200", "-png", "-f", "1", "-l", str(SCAN_MAX_PAGES), str(src), str(Path(tmp) / "p")],
            capture_output=True,
            timeout=OCR_TIMEOUT_S * 2,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError("pdftoppm en échec")
        return [p.read_bytes() for p in sorted(Path(tmp).glob("p-*.png"))]


def _ocr_image(content: bytes, suffix: str) -> str:
    exe = shutil.which("tesseract")
    if exe is None:
        return ""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / f"img{suffix}"
        src.write_bytes(content)
        res = subprocess.run(  # noqa: S603 - binaire local, chemin résolu, pas de shell
            [exe, str(src), "stdout", "-l", "fra+eng"],
            capture_output=True,
            timeout=OCR_TIMEOUT_S,
            check=False,
        )
        if res.returncode != 0:  # langue fra absente : repli sur la langue par défaut
            res = subprocess.run(  # noqa: S603
                [exe, str(src), "stdout"], capture_output=True, timeout=OCR_TIMEOUT_S, check=False
            )
        return res.stdout.decode("utf-8", "replace")


def extract_text(content: bytes, mime: str) -> dict[str, Any]:
    """{method, status, text, pages, warnings}. status : ok | empty | ocr_unavailable | error."""
    warnings: list[str] = []
    if mime == "application/pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(BytesIO(content))
            pages = len(reader.pages)
            if pages > MAX_PAGES:
                warnings.append(f"{pages} pages : seules les {MAX_PAGES} premières sont lues.")
            text = "\n".join((p.extract_text() or "") for p in reader.pages[:MAX_PAGES])
        except Exception as exc:  # PDF corrompu ou chiffré : explicite, jamais silencieux
            return {
                "method": "pdf_text",
                "status": "error",
                "text": "",
                "pages": None,
                "warnings": [f"Lecture du PDF impossible : {type(exc).__name__}."],
            }
        if len(text.strip()) >= MIN_TEXT:
            return {
                "method": "pdf_text",
                "status": "ok",
                "text": text[:MAX_TEXT],
                "pages": pages,
                "warnings": warnings,
            }
        warnings.append("PDF sans couche texte (probablement scanné).")
        if not ocr_available():
            return {
                "method": "none",
                "status": "ocr_unavailable",
                "text": "",
                "pages": pages,
                "warnings": [*warnings, "OCR indisponible sur cette machine (tesseract absent)."],
            }
        if not pdf_render_available():
            return {
                "method": "none",
                "status": "ocr_unavailable",
                "text": "",
                "pages": pages,
                "warnings": [*warnings, "PDF scanné : conversion des pages impossible (pdftoppm absent)."],
            }
        try:
            ocr_text = "\n\f\n".join(_ocr_image(img, ".png") for img in _render_pdf_pages(content))
        except (OSError, subprocess.TimeoutExpired, RuntimeError) as exc:
            return {
                "method": "ocr",
                "status": "error",
                "text": "",
                "pages": pages,
                "warnings": [*warnings, f"OCR du PDF scanné en échec : {type(exc).__name__}."],
            }
        if pages > SCAN_MAX_PAGES:
            warnings.append(f"PDF scanné : seules les {SCAN_MAX_PAGES} premières pages sont lues par OCR.")
        warnings.append("Texte issu d'OCR : erreurs de lecture possibles.")
        status = "ok" if len(ocr_text.strip()) >= MIN_TEXT else "empty"
        return {
            "method": "ocr",
            "status": status,
            "text": ocr_text[:MAX_TEXT],
            "pages": pages,
            "warnings": warnings,
        }
    if not ocr_available():
        return {
            "method": "none",
            "status": "ocr_unavailable",
            "text": "",
            "pages": 1,
            "warnings": ["Image : OCR indisponible sur cette machine (tesseract absent)."],
        }
    try:
        text = _ocr_image(
            content, ".png" if mime == "image/png" else ".jpg" if mime == "image/jpeg" else ".tif"
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "method": "ocr",
            "status": "error",
            "text": "",
            "pages": 1,
            "warnings": [f"OCR en échec : {type(exc).__name__}."],
        }
    status = "ok" if len(text.strip()) >= MIN_TEXT else "empty"
    return {
        "method": "ocr",
        "status": status,
        "text": text[:MAX_TEXT],
        "pages": 1,
        "warnings": ["Texte issu d'OCR : erreurs de lecture possibles."],
    }


# ---------- champs candidats ----------

MONTHS = {
    "janvier": 1,
    "fevrier": 2,
    "février": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "aout": 8,
    "août": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "decembre": 12,
    "décembre": 12,
}
_AMOUNT = r"(\d{1,3}(?:[   .]\d{3})+(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?)"
RE_AMOUNT = re.compile(_AMOUNT)
RE_DATE_NUM = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b")
RE_DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
RE_DATE_TXT = re.compile(r"\b(\d{1,2})\s+(" + "|".join(MONTHS) + r")\s+(\d{4})\b", re.IGNORECASE)
TOTAL_KEYS: dict[str, re.Pattern[str]] = {
    "ttc": re.compile(
        r"(total\s*t\.?t\.?c\.?|montant\s*t\.?t\.?c\.?|net\s*[àa]\s*payer|total\s*[àa]\s*payer)"
        r"[^\d\n]{0,25}" + _AMOUNT,
        re.IGNORECASE,
    ),
    "ht": re.compile(
        r"(total\s*h\.?t\.?|montant\s*h\.?t\.?|sous[- ]total)[^\d\n]{0,25}" + _AMOUNT, re.IGNORECASE
    ),
    "vat": re.compile(
        r"(t\.?v\.?a\.?|taxe\s*sur\s*la\s*valeur\s*ajout[ée]e)(?:\s*\d{1,2}(?:[.,]\d+)?\s*%)?"
        r"[^\d\n]{0,25}" + _AMOUNT,
        re.IGNORECASE,
    ),
}
RE_REF = re.compile(
    r"(?:facture|invoice|avoir)\s*(?:n[°o]\.?|num[ée]ro|no\.?|#)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-_.]{1,30})",
    re.IGNORECASE,
)
RE_TAX_ID = re.compile(
    r"\b(NIF|IFU|RCCM|NCC|N[°o]\s*contribuable)\s*[:\-]?\s*([A-Z0-9][A-Z0-9 /\-.]{3,30})", re.IGNORECASE
)


def parse_amount(raw: str) -> Decimal | None:
    s = raw.replace(" ", " ").replace(" ", " ").strip()
    if re.fullmatch(r"\d{1,3}(?:[ .]\d{3})+(?:,\d{1,2})?", s):
        s = s.replace(" ", "").replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d+,\d{1,2}", s):
        s = s.replace(",", ".")
    try:
        v = Decimal(s)
    except InvalidOperation:
        return None
    return v if v >= 0 else None


def _date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def candidates(text: str) -> dict[str, Any]:
    """Propositions extraites du texte, avec la ligne d'origine pour vérification."""
    dates: list[dict[str, str]] = []
    for m in RE_DATE_NUM.finditer(text):
        d = _date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if d:
            dates.append({"value": d.isoformat(), "raw": m.group(0)})
    for m in RE_DATE_ISO.finditer(text):
        d = _date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if d:
            dates.append({"value": d.isoformat(), "raw": m.group(0)})
    for m in RE_DATE_TXT.finditer(text):
        d = _date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
        if d:
            dates.append({"value": d.isoformat(), "raw": m.group(0)})
    unique: dict[str, dict[str, str]] = {}
    for x in dates:
        unique.setdefault(x["value"], x)
    dates = list(unique.values())

    totals: dict[str, dict[str, str]] = {}
    for key, rx in TOTAL_KEYS.items():
        for line in text.splitlines():
            hit = rx.search(line)
            if hit:
                v = parse_amount(hit.group(2))
                if v is not None and v > 0:
                    totals[key] = {"value": str(v), "line": line.strip()[:200]}
                    break
    refs = list(dict.fromkeys(m.group(1).strip(".-") for m in RE_REF.finditer(text)))[:5]
    tax_ids = list(
        dict.fromkeys(f"{m.group(1).upper()} {m.group(2).strip()}" for m in RE_TAX_ID.finditer(text))
    )[:5]
    checks: list[str] = []
    if {"ht", "vat", "ttc"} <= set(totals):
        ht, vat, ttc = (Decimal(totals[k]["value"]) for k in ("ht", "vat", "ttc"))
        if ht + vat == ttc:
            checks.append(f"Cohérence vérifiée : HT {ht} + TVA {vat} = TTC {ttc}.")
        else:
            checks.append(f"INCOHÉRENCE : HT {ht} + TVA {vat} = {ht + vat} ≠ TTC {ttc} (lecture à vérifier).")
    return {
        "dates": dates[:10],
        "totals": totals,
        "references": refs,
        "tax_ids": tax_ids,
        "checks": checks,
        "note": "Propositions extraites automatiquement : à vérifier sur la pièce avant de les confirmer.",
    }
