"use client";

import { createContext, useContext, type HTMLAttributes, type ReactNode } from "react";
import { cn } from "@/lib/utils";
import { InfoTip } from "./info-tip";

export function Card({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cn("rounded-md border border-slate-200 bg-white p-3", className)} {...props} />
  );
}

export function CardTitle({ children, hint }: { children: ReactNode; hint?: ReactNode }) {
  return (
    <div className="mb-2 flex items-baseline justify-between gap-2">
      <h2 className="text-sm font-semibold text-navy-900">{children}</h2>
      {hint ? <span className="text-xs text-slate-500">{hint}</span> : null}
    </div>
  );
}

/** Vue intégrée dans une autre (section d'une page, tiroir) : le titre est déjà porté par le conteneur. */
const EmbeddedContext = createContext(false);
export function Embedded({ children }: { children: ReactNode }) {
  return <EmbeddedContext.Provider value={true}>{children}</EmbeddedContext.Provider>;
}

/**
 * En-tête d'écran. Les mentions de limites passent dans `info` (icône (i)) ; `infoTone="warn"` pour un
 * avertissement qui ne doit pas passer inaperçu.
 */
export function PageHeader({
  title,
  subtitle,
  info,
  infoTone,
  crumbs,
}: {
  title: string;
  subtitle?: string;
  info?: ReactNode;
  infoTone?: "info" | "warn";
  crumbs?: { label: string }[];
}) {
  const embedded = useContext(EmbeddedContext);
  const tip = info ? <InfoTip tone={infoTone}>{info}</InfoTip> : null;
  if (embedded) {
    if (!subtitle && !tip) return null;
    return (
      <header className="mb-3 flex items-start gap-2">
        {subtitle ? <p className="text-sm text-slate-600">{subtitle}</p> : null}
        {tip}
      </header>
    );
  }
  const help = subtitle || tip ? (
    <InfoTip tone={infoTone}>{subtitle ? <p className="mb-1">{subtitle}</p> : null}{info}</InfoTip>
  ) : null;
  return (
    <header data-chrome className="mb-2 flex flex-wrap items-center gap-x-2 border-b border-slate-200 pb-2">
      {crumbs && crumbs.length > 0 && <span className="text-xs text-slate-500">{crumbs.map((c) => c.label).join(" / ")}<span aria-hidden className="mx-1.5 text-slate-300">/</span></span>}
      <h1 className="text-base font-semibold tracking-tight text-navy-900">{title}</h1>
      {help}
    </header>
  );
}
