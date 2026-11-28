"use client";

import { createContext, useContext, type HTMLAttributes, type ReactNode } from "react";
import { cn } from "@/lib/utils";
import { InfoTip } from "./info-tip";

export function Card({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cn("rounded-xl border border-slate-200 bg-white p-5 shadow-sm", className)} {...props} />
  );
}

export function CardTitle({ children, hint }: { children: ReactNode; hint?: ReactNode }) {
  return (
    <div className="mb-3 flex items-baseline justify-between gap-2">
      <h2 className="text-sm font-semibold text-slate-900">{children}</h2>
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
}: {
  title: string;
  subtitle?: string;
  info?: ReactNode;
  infoTone?: "info" | "warn";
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
  return (
    <header className="mb-4">
      <div className="flex items-center gap-2">
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {tip}
      </div>
      {subtitle ? <p className="mt-1 text-sm text-slate-600">{subtitle}</p> : null}
    </header>
  );
}
