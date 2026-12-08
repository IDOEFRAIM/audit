"use client";

import { useQuery } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { z } from "zod";
import { HistoryPanel, Pill, type Tone } from "@/components/ds";
import { AlertRow } from "@/features/audit/control-lotg";
import { API_BASE, api } from "@/lib/api";
import { useMission } from "@/lib/mission-context";
import { useOrg } from "@/lib/org-context";
import { cn } from "@/lib/utils";

/**
 * Panneau transversal de provenance : d'où vient une information, à quoi elle sert, ce qui a changé.
 * Lecture seule : ouvrir, parcourir ou fermer le panneau ne modifie rien et n'acquitte jamais une alerte de preuve.
 * Le seul geste d'écriture est le formulaire de réexamen explicite existant (AlertRow), identique à celui de l'écran Valider.
 * Les liens sont reconstitués à partir des contrats existants (aucune nouvelle table, aucune bibliothèque documentaire).
 */
export type Kind = "evidence" | "control" | "risk" | "objective" | "procedure" | "interview" | "observation" | "test" | "exception" | "finding";
export type Ref = { kind: Kind; id: string; label?: string };

const KIND_LABEL: Record<Kind, string> = {
  evidence: "Preuve", control: "Contrôle", risk: "Risque", objective: "Objectif de contrôle", procedure: "Procédure", interview: "Entretien",
  observation: "Observation", test: "Test de conformité", exception: "Exception", finding: "Constat",
};
type Row = Record<string, unknown>;
const any = z.unknown();
const rowsOf = (v: unknown): Row[] => (Array.isArray(v) ? (v as Row[]) : []);
const objOf = (v: unknown): Row => (v && typeof v === "object" && !Array.isArray(v) ? (v as Row) : {});
const idsOf = (v: unknown): string[] => (Array.isArray(v) ? (v as unknown[]).map(String) : []);
const txt = (v: unknown) => (v === null || v === undefined || v === "" ? null : String(v));

type Ctx = { open: (r: Ref) => void; close: () => void; current: Ref | null; base: string | null };
const ProvContext = createContext<Ctx>({ open: () => {}, close: () => {}, current: null, base: null });
export const useProvenance = () => useContext(ProvContext);

const LISTS: Partial<Record<Kind, [string, string, (d: unknown) => Row[]]>> = {
  evidence: ["evidence", "knowledge/evidence", rowsOf], control: ["controls", "control/controls", rowsOf], objective: ["objectives", "control/objectives", rowsOf],
  risk: ["risks", "plan/risks", (d) => rowsOf(objOf(d).risks)], procedure: ["procedures", "knowledge/procedures", (d) => rowsOf(objOf(d).procedures)],
  observation: ["observations", "knowledge/observations", rowsOf], interview: ["interviews", "knowledge/interviews", rowsOf], finding: ["findings", "control/lotf/findings", rowsOf], test: ["tests", "control/lotc/tests-index", rowsOf],
};

/** Intitulé réel d'un objet lié (jamais « Contrôle 1 ») : lit la même liste que le panneau, partagée par le cache. */
function useTitle(kind: Kind, id: string): string | null {
  const { base } = useProvenance();
  const spec = LISTS[kind];
  const q = useQuery({ queryKey: ["prov", base, spec?.[0] ?? "none"], queryFn: () => api(`${base}/${spec?.[1]}`, any), enabled: !!base && !!spec, staleTime: 15_000, retry: false });
  const x = spec ? spec[2](q.data).find((r) => r.id === id) : undefined;
  return x ? txt(x.title) : null;
}

/** Lien vers le panneau : ouvre la provenance sans quitter l'écran ni perdre la saisie en cours. */
export function ProvLink({ kind, id, children, className }: { kind: Kind; id: string; children?: ReactNode; className?: string }) {
  const { open } = useProvenance();
  const title = useTitle(kind, id);
  return <button type="button" className={cn("text-left text-navy-700 underline decoration-dotted underline-offset-2 hover:decoration-solid", className)} onClick={() => open({ kind, id, label: title ?? undefined })}>{title ?? children ?? KIND_LABEL[kind]}</button>;
}

const MIN = 340;
const MAX = 720;

