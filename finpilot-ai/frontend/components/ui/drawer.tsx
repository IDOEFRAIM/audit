"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { cn } from "@/lib/utils";

/** Tiroir latéral : afficher le détail d'une ligne sans quitter l'écran (Échap pour fermer). */
export function Drawer({
  open,
  title,
  onClose,
  children,
  wide = false,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    ref.current?.focus();
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 flex justify-end" role="presentation">
      <button aria-label="Fermer le détail" className="absolute inset-0 bg-slate-900/30" onClick={onClose} tabIndex={-1} />
      <aside
        ref={ref}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={cn(
          "relative flex h-full w-full flex-col overflow-y-auto border-l border-slate-200 bg-white p-5 shadow-xl outline-none",
          wide ? "max-w-4xl" : "max-w-2xl",
        )}
      >
        <div className="mb-4 flex items-start justify-between gap-3">
          <h2 className="text-base font-semibold">{title}</h2>
          <button className="rounded-md px-2 py-1 text-sm text-slate-600 hover:bg-slate-100" onClick={onClose}>
            Fermer (Échap)
          </button>
        </div>
        {children}
      </aside>
    </div>
  );
}
