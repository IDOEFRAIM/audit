"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { api } from "@/lib/api";
import { classificationSchema, suggestionSchema, type ClassificationState } from "@/lib/schemas";

type Draft = Record<string, { text: string; none: boolean }>;

const parse = (t: string) => t.split(/[\s,;]+/).map((x) => x.trim()).filter(Boolean);

function toDraft(c: ClassificationState): Draft {
  const out: Draft = {};
  for (const k of Object.keys(c.categories)) {
    const v = (c.classification?.[k] ?? null) as string[] | null;
    out[k] = { text: v ? v.join(", ") : "", none: v !== null && v.length === 0 };
  }
  return out;
}

/** Déclaration EXPLICITE de la classification du bilan : rien n'est déduit ni appliqué automatiquement. */
export function ClassificationCard({ orgId }: { orgId: string }) {
  const qc = useQueryClient();
  const key = ["classification", orgId];
  const q = useQuery({ queryKey: key, queryFn: () => api(`/organizations/${orgId}/classification`, classificationSchema) });
  return (
    <Card>
      <CardTitle>Classification du bilan</CardTitle>
      {q.isLoading && <Loading />}
      {q.error != null && <ErrorBox error={q.error} />}
      {q.data && <Form key={`${q.data.fingerprint}`} orgId={orgId} c={q.data} onSaved={() => qc.invalidateQueries({ queryKey: key })} />}
    </Card>
  );
}

function Form({ orgId, c, onSaved }: { orgId: string; c: ClassificationState; onSaved: () => void }) {
  const [draft, setDraft] = useState<Draft>(() => toDraft(c));
  const [by, setBy] = useState((c.classification?.confirmed_by as string | undefined) ?? "");
  const save = useMutation({
    mutationFn: () => {
      const body: Record<string, unknown> = { confirmed_by: by };
      for (const [k, v] of Object.entries(draft)) {
        if (v.none) body[k] = [];
        else if (v.text.trim()) body[k] = parse(v.text);
      }
      return api(`/organizations/${orgId}/classification`, classificationSchema, { method: "PUT", json: body });
    },
    onSuccess: onSaved,
  });
  const reset = useMutation({
    mutationFn: () => api(`/organizations/${orgId}/classification`, classificationSchema, { method: "DELETE" }),
    onSuccess: onSaved,
  });
  const suggest = useMutation({
    mutationFn: () => api(`/organizations/${orgId}/classification/suggestion`, suggestionSchema),
    onSuccess: (s) =>
      setDraft((d) => {
        const next = { ...d };
        for (const [k, v] of Object.entries(s.categories)) if (next[k] && !next[k].text && !next[k].none) next[k] = { text: v.join(", "), none: false };
        return next;
      }),
  });
  const declared = Object.keys(c.categories).length - c.missing.length;
  return (
    <div>
      <p className="text-sm text-slate-600">
        Indiquez, pour ce dossier, les préfixes de comptes de chaque catégorie du bilan. Un compte ne peut appartenir qu&apos;à une
        catégorie. <strong>Catégorie vide = non renseignée</strong> (les indicateurs qui en dépendent restent « Données
        insuffisantes ») ; cochez « Aucun compte » si la catégorie est réellement vide. {c.disclaimer}
      </p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <Badge tone={c.classification ? "info" : "neutral"}>
          {c.classification ? `${declared}/${Object.keys(c.categories).length} catégories déclarées` : "Aucune classification déclarée"}
        </Badge>
        {c.declared_at && <span className="text-xs text-slate-500">déclarée le {new Date(c.declared_at).toLocaleString("fr-FR")}</span>}
        <Button variant="outline" size="sm" disabled={suggest.isPending} onClick={() => suggest.mutate()}>
          Reprendre la proposition de travail
        </Button>
      </div>
      <p className="mt-1 text-xs text-slate-500">La proposition ne reprend que quelques préfixes du mapping simplifié, sans valeur de validation ; elle ne s&apos;applique qu&apos;une fois enregistrée par vous.</p>
      <div className="mt-3 grid gap-3 md:grid-cols-2">
        {Object.entries(c.categories).map(([k, meta]) => (
          <div key={k} className="rounded-md border border-slate-200 p-2">
            <label className="block text-xs font-medium text-slate-700" htmlFor={`cls-${k}`}>
              {meta.label} <span className="font-normal text-slate-500">({meta.side === "asset" ? "actif" : "passif"})</span>
            </label>
            <input
              id={`cls-${k}`}
              className={`${fieldClass} mt-1`}
              placeholder="ex. 41, 411"
              disabled={draft[k]?.none}
              value={draft[k]?.text ?? ""}
              onChange={(e) => setDraft((d) => ({ ...d, [k]: { ...d[k], text: e.target.value } }))}
            />
            <label className="mt-1 flex items-center gap-1 text-xs text-slate-600">
              <input
                type="checkbox"
                checked={draft[k]?.none ?? false}
                onChange={(e) => setDraft((d) => ({ ...d, [k]: { text: e.target.checked ? "" : d[k].text, none: e.target.checked } }))}
              />
              Aucun compte
            </label>
            <p className="mt-1 text-xs text-slate-500">{meta.help}</p>
          </div>
        ))}
      </div>
      <label className="mt-3 block text-xs text-slate-600">
        Déclarée par (nom de la personne qui engage cette classification)
        <input className={`${fieldClass} mt-1 max-w-sm`} value={by} onChange={(e) => setBy(e.target.value)} />
      </label>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button disabled={!by.trim() || save.isPending} onClick={() => save.mutate()}>
          {save.isPending ? "Enregistrement…" : "Déclarer cette classification"}
        </Button>
        {c.classification && (
          <Button variant="ghost" disabled={reset.isPending} onClick={() => reset.mutate()}>
            Retirer la classification
          </Button>
        )}
      </div>
      <p className="mt-1 text-xs text-slate-500">
        Un changement crée une nouvelle version des données (la classification fait partie des règles) : les analyses
        antérieures sont signalées obsolètes et restent consultables.
      </p>
      {save.error != null && <div className="mt-2"><ErrorBox error={save.error} /></div>}
      {reset.error != null && <div className="mt-2"><ErrorBox error={reset.error} /></div>}
    </div>
  );
}