export function ProvenanceProvider({ children }: { children: ReactNode }) {
  const [stack, setStack] = useState<Ref[]>([]);
  const [width, setWidth] = useState(420);
  const trigger = useRef<HTMLElement | null>(null);
  const open = useCallback((r: Ref) => {
    if (!trigger.current && document.activeElement instanceof HTMLElement && document.activeElement !== document.body) trigger.current = document.activeElement; // pour rendre le focus à la fermeture
    setStack((s) => (s.length && s[s.length - 1].kind === r.kind && s[s.length - 1].id === r.id ? s : [...s, r]));
  }, []);
  const close = useCallback(() => {
    setStack([]);
    const el = trigger.current; trigger.current = null;
    if (el && document.contains(el)) requestAnimationFrame(() => el.focus());
  }, []);
  const current = stack.length ? stack[stack.length - 1] : null;
  useEffect(() => {
    document.body.style.paddingRight = current ? `${width}px` : "";
    return () => { document.body.style.paddingRight = ""; };
  }, [current, width]);
  const { base } = useMission();
  const value = useMemo(() => ({ open, close, current, base }), [open, close, current, base]);
  return (
    <ProvContext.Provider value={value}>
      {children}
      {current && <ProvenancePanel stack={stack} width={width} setWidth={setWidth} back={() => setStack((s) => s.slice(0, -1))} open={open} close={close} />}
    </ProvContext.Provider>
  );
}

function useIndex(base: string | null, enabled: boolean) {
  const useGet = (key: string, path: string) => useQuery({ queryKey: ["prov", base, key], queryFn: () => api(`${base}/${path}`, any), enabled: enabled && !!base, staleTime: 15_000, retry: false });
  const evidence = useGet("evidence", "knowledge/evidence");
  const controls = useGet("controls", "control/controls");
  const objectives = useGet("objectives", "control/objectives");
  const risks = useGet("risks", "plan/risks");
  const procedures = useGet("procedures", "knowledge/procedures");
  const observations = useGet("observations", "knowledge/observations");
  const interviews = useGet("interviews", "knowledge/interviews");
  const findings = useGet("findings", "control/lotf/findings");
  const tests = useGet("tests", "control/lotc/tests-index");
  const history = useGet("history", "control/lotg/evidence-history");
  const alerts = useGet("alerts", "control/lotg/evidence-alerts");
  const reviews = useGet("reviews", "control/lotg/evidence-reviews");
  const loading = [evidence, controls, objectives, risks, procedures, observations, interviews, findings, tests, history, alerts].some((q) => q.isLoading);
  return {
    loading,
    evidence: rowsOf(evidence.data), controls: rowsOf(controls.data), objectives: rowsOf(objectives.data), risks: rowsOf(objOf(risks.data).risks),
    procedures: rowsOf(objOf(procedures.data).procedures), observations: rowsOf(observations.data), interviews: rowsOf(interviews.data), findings: rowsOf(findings.data), tests: rowsOf(tests.data),
    history: rowsOf(history.data), problems: rowsOf(objOf(alerts.data).problems), reviews: rowsOf(reviews.data),
  };
}
type Index = ReturnType<typeof useIndex>;

type Node = { title: string; subtitle?: string; state?: { label: string; tone: Tone }; facts: [string, unknown][]; links: Ref[]; found: boolean; evidenceId?: string; documentId?: string | null; history: { label: string; sub?: string }[]; review?: string };

function ref(kind: Kind, id: string, label?: string): Ref { return { kind, id, label }; }

