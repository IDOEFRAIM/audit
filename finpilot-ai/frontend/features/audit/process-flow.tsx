"use client";

import {
  Background, Controls, type Connection, type Edge, Handle, MarkerType, MiniMap, type Node, type NodeChange,
  type NodeProps, Position, ReactFlow, ReactFlowProvider, type EdgeChange, useReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useEffect, useRef, useState } from "react";
import { ProvLink } from "@/components/provenance";
import { Button } from "@/components/ui/button";
import { fieldClass } from "@/components/ui/states";
import { type Row, s } from "./common";
import { LABEL, rows, useK, useKCall } from "./understanding-common";
import { LANE_H, autoLayout, blankNode, connect, disconnect, dropInLane, invalidEdges, removeNode, setActor, setEdgeLabel, toPayload } from "./process-model";

/**
 * Éditeur de cartographie (React Flow) — UN SEUL modèle métier (kn_process : couloirs, activités, liens, x/y) partagé avec la
 * vue tabulaire. Le travail en cours est une copie locale ; « Enregistrer » envoie le modèle complet (PUT) : aucune seconde
 * représentation. Les couloirs sont des bandes horizontales (un acteur ou un service) ; déposer une activité dans un couloir
 * lui affecte ce couloir et l'acteur correspondant. Aucun moteur BPMN : début, activité, décision, fin, liens étiquetés
 * (condition), boucles métier autorisées. Un contrôle associé est « identifié », jamais évalué.
 */
const LANE_W = 2600;
const KINDS: Record<string, string> = { activity: "Activité", decision: "Décision", start: "Début", end: "Fin" };
const CATEGORIES = ["initiation", "execution", "authorisation", "validation", "recording", "custody", "control", "reconciliation", "review"];
const TONE: Record<string, string> = { planned: "#e2e8f0", declared: "#dbeafe", observed: "#dcfce7", validated: "#fef9c3" };
const uid = (pre: string) => `${pre}${crypto.randomUUID().slice(0, 8)}`;
const list = (v: unknown): string[] => (Array.isArray(v) ? (v as string[]) : []);

function ActivityNode({ data, selected }: NodeProps<Node<{ n: Row }>>) {
  const n = data.n;
  const kind = s(n.kind);
  const shape = kind === "start" || kind === "end" ? "rounded-full" : kind === "decision" ? "rounded-md border-dashed" : "rounded-md";
  return (
    <div className={`w-[150px] border-2 px-2 py-1 text-center text-[11px] ${shape} ${selected ? "border-blue-600" : "border-slate-600"}`} style={{ background: TONE[s(n.status)] ?? "#fff" }}>
      <Handle type="target" position={Position.Left} />
      <div className="font-medium leading-tight">{kind === "decision" ? "◇ " : ""}{s(n.label, "(sans intitulé)")}</div>
      <div className="mt-0.5 text-[9px] text-slate-600">
        {n.category ? LABEL[s(n.category)] ?? s(n.category) : ""}
        {list(n.controls).length ? ` · ${list(n.controls).length} contrôle(s)` : ""}
        {list(n.risk_ids).length ? ` · ${list(n.risk_ids).length} risque(s)` : ""}
      </div>
      <Handle type="source" position={Position.Right} />
    </div>
  );
}
function LaneNode({ data }: NodeProps<Node<{ label: string }>>) {
  return <div className="pointer-events-none h-full w-full border-b border-slate-300 bg-slate-50/70 px-2 py-1 text-xs font-semibold text-slate-600">{data.label}</div>;
}
const nodeTypes = { act: ActivityNode, lane: LaneNode };

type Options = { systems: Row[]; risks: Row[]; evidence: Row[]; sources: { k: string; id: string; label: string }[]; actors: Row[] };

export function ProcessWorkbench({ base, p, canWrite, who, studio = false }: { base: string; p: Row; canWrite: boolean; who: string; studio?: boolean }) {
  // Remontage quand le modèle serveur change (version enregistrée) : le travail en cours repart du modèle enregistré.
  const sig = `${s(p.id)}:${s(p.version)}:${JSON.stringify(p.nodes)}:${JSON.stringify(p.edges)}:${JSON.stringify(p.lanes)}`;
  return <ReactFlowProvider><Workbench key={sig} base={base} p={p} canWrite={canWrite} who={who} studio={studio} /></ReactFlowProvider>;
}

