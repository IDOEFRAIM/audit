"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { ErrorBox, fieldClass } from "@/components/ui/states";
import { cn } from "@/lib/utils";
import { InfoTip } from "./ui/info-tip";

/**
 * Design system FinPilot (voir docs/ux/FINPILOT_DESIGN_SYSTEM.md).
 * Couleurs : bleu marine = identité et action principale ; vert = état positif ; orange = attention ; rouge = erreur, blocage, exception.
 * Un composant par besoin : un titre de page, un panneau, un tableau, un état, un rail de navigation contextuelle.
 */

export type Tone = "neutral" | "info" | "ok" | "attention" | "error";

const PILL: Record<Tone, string> = {
  neutral: "bg-slate-100 text-slate-700 ring-slate-200",
  info: "bg-navy-50 text-navy-800 ring-navy-200",
  ok: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  attention: "bg-amber-50 text-amber-900 ring-amber-300",
  error: "bg-red-50 text-red-800 ring-red-300",
};

/** Étiquette d'état métier : texte toujours présent (la couleur ne porte jamais seule l'information). */
export function Pill({ tone = "neutral", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return <span title={title} className={cn("inline-flex items-center whitespace-nowrap rounded px-1.5 py-0.5 text-xs font-medium ring-1 ring-inset", PILL[tone])}>{children}</span>;
}

/** Titre de page : fil d'Ariane (où suis-je ?), titre, une phrase d'aide, actions principales à droite. */
export function PageTitle({ crumbs, title, subtitle, actions, info }: { crumbs?: { label: string; href?: string }[]; title: string; subtitle?: ReactNode; actions?: ReactNode; info?: ReactNode }) {
  return (
    <header className="mb-4 flex flex-wrap items-end justify-between gap-3 border-b border-slate-200 pb-3">
      <div className="min-w-0">
        {crumbs && crumbs.length > 0 && (
          <nav aria-label="Fil d'Ariane" className="mb-1 text-xs text-slate-500">
            {crumbs.map((c, i) => (
              <span key={c.label}>
                {i > 0 && <span aria-hidden className="mx-1.5 text-slate-300">/</span>}
                {c.href ? <Link href={c.href} className="hover:text-navy-700 hover:underline">{c.label}</Link> : <span>{c.label}</span>}
              </span>
            ))}
          </nav>
        )}
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight text-navy-900">{title}{info && <InfoTip>{info}</InfoTip>}</h1>
        {subtitle && <p className="mt-0.5 max-w-3xl text-sm text-slate-600">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

/** Panneau : un bloc d'information avec son titre et ses actions ; remplace la carte arrondie générique. */
export function Panel({ title, aside, actions, children, className, flush }: { title?: string; aside?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; flush?: boolean }) {
  return (
    <section className={cn("rounded-md border border-slate-200 bg-white", className)}>
      {(title || actions) && (
        <div className="flex items-center justify-between gap-2 border-b border-slate-200 px-3 py-2">
          <h2 className="text-sm font-semibold text-navy-900">{title}{aside && <span className="ml-2 text-xs font-normal text-slate-500">{aside}</span>}</h2>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className={flush ? "" : "p-3"}>{children}</div>
    </section>
  );
}

/** Tableau de travail : en-tête fixe, défilement interne, densité compacte, ligne active. */
export function TableShell({ children, maxHeight = "calc(100vh - 20rem)", label }: { children: ReactNode; maxHeight?: string; label?: string }) {
  return (
    <div
      role="region" aria-label={label} tabIndex={0} style={{ maxHeight }}
      className="overflow-auto rounded-md border border-slate-200 bg-white [&_thead_th]:sticky [&_thead_th]:top-0 [&_thead_th]:z-10 [&_thead_th]:border-b [&_thead_th]:border-slate-200 [&_thead_th]:bg-slate-50 [&_thead_th]:px-2 [&_thead_th]:text-left [&_thead_th]:text-xs [&_thead_th]:font-semibold [&_thead_th]:text-slate-600 [&_tbody_td]:px-2 [&_tbody_tr]:border-t [&_tbody_tr]:border-slate-100"
    >
      {children}
    </div>
  );
}

/** État vide : dit pourquoi c'est vide et propose le geste suivant. */
export function EmptyState({ title, hint, action }: { title: string; hint?: ReactNode; action?: ReactNode }) {
  return (
    <div className="rounded-md border border-dashed border-slate-300 bg-white px-4 py-8 text-center">
      <p className="text-sm font-medium text-slate-800">{title}</p>
      {hint && <p className="mx-auto mt-1 max-w-md text-xs text-slate-500">{hint}</p>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}

/** Alerte en ligne : attention (orange), erreur ou blocage (rouge), information (marine). */
export function Notice({ tone = "info", title, children, action }: { tone?: "info" | "attention" | "error" | "ok"; title?: string; children?: ReactNode; action?: ReactNode }) {
  const cls = { info: "border-navy-200 bg-navy-50 text-navy-900", attention: "border-amber-300 bg-amber-50 text-amber-900", error: "border-red-300 bg-red-50 text-red-900", ok: "border-emerald-300 bg-emerald-50 text-emerald-900" }[tone];
  return (
    <div role={tone === "error" ? "alert" : "note"} className={cn("flex flex-wrap items-start justify-between gap-2 rounded-md border px-3 py-2 text-sm", cls)}>
      <div>{title && <p className="font-medium">{title}</p>}{children && <div className={cn(title && "mt-0.5", "text-[13px]")}>{children}</div>}</div>
      {action}
    </div>
  );
}

/** Navigation contextuelle verticale d'un dossier (modules d'une étape) : libellé, état et compteur. */
export type RailItem<K extends string> = { key: K; label: string; count?: number | string; tone?: Tone; hint?: string };
export type RailGroup<K extends string> = { title: string; items: RailItem<K>[] };
export function Rail<K extends string>({ label, groups, value, onChange }: { label: string; groups: RailGroup<K>[]; value: K; onChange: (k: K) => void }) {
  return (
    <nav aria-label={label} className="space-y-3 lg:sticky lg:top-14 lg:self-start">
      {groups.map((g) => (
        <div key={g.title}>
          <p className="px-2 pb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">{g.title}</p>
          <ul>
            {g.items.map((i) => {
              const cur = i.key === value;
              return (
                <li key={i.key}>
                  <button
                    type="button" onClick={() => onChange(i.key)} aria-current={cur ? "page" : undefined} title={i.hint}
                    className={cn("flex w-full items-center justify-between gap-2 border-l-2 px-2 py-1.5 text-left text-sm", cur ? "border-navy-800 bg-navy-50 font-semibold text-navy-900" : "border-transparent text-slate-700 hover:bg-slate-100")}
                  >
                    <span>{i.label}</span>
                    {i.count !== undefined && <span className={cn("rounded px-1.5 text-xs tabular", i.tone === "attention" ? "bg-amber-100 text-amber-900" : i.tone === "error" ? "bg-red-100 text-red-800" : "bg-slate-100 text-slate-600")}>{i.count}</span>}
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

/** Champ avec libellé visible, aide et message d'erreur ; l'inconnu se dit « Inconnu », jamais par un champ vide silencieux. */
export function FormRow({ label, hint, error, required, children }: { label: string; hint?: string; error?: string; required?: boolean; children: ReactNode }) {
  return (
    <label className="block text-sm">
      <span className="mb-0.5 block text-xs font-medium text-slate-700">{label}{required && <span className="text-red-700"> *</span>}</span>
      {children}
      {error ? <span role="alert" className="mt-0.5 block text-xs text-red-700">{error}</span> : hint ? <span className="mt-0.5 block text-xs text-slate-500">{hint}</span> : null}
    </label>
  );
}

/** Panneau latéral ancré : le détail s'ouvre à côté de la liste, qui garde sa position. Échap le ferme. */
export function DockedPanel({ title, subtitle, onClose, children }: { title: string; subtitle?: ReactNode; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <aside aria-label={title} className="rounded-md border border-navy-200 bg-white lg:sticky lg:top-14 lg:max-h-[calc(100vh-4.5rem)] lg:self-start lg:overflow-y-auto">
      <div className="sticky top-0 z-10 flex items-start justify-between gap-2 border-b border-navy-200 bg-navy-50 px-3 py-2">
        <div className="min-w-0">
          <h2 className="truncate text-sm font-semibold text-navy-900">{title}</h2>
          {subtitle && <div className="text-xs text-slate-600">{subtitle}</div>}
        </div>
        <button type="button" onClick={onClose} className="shrink-0 rounded px-2 py-0.5 text-xs text-slate-600 hover:bg-white">Fermer (Échap)</button>
      </div>
      <div className="p-3">{children}</div>
    </aside>
  );
}

/** Prévient d'une perte de saisie quand on quitte la page avec des modifications non enregistrées. */
export function useUnsavedGuard(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return;
    const h = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ""; };
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, [dirty]);
}

// ---------------------------------------------------------------------------------------------------------------------
// Éléments issus de l'ancien kit de l'évaluation du contrôle interne, fusionnés ici (un seul design system).
// ---------------------------------------------------------------------------------------------------------------------
const STAT_TONES: Record<string, string> = {
  neutral: "border-slate-200 bg-white text-slate-700",
  warn: "border-amber-300 bg-amber-50 text-amber-900",
  ok: "border-emerald-300 bg-emerald-50 text-emerald-900",
  info: "border-sky-300 bg-sky-50 text-sky-900",
};

/** Pastille chiffrée : une valeur lisible d'un coup d'œil, avec son libellé. */
export function Stat({ label, value, tone = "neutral", title }: { label: string; value: string | number; tone?: keyof typeof STAT_TONES; title?: string }) {
  return (
    <span title={title} className={`inline-flex items-baseline gap-1.5 rounded-md border px-2.5 py-1 text-xs ${STAT_TONES[tone]}`}>
      <strong className="text-sm font-semibold">{value}</strong>
      {label}
    </span>
  );
}

/** « À savoir » : les rappels de méthode restent accessibles sans encombrer l'écran. */
export function Know({ title = "À savoir", children }: { title?: string; children: React.ReactNode }) {
  return (
    <details className="group rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700">
      <summary className="cursor-pointer select-none font-medium text-slate-700">{title}</summary>
      <div className="mt-1 space-y-1 leading-relaxed">{children}</div>
    </details>
  );
}

export type Choice = { key: string; label: string; hint?: string; min?: number };

/**
 * Décision sur un élément : une action principale visible, les autres dans « Autres décisions ». Le motif apparaît APRÈS le choix,
 * à côté du bouton de validation, avec le nombre de caractères manquants.
 */
export function DecisionBox({ primary, others, minReason = 15, disabled, onDecide, reasonLabel = "Motif" }: {
  primary: Choice; others: Choice[]; minReason?: number; disabled?: boolean; reasonLabel?: string; onDecide: (key: string, reason: string) => void;
}) {
  const [chosen, setChosen] = useState<Choice | null>(null);
  const [menu, setMenu] = useState(false);
  const [reason, setReason] = useState("");
  const min = chosen?.min ?? minReason;
  const need = Math.max(0, min - reason.trim().length);
  const pick = (c: Choice) => { setChosen(c); setMenu(false); setReason(""); };
  if (chosen) {
    return (
      <div className="mt-2 space-y-1 rounded-md border border-slate-300 bg-slate-50 p-2" data-testid="decision-form">
        <p className="text-sm font-medium">{chosen.label}</p>
        {chosen.hint && <p className="text-xs text-slate-600">{chosen.hint}</p>}
        <input className={fieldClass} autoFocus aria-label={reasonLabel} placeholder={`${reasonLabel} (${min} caractères au moins)`} value={reason} onChange={(e) => setReason(e.target.value)} />
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" disabled={disabled || need > 0} onClick={() => { onDecide(chosen.key, reason.trim()); setChosen(null); setReason(""); }}>Valider cette décision</Button>
          <Button size="sm" variant="ghost" onClick={() => setChosen(null)}>Annuler</Button>
          {need > 0 && <span className="text-xs text-slate-500">Encore {need} caractère(s)</span>}
        </div>
      </div>
    );
  }
  return (
    <div className="relative mt-2 flex flex-wrap items-center gap-2">
      <Button size="sm" disabled={disabled} onClick={() => pick(primary)}>{primary.label}</Button>
      {others.length > 0 && (
        <>
          <Button size="sm" variant="outline" aria-expanded={menu} onClick={() => setMenu(!menu)}>Autres décisions ▾</Button>
          {menu && (
            <ul className="absolute left-0 top-full z-10 mt-1 w-72 rounded-md border border-slate-200 bg-white p-1 shadow-lg" role="menu">
              {others.map((c) => (
                <li key={c.key} role="none">
                  <button type="button" role="menuitem" className="block w-full rounded px-2 py-1.5 text-left text-sm hover:bg-slate-100" onClick={() => pick(c)}>
                    {c.label}
                    {c.hint && <span className="block text-xs text-slate-500">{c.hint}</span>}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}

/**
 * Navigation : trois niveaux visuellement distincts, jamais deux rangées du même style.
 *  - niveau 2 (moments d'une étape) : contrôle segmenté plein (`segClass`) ;
 *  - niveau 3 (outils / sections) : onglets soulignés (`tabClass`) ;
 *  - niveau 4 (vues à l'intérieur d'un outil) : contrôle segmenté léger (`SubTabs`).
 */
export const tabClass = (on: boolean) => cn("-mb-px border-b-2 px-0.5 pb-1.5 pt-1 text-[13px]", on ? "border-navy-800 font-semibold text-navy-900" : "border-transparent text-slate-600 hover:border-slate-300 hover:text-slate-900");
export const segClass = (on: boolean) => cn("inline-flex h-7 items-center gap-1.5 rounded px-2.5 text-xs font-medium", on ? "bg-navy-800 text-white" : "text-slate-700 hover:bg-slate-100");

export function SubTabs<K extends string>({ label, tabs, value, onChange }: { label: string; tabs: ReadonlyArray<readonly [K, string, ...unknown[]]>; value: K; onChange: (k: K) => void }) {
  return (
    <div className="inline-flex max-w-full flex-wrap gap-0.5 rounded-md border border-slate-200 bg-white p-0.5" role="tablist" aria-label={label}>
      {tabs.map(([k, l]) => (
        <button key={k} type="button" role="tab" aria-selected={value === k} onClick={() => onChange(k)}
          className={cn("h-6 rounded px-2.5 text-xs", value === k ? "bg-navy-100 font-semibold text-navy-900" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900")}>{l}</button>
      ))}
    </div>
  );
}

/** Chiffres clés : une seule bande à cellules séparées (jamais une mosaïque de cartes). Descriptifs, jamais un score. */
export function KeyFigures({ items, testId }: { items: { label: string; value: ReactNode }[]; testId?: string }) {
  return (
    <dl data-testid={testId} className="grid grid-cols-2 overflow-hidden rounded-md border border-slate-200 bg-slate-200 gap-px sm:grid-cols-3 lg:grid-cols-5">
      {items.map((i) => (
        <div key={i.label} className="bg-white px-3 py-2">
          <dt className="text-xs text-slate-500">{i.label}</dt>
          <dd className="tabular text-base font-semibold text-navy-900">{i.value}</dd>
        </div>
      ))}
    </dl>
  );
}


/** Section repliable d'une fiche : numéro, titre, résumé d'état ; une seule chose à faire à la fois. */
export function Section({ n, title, summary, defaultOpen = false, children }: { n: number; title: string; summary?: string; defaultOpen?: boolean; children: React.ReactNode }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section className="rounded-md border border-slate-200 bg-white">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex w-full items-center gap-2 px-3 py-2 text-left">
        <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-navy-800 text-xs text-white">{n}</span>
        <span className="text-sm font-semibold">{title}</span>
        {summary && <span className="ml-1 truncate text-xs text-slate-500">{summary}</span>}
        <span className="ml-auto text-xs text-slate-400" aria-hidden>{open ? "▲" : "▼"}</span>
      </button>
      {open && <div className="space-y-2 border-t border-slate-100 px-3 py-3">{children}</div>}
    </section>
  );
}

/** Indicateur d'enregistrement : jamais de doute sur ce qui est sauvegardé (annoncé aux lecteurs d'écran). */
export function SaveIndicator({ state, at }: { state: "idle" | "saving" | "saved" | "error"; at?: string }) {
  return (
    <span role="status" aria-live="polite" className="text-xs">
      {state === "saving" && <span className="text-slate-600">Enregistrement…</span>}
      {state === "saved" && <span className="text-emerald-800">Enregistré{at ? ` à ${at}` : ""}</span>}
      {state === "error" && <span className="text-red-700">Échec de l&apos;enregistrement : réessayez</span>}
    </span>
  );
}

/** Mise en page à trois zones d'un espace de travail : liste (17 rem) · travail · contexte (19 rem, sous le travail sur petit écran). */
export function WorkspaceLayout({ list, main, context }: { list: ReactNode; main: ReactNode; context?: ReactNode }) {
  return (
    <div className={cn("grid gap-3", context ? "lg:grid-cols-[17rem_minmax(0,1fr)] xl:grid-cols-[17rem_minmax(0,1fr)_19rem]" : "lg:grid-cols-[17rem_minmax(0,1fr)]")}>
      <div className="lg:sticky lg:top-14 lg:max-h-[calc(100vh-5rem)] lg:self-start lg:overflow-y-auto">{list}</div>
      <div className="min-w-0">{main}</div>
      {context && <div className="xl:sticky xl:top-14 xl:max-h-[calc(100vh-5rem)] xl:self-start xl:overflow-y-auto">{context}</div>}
    </div>
  );
}

/** Historique : une ligne par version ou événement, la plus récente en dernier ; jamais de contenu inventé. */
export function HistoryPanel({ items, empty = "Aucun historique." }: { items: { label: string; sub?: string }[]; empty?: string }) {
  if (!items.length) return <p className="text-xs italic text-slate-500">{empty}</p>;
  return <ol className="space-y-1">{items.map((h, i) => <li key={i} className="text-xs"><span className="text-slate-900">{h.label}</span>{h.sub && <span className="ml-2 text-slate-500">{h.sub.slice(0, 16)}</span>}</li>)}</ol>;
}

/** État d'erreur : message lisible et geste de reprise (jamais un code brut). */
export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return <div className="space-y-2"><ErrorBox error={error} />{onRetry && <Button size="sm" variant="outline" onClick={onRetry}>Réessayer</Button>}</div>;
}

/** Fenêtre de confirmation avant un geste lourd : dit ce qui va se passer, le bouton principal porte le verbe de l'action. */
export function ConfirmationDialog({ open, title, children, confirmLabel, danger, onConfirm, onCancel }: { open: boolean; title: string; children: ReactNode; confirmLabel: string; danger?: boolean; onConfirm: () => void; onCancel: () => void }) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onCancel(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onCancel]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4" role="presentation">
      <div role="alertdialog" aria-modal="true" aria-label={title} className="w-full max-w-md rounded-md border border-slate-200 bg-white p-4">
        <h2 className="text-base font-semibold text-navy-900">{title}</h2>
        <div className="mt-2 text-sm text-slate-700">{children}</div>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" onClick={onCancel}>Annuler</Button>
          <Button variant={danger ? "danger" : "primary"} onClick={onConfirm}>{confirmLabel}</Button>
        </div>
      </div>
    </div>
  );
}