function resolve(r: Ref, ix: Index): Node {
  const by = (list: Row[], id: string) => list.find((x) => x.id === id);
  const links: Ref[] = [];
  const add = (kind: Kind, list: Row[], ids: string[], key = "title") => ids.forEach((i) => { const x = by(list, i); if (x) links.push(ref(kind, i, txt(x[key]) ?? undefined)); });
  const reverse = (kind: Kind, list: Row[], field: string, id: string, key = "title") => list.forEach((x) => { if (idsOf(x[field]).includes(id)) links.push(ref(kind, String(x.id), txt(x[key]) ?? undefined)); });
  const missing: Node = { title: r.label ?? "Élément introuvable", found: false, facts: [], links: [], history: [] };
  if (r.kind === "evidence") {
    const e = by(ix.evidence, r.id);
    if (!e) return { ...missing, title: r.label ?? "Preuve supprimée ou inaccessible", subtitle: "Cette preuve n'est plus dans le dossier. Les travaux qui la citent restent signalés." };
    (idsOf((e.links as Row[] | undefined)?.map((l) => l.id))).forEach((i) => {
      const l = (e.links as Row[]).find((x) => x.id === i)!;
      const k = String(l.kind) as Kind;
      const src = k === "interview" ? ix.interviews : k === "observation" ? ix.observations : k === "procedure" ? ix.procedures : [];
      const x = by(src, i);
      if (x) links.push(ref(k, i, txt(x.title) ?? undefined));
    });
    reverse("control", ix.controls, "evidence_ids", r.id); reverse("objective", ix.objectives, "evidence_ids", r.id); reverse("finding", ix.findings, "evidence_ids", r.id, "title");
    reverse("observation", ix.observations, "evidence_ids", r.id); reverse("procedure", ix.procedures, "evidence_ids", r.id);
    ix.interviews.forEach((iv) => { if (rowsOf(iv.questions).some((q) => idsOf(q.evidence_ids).includes(r.id))) links.push(ref("interview", String(iv.id), txt(iv.title) ?? undefined)); });
    ix.tests.forEach((t) => { if (rowsOf(t.exceptions).some((x) => idsOf(x.evidence_ids).includes(r.id))) links.push(ref("test", String(t.id), txt(t.title) ?? undefined)); });
    const hist = rowsOf(ix.history.find((h) => h.evidence_id === r.id)?.versions);
    const prob = ix.problems.filter((p) => p.evidence_id === r.id);
    return {
      found: true, title: String(e.title), subtitle: "Preuve du dossier", evidenceId: r.id, documentId: txt(e.document_id),
      state: prob.length ? { label: "Alerte : preuve modifiée ou indisponible", tone: "attention" } : { label: String(e.status) === "unverified" ? "Non vérifiée" : String(e.status), tone: "neutral" },
      facts: [["Nature", e.source_type], ["Date de la preuve", e.evidence_date], ["Source", e.source_person], ["Recueillie par", e.collector], ["Document", e.document_name], ["Version du document", e.document_version], ["Page", e.page_ref], ["Limites", e.limits], ["Description", e.description]],
      links, history: hist.map((v) => ({ label: `v${String(v.seq)} — ${String(v.label)}`, sub: txt(v.detected_at) ?? undefined })),
    };
  }
  if (r.kind === "control") {
    const c = by(ix.controls, r.id); if (!c) return missing;
    add("risk", ix.risks, idsOf(c.risk_ids)); add("objective", ix.objectives, idsOf(c.objective_ids)); add("evidence", ix.evidence, idsOf(c.evidence_ids));
    ix.tests.forEach((t) => { if (t.control_id === r.id) links.push(ref("test", String(t.id), txt(t.title) ?? undefined)); });
    reverse("finding", ix.findings, "control_ids", r.id);
    return { found: true, title: String(c.title), subtitle: `Contrôle · version ${String(c.version)}`, state: { label: String(c.review_state_label ?? c.review_state), tone: c.review_state === "validated" ? "ok" : "neutral" },
      facts: [["Type", c.control_type_label], ["Mode d'exécution", c.execution_mode_label], ["Fréquence", c.frequency], ["Déclenchement", c.trigger], ["Description", c.description], ["Documents attendus", idsOf(c.expected_documents).join(" ; ") || null], ["Limites", c.limits]],
      links, history: rowsOf(c.history).map((h) => ({ label: `v${String(h.version ?? "?")} — ${String(h.reason ?? h.action ?? "modification")}`, sub: txt(h.at) ?? undefined })), review: txt(c.review_note) ?? undefined };
  }
  if (r.kind === "risk") {
    const k = by(ix.risks, r.id); if (!k) return missing;
    add("objective", ix.objectives, idsOf(k.objective_ids)); reverse("control", ix.controls, "risk_ids", r.id); reverse("finding", ix.findings, "risk_ids", r.id);
    return { found: true, title: String(k.title), subtitle: "Risque (planification)", state: { label: `Inhérent : ${String(k.inherent_level ?? "non apprécié")}`, tone: k.inherent_level === "high" ? "error" : "neutral" },
      facts: [["Cycle", k.cycle_key], ["Catégorie", k.category_label], ["Assertions", idsOf(k.assertions).join(", ") || null], ["Risque lié au contrôle", k.control_level], ["Description", k.description], ["Justification", k.rationale]], links, history: [] };
  }
  if (r.kind === "objective") {
    const o = by(ix.objectives, r.id); if (!o) return missing;
    add("risk", ix.risks, idsOf(o.risk_ids)); reverse("control", ix.controls, "objective_ids", r.id); add("evidence", ix.evidence, idsOf(o.evidence_ids));
    return { found: true, title: String(o.title), subtitle: "Objectif de contrôle", state: { label: String(o.status_label ?? o.status), tone: "neutral" }, facts: [["Assertions", idsOf(o.assertion_labels).join(", ") || null], ["Description", o.description], ["Justification", o.rationale], ["Décidé par", o.decided_by]], links,
      history: rowsOf(o.history).map((h) => ({ label: String(h.reason ?? h.action ?? "modification"), sub: txt(h.at) ?? undefined })) };
  }
  if (r.kind === "procedure") {
    const p = by(ix.procedures, r.id); if (!p) return missing;
    add("evidence", ix.evidence, idsOf(p.evidence_ids));
    return { found: true, title: String(p.title), subtitle: `Procédure · version ${String(p.version ?? "?")}`, state: { label: String(p.status_label ?? p.status), tone: "neutral" }, facts: [["Objet", p.objective], ["Cycle", p.cycle_key], ["Manuel", p.manual_ref], ["En vigueur depuis", p.effective_on], ["Étapes", rowsOf(p.steps).length || null]], links, history: rowsOf(p.history).map((h) => ({ label: `v${String(h.version ?? "?")}`, sub: txt(h.at) ?? undefined })) };
  }
  if (r.kind === "interview") {
    const iv = by(ix.interviews, r.id); if (!iv) return missing;
    const qs = rowsOf(iv.questions);
    qs.forEach((q) => add("evidence", ix.evidence, idsOf(q.evidence_ids)));
    return { found: true, title: String(iv.title), subtitle: "Entretien", state: { label: String(iv.status), tone: "neutral" }, facts: [["Objectif", iv.objective], ["Date prévue", iv.planned_date], ["Date réelle", iv.actual_date], ["Questions répondues", `${qs.filter((q) => q.answer).length} / ${qs.length}`], ["Documents demandés", idsOf(iv.documents_requested).join(" ; ") || null]], links, history: [] };
  }
  if (r.kind === "observation") {
    const o = by(ix.observations, r.id); if (!o) return missing;
    add("evidence", ix.evidence, idsOf(o.evidence_ids));
    return { found: true, title: String(o.title), subtitle: "Observation", state: { label: String(o.comparison), tone: o.comparison === "divergence" ? "error" : "neutral" }, facts: [["Pratique attendue", o.expected_practice], ["Pratique déclarée", o.declared_practice], ["Pratique observée", o.observed_practice], ["Explication", o.comparison_note], ["Limites", o.limits]], links, history: [] };
  }
  if (r.kind === "test") {
    const t = by(ix.tests, r.id); if (!t) return missing;
    if (t.control_id) { const c = by(ix.controls, String(t.control_id)); if (c) links.push(ref("control", String(c.id), String(c.title))); }
    add("risk", ix.risks, idsOf(t.risk_ids));
    rowsOf(t.exceptions).forEach((x) => links.push(ref("exception", String(x.id), `Exception ${String(x.item_ref)}`)));
    return { found: true, title: String(t.title), subtitle: "Test de conformité", state: { label: String(t.conclusion_label ?? t.conclusion), tone: "neutral" }, facts: [["Objectif", t.objective], ["Période", `${String(t.period_from ?? "?")} → ${String(t.period_to ?? "?")}`], ["État du travail", t.work_state_label], ["Limites", t.limits]], links,
      history: [] };
  }
  if (r.kind === "exception") {
    for (const t of ix.tests) {
      const x = rowsOf(t.exceptions).find((e) => e.id === r.id);
      if (!x) continue;
      links.push(ref("test", String(t.id), String(t.title))); add("evidence", ix.evidence, idsOf(x.evidence_ids)); add("risk", ix.risks, idsOf(x.risk_ids));
      return { found: true, title: `Exception sur ${String(x.item_ref)}`, subtitle: "Exception d'un test de conformité", state: { label: String(x.decision_label ?? x.decision), tone: x.decision === "open" ? "attention" : "neutral" },
        facts: [["Valeur attendue", x.expected_value], ["Valeur constatée", x.observed_value], ["Explication", x.explanation], ["Cause", x.cause], ["Effet", x.effect], ["Décision", x.decision_note]], links, history: rowsOf(x.history).map((h) => ({ label: String(h.action ?? h.reason ?? "modification"), sub: txt(h.at) ?? undefined })) };
    }
    return missing;
  }
  if (r.kind === "finding") {
    const f = by(ix.findings, r.id); if (!f) return missing;
    add("control", ix.controls, idsOf(f.control_ids)); add("risk", ix.risks, idsOf(f.risk_ids)); add("evidence", ix.evidence, idsOf(f.evidence_ids));
    return { found: true, title: String(f.title), subtitle: `Constat ${String(f.ref ?? "")}`, state: { label: String(f.qualification_label ?? f.qualification), tone: f.severity === "high" ? "error" : "neutral" },
      facts: [["Critère", f.criterion], ["Condition", f.condition], ["Cause", f.cause_label], ["Effet", f.effect], ["Sévérité", f.severity_label], ["Communication", f.communication_label], ["Revue", f.review_label]], links, history: [], review: txt(f.review_note) ?? undefined };
  }
  return missing;
}

