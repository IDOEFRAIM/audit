"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { Badge, severityTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { ErrorBox } from "@/components/ui/states";
import { api } from "@/lib/api";
import { FIELD_LABEL, KIND_LABEL, SEVERITY_LABEL } from "@/lib/format";
import { commitSchema, type Staged } from "@/lib/schemas";
import type { ValidatedImport } from "./mapping-form";

export function ReportView({
  orgId,
  staged,
  validated,
  onBack,
  onReset,
}: {
  orgId: string;
  staged: Staged;
  validated: ValidatedImport;
  onBack: () => void;
  onReset: () => void;
}) {
  const { report } = validated;
  const qc = useQueryClient();
  const [acceptInvalid, setAcceptInvalid] = useState(false);
  const commit = useMutation({
    mutationFn: () =>
      api(`/organizations/${orgId}/imports/${staged.batch_id}/commit`, commitSchema, {
        json: {
          mapping: validated.mapping,
          default_currency: validated.default_currency,
          default_period: validated.default_period,
          accept_invalid_rows: acceptInvalid,
          mode: validated.mode,
          replaces_batch_id: validated.replaces_batch_id,
          change_note: validated.change_note,
        },
      }),
    onSuccess: () => qc.invalidateQueries(),
  });

  if (commit.data) {
    return (
      <Card>
        <CardTitle>Import terminé</CardTitle>
        <p className="text-sm">
          <strong>{commit.data.imported_rows}</strong> ligne(s) importée(s)
          {commit.data.skipped_invalid_rows > 0 && <>, {commit.data.skipped_invalid_rows} ligne(s) invalide(s) exclue(s)</>}.
          Le fichier original est conservé pour la traçabilité.
          {commit.data.data_version?.number !== undefined && (
            <> Données désormais en <strong>version V{commit.data.data_version.number}</strong>
            {commit.data.version_created ? " (nouvelle version)" : ""} : les analyses antérieures sont conservées et
            signalées si elles sont devenues obsolètes.</>
          )}
        </p>
        <div className="mt-4 flex gap-2">
          <Link className="inline-flex h-9 items-center rounded-md bg-slate-900 px-4 text-sm font-medium text-white" href="/">
            Voir le tableau de bord
          </Link>
          <Button variant="outline" onClick={onReset}>Importer un autre fichier</Button>
        </div>
      </Card>
    );
  }

  const needsAccept = report.invalid_rows > 0;
  const canImport = report.can_commit && (!needsAccept || acceptInvalid);

  return (
    <div className="space-y-4">
      <Card>
        <CardTitle hint="Étape 3 sur 3">Résultat de la validation</CardTitle>
        <div className="grid grid-cols-3 gap-3 text-center">
          <Stat label="Lignes lues" value={report.total_rows} />
          <Stat label="Lignes valides" value={report.valid_rows} tone="ok" />
          <Stat label="Lignes invalides" value={report.invalid_rows} tone={report.invalid_rows ? "bad" : "neutral"} />
        </div>
        {report.blocking_reasons.length > 0 && (
          <div role="alert" className="mt-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">
            <p className="font-medium">Import impossible en l&apos;état :</p>
            <ul className="mt-1 list-disc pl-5">
              {report.blocking_reasons.map((r) => <li key={r}>{r}</li>)}
            </ul>
          </div>
        )}
        {needsAccept && (
          <label className="mt-4 flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={acceptInvalid} onChange={(e) => setAcceptInvalid(e.target.checked)} />
            <span>
              J&apos;accepte d&apos;exclure les {report.invalid_rows} ligne(s) invalide(s) de l&apos;import. Elles resteront
              visibles dans le rapport de validation.
            </span>
          </label>
        )}
        <div className="mt-4 flex gap-2">
          <Button disabled={!canImport || commit.isPending} onClick={() => commit.mutate()}>
            {commit.isPending ? "Import…" : "Importer les données"}
          </Button>
          <Button variant="ghost" onClick={onBack}>Modifier la correspondance</Button>
        </div>
        {commit.error && <div className="mt-3"><ErrorBox error={commit.error} /></div>}
      </Card>

      {report.alerts.length > 0 && (
        <Card>
          <CardTitle hint="Signaux à vérifier, pas des erreurs certaines">Alertes de qualité ({report.alerts.length})</CardTitle>
          <ul className="divide-y divide-slate-100">
            {report.alerts.map((a) => (
              <li key={a.id} className="py-2 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={severityTone(a.severity)}>{SEVERITY_LABEL[a.severity]}</Badge>
                  <span className="font-medium">{KIND_LABEL[a.kind] ?? a.kind}</span>
                  {a.blocking && <Badge tone="bad">bloquant</Badge>}
                </div>
                <p className="mt-1 text-slate-700">{a.description}</p>
                {a.source_rows.length > 0 && (
                  <p className="text-xs text-slate-500">
                    Lignes sources : {a.source_rows.slice(0, 15).join(", ")}
                    {a.source_rows.length > 15 && "…"}
                  </p>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {report.invalid_row_samples.length > 0 && (
        <Card className="overflow-x-auto">
          <CardTitle hint={`${report.invalid_row_samples.length} affichée(s) sur ${report.invalid_rows}`}>
            Lignes invalides
          </CardTitle>
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs text-slate-500">
                <th className="px-2 py-1">Ligne</th><th className="px-2 py-1">Champ</th><th className="px-2 py-1">Motif</th>
              </tr>
            </thead>
            <tbody>
              {report.invalid_row_samples.slice(0, 50).flatMap((r) =>
                r.issues.map((i, k) => (
                  <tr key={`${r.source_row}-${k}`} className="border-b border-slate-100">
                    <td className="px-2 py-1 tabular">{r.source_row}</td>
                    <td className="px-2 py-1">{FIELD_LABEL[i.field] ?? i.field}</td>
                    <td className="px-2 py-1">{i.message}</td>
                  </tr>
                )),
              )}
            </tbody>
          </table>
        </Card>
      )}

      {report.checks_not_performed.length > 0 && (
        <p className="text-xs text-slate-500">
          Contrôles non effectués : comptes inconnus du référentiel (aucun plan de comptes chargé).
        </p>
      )}
    </div>
  );
}

function Stat({ label, value, tone = "neutral" }: { label: string; value: number; tone?: "ok" | "bad" | "neutral" }) {
  const color = tone === "ok" ? "text-emerald-700" : tone === "bad" ? "text-red-700" : "text-slate-900";
  return (
    <div className="rounded-lg bg-slate-50 p-3">
      <p className={`text-2xl font-semibold tabular ${color}`}>{value}</p>
      <p className="text-xs text-slate-500">{label}</p>
    </div>
  );
}
