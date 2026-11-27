"use client";

import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { Badge } from "@/components/ui/badge";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading } from "@/components/ui/states";
import { api } from "@/lib/api";
import { batchSummarySchema } from "@/lib/schemas";

const MODE: Record<string, string> = { add: "ajout", complete: "complément", replace: "remplacement", correct: "correction" };
const STATUS: Record<string, { label: string; tone: "ok" | "warn" | "neutral" }> = {
  committed: { label: "Actif", tone: "ok" },
  superseded: { label: "Remplacé", tone: "neutral" },
  deleted: { label: "Supprimé (logique)", tone: "neutral" },
  staged: { label: "En attente de validation", tone: "warn" },
  rejected: { label: "Rejeté", tone: "neutral" },
};

export function ImportHistory({ orgId }: { orgId: string }) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["imports", orgId],
    queryFn: () => api(`/organizations/${orgId}/imports`, z.array(batchSummarySchema)),
  });
  if (isLoading) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  if (!data?.length) return <EmptyBox>Aucun import pour cette organisation.</EmptyBox>;
  return (
    <Card className="overflow-x-auto">
      <CardTitle>Historique des imports</CardTitle>
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-xs text-slate-500">
            <th className="px-2 py-1">Fichier</th><th className="px-2 py-1">Type</th>
            <th className="px-2 py-1">Périodes</th><th className="px-2 py-1">Statut</th><th className="px-2 py-1">Date</th>
          </tr>
        </thead>
        <tbody>
          {data.map((b) => {
            const s = STATUS[b.status] ?? { label: b.status, tone: "neutral" as const };
            return (
              <tr key={b.id} className="border-b border-slate-100">
                <td className="px-2 py-1.5">{b.original_name}</td>
                <td className="px-2 py-1.5">{b.kind === "journal" ? "Journal" : "Balance"}{b.mode !== "add" ? ` · ${MODE[b.mode] ?? b.mode}` : ""}</td>
                <td className="px-2 py-1.5 text-xs">{b.periods.join(", ") || "—"}</td>
                <td className="px-2 py-1.5"><Badge tone={s.tone}>{s.label}</Badge></td>
                <td className="px-2 py-1.5 tabular">
                  {new Date(b.committed_at ?? b.created_at).toLocaleString("fr-FR")}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </Card>
  );
}
