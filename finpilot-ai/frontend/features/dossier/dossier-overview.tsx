import Link from "next/link";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox } from "@/components/ui/states";
import type { DataVersion, Dossier, VersionDiff } from "@/lib/schemas";

export const ACTION_LABEL: Record<string, string> = {
  initial: "Première version",
  import: "Ajout d'un import",
  replace: "Remplacement d'un import",
  correct: "Correction d'un import",
  delete: "Suppression logique d'un import",
  rules: "Changement de règles (référentiel)",
};
const IMPORT_STATUS: Record<string, { label: string; tone: "ok" | "neutral" }> = {
  committed: { label: "Actif", tone: "ok" },
  superseded: { label: "Remplacé", tone: "neutral" },
  deleted: { label: "Supprimé (logique)", tone: "neutral" },
  rejected: { label: "Rejeté", tone: "neutral" },
};

export function VersionCard({ v }: { v: DataVersion }) {
  return (
    <div className="text-sm" data-testid="current-version">
      <p>
        <Badge tone="info">Version actuelle V{v.number}</Badge>{" "}
        <span className="text-slate-600">{ACTION_LABEL[v.action] ?? v.action}</span>
      </p>
      <p className="mt-1 text-xs text-slate-500">
        Empreinte {v.fingerprint.slice(0, 12)}… · créée le {new Date(v.created_at).toLocaleString("fr-FR")} · règles
        de calcul {v.rules_version}
        {v.chart_of_accounts ? ` · référentiel ${v.chart_of_accounts}` : " · référentiel non défini"}
      </p>
    </div>
  );
}

export function DiffPanel({ diff, onClose }: { diff: VersionDiff; onClose: () => void }) {
  return (
    <Card data-testid="diff-panel" className="border-blue-200">
      <CardTitle hint={`V${diff.from_version.number} → V${diff.to_version.number}`}>Changements entre versions</CardTitle>
      {diff.identical ? (
        <p className="text-sm">Les données et les règles sont identiques : l&apos;analyse reste valable.</p>
      ) : (
        <ul className="list-disc space-y-1 pl-5 text-sm">
          {diff.added_imports.map((i) => (
            <li key={i.batch_id}>
              Import ajouté : <strong>{i.original_name}</strong> ({i.periods.join(", ") || "périodes ?"})
            </li>
          ))}
          {diff.removed_imports.map((i) => (
            <li key={i.batch_id}>
              Import retiré (remplacé ou supprimé) : <strong>{i.original_name}</strong> ({i.periods.join(", ")})
            </li>
          ))}
          {diff.periods_added.length > 0 && <li>Périodes ajoutées : {diff.periods_added.join(", ")}</li>}
          {diff.periods_removed.length > 0 && <li>Périodes retirées : {diff.periods_removed.join(", ")}</li>}
          {diff.rules_changed && <li>Règles modifiées : {diff.rules_changes.join(", ")}</li>}
        </ul>
      )}
      <div className="mt-3">
        <Button variant="ghost" size="sm" onClick={onClose}>Fermer</Button>
      </div>
    </Card>
  );
}

export function DossierOverview({
  dossier,
  onShowVersionDiff,
}: {
  dossier: Dossier;
  onShowVersionDiff: (versionId: string) => void;
}) {
  const org = dossier.organization;
  const v = dossier.current_version;
  return (
    <div className="space-y-4">
      <Card>
        <CardTitle hint={org.status === "archived" ? "Dossier archivé (lecture seule)" : undefined}>
          {org.company_name || org.name}
        </CardTitle>
        <dl className="grid gap-1 text-sm sm:grid-cols-[12rem_1fr]">
          <dt className="text-slate-500">Dossier</dt>
          <dd>{org.name}</dd>
          <dt className="text-slate-500">Devise</dt>
          <dd>{dossier.currencies.join(", ") || org.default_currency || "—"}</dd>
          <dt className="text-slate-500">Référentiel</dt>
          <dd>{org.chart_of_accounts ?? "Non défini (indicateurs bloqués)"}</dd>
          <dt className="text-slate-500">Périodes disponibles</dt>
          <dd data-testid="periods">{dossier.periods.join(", ") || "Aucune"}</dd>
        </dl>
        <div className="mt-3">{v ? <VersionCard v={v} /> : null}</div>
      </Card>

      {!v ? (
        <EmptyBox>
          Ce dossier est vide : aucune donnée n&apos;a encore été importée.{" "}
          <Link className="font-medium underline" href="/imports">Ajouter un premier import</Link>
        </EmptyBox>
      ) : (
        <>
          <Card className="overflow-x-auto">
            <CardTitle>Imports</CardTitle>
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs text-slate-500">
                  <th className="px-2 py-1">Fichier</th><th className="px-2 py-1">Périodes</th>
                  <th className="px-2 py-1">Statut</th><th className="px-2 py-1">Empreinte</th>
                </tr>
              </thead>
              <tbody>
                {dossier.imports.map((b) => {
                  const s = IMPORT_STATUS[b.status] ?? { label: b.status, tone: "neutral" as const };
                  return (
                    <tr key={b.id} className="border-b border-slate-100">
                      <td className="px-2 py-1.5">
                        {b.original_name}
                        {b.mode !== "add" && <span className="ml-1 text-xs text-slate-500">({b.mode})</span>}
                        {b.change_note && <div className="text-xs text-slate-500">Note : {b.change_note}</div>}
                      </td>
                      <td className="px-2 py-1.5 text-xs">{b.periods.join(", ") || "—"}</td>
                      <td className="px-2 py-1.5"><Badge tone={s.tone}>{s.label}</Badge></td>
                      <td className="px-2 py-1.5 font-mono text-xs">{b.sha256 ? b.sha256.slice(0, 10) : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </Card>

          <Card>
            <CardTitle>Historique des versions</CardTitle>
            <ol className="space-y-2 text-sm" aria-label="Historique des versions">
              {dossier.versions.map((ver) => (
                <li key={ver.id} className="flex flex-wrap items-center gap-2" data-testid={`version-${ver.number}`}>
                  <Badge tone={ver.is_current ? "info" : "neutral"}>V{ver.number}</Badge>
                  <span>{ACTION_LABEL[ver.action] ?? ver.action}</span>
                  <span className="text-xs text-slate-500">{new Date(ver.created_at).toLocaleString("fr-FR")}</span>
                  <span className="text-xs text-slate-500">· {ver.periods.join(", ") || "aucune période"}</span>
                  {!ver.is_current && (
                    <Button variant="ghost" size="sm" onClick={() => onShowVersionDiff(ver.id)}>
                      Comparer à la version actuelle
                    </Button>
                  )}
                </li>
              ))}
            </ol>
          </Card>
        </>
      )}
    </div>
  );
}
