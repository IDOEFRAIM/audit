"""Lecture brute de fichiers CSV/XLSX. Toutes les valeurs restent des chaines :
aucune conversion numerique implicite (pas de pandas, pas de float)."""

import csv
import io
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import openpyxl

from app.core.errors import PayloadTooLarge, ValidationFailure

CSV_DELIMITERS = ";,\t|"


@dataclass
class ParsedTable:
    columns: list[str]
    rows: list[tuple[int, dict[str, str]]]  # (numero de ligne source, valeurs)
    malformed: dict[int, str] = field(default_factory=dict)  # ligne -> motif
    encoding: str | None = None
    delimiter: str | None = None


def _decode(raw: bytes) -> tuple[str, str]:
    if b"\x00" in raw:
        raise ValidationFailure("Fichier binaire ou corrompu : octets nuls détectés.")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1"), "latin-1"


def _check_header(header: list[str]) -> list[str]:
    cols = [h.strip() for h in header]
    while cols and cols[-1] == "":
        cols.pop()
    if not cols:
        raise ValidationFailure("Fichier vide : aucun en-tête de colonne trouvé.")
    if any(c == "" for c in cols):
        raise ValidationFailure("En-tête invalide : nom de colonne vide.")
    dup = sorted({c for c in cols if cols.count(c) > 1})
    if dup:
        raise ValidationFailure(f"En-tête invalide : colonnes dupliquées {dup}.")
    return cols


def read_csv(path: Path, max_rows: int) -> ParsedTable:
    text, enc = _decode(path.read_bytes())
    first_line = next((ln for ln in text.splitlines() if ln.strip()), "")
    delim = max(CSV_DELIMITERS, key=lambda d: first_line.count(d))
    if first_line.count(delim) == 0:
        delim = ","
    try:
        reader = csv.reader(io.StringIO(text), delimiter=delim)
        header: list[str] | None = None
        table = ParsedTable(columns=[], rows=[], encoding=enc, delimiter=delim)
        for lineno, rec in enumerate(reader, start=1):
            if not any(c.strip() for c in rec):
                continue
            if header is None:
                header = rec
                table.columns = _check_header(rec)
                continue
            if len(table.rows) >= max_rows:
                raise PayloadTooLarge(f"Trop de lignes (maximum {max_rows}).")
            n = len(table.columns)
            if len(rec) > n and any(c.strip() for c in rec[n:]):
                table.malformed[lineno] = f"{len(rec)} champs au lieu de {n}"
            vals = [c.strip() for c in rec[:n]] + [""] * max(0, n - len(rec))
            table.rows.append((lineno, dict(zip(table.columns, vals, strict=True))))
    except csv.Error as exc:
        raise ValidationFailure(f"CSV malformé : {exc}") from exc
    if header is None:
        raise ValidationFailure("Fichier vide.")
    return table


def _cell(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat() if v.time() == datetime.min.time() else v.isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float):
        return repr(v)  # representation la plus courte ; limite documentee des XLSX
    if isinstance(v, int | Decimal):
        return str(v)
    return str(v).strip()


def read_xlsx(path: Path, max_rows: int) -> ParsedTable:
    with path.open("rb") as fh:
        if fh.read(2) != b"PK":
            raise ValidationFailure("Ce fichier n'est pas un classeur XLSX valide.")
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as exc:
        raise ValidationFailure(f"XLSX illisible : {exc}") from exc
    try:
        ws = wb.active
        if ws is None:
            raise ValidationFailure("Classeur sans feuille.")
        table = ParsedTable(columns=[], rows=[])
        header_seen = False
        for lineno, rec in enumerate(ws.iter_rows(values_only=True), start=1):
            cells = [_cell(c) for c in rec]
            if not any(cells):
                continue
            if not header_seen:
                table.columns = _check_header(cells)
                header_seen = True
                continue
            if len(table.rows) >= max_rows:
                raise PayloadTooLarge(f"Trop de lignes (maximum {max_rows}).")
            n = len(table.columns)
            vals = cells[:n] + [""] * max(0, n - len(cells))
            table.rows.append((lineno, dict(zip(table.columns, vals, strict=True))))
        if not header_seen:
            raise ValidationFailure("Feuille vide.")
        return table
    except (zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise ValidationFailure(f"XLSX illisible : {exc}") from exc
    finally:
        wb.close()


def read_table(path: Path, ext: str, max_rows: int) -> ParsedTable:
    if ext == ".csv":
        return read_csv(path, max_rows)
    if ext == ".xlsx":
        return read_xlsx(path, max_rows)
    raise ValidationFailure("Extension non prise en charge (.csv ou .xlsx uniquement).")
