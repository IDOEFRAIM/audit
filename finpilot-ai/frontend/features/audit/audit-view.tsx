"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { OrgGate } from "@/components/org-gate";
import { Button } from "@/components/ui/button";
import { Card, CardTitle, PageHeader } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { StatusChip } from "@/components/ui/status";
import { api } from "@/lib/api";
import { useMission } from "@/lib/mission-context";
import { auditEngagementSchema, type AuditEngagement } from "@/lib/schemas";
import { cn } from "@/lib/utils";
import { type Row, loose, money, s as str } from "./common";
import { BankView } from "./bank-view";
import { CycleWorkspace } from "./cycles-workspace";
import { FindingsTab, MisstatementsTab } from "./findings-tabs";
import { ControlsTab, FollowupTab, KnowledgeTab, StepStrip } from "./method-tabs";
import { PlanView } from "./plan-view";
import { ControlView } from "./control-view";
import { UnderstandingView } from "./understanding-view";
import { PlanningTab } from "./planning-tab";
import { RequestsView } from "./requests-view";
import { SummaryTab } from "./summary-tab";
import { VersionsView } from "./versions-view";

const DISCLAIMER =
  "Outil d'aide à l'audit : les tests dépistent des points à examiner ; seules les conclusions saisies par l'auditeur engagent la mission. Aucune assurance ni conformité réglementaire n'est affirmée ; seuils de travail non normatifs.";

export type AuditTab =
  | "plan" | "planning" | "understanding" | "knowledge" | "controls" | "evaluation" | "cycles" | "bank" | "requests" | "versions" | "misstatements" | "findings" | "summary" | "followup";

/** Écrans de la démarche : titre, sous-titre et adresse. Le programme et les travaux sont dans « cycles ». */
export const AUDIT_SCREENS: Record<AuditTab, { title: string; subtitle: string; href: string; phase: number }> = {
  plan: { title: "Dossier de planification", subtitle: "Périmètre, objectifs, risques majeurs, calendrier et équipe : les cinq modules de la planification, reliés entre eux. Les propositions de l'assistant restent à valider.", href: "/audit/plan", phase: 1 },
  planning: { title: "Planification & Seuils", subtitle: "Repère de seuil, seuils de signification et de travail, périodes de balance.", href: "/audit/planification", phase: 1 },
  understanding: { title: "Dossier de prise de connaissance", subtitle: "Étape II : fiche de l'entité, organisation, entretiens, observations, procédures et processus, avec leurs preuves. Le logiciel structure ; l'auditeur observe, juge et valide.", href: "/audit/prise-de-connaissance", phase: 2 },
  knowledge: { title: "Prise de connaissance (notes libres)", subtitle: "Sections rédigées par l'auditeur : activité, organisation, environnement, systèmes, parties liées, audit précédent, risques.", href: "/audit/connaissance", phase: 2 },
  controls: { title: "Contrôle interne", subtitle: "Risques et contrôles saisis par l'auditeur, avec l'appréciation de la conception et du fonctionnement.", href: "/audit/controle-interne", phase: 3 },
  evaluation: { title: "Évaluation du contrôle interne", subtitle: "Étape III (lot A) : objectifs de contrôle, contrôles candidats issus de l'étape II, registre consolidé, matrice des risques et des contrôles et reprise des anciennes saisies. Aucune efficacité n'est évaluée à ce stade.", href: "/audit/evaluation-controle", phase: 3 },
  cycles: { title: "Contrôle des cycles", subtitle: "Cycle et feuille maîtresse à gauche ; programme de travail, feuilles de travail et échantillons du cycle choisi à droite.", href: "/audit/cycles", phase: 4 },
  bank: { title: "Rapprochement bancaire", subtitle: "Relevé de la banque pointé avec le compte 52x du journal : pointages confirmés, éléments expliqués et écarts non expliqués.", href: "/audit/rapprochement", phase: 4 },
  requests: { title: "Pièces & circularisation", subtitle: "Pièces demandées au client (PBC) et confirmations directes des tiers : suivi des réponses, écarts et taux de couverture.", href: "/audit/demandes", phase: 4 },
  versions: { title: "Versions de balance", subtitle: "Écarts entre deux versions des données (V1 contre V2) : comptes créés, supprimés ou modifiés, impact sur le résultat et feuilles de travail à revoir.", href: "/audit/versions", phase: 1 },
  misstatements: { title: "Écarts d'audit", subtitle: "Écarts relevés, effet cumulé sur le résultat et comparaison au seuil de signification.", href: "/audit/ecarts", phase: 5 },
  findings: { title: "Points d'audit", subtitle: "Constats communiqués à la direction et leur statut.", href: "/audit/points", phase: 5 },
  summary: { title: "Synthèse et clôture", subtitle: "Avancement, points bloquants, conclusion et dossier de synthèse (PDF).", href: "/audit/synthese", phase: 6 },
  followup: { title: "Suivi des recommandations", subtitle: "Mise en œuvre des recommandations, y compris après la clôture de la mission.", href: "/audit/suivi", phase: 7 },
};
export function AuditView({ tab }: { tab?: AuditTab }) {
  const screen = tab ? AUDIT_SCREENS[tab] : null;
  return (
    <div>
      <PageHeader
        title={screen?.title ?? "Accueil de la mission"}
        subtitle={tab === "cycles" ? undefined : (screen?.subtitle ?? "Où en est la mission et par où commencer. Le dossier client et la mission active se règlent dans la barre du haut.")}
        info={tab === "cycles" ? <>{screen?.subtitle} {DISCLAIMER}</> : DISCLAIMER}
      />
      <OrgGate>{(org) => <Missions key={org.id} orgId={org.id} tab={tab} />}</OrgGate>
    </div>
  );
}

