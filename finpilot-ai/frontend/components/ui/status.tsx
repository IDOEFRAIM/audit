import { cn } from "@/lib/utils";

/** Système de statuts universel : lisible en un coup d'œil (couleur + icône + libellé). */
export type Status = "todo" | "progress" | "anomaly" | "validated";

const META: Record<Status, { label: string; icon: string; cls: string }> = {
  todo: { label: "À faire", icon: "○", cls: "bg-slate-100 text-slate-700" },
  progress: { label: "En cours", icon: "◐", cls: "bg-blue-50 text-blue-800" },
  anomaly: { label: "Anomalie détectée", icon: "▲", cls: "bg-red-50 text-red-800" },
  validated: { label: "Validé", icon: "✓", cls: "bg-emerald-50 text-emerald-800" },
};

export function StatusChip({ status, label, className }: { status: Status; label?: string; className?: string }) {
  const m = META[status];
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium", m.cls, className)}>
      <span aria-hidden="true">{m.icon}</span>
      {label ?? m.label}
    </span>
  );
}

export function statusLabel(status: Status): string {
  return META[status].label;
}

/** Barre de progression accessible (valeur factuelle fournie par l'appelant). */
export function ProgressBar({ done, total, label }: { done: number; total: number; label: string }) {
  const pct = total > 0 ? Math.round((done / total) * 100) : 0;
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={total}
      aria-valuenow={done}
      className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200"
    >
      <div className="h-full rounded-full bg-emerald-600" style={{ width: `${pct}%` }} />
    </div>
  );
}
