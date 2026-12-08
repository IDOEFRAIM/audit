import type { ReactNode } from "react";

export function Loading({ label = "Chargement…" }: { label?: string }) {
  return (
    <div role="status" className="rounded-md border border-slate-200 bg-white p-4 text-sm text-slate-600">
      {label}
    </div>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  const msg = error instanceof Error ? error.message : "Erreur inconnue";
  return (
    <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-800">
      {msg}
    </div>
  );
}

export function EmptyBox({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-md border border-dashed border-slate-300 bg-white p-4 text-sm text-slate-600">
      {children}
    </div>
  );
}

export const fieldClass =
  "h-8 w-full rounded border border-slate-300 bg-white px-2.5 text-[13px] text-slate-900 placeholder:text-slate-500 focus-visible:outline-2 focus-visible:outline-navy-600 disabled:bg-slate-50 disabled:text-slate-500";
