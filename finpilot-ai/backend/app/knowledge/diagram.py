"""Representation graphique d'une cartographie dans les exports PDF (reportlab, sans nouvelle dependance).

Meme modele que l'editeur : couloirs (bandes), activites, decisions, debut/fin, liens etiquetes. Le diagramme est decoupe en
segments de colonnes pour rester lisible sur une page A4 ; les liens qui franchissent un segment sont signales par une
fleche de renvoi. Les activites « de modele » non confirmees sont grisees ; les activites sans acteur connu sont signalees.
"""

from typing import Any

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors

COLS = 5  # colonnes par segment
CW, NW, NH, LH, MARGIN = 92.0, 80.0, 34.0, 70.0, 6.0
STATUS_FILL = {
    "planned": colors.HexColor("#e5e7eb"),
    "declared": colors.HexColor("#dbeafe"),
    "observed": colors.HexColor("#dcfce7"),
    "validated": colors.HexColor("#fef9c3"),
}


def _wrap(text: str, width: int = 17, lines: int = 3) -> list[str]:
    words, out, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 <= width:
            cur = (cur + " " + w).strip()
        else:
            out.append(cur)
            cur = w
    if cur:
        out.append(cur)
    out = out[:lines]
    if len(" ".join(words)) > sum(len(x) + 1 for x in out):
        out[-1] = out[-1][: width - 1] + "…"
    return out


def layout(p: dict[str, Any]) -> tuple[dict[str, tuple[int, int]], int]:
    """(colonne, ligne) de chaque activité : colonne = profondeur dans le graphe (les retours ne la modifient pas), ligne =
    couloir (ou dernière bande « sans couloir »)."""
    nodes, edges, lanes = p["nodes"], p["edges"], p["lanes"]
    depth = {n["id"]: 0 for n in nodes}
    for _ in range(len(nodes)):
        for e in edges:
            a, b = depth.get(e.get("source")), depth.get(e.get("target"))
            if a is not None and b is not None and b < a + 1 <= len(nodes):
                depth[e["target"]] = a + 1
    idx = {ln["id"]: i for i, ln in enumerate(lanes)}
    by_actor = {ln.get("actor_id"): ln["id"] for ln in lanes if ln.get("actor_id")}
    pos: dict[str, tuple[int, int]] = {}
    for n in nodes:
        lane = n.get("lane_id") if n.get("lane_id") in idx else by_actor.get(n.get("actor_id"))
        pos[n["id"]] = (depth[n["id"]], idx.get(lane, len(lanes)))
    return pos, len(lanes) + (1 if any(r == len(lanes) for _, r in pos.values()) else 0)


