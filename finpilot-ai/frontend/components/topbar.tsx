"use client";

import { useQuery } from "@tanstack/react-query";
import { Menu, MessageSquare } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ChatView } from "@/features/ai/chat-view";
import { money } from "@/features/audit/common";
import { useMissionSteps } from "@/features/audit/method-tabs";
import { Embedded } from "@/components/ui/card";
import { Drawer } from "@/components/ui/drawer";
import { fieldClass } from "@/components/ui/states";
import { ProgressBar, StatusChip } from "@/components/ui/status";
import { fetchHealth } from "@/lib/api";
import { useMission } from "@/lib/mission-context";
import { useOrg } from "@/lib/org-context";
import { MissionSearch } from "@/components/provenance";
import { cn } from "@/lib/utils";
import { MODE_LABEL, useWorkMode, type WorkMode } from "@/lib/work-mode";

/** Avancement de la mission en 7 étapes, les mêmes que dans le menu. */
function MissionProgress({ base }: { base: string }) {
  const { steps } = useMissionSteps(base);
  if (!steps) return null;
  const done = steps.filter((x) => x.state === "done").length;
  return (
    <div className="flex items-center gap-2" title="Étapes de la démarche terminées (sur 7)">
      <span className="w-24"><ProgressBar done={done} total={steps.length} label="Avancement de la mission" /></span>
      <span className="text-xs font-medium tabular">{done}/{steps.length}</span>
    </div>
  );
}

/** Point de synchronisation avec le serveur d'analyse : vert quand il répond, rouge sinon (le détail n'apparaît qu'en cas de problème). */
function ServerDot() {
  const { isError, isPending } = useQuery({ queryKey: ["health"], queryFn: fetchHealth });
  const label = isPending ? "Connexion au serveur…" : isError ? "Serveur d'analyse injoignable" : "Serveur connecté";
  return (
    <>
      <span
        role="status"
        aria-label={label}
        title={label}
        className={cn("h-2.5 w-2.5 shrink-0 rounded-full", isPending ? "bg-slate-300" : isError ? "bg-red-600" : "bg-emerald-500")}
      />
      {isError && <span role="alert" className="text-xs font-medium text-red-700">Serveur injoignable</span>}
    </>
  );
}

/** Bandeau permanent d'un environnement de démonstration : données fictives, aucune authentification. */
function DemoBanner() {
  const { data } = useQuery({ queryKey: ["health"], queryFn: fetchHealth });
  if (!data?.demo_mode) return null;
  return (
    <div role="note" className="w-full basis-full bg-amber-100 px-3 py-1 text-center text-xs font-medium text-amber-900" data-testid="demo-banner">
      ENVIRONNEMENT DE DÉMONSTRATION — données entièrement fictives · version {data.release ?? "candidate"} · aucune authentification : n&apos;importez AUCUNE donnée réelle ni confidentielle
    </div>
  );
}

/** Barre supérieure unique : dossier client › mission active | période | seuil | avancement, assistant. */
export function Topbar({ onMenu }: { onMenu: () => void }) {
  const { orgs, active, setActiveId } = useOrg();
  const { missions, current, select, base, author, setAuthor } = useMission();
  const [assistant, setAssistant] = useState(false);
  const { mode, setMode } = useWorkMode();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.altKey && !e.ctrlKey && !e.metaKey && e.key.toLowerCase() === "a") {
        e.preventDefault();
        setAssistant((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const sel = cn(fieldClass, "h-8 w-auto max-w-44 text-xs font-medium");
  return (
    <header className="sticky top-0 z-30 flex min-h-11 flex-wrap items-center gap-x-3 gap-y-1 border-b border-slate-200 bg-white px-3 py-1.5">
      <DemoBanner />
      <button
        type="button"
        aria-label="Menu"
        className="rounded-md border border-slate-300 px-2 py-1 text-xs" title="Replier ou afficher le menu"
        onClick={onMenu}
      >
        <Menu aria-hidden className="h-4 w-4" />
      </button>
      <Link href="/audit" className="text-sm font-semibold tracking-tight">FinPilot AI</Link>
      <span aria-hidden="true" className="hidden h-5 w-px bg-slate-200 sm:block" />
      <ServerDot />
      {orgs.length > 0 && (
        <select
          aria-label="Dossier client"
          className={sel}
          value={active?.id ?? ""}
          onChange={(e) => setActiveId(e.target.value)}
        >
          {orgs.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
        </select>
      )}
      {active && (
        <>
          <span aria-hidden="true" className="text-slate-400">›</span>
          {missions.length > 0 && current ? (
            <select aria-label="Mission active" className={sel} value={current.id} onChange={(e) => select(e.target.value)}>
              {missions.map((m) => <option key={m.id} value={m.id}>{m.title}</option>)}
            </select>
          ) : (
            <Link href="/audit" className="text-xs text-slate-600 underline">Aucune mission d&apos;audit</Link>
          )}
        </>
      )}
      {current && (
        <>
          <span className="hidden text-xs text-slate-600 2xl:inline">
            {current.date_from} → {current.date_to}
          </span>
          <span className="hidden text-xs text-slate-600 2xl:inline">
            Seuil global <strong className="tabular text-slate-900">{money(current.materiality)}</strong>
          </span>
          {current.status === "closed" && <StatusChip status="validated" label="Clôturée" />}
          {base && <MissionProgress base={base} />}
        </>
      )}
      <div className="ml-auto flex items-center gap-2">
        {current?.status === "open" && (
          <label className="hidden items-center gap-1 text-xs text-slate-600 2xl:flex xl:flex" title="Nom enregistré comme auteur de vos travaux. Déclaratif : il n'est pas authentifié.">
            <span className="hidden 2xl:inline">Intervenant</span>
            <input
              aria-label="Intervenant (nom enregistré sur les travaux)"
              placeholder="Intervenant" className={cn(fieldClass, "h-8 w-32 text-xs")}
              value={author}
              onChange={(e) => setAuthor(e.target.value)}
            />
          </label>
        )}
        {base && <MissionSearch />}
        <select aria-label="Mode de travail" title="Standard : menu et repères · Grand espace : menu replié · Concentration : menu et repères masqués" className={cn(fieldClass, "h-8 w-auto text-xs")} value={mode} onChange={(e) => setMode(e.target.value as WorkMode)}>
          {(Object.keys(MODE_LABEL) as WorkMode[]).map((m) => <option key={m} value={m}>{MODE_LABEL[m]}</option>)}
        </select>
        <button
          type="button"
          onClick={() => setAssistant(true)}
          title="Poser une question sur vos chiffres (Alt+A)"
          className="inline-flex h-8 items-center gap-1.5 whitespace-nowrap rounded bg-navy-800 px-3 text-xs font-medium text-white hover:bg-navy-700"
        >
          <MessageSquare aria-hidden className="h-3.5 w-3.5" /> Assistant Audit
        </button>
      </div>
      <Drawer open={assistant} title="Assistant Audit" onClose={() => setAssistant(false)}>
        <Embedded>
          <ChatView />
        </Embedded>
      </Drawer>
    </header>
  );
}