function dedupe(links: Ref[]) { const seen = new Set<string>(); return links.filter((l) => { const k = `${l.kind}:${l.id}`; if (seen.has(k)) return false; seen.add(k); return true; }); }

function ProvenancePanel({ stack, width, setWidth, back, open, close }: { stack: Ref[]; width: number; setWidth: (w: number) => void; back: () => void; open: (r: Ref) => void; close: () => void }) {
  const { base, author, current: mission } = useMission();
  const { active } = useOrg();
  const ix = useIndex(base, true);
  const cur = stack[stack.length - 1];
  const node = useMemo(() => resolve(cur, ix), [cur, ix]);
  const drag = useRef(false);
  const panelRef = useRef<HTMLElement>(null);
  useEffect(() => { panelRef.current?.focus(); }, [cur.kind, cur.id]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") close(); };
    const move = (e: PointerEvent) => { if (drag.current) setWidth(Math.min(MAX, Math.max(MIN, window.innerWidth - e.clientX))); };
    const up = () => { drag.current = false; };
    window.addEventListener("keydown", onKey); window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
  }, [close, setWidth]);
  const canWrite = mission?.status === "open" && !!author.trim();
  const problems = node.evidenceId ? ix.problems.filter((p) => p.evidence_id === node.evidenceId) : [];
  const reviews = node.evidenceId ? ix.reviews.filter((x) => x.evidence_id === node.evidenceId) : [];
  const links = dedupe(node.links);
  return (
    <aside ref={panelRef} tabIndex={-1} role="complementary" aria-label="Provenance" style={{ width }} className="fixed bottom-0 right-0 top-11 z-30 flex flex-col border-l border-navy-200 bg-white outline-none" data-testid="prov-sidepanel">
      <div role="separator" aria-orientation="vertical" aria-label="Redimensionner le panneau" tabIndex={0} onPointerDown={() => { drag.current = true; }}
        onKeyDown={(e) => { if (e.key === "ArrowLeft") setWidth(Math.min(MAX, width + 20)); if (e.key === "ArrowRight") setWidth(Math.max(MIN, width - 20)); }}
        className="absolute left-0 top-0 h-full w-1.5 -translate-x-1/2 cursor-col-resize hover:bg-navy-300 focus-visible:bg-navy-300" />
      <header className="flex items-start gap-2 border-b border-navy-200 bg-navy-50 px-3 py-2">
        {stack.length > 1 && <button type="button" onClick={back} className="shrink-0 rounded border border-slate-300 bg-white px-2 py-0.5 text-xs">← Retour</button>}
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Provenance · {KIND_LABEL[cur.kind]}</p>
          <h2 className="text-sm font-semibold text-navy-900">{node.title}</h2>
          {node.found && node.subtitle && <p className="text-xs text-slate-600">{node.subtitle}</p>}
        </div>
        <button type="button" onClick={close} className="shrink-0 rounded px-2 py-0.5 text-xs text-slate-600 hover:bg-white">Fermer (Échap)</button>
      </header>
      <div className="flex-1 space-y-4 overflow-y-auto px-3 py-3 text-sm">
        {ix.loading && <p role="status" className="text-xs text-slate-500">Chargement des liens…</p>}
        {!node.found && !ix.loading && <p className="rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900">{node.subtitle ?? "Cet élément est introuvable : il a peut-être été supprimé. Aucune information n'est inventée."}</p>}
        {node.state && <Pill tone={node.state.tone}>{node.state.label}</Pill>}
        {problems.length > 0 && (
          <section aria-label="Alertes de la preuve" className="space-y-2" data-testid="prov-alerts">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-amber-900">Alertes : réexamen explicite requis</h3>
            <p className="text-xs text-slate-600">Consulter cette fiche ou enregistrer un travail n&apos;acquitte jamais une alerte. Seule une décision motivée ci-dessous le fait.</p>
            {base && problems.map((p) => <AlertRow key={`${String(p.holder_id)}-${String(p.evidence_id)}`} base={base} p={p} canWrite={canWrite} who={author.trim()} />)}
          </section>
        )}
        {node.found && node.facts.length > 0 && (
          <section aria-label="Informations">
            <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Informations</h3>
            <dl className="space-y-1.5">
              {node.facts.map(([k, v]) => { const t = txt(v); return (
                <div key={k}><dt className="text-xs text-slate-500">{k}</dt><dd className={t ? "text-slate-900" : "text-xs italic text-amber-800"}>{t ?? "Inconnu"}</dd></div>
              ); })}
            </dl>
          </section>
        )}
        {node.documentId && active && <DocPreview orgId={active.id} id={node.documentId} />}
        {links.length > 0 && (
          <section aria-label="Objets liés">
            <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Objets liés ({links.length})</h3>
            <ul className="space-y-1">
              {links.map((l) => <li key={`${l.kind}:${l.id}`} className="flex gap-2 text-sm"><span className="w-28 shrink-0 text-xs text-slate-500">{KIND_LABEL[l.kind]}</span><button type="button" className="text-left text-navy-700 underline decoration-dotted hover:decoration-solid" onClick={() => open(l)}>{l.label ?? l.id}</button></li>)}
            </ul>
          </section>
        )}
        {node.found && links.length === 0 && <p className="text-xs italic text-slate-500">Aucun objet lié trouvé dans le dossier.</p>}
        {node.history.length > 0 && (
          <section aria-label="Versions et historique">
            <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Versions et historique</h3>
            <HistoryPanel items={node.history} />
          </section>
        )}
        {reviews.length > 0 && (
          <section aria-label="Réexamens">
            <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Réexamens enregistrés</h3>
            <ul className="space-y-1">{reviews.map((x, i) => <li key={i} className="text-xs">{String(x.decision_label ?? x.decision)} — {String(x.author)} <span className="text-slate-500">{String(x.created_at ?? "").slice(0, 16)}</span><br />{String(x.justification ?? "")}</li>)}</ul>
          </section>
        )}
        {node.review && <section aria-label="Revue"><h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Note de revue</h3><p className="text-xs">{node.review}</p></section>}
      </div>
    </aside>
  );
}

