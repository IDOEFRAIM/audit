"""Écriture d'un .docx simple (paragraphes, titres, tableau, sauts de page) sans dépendance externe.

Le fichier est du WordprocessingML minimal : il s'ouvre dans Word, LibreOffice et Google Docs et reste
entièrement modifiable (styles directs, pas de contenu verrouillé).
"""

import io
import zipfile
from dataclasses import dataclass
from xml.sax.saxutils import escape

_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


@dataclass
class P:
    text: str
    bold: bool = False
    size: int = 22  # demi-points
    align: str = "left"
    space_after: int = 120


class PageBreak:
    pass


@dataclass
class Table:
    header: list[str]
    rows: list[list[str]]
    widths: list[int] | None = None  # en twips


def _run(text: str, bold: bool, size: int) -> str:
    props = f'<w:rPr>{"<w:b/>" if bold else ""}<w:sz w:val="{size}"/></w:rPr>'
    parts = text.split("\n")
    body = "<w:br/>".join(f'<w:t xml:space="preserve">{escape(p)}</w:t>' for p in parts)
    return f"<w:r>{props}{body}</w:r>"


def _para(p: P) -> str:
    return (
        f'<w:p><w:pPr><w:jc w:val="{p.align}"/><w:spacing w:after="{p.space_after}"/></w:pPr>'
        f"{_run(p.text, p.bold, p.size)}</w:p>"
    )


def _cell(text: str, width: int, bold: bool) -> str:
    return (
        f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/></w:tcPr>'
        f'<w:p><w:pPr><w:spacing w:after="40"/></w:pPr>{_run(text, bold, 20)}</w:p></w:tc>'
    )


def _table(t: Table) -> str:
    n = len(t.header)
    widths = t.widths or [int(9000 / n)] * n
    borders = "".join(
        f'<w:{b} w:val="single" w:sz="4" w:space="0" w:color="999999"/>'
        for b in ("top", "left", "bottom", "right", "insideH", "insideV")
    )
    rows = ["<w:tr>" + "".join(_cell(h, w, True) for h, w in zip(t.header, widths, strict=True)) + "</w:tr>"]
    for r in t.rows:
        rows.append(
            "<w:tr>" + "".join(_cell(c, w, False) for c, w in zip(r, widths, strict=True)) + "</w:tr>"
        )
    props = f"<w:tblPr><w:tblW w:w='0' w:type='auto'/><w:tblBorders>{borders}</w:tblBorders></w:tblPr>"
    return f"<w:tbl>{props}{''.join(rows)}</w:tbl>"


def build_docx(blocks: list[P | PageBreak | Table]) -> bytes:
    body: list[str] = []
    for b in blocks:
        if isinstance(b, P):
            body.append(_para(b))
        elif isinstance(b, PageBreak):
            body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        else:
            body.append(_table(b))
            body.append("<w:p/>")  # Word exige un paragraphe après un tableau
    sect = (
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" '
        'w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>'
    )
    xml_head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    document = f'{xml_head}<w:document {_NS}><w:body>{"".join(body)}{sect}</w:body></w:document>'
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/></Relationships>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", document)
    return buf.getvalue()


DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
