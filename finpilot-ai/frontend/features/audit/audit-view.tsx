"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { OrgGate } from "@/components/org-gate";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle, PageHeader } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { api } from "@/lib/api";
import { auditEngagementSchema, type AuditEngagement } from "@/lib/schemas";
import { money } from "./common";
import { FindingsTab, MisstatementsTab } from "./findings-tabs";
import { LeadTab } from "./lead-tab";
import { ControlsTab, FollowupTab, KnowledgeTab, PhaseStrip } from "./method-tabs";
import { PlanningTab } from "./planning-tab";
import { ProgramTab } from "./program-tab";
import { SummaryTab } from "./summary-tab";
import { WorkTab } from "./work-tab";

const DISCLAIMER =
  "Outil d'aide à l'audit : les tests dépistent des points à examiner ; seules les conclusions saisies par l'auditeur engagent la mission. Aucune assurance ni conformité réglementaire n'est affirmée ; seuils de travail non normatifs.";

// Onglets dans l'ordre de la démarche en 7 étapes ; le numéro de l'étape est le 3e élément.
const TABS = [
  ["planning", "Planification", 1],
  ["knowledge", "Prise de connaissance", 2],
  ["controls", "Contrôle interne", 3],
  ["lead", "Feuilles maîtresses", 4],
  ["program", "Programme", 4],
  ["work", "Travaux et échantillons", 4],
  ["misstatements", "Anomalies", 5],
  ["findings", "Points d'audit", 5],
  ["summary", "Synthèse", 6],
  ["followup", "Suivi des recommandations", 7],
] as const;
type Tab = (typeof TABS)[number][0];

export function AuditView() {
  return (
    <div>
      <PageHeader
        title="Audit"
        subtitle="Démarche en 7 étapes : planification, prise de connaissance, contrôle interne, tests d'audit, analyse des constats, rapport, suivi des recommandations."
      />
      <p className="mb-4 rounded-md bg-slate-50 p-3 text-xs text-slate-600">{DISCLAIMER}</p>
      <OrgGate>{(org) => <Missions key={org.id} orgId={org.id} />}</OrgGate>
    </div>
  );
}

function Missions({ orgId }: { orgId: string }) {
  const qc = useQueryClient();
  const [sel, setSel] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ["audits", orgId],
    queryFn: () => api(`/organizations/${orgId}/audits`, z.array(auditEngagementSchema)),
  });
  const current = list.data?.find((e) => e.id === sel) ?? null;
  const reload = () => qc.invalidateQueries({ queryKey: ["audits", orgId] });
  return (
    <div className="space-y-4">
      {list.isLoading && <Loading />}
      {list.error != null && <ErrorBox error={list.error} />}
      {list.data && list.data.length === 0 && <EmptyBox>Aucune mission. Créez-en une ci-dessous.</EmptyBox>}
      {list.data && list.data.length > 0 && (
        <Card>
          <CardTitle>Missions</CardTitle>
          <ul className="space-y-1 text-sm">
            {list.data.map((e) => (
              <li key={e.id}>
                <button className={`underline ${e.id === sel ? "font-semibold" : ""}`} onClick={() => setSel(e.id)}>{e.title}</button>{" "}
                <span className="text-xs text-slate-500">{e.date_from} → {e.date_to} · seuil {money(e.materiality)}</span>{" "}
                <Badge tone={e.status === "closed" ? "neutral" : "info"}>{e.status === "closed" ? "Clôturée" : "Ouverte"}</Badge>
              </li>
            ))}
          </ul>
        </Card>
      )}
      {current ? (
        <Engagement key={current.id} orgId={orgId} e={current} onChanged={reload} />
      ) : (
        <NewEngagement orgId={orgId} onCreated={(e) => { setSel(e.id); reload(); }} />
      )}
      {current && <button className="text-xs underline" onClick={() => setSel(null)}>Nouvelle mission…</button>}
    </div>
  );
}