function Missions({ orgId, tab }: { orgId: string; tab?: AuditTab }) {
  const { missions, current, select, isLoading, reload } = useMission();
  const [creating, setCreating] = useState(false);
  if (isLoading) return <Loading />;

  if (!tab) {
    return (
      <div className="space-y-4">
        {missions.length === 0 && <EmptyBox>Aucune mission. Créez-en une ci-dessous.</EmptyBox>}
        {current && <MissionHome base={`/organizations/${orgId}/audits/${current.id}`} />}
        {missions.length > 0 && <MissionTable missions={missions} sel={current?.id ?? null} onSelect={select} />}
        {creating || missions.length === 0 ? (
          <NewEngagement orgId={orgId} onCreated={(e) => { select(e.id); setCreating(false); reload(); }} />
        ) : (
          <Button variant="outline" onClick={() => setCreating(true)}>Nouvelle mission…</Button>
        )}
      </div>
    );
  }
  if (!current) {
    return (
      <EmptyBox>
        Aucune mission pour ce dossier client.{" "}
        <Link className="font-medium underline" href="/audit">Créer une mission d&apos;audit</Link>.
      </EmptyBox>
    );
  }
  return <Screen key={current.id} orgId={orgId} e={current} tab={tab} />;
}

/** Accueil de la mission : les 5 étapes (les 5 paniers), par où commencer et les chiffres clés. */
function MissionHome({ base }: { base: string }) {
  const router = useRouter();
  const q = useQuery({ queryKey: ["audit-dashboard", base], queryFn: () => api(`${base}/dashboard`, loose) });
  const d = q.data;
  const pr = (d?.procedures ?? {}) as Row;
  const wp = (d?.workpapers ?? {}) as Row;
  const fi = (d?.findings ?? {}) as Row;
  const ms = (d?.misstatements ?? {}) as Row;
  const th = (d?.thresholds ?? {}) as Row;
  const blockers = Array.isArray(d?.blockers) ? (d.blockers as unknown[]).length : 0;
  const tile = (label: string, value: string, sub?: string) => (
    <div className="rounded-lg border border-slate-200 bg-white p-3">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="text-lg font-semibold tabular">{value}</div>
      {sub && <div className="text-xs text-slate-500">{sub}</div>}
    </div>
  );
  return (
    <div className="space-y-4">
      <StepStrip base={base} onGo={(href) => router.push(href)} />
      {d && (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5" data-testid="mission-tiles">
          {tile("Seuil de signification", money(th.overall), `travail ${money(th.performance ?? th.working)}`)}
          {tile("Procédures", `${Number(pr.done ?? 0) + Number(pr.not_applicable ?? 0)}/${str(pr.total, "0")}`, `${str(pr.reviewed, "0")} revue(s)`)}
          {tile("Feuilles de travail", `${str(wp.concluded, "0")}/${str(wp.total, "0")}`, "conclues")}
          {tile("Écarts non corrigés", money(ms.net_effect_result), "effet net sur le résultat")}
          {tile("Points d'audit", str(fi.total, "0"), `${str(fi.high, "0")} à risque élevé`)}
        </div>
      )}
      {d && blockers > 0 && (
        <p className="text-sm text-slate-700">
          {blockers} point(s) bloquant(s) avant la clôture : voir <Link className="font-medium underline" href="/audit/synthese">Synthèse et clôture</Link>.
        </p>
      )}
    </div>
  );
}

