"use client";

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { ErrorBox, fieldClass } from "@/components/ui/states";
import { api } from "@/lib/api";
import { stagedSchema, type Staged } from "@/lib/schemas";

const MAX_MB = 20;

export function UploadForm({ orgId, onStaged }: { orgId: string; onStaged: (s: Staged) => void }) {
  const [kind, setKind] = useState<"journal" | "trial_balance">("journal");
  const [file, setFile] = useState<File | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);
  const upload = useMutation({
    mutationFn: (f: File) => {
      const form = new FormData();
      form.set("kind", kind);
      form.set("file", f);
      return api(`/organizations/${orgId}/imports`, stagedSchema, { form });
    },
    onSuccess: onStaged,
  });

  function pick(f: File | null) {
    setLocalError(null);
    if (f && !/\.(csv|xlsx)$/i.test(f.name)) {
      setLocalError("Format non pris en charge : choisissez un fichier .csv ou .xlsx.");
      setFile(null);
      return;
    }
    if (f && f.size > MAX_MB * 1024 * 1024) {
      setLocalError(`Fichier trop volumineux (maximum ${MAX_MB} Mo).`);
      setFile(null);
      return;
    }
    setFile(f);
  }

  return (
    <Card>
      <CardTitle hint="Étape 1 sur 3">Choisir un fichier</CardTitle>
      <div className="grid gap-3 sm:grid-cols-[14rem_1fr_auto] sm:items-end">
        <label className="text-sm">
          <span className="mb-1 block text-slate-700">Type de données</span>
          <select className={fieldClass} value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
            <option value="journal">Journal comptable</option>
            <option value="trial_balance">Balance générale</option>
          </select>
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-slate-700">Fichier CSV ou XLSX</span>
          <input
            type="file"
            accept=".csv,.xlsx"
            className="block w-full text-sm file:mr-3 file:rounded-md file:border file:border-slate-300 file:bg-white file:px-3 file:py-1.5"
            onChange={(e) => pick(e.target.files?.[0] ?? null)}
          />
        </label>
        <Button disabled={!file || upload.isPending} onClick={() => file && upload.mutate(file)}>
          {upload.isPending ? "Analyse…" : "Analyser le fichier"}
        </Button>
      </div>
      <p className="mt-3 text-xs text-slate-500">
        Le fichier reste sur votre machine. Rien n&apos;est importé avant votre validation (étape 3).
      </p>
      {localError && <div className="mt-3"><ErrorBox error={new Error(localError)} /></div>}
      {upload.error && <div className="mt-3"><ErrorBox error={upload.error} /></div>}
    </Card>
  );
}