def drawings(p: dict[str, Any]) -> list[Drawing]:
    nodes = {n["id"]: n for n in p["nodes"]}
    if not nodes:
        return []
    pos, rows = layout(p)
    lanes = [ln["label"] for ln in p["lanes"]] + (["Sans couloir"] if rows > len(p["lanes"]) else [])
    ncols = max(c for c, _ in pos.values()) + 1
    out: list[Drawing] = []
    for start in range(0, ncols, COLS):
        end = min(start + COLS, ncols)
        w = (end - start) * CW + 2 * MARGIN
        h = max(rows, 1) * LH + 2 * MARGIN
        d = Drawing(w, h)
        for r in range(rows):
            y = h - MARGIN - (r + 1) * LH
            d.add(
                Rect(
                    MARGIN,
                    y,
                    w - 2 * MARGIN,
                    LH,
                    fillColor=colors.HexColor("#f8fafc" if r % 2 else "#ffffff"),
                    strokeColor=colors.HexColor("#cbd5e1"),
                    strokeWidth=0.4,
                )
            )
            d.add(
                String(
                    MARGIN + 2, y + LH - 7, lanes[r][:40], fontSize=5.5, fillColor=colors.HexColor("#64748b")
                )
            )

        def center(nid: str, _s: int = start, _h: float = h) -> tuple[float, float]:
            c, r = pos[nid]
            return MARGIN + (c - _s) * CW + CW / 2, _h - MARGIN - r * LH - LH / 2 - 4

        inside = {nid for nid, (c, _) in pos.items() if start <= c < end}
        for e in p["edges"]:
            s, t = e.get("source"), e.get("target")
            if s in inside and t in inside:
                (x1, y1), (x2, y2) = center(s), center(t)
                back = pos[t][0] <= pos[s][0]
                x1e, x2e = (x1 + NW / 2, x2 - NW / 2) if not back else (x1 - NW / 2, x2 + NW / 2)
                d.add(
                    Line(
                        x1e,
                        y1,
                        x2e,
                        y2,
                        strokeColor=colors.HexColor("#475569"),
                        strokeWidth=0.7,
                        strokeDashArray=[2, 1] if back else None,
                    )
                )
                sign = 1 if x2e >= x1e else -1
                d.add(
                    Polygon(
                        [x2e, y2, x2e - 3 * sign, y2 + 1.6, x2e - 3 * sign, y2 - 1.6],
                        fillColor=colors.HexColor("#475569"),
                        strokeColor=None,
                    )
                )
                if e.get("label"):
                    d.add(
                        String(
                            (x1e + x2e) / 2,
                            (y1 + y2) / 2 + 2,
                            str(e["label"])[:26],
                            fontSize=4.8,
                            fillColor=colors.HexColor("#334155"),
                            textAnchor="middle",
                        )
                    )
            elif s in inside:
                x1, y1 = center(s)
                d.add(
                    String(
                        x1 + NW / 2 + 1,
                        y1 - 2,
                        "→ suite" + (f" [{str(e['label'])[:14]}]" if e.get("label") else ""),
                        fontSize=4.5,
                        fillColor=colors.HexColor("#64748b"),
                    )
                )
            elif t in inside:
                x2, y2 = center(t)
                d.add(
                    String(
                        x2 - NW / 2 - 1,
                        y2 - 2,
                        "suite →" if pos[s][0] < start else "retour ←",
                        fontSize=4.5,
                        fillColor=colors.HexColor("#64748b"),
                        textAnchor="end",
                    )
                )
        for nid in inside:
            n = nodes[nid]
            x, y = center(nid)
            fill = STATUS_FILL.get(n.get("status", ""), colors.white)
            kind = n.get("kind", "activity")
            if kind == "decision":
                d.add(
                    Polygon(
                        [x, y + NH / 2, x + NW / 2, y, x, y - NH / 2, x - NW / 2, y],
                        fillColor=fill,
                        strokeColor=colors.HexColor("#334155"),
                        strokeWidth=0.6,
                    )
                )
            else:
                d.add(
                    Rect(
                        x - NW / 2,
                        y - NH / 2,
                        NW,
                        NH,
                        rx=NH / 2 if kind in {"start", "end"} else 3,
                        ry=NH / 2 if kind in {"start", "end"} else 3,
                        fillColor=fill,
                        strokeColor=colors.HexColor("#334155"),
                        strokeWidth=1.2 if kind == "end" else 0.6,
                    )
                )
            for i, line in enumerate(_wrap(str(n.get("label") or "(sans intitulé)"))):
                d.add(String(x, y + 5 - i * 6, line, fontSize=5, textAnchor="middle", fillColor=colors.black))
            known = n.get("actor_id") or any(
                ln["id"] == n.get("lane_id") and ln.get("actor_id") for ln in p["lanes"]
            )
            if kind in {"activity", "decision"} and not known:
                d.add(
                    String(
                        x,
                        y - NH / 2 - 5,
                        "responsable à recueillir",
                        fontSize=4,
                        textAnchor="middle",
                        fillColor=colors.HexColor("#b45309"),
                    )
                )
        out.append(d)
    return out