/** Aperçu d'un document déjà présent dans le dossier (aucune nouvelle bibliothèque) : image ou PDF ; sinon téléchargement. */
function DocPreview({ orgId, id }: { orgId: string; id: string }) {
  const meta = useQuery({ queryKey: ["prov-doc", orgId, id], queryFn: () => api(`/organizations/${orgId}/documents/${id}`, any), retry: false });
  const m = objOf(meta.data);
  const name = txt(m.original_name ?? m.filename ?? m.name ?? m.title) ?? "document";
  const url = `${API_BASE}/organizations/${orgId}/documents/${id}/file`;
  const mime = txt(m.mime) ?? "";
  const kind = /^image\//.test(mime) || /\.(png|jpe?g|gif|webp)$/i.test(name) ? "img" : mime === "application/pdf" || /\.pdf$/i.test(name) ? "pdf" : "other";
  return (
    <section aria-label="Document">
      <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Document</h3>
      {kind === "img" && <img src={url} alt={name} className="max-h-64 w-full rounded border border-slate-200 object-contain" />}
      {kind === "pdf" && <iframe title={`Aperçu de ${name}`} src={url} className="h-72 w-full rounded border border-slate-200" />}
      {kind === "other" && <p className="text-xs text-slate-600">Aperçu non disponible pour ce format.</p>}
      <a className="text-xs text-navy-700 underline" href={url} target="_blank" rel="noreferrer">Ouvrir {name}</a>
    </section>
  );
}

