import { describe, expect, it } from "vitest";
import type { Row } from "./common";
import {
  LANE_H, autoLayout, blankNode, businessKey, connect, disconnect, dropInLane, invalidEdges, isLoop, removeNode, setActor,
  setEdgeLabel, sources, toPayload,
} from "./process-model";

const lanes = [{ id: "l1", label: "Achats", actor_id: "A1" }, { id: "l2", label: "Magasin", actor_id: "A2" }];
const nodes: Row[] = [
  { ...blankNode("a", "start", 0, 2), x: 10, y: 10 },
  { ...blankNode("b", "activity", 1, 2), label: "Réception", x: 200, y: 20, evidence_ids: ["E1"], source_refs: [{ kind: "procedure", id: "P1" }], system_ids: ["S1", "S2"] },
  { ...blankNode("c", "decision", 2, 2), label: "Conforme ?", x: 400, y: 20 },
];

describe("modèle de cartographie (logique pure de l'éditeur)", () => {
  it("crée un nœud vierge sans responsable ni source inventés", () => {
    const n = blankNode("n9", "activity", 7, 3);
    expect(n.actor_id).toBeNull();
    expect(n.evidence_ids).toEqual([]);
    expect(n.status).toBe("declared");
    expect(n.y).toBe(3 * LANE_H + 40 + 60);
  });
  it("supprime un nœud et ses liens, rien d'autre", () => {
    const edges = [{ id: "1", source: "a", target: "b" }, { id: "2", source: "b", target: "c" }, { id: "3", source: "a", target: "c" }];
    const r = removeNode(nodes, edges, "b");
    expect(r.nodes.map((n) => n.id)).toEqual(["a", "c"]);
    expect(r.edges.map((e) => e.id)).toEqual(["3"]);
  });
  it("connecte et déconnecte ; refuse l'auto-lien et le doublon", () => {
    let edges = connect([], "a", "b", "e1");
    expect(edges).toHaveLength(1);
    expect(connect(edges, "a", "a", "e2")).toHaveLength(1);
    expect(connect(edges, "a", "b", "e3")).toHaveLength(1);
    edges = disconnect(edges, "e1");
    expect(edges).toHaveLength(0);
  });
  it("gère les branches conditionnelles et les boucles métier", () => {
    let edges = connect([], "b", "c", "e1");
    edges = connect(edges, "c", "b", "e2", "non : nouvelle réception");
    edges = connect(edges, "c", "a", "e3", "oui");
    edges = setEdgeLabel(edges, "e3", "oui : conforme");
    expect(edges.find((e) => e.id === "e3")?.label).toBe("oui : conforme");
    expect(isLoop(nodes, edges, edges[1])).toBe(true); // retour vers l'activité précédente
    expect(isLoop(nodes, edges, edges[0])).toBe(false);
    expect(edges.filter((e) => e.source === "c")).toHaveLength(2); // deux issues : branche complète
  });
  it("affecte une activité au couloir où elle est déposée (et à son acteur), sinon « sans couloir »", () => {
    expect(dropInLane(nodes[1], lanes, 10)).toMatchObject({ lane_id: "l1", actor_id: "A1" });
    expect(dropInLane(nodes[1], lanes, LANE_H + 10)).toMatchObject({ lane_id: "l2", actor_id: "A2" });
    expect(dropInLane(nodes[1], lanes, 5 * LANE_H)).toMatchObject({ lane_id: null });
  });
  it("un déplacement dans le couloir actuel ne change aucune donnée métier ; début et fin ne reçoivent pas de responsable", () => {
    const inLane = { ...nodes[1], lane_id: "l1", actor_id: null };
    expect(dropInLane(inLane, lanes, 20)).toBe(inLane); // même couloir : objet inchangé, acteur toujours inconnu
    const fin = { ...blankNode("z", "end", 0, 2), lane_id: null };
    expect(dropInLane(fin, lanes, LANE_H + 10)).toMatchObject({ lane_id: "l2", actor_id: null });
  });
  it("changer l'acteur déplace l'activité dans son couloir ; acteur sans couloir : couloir inchangé", () => {
    expect(setActor(nodes[1], lanes, "A2")).toMatchObject({ lane_id: "l2", actor_id: "A2", y: LANE_H + 40 });
    expect(setActor({ ...nodes[1], lane_id: "l1" }, lanes, "A9")).toMatchObject({ lane_id: "l1", actor_id: "A9" });
  });
  it("persiste les positions et conserve sources, preuves, systèmes et responsabilités dans la charge utile", () => {
    const moved = nodes.map((n) => ({ ...n, x: Number(n.x) + 500, y: 300 }));
    const p = toPayload(lanes, moved, []);
    expect(p.nodes[1]).toMatchObject({ x: 700, y: 300, evidence_ids: ["E1"], system_ids: ["S1", "S2"] });
    expect(sources(p.nodes[1])).toEqual({ evidence: ["E1"], refs: [{ kind: "procedure", id: "P1" }], systems: ["S1", "S2"] });
    expect(businessKey(moved)).toBe(businessKey(nodes)); // un déplacement ne change aucune donnée métier
  });
  it("une modification de contenu change la clé métier", () => {
    const edited = nodes.map((n) => (n.id === "b" ? { ...n, label: "Réception conforme" } : n));
    expect(businessKey(edited)).not.toBe(businessKey(nodes));
  });
  it("signale les liens dont l'extrémité a été supprimée (référence supprimée)", () => {
    const edges = [{ id: "1", source: "a", target: "b" }, { id: "2", source: "b", target: "zzz" }];
    expect(invalidEdges(nodes, edges).map((e) => e.id)).toEqual(["2"]);
  });
  it("la disposition automatique place par couloir de l'acteur et profondeur, et conserve les positions existantes", () => {
    const free = [{ ...blankNode("a", "start", 0, 2), actor_id: "A2" }, { ...blankNode("b", "activity", 1, 2), actor_id: "A1" }];
    const laid = autoLayout(free.map((n) => ({ ...n, x: null, y: null })), [{ id: "1", source: "a", target: "b" }], lanes);
    expect(laid[0]).toMatchObject({ lane_id: "l2" });
    expect(Number(laid[1].x)).toBeGreaterThan(Number(laid[0].x));
    expect(autoLayout(nodes, [], lanes)[1]).toMatchObject({ x: 200, y: 20 });
  });
});
