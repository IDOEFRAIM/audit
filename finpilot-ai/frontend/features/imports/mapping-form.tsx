"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { ErrorBox, fieldClass } from "@/components/ui/states";
import { api } from "@/lib/api";
import { FIELD_LABEL } from "@/lib/format";
import { batchSummarySchema, reportSchema, type ImportReport, type Staged } from "@/lib/schemas";

const optionsSchema = z.object({
  default_currency: z.string().regex(/^([A-Za-z]{3})?$/, "Code à 3 lettres"),
  default_period: z.string().max(50),
});
type Options = z.infer<typeof optionsSchema>;

export type ImportMode = "add" | "complete" | "replace" | "correct";

export const MODE_LABEL: Record<ImportMode, string> = {
  add: "Ajouter de nouvelles périodes",
  complete: "Compléter une période existante (journal)",
  replace: "Remplacer un import existant",
  correct: "Corriger un import existant (note obligatoire)",
};

export type ValidatedImport = {
  report: ImportReport;
  mapping: Record<string, string>;
  default_currency?: string;
  default_period?: string;
  mode: ImportMode;
  replaces_batch_id?: string;
  change_note?: string;
};

export function MappingForm({
  orgId,
  staged,
  orgCurrency,
  onValidated,
  onCancel,
}: {
  orgId: string;
  staged: Staged;
  orgCurrency: string | null;
  onValidated: (v: ValidatedImport) => void;
  onCancel: () => void;
}) {
  const [mapping, setMapping] = useState<Record<string, string>>(staged.suggested_mapping);
  const [mode, setMode] = useState<ImportMode>("add");
  const [target, setTarget] = useState("");
  const [note, setNote] = useState("");
  const imports = useQuery({
    queryKey: ["imports", orgId],
    queryFn: () => api(`/organizations/${orgId}/imports`, z.array(batchSummarySchema)),
  });
  const targets = (imports.data ?? []).filter((b) => b.status === "committed" && b.kind === staged.kind);
  const needsTarget = mode === "replace" || mode === "correct";
  const modeError =
    needsTarget && !target
      ? "Choisissez l'import à remplacer."
      : mode === "correct" && !note.trim()
        ? "Une correction exige une note."
        : null;
  const form = useForm<Options>({
    resolver: zodResolver(optionsSchema),
    defaultValues: { default_currency: orgCurrency ?? "", default_period: "" },
  });
  const validate = useMutation({
    mutationFn: async (o: Options) => {
      const payload = {
        mapping,
        default_currency: o.default_currency || undefined,
        default_period: o.default_period || undefined,
        mode,
        replaces_batch_id: needsTarget ? target : undefined,
        change_note: note.trim() || undefined,
      };
      const report = await api(`/organizations/${orgId}/imports/${staged.batch_id}/validate`, reportSchema, {
        json: payload,
      });
      return { report, ...payload } satisfies ValidatedImport;
    },
    onSuccess: onValidated,
  });

  const fields = [...staged.required_fields, ...staged.optional_fields];
  const cols = staged.columns;

  return (
    <div className="space-y-4">
      <Card>
        <CardTitle hint="Étape 2 sur 3">Vérifier la correspondance des colonnes</CardTitle>
        <p className="mb-3 text-sm text-slate-600">
          <strong>{staged.original_name}</strong> · {staged.row_count} ligne(s)
          {staged.encoding && <> · encodage {staged.encoding}</>}
          {staged.delimiter && <> · séparateur « {staged.delimiter === "\t" ? "tabulation" : staged.delimiter} »</>}
        </p>
        {staged.duplicate_of_batch && (
          <div role="alert" className="mb-3 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
            Un fichier identique (même empreinte SHA-256) a déjà été importé. Importer de nouveau dupliquerait les données.
          </div>
        )}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {fields.map((f) => {
            const required = staged.required_fields.includes(f);
            return (
              <label key={f} className="text-sm">
                <span className="mb-1 flex items-center gap-2 text-slate-700">
                  {FIELD_LABEL[f] ?? f}
                  {required && <Badge tone="info">obligatoire</Badge>}
                </span>
                <select
                  className={fieldClass}
                  value={mapping[f] ?? ""}
                  onChange={(e) =>
                    setMapping((m) => {
                      const next = { ...m };
                      if (e.target.value) next[f] = e.target.value;
                      else delete next[f];
                      return next;
                    })
                  }
                >
                  <option value="">— non associé —</option>
                  {cols.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </label>
            );
          })}
        </div>
        <fieldset className="mt-4 rounded-md border border-slate-200 p-3">
          <legend className="px-1 text-sm font-medium text-slate-700">Que représente ce fichier ?</legend>
          <select className={fieldClass} value={mode} aria-label="Mode d'import" onChange={(e) => setMode(e.target.value as ImportMode)}>
            {(Object.keys(MODE_LABEL) as ImportMode[])
              .filter((m) => m !== "complete" || staged.kind === "journal")
              .map((m) => (
                <option key={m} value={m}>{MODE_LABEL[m]}</option>
              ))}
          </select>
          <p className="mt-1 text-xs text-slate-500">
            Une période déjà couverte n&apos;est jamais écrasée sans votre demande explicite ; chaque modification crée une
            nouvelle version des données et rend obsolètes les analyses concernées.
          </p>
          {needsTarget && (
            <select className={`${fieldClass} mt-2`} value={target} aria-label="Import à remplacer" onChange={(e) => setTarget(e.target.value)}>
              <option value="">— import à remplacer —</option>
              {targets.map((b) => (
                <option key={b.id} value={b.id}>{b.original_name} ({b.periods.join(", ") || "périodes ?"})</option>
              ))}
            </select>
          )}
          {(mode === "correct" || mode === "replace") && (
            <input className={`${fieldClass} mt-2`} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)}
              placeholder={mode === "correct" ? "Note de correction (obligatoire)" : "Note (facultative)"} aria-label="Note de modification" />
          )}
          {modeError && <p className="mt-1 text-xs text-red-700">{modeError}</p>}
        </fieldset>
        <form
          className="mt-4 grid gap-3 sm:grid-cols-2"
          onSubmit={form.handleSubmit((o) => validate.mutate(o))}
        >
          <label className="text-sm">
            <span className="mb-1 block text-slate-700">Devise par défaut (si colonne absente)</span>
            <input className={fieldClass} maxLength={3} placeholder="XOF" {...form.register("default_currency")} />
            <span className="text-xs text-red-700">{form.formState.errors.default_currency?.message}</span>
          </label>
          {staged.kind === "trial_balance" && (
            <label className="text-sm">
              <span className="mb-1 block text-slate-700">Période par défaut (si colonne absente)</span>
              <input className={fieldClass} placeholder="2024-12" {...form.register("default_period")} />
            </label>
          )}
          <div className="flex gap-2 sm:col-span-2">
            <Button type="submit" disabled={validate.isPending || modeError !== null}>
              {validate.isPending ? "Validation…" : "Valider les données"}
            </Button>
            <Button variant="ghost" onClick={onCancel}>
              Annuler
            </Button>
          </div>
        </form>
        {validate.error && <div className="mt-3"><ErrorBox error={validate.error} /></div>}
      </Card>

      <Card className="overflow-x-auto">
        <CardTitle hint={`${Math.min(5, staged.preview.length)} premières lignes`}>Aperçu du fichier</CardTitle>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500">
              {cols.map((c) => (
                <th key={c} className="px-2 py-1 font-medium">{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {staged.preview.slice(0, 5).map((row, i) => (
              <tr key={i} className="border-b border-slate-100">
                {cols.map((c) => (
                  <td key={c} className="max-w-48 truncate px-2 py-1">{row[c]}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