/**
 * Recherche dans les objets de la mission (référence, intitulé, cycle) : ouvre le résultat dans le panneau de provenance. Les listes ne
 * sont chargées qu'au premier usage ; la clé de cache contient la mission, donc aucune donnée d'une autre mission n'est jamais proposée.
 */
export function MissionSearch() {
  const { base, open } = useProvenance();
  const [q, setQ] = useState("");
  const [armed, setArmed] = useState(false);
  const ix = useIndex(base, armed);
  const needle = q.trim().toLowerCase();
  const hits = useMemo(() => {
    if (needle.length < 2) return [] as Ref[];
    const out: Ref[] = [];
    const scan = (kind: Kind, list: Row[], extra: (x: Row) => string = () => "") => list.forEach((x) => {
      const title = txt(x.title) ?? "";
      if (`${txt(x.ref) ?? ""} ${title} ${extra(x)}`.toLowerCase().includes(needle)) out.push({ kind, id: String(x.id), label: `${txt(x.ref) ? `${String(x.ref)} — ` : ""}${title}` });
    });
    scan("finding", ix.findings); scan("control", ix.controls, (x) => idsOf(x.cycle_keys).join(" ")); scan("risk", ix.risks, (x) => String(x.cycle_key ?? "")); scan("test", ix.tests);
    scan("evidence", ix.evidence, (x) => String(x.document_name ?? "")); scan("procedure", ix.procedures); scan("interview", ix.interviews); scan("observation", ix.observations); scan("objective", ix.objectives);
    return out.slice(0, 14);
  }, [needle, ix]);
  return (
    <div className="relative">
      <input
        type="search" aria-label="Rechercher dans la mission" placeholder="Rechercher (réf., intitulé, cycle)…" value={q}
        onFocus={() => setArmed(true)} onChange={(e) => { setArmed(true); setQ(e.target.value); }} onKeyDown={(e) => { if (e.key === "Escape") setQ(""); }}
        className="h-8 w-40 rounded-md border border-slate-300 bg-white px-2 text-xs focus-visible:outline-2 focus-visible:outline-navy-600"
      />
      {needle.length >= 2 && (
        <ul role="listbox" aria-label="Résultats" className="absolute right-0 z-40 mt-1 max-h-80 w-96 overflow-y-auto rounded-md border border-slate-200 bg-white p-1 shadow-md">
          {ix.loading && <li className="px-2 py-1 text-xs text-slate-500">Chargement…</li>}
          {!ix.loading && hits.length === 0 && <li className="px-2 py-1 text-xs text-slate-500">Aucun résultat.</li>}
          {hits.map((h) => (
            <li key={`${h.kind}:${h.id}`} role="option" aria-selected={false}>
              <button type="button" className="flex w-full items-baseline gap-2 rounded px-2 py-1 text-left text-sm hover:bg-slate-100" onClick={() => { open(h); setQ(""); }}>
                <span className="w-24 shrink-0 text-[11px] text-slate-500">{KIND_LABEL[h.kind]}</span><span className="truncate">{h.label}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
