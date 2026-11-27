import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyBox } from "@/components/ui/states";
import type { Run } from "@/lib/schemas";

export const STATUS_META: Record<Run["status"], { label: string; tone: "ok" | "warn" | "bad" | "neutral" }> = {
  current: { label: "À jour", tone: "ok" },
  partially_impacted: { label: "Partiellement impactée", tone: "warn" },
  obsolete: { label: "Obsolète", tone: "bad" },
  non_reproducible: { label: "Non reproductible", tone: "bad" },
};

const KIND_LABEL: Record<string, string> = {
  investigation: "Investigation",
  diagnostic: "Diagnostic",
  ai_answer: "Réponse de l'analyste",
};

export function AnalysisList({
  runs,
  recomputingId,
  onRecompute,
  onShowDiff,
}: {
  runs: Run[];
  recomputingId: string | null;
  onRecompute: (run: Run) => void;
  onShowDiff: (run: Run) => void;
}) {
  if (runs.length === 0) {
    return <EmptyBox>Aucune analyse enregistrée. Lancez une investigation ou posez une question à l&apos;analyste.</EmptyBox>;
  }
  return (
    <ul className="divide-y divide-slate-100" aria-label="Analyses récentes">
      {runs.map((r) => {
        const meta = STATUS_META[r.status];
        const stale = r.status !== "current";
        const busy = recomputingId === r.id;
        return (
          <li key={r.id} className="py-3 text-sm" data-testid={`run-${r.id}`}>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium">{r.title}</span>
              <Badge tone="neutral">{KIND_LABEL[r.kind] ?? r.kind}</Badge>
              <Badge tone="info">Données V{r.data_version.number}</Badge>
              <Badge tone={meta.tone}>{meta.label}</Badge>
              <span className="text-xs text-slate-500">{new Date(r.created_at).toLocaleString("fr-FR")}</span>
            </div>
            {stale && (
              <div className="mt-1 rounded-md bg-slate-50 p-2 text-xs text-slate-700" role="note">
                <p>
                  Cette analyse a été produite avec les données V{r.data_version.number}.
                  {r.current_version.number !== r.data_version.number && (
                    <> Une version V{r.current_version.number} est maintenant disponible.</>
                  )}
                </p>
                <p className="mt-0.5">{r.reason}</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  <Button variant="outline" size="sm" onClick={() => onShowDiff(r)}>
                    Voir les changements
                  </Button>
                  <Button size="sm" disabled={busy} onClick={() => onRecompute(r)}>
                    {busy ? "Recalcul en cours…" : "Relancer l'analyse"}
                  </Button>
                </div>
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