function Workbench({ base, p, canWrite, who, studio }: { base: string; p: Row; canWrite: boolean; who: string; studio: boolean }) {
  const call = useKCall(base);
  const rf = useReactFlow();
  const shell = useRef<HTMLDivElement>(null);
  const risks = useK(base, "risks/register");
  const evidence = useK(base, "evidence");
  const actors = useK(base, "actors");
  const iv = useK(base, "interviews");
  const ob = useK(base, "observations");
  const pr = useK(base, "procedures");
  const sysq = useK(base, "systems");
  const opts: Options = {
    systems: rows((sysq.data as Row | undefined)?.systems),
    risks: rows((risks.data as Row | undefined)?.risks),
    evidence: rows(evidence.data),
    actors: rows((actors.data as Row | undefined)?.actors),
    sources: [
      ...rows(iv.data).map((x) => ({ k: "interview", id: s(x.id), label: `Entretien : ${s(x.title)}` })),
      ...rows(ob.data).map((x) => ({ k: "observation", id: s(x.id), label: `Observation : ${s(x.title)}` })),
      ...rows((pr.data as Row | undefined)?.procedures).map((x) => ({ k: "procedure", id: s(x.id), label: `Procédure : ${s(x.title)}` })),
    ],
  };
  const [nodes, setNodes] = useState<Row[]>(() => autoLayout(rows(p.nodes), rows(p.edges), rows(p.lanes)));
  const [edges, setEdges] = useState<Row[]>(() => rows(p.edges));
  const [lanes, setLanes] = useState<Row[]>(() => rows(p.lanes));
  const [dirty, setDirty] = useState(false);
  const [sel, setSel] = useState<{ kind: "node" | "edge"; id: string } | null>(null);
  const [laneActor, setLaneActor] = useState("");
  const locked = !canWrite || call.isPending;

  useEffect(() => {
    if (!dirty) return;
    const h = (e: BeforeUnloadEvent) => { e.preventDefault(); };
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, [dirty]);

  const touch = () => setDirty(true);
  const hasLoose = nodes.some((n) => !n.lane_id || !lanes.some((l) => l.id === n.lane_id));
  const bands = [...lanes, ...(hasLoose || lanes.length === 0 ? [{ id: "", label: "Sans couloir" } as Row] : [])];

  const rfNodes: Node[] = [
    ...bands.map((l, i): Node => ({ id: `lane:${s(l.id, "none")}`, type: "lane", position: { x: 0, y: i * LANE_H }, data: { label: s(l.label) }, draggable: false, selectable: false, deletable: false, focusable: false, zIndex: -1, style: { width: LANE_W, height: LANE_H } })),
    ...nodes.map((n): Node => ({ id: s(n.id), type: "act", position: { x: Number(n.x ?? 0), y: Number(n.y ?? 0) }, data: { n }, selected: sel?.kind === "node" && sel.id === n.id })),
  ];
  const rfEdges: Edge[] = edges.map((e): Edge => ({
    id: s(e.id), source: s(e.source), target: s(e.target), label: e.label ? s(e.label) : undefined, markerEnd: { type: MarkerType.ArrowClosed },
    labelBgStyle: { fill: "#fff" }, selected: sel?.kind === "edge" && sel.id === e.id, style: { strokeWidth: 1.6 },
  }));

  const onNodesChange = (ch: NodeChange[]) => {
    for (const c of ch) {
      if (c.type === "position" && c.position && !c.id.startsWith("lane:")) {
        setNodes((ns) => ns.map((n) => (n.id === c.id ? { ...n, x: c.position!.x, y: c.position!.y } : n)));
        touch();
      } else if (c.type === "remove" && !c.id.startsWith("lane:")) {
        setNodes((ns) => ns.filter((n) => n.id !== c.id));
        setEdges((es) => es.filter((e) => e.source !== c.id && e.target !== c.id));
        setSel(null); touch();
      }
    }
  };
  const onEdgesChange = (ch: EdgeChange[]) => {
    for (const c of ch) if (c.type === "remove") { setEdges((es) => es.filter((e) => e.id !== c.id)); setSel(null); touch(); }
  };
  const onConnect = (c: Connection) => {
    if (!c.source || !c.target) return;
    const id = uid("e");
    const next = connect(edges, c.source, c.target, id);
    if (next === edges) return;
    setEdges(next);
    setSel({ kind: "edge", id }); touch();
  };
  const onDragStop = (_: unknown, node: Node) => {
    if (node.id.startsWith("lane:")) return;
    setNodes((ns) => ns.map((n) => (n.id === node.id ? dropInLane(n, lanes, node.position.y) : n)));
    touch();
  };

  const patchNode = (id: string, patch: Row) => {
    setNodes((ns) => ns.map((n) => {
      if (n.id !== id) return n;
      const merged = { ...n, ...patch };
      return "actor_id" in patch && patch.actor_id ? setActor(merged, lanes, s(patch.actor_id)) : merged;
    }));
    touch();
  };
  const relayout = () => { setNodes((ns) => autoLayout(ns.map((n) => ({ ...n, x: null, y: null })), edges, lanes, true)); touch(); };
  const addNode = (kind: string) => {
    const id = uid("n");
    setNodes((ns) => [...ns, blankNode(id, kind, nodes.length, lanes.length)]);
    setSel({ kind: "node", id }); touch();
  };
  const save = () => call.mutate({ path: `processes/${s(p.id)}`, method: "PUT", json: { author: who, ...toPayload(lanes, nodes, edges) } }, { onSuccess: () => setDirty(false) });
  const removeSel = () => {
    if (!sel) return;
    if (sel.kind === "node") { const r = removeNode(nodes, edges, sel.id); setNodes(r.nodes); setEdges(r.edges); }
    else setEdges(disconnect(edges, sel.id));
    setSel(null); touch();
  };
  const selNode = sel?.kind === "node" ? nodes.find((n) => n.id === sel.id) : undefined;
  const selEdge = sel?.kind === "edge" ? edges.find((e) => e.id === sel.id) : undefined;
  const text = (arr: unknown) => list(arr).join(" ; ");
  const split = (v: string) => v.split(";").map((x) => x.trim()).filter(Boolean);
  const multi = (e: React.ChangeEvent<HTMLSelectElement>) => Array.from(e.target.selectedOptions).map((o) => o.value);

  const propsBlock = (
    <>
      {selEdge && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <label className="text-xs text-slate-600" htmlFor="edge-label">Condition du lien (décision) ou libellé</label>
          <input id="edge-label" className={`${fieldClass} !w-72`} disabled={locked} value={s(selEdge.label, "")} onChange={(e) => { setEdges(setEdgeLabel(edges, s(selEdge.id), e.target.value)); touch(); }} />
          <span className="text-xs text-slate-500">Un retour vers une activité antérieure est une boucle métier, autorisée.</span>
        </div>
      )}
      {selNode && (
        <div className={studio ? "grid grid-cols-1 gap-2 text-sm" : "grid gap-2 rounded border border-slate-200 p-2 text-sm md:grid-cols-3"} aria-label="Propriétés de l'activité">
          <label className="text-xs">Intitulé<input className={fieldClass} disabled={locked} value={s(selNode.label, "")} onChange={(e) => patchNode(s(selNode.id), { label: e.target.value })} /></label>
          <label className="text-xs">Type<select className={fieldClass} disabled={locked} value={s(selNode.kind)} onChange={(e) => patchNode(s(selNode.id), { kind: e.target.value })}>{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label className="text-xs">Statut<select className={fieldClass} disabled={locked} value={s(selNode.status)} onChange={(e) => patchNode(s(selNode.id), { status: e.target.value })}>{["planned", "declared", "observed", "validated"].map((k) => <option key={k} value={k}>{LABEL[k]}</option>)}</select></label>
          <label className="text-xs">Acteur responsable<select className={fieldClass} disabled={locked} value={s(selNode.actor_id, "")} onChange={(e) => patchNode(s(selNode.id), { actor_id: e.target.value || null })}><option value="">Inconnu (à recueillir)</option>{opts.actors.map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}</select></label>
          <label className="text-xs">Nature de la responsabilité<select className={fieldClass} disabled={locked} value={s(selNode.category, "")} onChange={(e) => patchNode(s(selNode.id), { category: e.target.value || null })}><option value="">—</option>{CATEGORIES.map((k) => <option key={k} value={k}>{LABEL[k]}</option>)}</select></label>
          <label className="text-xs">Contrôles identifiés (séparés par « ; »)<input className={fieldClass} disabled={locked} value={text(selNode.controls)} onChange={(e) => patchNode(s(selNode.id), { controls: split(e.target.value) })} /></label>
          <label className="text-xs">Documents en entrée<input className={fieldClass} disabled={locked} value={text(selNode.documents_in)} onChange={(e) => patchNode(s(selNode.id), { documents_in: split(e.target.value) })} /></label>
          <label className="text-xs">Documents en sortie<input className={fieldClass} disabled={locked} value={text(selNode.documents_out)} onChange={(e) => patchNode(s(selNode.id), { documents_out: split(e.target.value) })} /></label>
          <label className="text-xs">Systèmes<input className={fieldClass} disabled={locked} value={text(selNode.systems)} onChange={(e) => patchNode(s(selNode.id), { systems: split(e.target.value) })} /></label>
          <label className="text-xs">Systèmes (référentiel)<select multiple className={`${fieldClass} !h-20`} disabled={locked} value={list(selNode.system_ids)} onChange={(e) => patchNode(s(selNode.id), { system_ids: multi(e) })}>{opts.systems.map((r) => <option key={s(r.id)} value={s(r.id)}>{s(r.name)}</option>)}</select></label>
          <label className="text-xs">Risques associés<select multiple className={`${fieldClass} !h-20`} disabled={locked} value={list(selNode.risk_ids)} onChange={(e) => patchNode(s(selNode.id), { risk_ids: multi(e) })}>{opts.risks.map((r) => <option key={s(r.id)} value={s(r.id)}>{s(r.title)}</option>)}</select></label>
          <label className="text-xs">Preuves<select multiple className={`${fieldClass} !h-20`} disabled={locked} value={list(selNode.evidence_ids)} onChange={(e) => patchNode(s(selNode.id), { evidence_ids: multi(e) })}>{opts.evidence.map((r) => <option key={s(r.id)} value={s(r.id)}>{s(r.title)}</option>)}</select></label>
          <label className="text-xs">Sources (entretien, observation, procédure)<select multiple className={`${fieldClass} !h-20`} disabled={locked} value={rows(selNode.source_refs).map((x) => `${s(x.kind)}:${s(x.id)}`)} onChange={(e) => patchNode(s(selNode.id), { source_refs: multi(e).map((v) => ({ kind: v.split(":")[0], id: v.split(":")[1] })) })}>{opts.sources.map((x) => <option key={`${x.k}:${x.id}`} value={`${x.k}:${x.id}`}>{x.label}</option>)}</select></label>
        </div>
      )}
    </>
  );
  return (
    <div ref={shell} className={studio ? "space-y-2 bg-white" : "mt-2 space-y-2"} data-testid="process-workbench">
      {p.status === "validated" && !studio && <p className="text-xs text-slate-600" role="note">Cartographie validée (v{s(p.version)}) : un déplacement dans le même couloir ne change rien ; déposer une activité dans un autre couloir lui affecte l&apos;acteur du couloir (donnée métier) ; toute modification de contenu archive cette version et la repasse en brouillon.</p>}
      <div className="flex flex-wrap items-center gap-2 text-sm">
        {Object.entries(KINDS).map(([k, v]) => <Button key={k} size="sm" variant="outline" disabled={locked} onClick={() => addNode(k)}>+ {v}</Button>)}
        <select className={`${fieldClass} !w-52`} value={laneActor} onChange={(e) => setLaneActor(e.target.value)} aria-label="Acteur du nouveau couloir">
          <option value="">Couloir pour l&apos;acteur…</option>
          {opts.actors.map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}
        </select>
        <Button size="sm" variant="outline" disabled={locked || !laneActor} onClick={() => { const a = opts.actors.find((x) => x.id === laneActor); setLanes([...lanes, { id: uid("l"), label: s(a?.name), actor_id: laneActor }]); setLaneActor(""); touch(); }}>+ Couloir</Button>
        <Button size="sm" variant="outline" disabled={locked || !sel} onClick={removeSel}>Supprimer la sélection</Button>
        <Button size="sm" variant="outline" disabled={locked || nodes.length === 0} onClick={relayout}>Disposition automatique</Button>
        <Button size="sm" variant="outline" onClick={() => rf.fitView({ padding: 0.15, duration: 200 })}>Ajuster à la vue</Button>
        {studio && <Button size="sm" variant="outline" onClick={() => { if (document.fullscreenElement) void document.exitFullscreen(); else void shell.current?.requestFullscreen?.(); }}>Plein écran</Button>}
        <Button size="sm" disabled={locked || !dirty} onClick={save}>Enregistrer la cartographie</Button>
        {dirty && <Button size="sm" variant="outline" onClick={() => { setNodes(autoLayout(rows(p.nodes), rows(p.edges), rows(p.lanes))); setEdges(rows(p.edges)); setLanes(rows(p.lanes)); setSel(null); setDirty(false); }}>Annuler les modifications</Button>}
        {dirty && <span role="status" className="text-xs text-amber-700">Modifications non enregistrées</span>}
      </div>
      <div className={studio ? "grid gap-3 xl:grid-cols-[minmax(0,1fr)_20rem]" : undefined}>
      <div className={studio ? "h-[calc(100vh-17rem)] min-h-[420px] rounded border border-slate-300 bg-white" : "h-[460px] rounded border border-slate-300 bg-white"} aria-label={`Éditeur de la cartographie ${s(p.title)}`}>
        <ReactFlow
          nodes={rfNodes} edges={rfEdges} nodeTypes={nodeTypes} onNodesChange={onNodesChange} onEdgesChange={onEdgesChange}
          onConnect={onConnect} onNodeDragStop={onDragStop} onNodeClick={(_, n) => !n.id.startsWith("lane:") && setSel({ kind: "node", id: n.id })}
          onEdgeClick={(_, e) => setSel({ kind: "edge", id: e.id })} onPaneClick={() => setSel(null)}
          isValidConnection={(c) => c.source !== c.target} nodesDraggable={canWrite} nodesConnectable={canWrite} elementsSelectable
          minZoom={0.2} maxZoom={2} fitView fitViewOptions={{ padding: 0.15, minZoom: 0.55, maxZoom: 1 }} deleteKeyCode={canWrite ? ["Backspace", "Delete"] : null}
        >
          <Background gap={20} /><Controls /><MiniMap pannable zoomable />
        </ReactFlow>
      </div>
      {studio && (
        <aside aria-label="Propriétés" className="max-h-[calc(100vh-17rem)] min-h-[420px] overflow-y-auto rounded border border-slate-200 bg-white p-3" data-testid="process-properties">
          {!selNode && !selEdge && <p className="text-sm text-slate-600">Sélectionnez une activité ou un lien dans le diagramme pour modifier ses propriétés ici, sans quitter le diagramme. Glissez une poignée d&apos;une activité vers une autre pour les relier.</p>}
          {propsBlock}
          {selNode && (list(selNode.evidence_ids).length > 0 || list(selNode.risk_ids).length > 0) && (
            <div className="mt-3 border-t border-slate-200 pt-2 text-xs"><p className="mb-1 font-semibold text-slate-700">Provenance</p>
              {list(selNode.risk_ids).map((i) => <p key={i}><ProvLink kind="risk" id={i} className="text-xs">Risque associé</ProvLink></p>)}
              {list(selNode.evidence_ids).map((i) => <p key={i}><ProvLink kind="evidence" id={i} className="text-xs">Preuve associée</ProvLink></p>)}
            </div>
          )}
        </aside>
      )}
      </div>
      {invalidEdges(nodes, edges).map((e) => (
        <div key={s(e.id)} role="alert" className="flex items-center justify-between gap-2 rounded border border-red-300 bg-red-50 p-2 text-sm text-red-800">
          <span>Lien invalide (une extrémité n&apos;existe plus) : {s(e.id)}{e.label ? ` — ${s(e.label)}` : ""}. Il bloque la validation.</span>
          <Button size="sm" variant="outline" disabled={locked} onClick={() => { setEdges(disconnect(edges, s(e.id))); touch(); }}>Supprimer le lien invalide</Button>
        </div>
      ))}
      {!studio && propsBlock}
      {studio ? <details className="rounded border border-slate-200 px-3 py-2"><summary className="cursor-pointer select-none text-sm font-medium text-slate-700">Vue tabulaire synchronisée ({nodes.length} activités)</summary><div className="mt-2 overflow-x-auto">      <table className="w-full text-left text-sm" aria-label="Vue tabulaire synchronisée">
        <thead><tr><th>#</th><th>Activité</th><th>Type</th><th>Acteur</th><th>Responsabilité</th><th>Statut</th><th>Contrôles</th><th>Successeurs</th></tr></thead>
        <tbody>
          {nodes.map((n, i) => (
            <tr key={s(n.id)} className={sel?.id === n.id ? "bg-blue-50" : ""} onClick={() => setSel({ kind: "node", id: s(n.id) })}>
              <td>{i + 1}</td><td>{s(n.label)}</td><td>{KINDS[s(n.kind)]}</td>
              <td>{opts.actors.find((a) => a.id === n.actor_id)?.name ? s(opts.actors.find((a) => a.id === n.actor_id)?.name) : "—"}</td>
              <td>{n.category ? LABEL[s(n.category)] : "—"}</td><td>{LABEL[s(n.status)]}</td><td>{text(n.controls) || "—"}</td>
              <td>{edges.filter((e) => e.source === n.id).map((e) => `${s(nodes.find((x) => x.id === e.target)?.label)}${e.label ? ` (${s(e.label)})` : ""}`).join(", ") || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table></div></details> : (
      <table className="w-full text-left text-sm" aria-label="Vue tabulaire synchronisée">
        <thead><tr><th>#</th><th>Activité</th><th>Type</th><th>Acteur</th><th>Responsabilité</th><th>Statut</th><th>Contrôles</th><th>Successeurs</th></tr></thead>
        <tbody>
          {nodes.map((n, i) => (
            <tr key={s(n.id)} className={sel?.id === n.id ? "bg-blue-50" : ""} onClick={() => setSel({ kind: "node", id: s(n.id) })}>
              <td>{i + 1}</td><td>{s(n.label)}</td><td>{KINDS[s(n.kind)]}</td>
              <td>{opts.actors.find((a) => a.id === n.actor_id)?.name ? s(opts.actors.find((a) => a.id === n.actor_id)?.name) : "—"}</td>
              <td>{n.category ? LABEL[s(n.category)] : "—"}</td><td>{LABEL[s(n.status)]}</td><td>{text(n.controls) || "—"}</td>
              <td>{edges.filter((e) => e.source === n.id).map((e) => `${s(nodes.find((x) => x.id === e.target)?.label)}${e.label ? ` (${s(e.label)})` : ""}`).join(", ") || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      )}
      {rows(p.checks).length > 0 && (
        <ul className="list-disc pl-5 text-xs text-slate-600" aria-label="Contrôles structurels">
          {rows(p.checks).map((c, i) => <li key={i} className={c.severity === "error" ? "font-semibold text-red-700" : ""}>[{c.severity === "error" ? "Erreur" : c.severity === "warning" ? "Avertissement" : "Info"}] {s(c.message)}</li>)}
        </ul>
      )}
      {call.error && <p role="alert" className="text-sm text-red-700">{call.error instanceof Error ? call.error.message : "Erreur"}</p>}
    </div>
  );
}