function MissionTable({ missions, sel, onSelect }: { missions: AuditEngagement[]; sel: string | null; onSelect: (id: string) => void }) {
  return (
    <Card className="overflow-x-auto">
      <CardTitle>Missions</CardTitle>
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="text-xs text-slate-500">
            <th className="pr-4">Mission</th><th className="pr-4">Période</th><th className="pr-4" data-num>Seuil</th><th className="pl-2">Statut</th><th />
          </tr>
        </thead>
        <tbody>
          {missions.map((e) => (
            <tr key={e.id} className={cn("border-t border-slate-100", e.id === sel && "bg-slate-50")}>
              <td className="pr-4 font-medium">{e.title}</td>
              <td className="pr-4 text-xs text-slate-600">{e.date_from} → {e.date_to}</td>
              <td className="tabular pr-4">{money(e.materiality)}</td>
              <td className="pl-2">
                {e.status === "closed" ? <StatusChip status="validated" label="Clôturée" /> : <StatusChip status="progress" label="Ouverte" />}
              </td>
              <td className="text-right">
                <Button size="sm" variant={e.id === sel ? "primary" : "outline"} onClick={() => onSelect(e.id)}>
                  {e.id === sel ? "Active" : "Activer"}
                </Button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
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

/** Contenu d'un écran de la mission active. L'identité de la mission est dans la barre du haut, pas répétée ici. */
function Screen({ orgId, e, tab }: { orgId: string; e: AuditEngagement; tab: AuditTab }) {
  const qc = useQueryClient();
  const { author, reload } = useMission();
  const base = `/organizations/${orgId}/audits/${e.id}`;
  const open = e.status === "open";
  const changed = () => {
    reload();
    qc.invalidateQueries({ queryKey: ["audit-dashboard", base] });
    qc.invalidateQueries({ queryKey: ["audit-lead", base] });
    qc.invalidateQueries({ queryKey: ["audit-phases", base] });
  };
  return (
    <div className="space-y-4">
      {tab === "summary" && <SummaryTab base={base} e={e} onChanged={changed} />}
      {tab === "plan" && <PlanView base={base} open={open} author={author} />}
      {tab === "planning" && <PlanningTab base={base} open={open} onSaved={changed} />}
      {tab === "cycles" && <CycleWorkspace base={base} open={open} author={author} />}
      {tab === "requests" && <RequestsView base={base} open={open} author={author} />}
      {tab === "versions" && <VersionsView base={base} />}
      {tab === "bank" && <BankView base={base} open={open} author={author} />}
      {tab === "misstatements" && <MisstatementsTab base={base} open={open} author={author} />}
      {tab === "findings" && <FindingsTab base={base} open={open} author={author} />}
      {tab === "understanding" && <UnderstandingView base={base} open={open} author={author} />}
      {tab === "knowledge" && <KnowledgeTab base={base} open={open} author={author} />}
      {tab === "evaluation" && <ControlView base={base} open={open} author={author} />}
      {tab === "controls" && <ControlsTab base={base} open={open} author={author} />}
      {tab === "followup" && <FollowupTab base={base} author={author} />}
    </div>
  );
}