function NewEngagement({ orgId, onCreated }: { orgId: string; onCreated: (e: AuditEngagement) => void }) {
  const [f, setF] = useState({ title: "", date_from: "", date_to: "", currency: "XOF", materiality: "", materiality_basis: "", created_by: "" });
  const set = (k: keyof typeof f) => (ev: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: ev.target.value });
  const create = useMutation({
    mutationFn: () => api(`/organizations/${orgId}/audits`, auditEngagementSchema, { json: f }),
    onSuccess: onCreated,
  });
  const ok = Object.values(f).every((v) => v.trim()) && Number(f.materiality) > 0;
  return (
    <Card>
      <CardTitle>Nouvelle mission</CardTitle>
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="text-xs text-slate-600">Intitulé<input className={fieldClass} value={f.title} onChange={set("title")} /></label>
        <label className="text-xs text-slate-600">Début<input type="date" className={fieldClass} value={f.date_from} onChange={set("date_from")} /></label>
        <label className="text-xs text-slate-600">Fin<input type="date" className={fieldClass} value={f.date_to} onChange={set("date_to")} /></label>
        <label className="text-xs text-slate-600">Devise<input className={fieldClass} maxLength={3} value={f.currency} onChange={set("currency")} /></label>
        <label className="text-xs text-slate-600">Seuil de signification provisoire (saisi)<input inputMode="decimal" className={fieldClass} value={f.materiality} onChange={set("materiality")} /></label>
        <label className="text-xs text-slate-600">Auditeur<input className={fieldClass} value={f.created_by} onChange={set("created_by")} /></label>
      </div>
      <label className="mt-3 block text-xs text-slate-600">
        Justification du seuil provisoire (il pourra être recalculé à partir d&apos;un repère dans la planification)
        <textarea className="mt-1 min-h-16 w-full rounded-md border border-slate-300 p-2 text-sm" value={f.materiality_basis} onChange={set("materiality_basis")} />
      </label>
      <div className="mt-3"><Button disabled={!ok || create.isPending} onClick={() => create.mutate()}>Créer la mission</Button></div>
      {create.error != null && <div className="mt-2"><ErrorBox error={create.error} /></div>}
    </Card>
  );
}

function Engagement({ orgId, e, onChanged }: { orgId: string; e: AuditEngagement; onChanged: () => void }) {
  const qc = useQueryClient();
  const base = `/organizations/${orgId}/audits/${e.id}`;
  const open = e.status === "open";
  const [tab, setTab] = useState<Tab>("summary");
  const [author, setAuthor] = useState(e.created_by);
  const changed = () => {
    onChanged();
    qc.invalidateQueries({ queryKey: ["audit-dashboard", base] });
    qc.invalidateQueries({ queryKey: ["audit-lead", base] });
    qc.invalidateQueries({ queryKey: ["audit-phases", base] });
  };
  return (
    <div className="space-y-4">
      <Card>
        <CardTitle hint={open ? "Ouverte" : `Clôturée par ${e.closed_by}`}>{e.title}</CardTitle>
        <p className="text-sm">
          {e.date_from} → {e.date_to} · {e.currency} · seuil global <strong>{money(e.materiality)}</strong>
          {e.performance_materiality ? <> · seuil de travail <strong>{money(e.performance_materiality)}</strong></> : " · seuils non planifiés"}
        </p>
        {open && (
          <label className="mt-2 block max-w-xs text-xs text-slate-600">Intervenant (nom enregistré sur les travaux)
            <input className={fieldClass} value={author} onChange={(ev) => setAuthor(ev.target.value)} />
          </label>
        )}
      </Card>
      <PhaseStrip base={base} onGo={(n) => setTab(TABS.find((t) => t[2] === n)![0])} />
      <div role="tablist" aria-label="Mission" className="flex flex-wrap gap-1 border-b border-slate-200">
        {TABS.map(([k, label]) => (
          <button
            key={k}
            role="tab"
            aria-selected={tab === k}
            className={`rounded-t-md px-3 py-1.5 text-sm ${tab === k ? "border border-b-white border-slate-200 bg-white font-semibold" : "text-slate-600 hover:text-slate-900"}`}
            onClick={() => setTab(k)}
          >
            {label}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        {tab === "summary" && <SummaryTab base={base} e={e} onChanged={changed} />}
        {tab === "planning" && <PlanningTab base={base} open={open} onSaved={changed} />}
        {tab === "lead" && <LeadTab base={base} open={open} author={author} />}
        {tab === "program" && <ProgramTab base={base} open={open} author={author} />}
        {tab === "work" && <WorkTab base={base} open={open} author={author} />}
        {tab === "misstatements" && <MisstatementsTab base={base} open={open} author={author} />}
        {tab === "findings" && <FindingsTab base={base} open={open} author={author} />}
        {tab === "knowledge" && <KnowledgeTab base={base} open={open} author={author} />}
        {tab === "controls" && <ControlsTab base={base} open={open} author={author} />}
        {tab === "followup" && <FollowupTab base={base} author={author} />}
      </div>
    </div>
  );
}
