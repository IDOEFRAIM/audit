import type { ReactNode } from "react";

export function Loading({ label = "Chargement…" }: { label?: string }) {
  return (
    <div role="status" className="animate-pulse rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
      {label}
    </div>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  const msg = error instanceof Error ? error.message : "Erreur inconnue";
  return (
    <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
      {msg}
    </div>
  );
}

export function EmptyBox({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-slate-300 bg-white p-6 text-sm text-slate-600">
      {children}
    </div>
  );
}

export const fieldClass =
  "h-9 w-full rounded-md border border-slate-300 bg-white px-3 text-sm focus-visible:outline-2 focus-visible:outline-blue-600";
