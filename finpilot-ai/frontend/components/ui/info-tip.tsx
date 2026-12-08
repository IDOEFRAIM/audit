"use client";

import { useId, type ReactNode } from "react";
import { cn } from "@/lib/utils";

/**
 * Icône (i) : regroupe une mention technique ou une limite de l'outil au lieu d'un bandeau permanent.
 * Le texte s'affiche au survol et au focus clavier ; il reste dans le DOM pour les lecteurs d'écran.
 * `tone="warn"` colore l'icône pour les avertissements à ne pas manquer (ex. mapping non validé).
 */
export function InfoTip({
  children,
  label = "Informations et limites",
  tone = "info",
  className,
}: {
  children: ReactNode;
  label?: string;
  tone?: "info" | "warn";
  className?: string;
}) {
  const id = useId();
  return (
    <span className={cn("group relative inline-flex align-middle", className)}>
      <button
        type="button"
        aria-label={label}
        aria-describedby={id}
        className={cn(
          "flex h-5 w-5 items-center justify-center rounded-full border text-[11px] font-semibold leading-none focus-visible:outline-2 focus-visible:outline-navy-600",
          tone === "warn"
            ? "border-amber-400 bg-amber-50 text-amber-800 hover:bg-amber-100"
            : "border-slate-300 bg-white text-slate-600 hover:bg-slate-100",
        )}
      >
        i
      </button>
      <span
        id={id}
        role="tooltip"
        className="absolute left-0 top-full z-50 mt-1 hidden w-72 rounded-md border border-slate-200 bg-white p-2 text-xs font-normal normal-case leading-snug tracking-normal text-slate-700 shadow-lg group-focus-within:block group-hover:block"
      >
        {children}
      </span>
    </span>
  );
}
