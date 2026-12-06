import type { Row } from "./common";

/**
 * Logique pure de l'éditeur de cartographie (sans React) : testable sans navigateur. Le modèle manipulé est celui du
 * serveur (kn_process) : couloirs, activités (x, y, lane_id, actor_id…), liens étiquetés. Aucun second modèle.
 */
export const LANE_H = 150;
export const GX = 210;
const s = (v: unknown) => (v === null || v === undefined ? "" : String(v));
const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);

export function blankNode(id: string, kind: string, index: number, laneCount: number): Row {
  return {
    id, label: kind === "start" ? "Début" : kind === "end" ? "Fin" : "", kind, lane_id: null, actor_id: null,
    category: kind === "activity" || kind === "decision" ? "execution" : null, status: "declared", controls: [], systems: [],
    system_ids: [], documents_in: [], documents_out: [], theme_keys: [], evidence_ids: [], procedure_ids: [], risk_ids: [],
    source_refs: [], x: 30 + (index % 6) * GX, y: laneCount * LANE_H + 40 + Math.floor(index / 6) * 60,
  };
}

export function removeNode(nodes: Row[], edges: Row[], id: string): { nodes: Row[]; edges: Row[] } {
  return { nodes: nodes.filter((n) => n.id !== id), edges: edges.filter((e) => e.source !== id && e.target !== id) };
}

/** Relie deux activités : refuse l'auto-lien et le doublon exact ; un retour en arrière est une boucle métier autorisée. */
export function connect(edges: Row[], source: string, target: string, id: string, label: string | null = null): Row[] {
  if (!source || !target || source === target) return edges;
  if (edges.some((e) => e.source === source && e.target === target && s(e.label) === s(label))) return edges;
  return [...edges, { id, source, target, label }];
}

export const disconnect = (edges: Row[], id: string): Row[] => edges.filter((e) => e.id !== id);

export const setEdgeLabel = (edges: Row[], id: string, label: string): Row[] =>
  edges.map((e) => (e.id === id ? { ...e, label: label || null } : e));

/** Liens dont une extrémité n'existe plus (référence supprimée) : erreur bloquante côté serveur. */
export const invalidEdges = (nodes: Row[], edges: Row[]): Row[] =>
  edges.filter((e) => !nodes.some((n) => n.id === e.source) || !nodes.some((n) => n.id === e.target));

/** Une activité déposée dans un AUTRE couloir rejoint ce couloir et son acteur ; déposée dans son couloir actuel, rien ne change
 * (un simple déplacement graphique ne modifie aucune donnée métier). Début et fin n'ont pas de responsable. */
export function dropInLane(node: Row, lanes: Row[], y: number): Row {
  const lane = lanes[Math.max(0, Math.floor((y + 23) / LANE_H))];
  const laneId = lane ? lane.id : null;
  if (laneId === (node.lane_id ?? null)) return node;
  const sansActeur = node.kind === "start" || node.kind === "end";
  return { ...node, lane_id: laneId, actor_id: sansActeur ? node.actor_id ?? null : lane?.actor_id ?? node.actor_id ?? null };
}

/** Changer l'acteur d'une activité la place dans le couloir de cet acteur (si elle existe). */
export function setActor(node: Row, lanes: Row[], actorId: string | null): Row {
  const idx = actorId ? lanes.findIndex((l) => l.actor_id === actorId) : -1;
  return idx >= 0 ? { ...node, actor_id: actorId, lane_id: lanes[idx].id, y: idx * LANE_H + 40 } : { ...node, actor_id: actorId };
}

/** Positions manquantes (ou forcées) : colonne = profondeur dans le graphe (les retours ne la modifient pas), ligne = couloir. */
export function autoLayout(nodes: Row[], edges: Row[], lanes: Row[], force = false): Row[] {
  const depth = new Map(nodes.map((n) => [s(n.id), 0]));
  for (let i = 0; i < nodes.length; i++) {
    for (const e of edges) {
      const a = depth.get(s(e.source));
      const b = depth.get(s(e.target));
      if (a !== undefined && b !== undefined && b < a + 1 && a + 1 <= nodes.length) depth.set(s(e.target), a + 1);
    }
  }
  const idx = new Map(lanes.map((l, i) => [s(l.id), i]));
  const byActor = new Map(lanes.filter((l) => l.actor_id).map((l) => [s(l.actor_id), s(l.id)]));
  const used = new Map<string, number>();
  return nodes.map((n0) => {
    const n = !n0.lane_id && n0.actor_id && byActor.has(s(n0.actor_id)) ? { ...n0, lane_id: byActor.get(s(n0.actor_id)) } : n0;
    if (!force && typeof n.x === "number" && typeof n.y === "number") return n;
    const r = idx.get(s(n.lane_id)) ?? lanes.length;
    const d = depth.get(s(n.id)) ?? 0;
    const k = `${r}:${d}`;
    const st = used.get(k) ?? 0;
    used.set(k, st + 1);
    return { ...n, x: 30 + d * GX, y: r * LANE_H + 40 + st * 60 };
  });
}

/** Un lien est une boucle métier si sa cible est au même rang ou avant sa source dans l'ordre des profondeurs. */
export function isLoop(nodes: Row[], edges: Row[], edge: Row): boolean {
  const laid = autoLayout(nodes.map((n) => ({ ...n, x: null, y: null })), edges, [], true);
  const x = new Map(laid.map((n) => [s(n.id), Number(n.x)]));
  return (x.get(s(edge.target)) ?? 0) <= (x.get(s(edge.source)) ?? 0);
}

/** Corps envoyé au serveur : les champs métier (sources, preuves, responsabilités) sont transmis tels quels. */
export const toPayload = (lanes: Row[], nodes: Row[], edges: Row[]) => ({ lanes, nodes: nodes.map((n) => ({ ...n })), edges });

/** Même contenu métier, hors disposition : sert à vérifier qu'un déplacement ne change rien d'autre. */
export function businessKey(nodes: Row[]): string {
  return JSON.stringify(nodes.map((n) => { const rest = { ...n }; delete rest.x; delete rest.y; return rest; }));
}
export const hasUnsavedLayout = (a: Row[], b: Row[]) => JSON.stringify(a.map((n) => [n.id, n.x, n.y])) !== JSON.stringify(b.map((n) => [n.id, n.x, n.y]));
export const sources = (n: Row) => ({ evidence: list(n.evidence_ids), refs: list(n.source_refs), systems: list(n.system_ids) });
