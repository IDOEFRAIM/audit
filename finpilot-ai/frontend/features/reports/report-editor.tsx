"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { API_BASE, api } from "@/lib/api";
import { reportDraftSchema, type ReportBlock, type ReportDraft, type ReportSection } from "@/lib/schemas";

type Edit = { commentary?: string; included?: boolean; title?: string };

export function BlockView({ block }: { block: ReportBlock }) {
  if (block.type === "text") {
    if (!block.text) return null;
    return (
      <p className={block.style === "small" ? "text-xs text-slate-500" : block.style === "bold" ? "text-sm font-semibold" : "text-sm"}>
        {block.text}
      </p>
    );
  }
  if (block.type === "bullets") {
    return (
      <ul className="list-disc space-y-0.5 pl-5 text-sm">
        {block.items.map((i, n) => (
          <li key={n}>{i}</li>
        ))}
      </ul>
    );
  }
  if (block.type === "table") {
    return (
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500">
              {block.header.map((h, n) => (
                <th key={n} className="px-2 py-1">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {block.rows.map((r, n) => (
              <tr key={n} className="border-b border-slate-100">
                {r.map((c, m) => (
                  <td key={m} className="px-2 py-1 tabular">{c}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }
  return <p className="text-xs text-slate-500">Graphique : visible dans l&apos;aperçu PDF (valeurs exactes dans les tableaux).</p>;
}

function SectionCard({
  s,
  edit,
  readOnly,
  onEdit,
  onRemove,
}: {
  s: ReportSection;
  edit: Edit | undefined;
  readOnly: boolean;
  onEdit: (e: Edit) => void;
  onRemove: () => void;
}) {
  const included = edit?.included ?? s.included;
  const commentary = edit?.commentary ?? s.commentary;
  const title = edit?.title ?? s.title;
  return (
    <Card data-testid={`section-${s.key}`} className={included ? "" : "opacity-60"}>
      <div className="flex flex-wrap items-center gap-2">
        {s.origin === "user" && !readOnly ? (
          <input
            aria-label={`Titre de la section ${s.title}`}
            className={`${fieldClass} max-w-md font-semibold`}
            value={title}
            onChange={(e) => onEdit({ title: e.target.value })}
          />
        ) : (
          <CardTitle>{title}</CardTitle>
        )}
        <Badge tone={s.origin === "engine" ? "info" : "neutral"}>
          {s.origin === "engine" ? "Calculé par le moteur" : "Rédigé par vous"}
        </Badge>
        {s.required ? <Badge tone="neutral">Obligatoire</Badge> : null}
        {!included ? <Badge tone="warn">Exclue du rapport</Badge> : null}
        {!readOnly && !s.required && (
          <label className="ml-auto flex items-center gap-1 text-xs text-slate-700">
            <input
              type="checkbox"
              checked={included}
              aria-label={`Inclure ${s.title}`}
              onChange={(e) => onEdit({ included: e.target.checked })}
            />
            Inclure
          </label>
        )}
        {!readOnly && s.origin === "user" && (
          <Button variant="ghost" size="sm" onClick={onRemove}>
            Supprimer
          </Button>
        )}
      </div>
      {s.blocks.length > 0 && (
        <div className="mt-2 space-y-2">
          {s.blocks.map((b, n) => (
            <BlockView key={n} block={b} />
          ))}
        </div>
      )}
      <div className="mt-3">
        {readOnly ? (
          commentary.trim() && (
            <div className="rounded-md bg-slate-50 p-2 text-sm">
              <p className="text-xs text-slate-500">Commentaire rédigé par vous (non calculé par le moteur)</p>
              <p className="whitespace-pre-wrap">{commentary}</p>
            </div>
          )
        ) : (
          <label className="block text-xs text-slate-600">
            {s.origin === "user" ? "Texte de la section" : "Votre commentaire (non calculé par le moteur)"}
            <textarea
              aria-label={`Commentaire — ${s.title}`}
              className="mt-1 min-h-20 w-full rounded-md border border-slate-300 p-2 text-sm"
              value={commentary}
              maxLength={5000}
              onChange={(e) => onEdit({ commentary: e.target.value })}
            />
          </label>
        )}
      </div>
    </Card>
  );
}

function Editor({ orgId, draft, onOpenDraft }: { orgId: string; draft: ReportDraft; onOpenDraft: (id: string) => void }) {
  const qc = useQueryClient();
  const [edits, setEdits] = useState<Record<string, Edit>>({});
  const [newTitle, setNewTitle] = useState("");
  const [acceptStale, setAcceptStale] = useState(false);
  const base = `/organizations/${orgId}/report-drafts/${draft.id}`;
  const readOnly = draft.status === "finalized";
  const dirty = Object.keys(edits).length > 0;
  const refresh = (d: ReportDraft) => {
    qc.setQueryData(["report-draft", orgId, d.id], d);
    qc.invalidateQueries({ queryKey: ["report-drafts", orgId] });
    qc.invalidateQueries({ queryKey: ["reports", orgId] });
  };
  const save = useMutation({
    mutationFn: (extra: { add_free_sections?: { title: string }[]; remove_sections?: string[] }) =>
      api(base, reportDraftSchema, {
        method: "PATCH",
        json: { expected_revision: draft.revision, edits, ...extra },
      }),
    onSuccess: (d) => {
      setEdits({});
      setNewTitle("");
      refresh(d);
    },
  });
  const finalize = useMutation({
    mutationFn: () =>
      api(`${base}/finalize`, reportDraftSchema, {
        json: { expected_revision: draft.revision, accept_stale: acceptStale },
      }),
    onSuccess: refresh,
  });
  const revise = useMutation({
    mutationFn: () => api(`${base}/revise`, reportDraftSchema, { method: "POST", json: {} }),
    onSuccess: (d) => {
      refresh(d);
      onOpenDraft(d.id);
    },
  });
  const busy = save.isPending || finalize.isPending || revise.isPending;
  const error = save.error ?? finalize.error ?? revise.error;
  const setEdit = (key: string, e: Edit) => setEdits((cur) => ({ ...cur, [key]: { ...cur[key], ...e } }));

  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-center gap-2">
          <CardTitle>{draft.title}</CardTitle>
          <Badge tone={readOnly ? "ok" : "warn"}>{readOnly ? "Finalisé" : "Brouillon"}</Badge>
          <Badge tone="info">Données V{draft.data_version.number}</Badge>
          <span className="text-xs text-slate-500">révision {draft.revision}</span>
        </div>
        {draft.stale && (
          <div role="note" className="mt-3 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
            <p>
              {readOnly
                ? `Ce rapport a été émis avec les données V${draft.data_version.number}. Une version V${draft.current_version?.number} est maintenant disponible.`
                : `Ce brouillon repose sur les données V${draft.data_version.number}. Une version V${draft.current_version?.number} est maintenant disponible : les chiffres ci-dessous ne la reflètent pas.`}
            </p>
            <div className="mt-2">
              <Button size="sm" variant="outline" disabled={busy} onClick={() => revise.mutate()}>
                {revise.isPending ? "Révision en cours…" : `Créer une révision sur V${draft.current_version?.number}`}
              </Button>
              <span className="ml-2 text-xs">Chiffres recalculés par le moteur ; vos commentaires sont repris.</span>
            </div>
          </div>
        )}
        {readOnly && draft.stale_at_finalization && (
          <p className="mt-2 text-xs text-amber-800">Émis alors que les données avaient déjà évolué (mention portée sur le PDF).</p>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-3">
          {!readOnly && (
            <>
              <Button disabled={!dirty || busy} onClick={() => save.mutate({})}>
                {save.isPending ? "Enregistrement…" : dirty ? "Enregistrer les modifications" : "Aucune modification"}
              </Button>
              <a
                className="text-sm font-medium underline"
                href={`${API_BASE}${base}/preview.pdf`}
                target="_blank"
                rel="noreferrer"
              >
                Aperçu PDF
              </a>
              {dirty && <span className="text-xs text-amber-800">L&apos;aperçu ne montre que les modifications enregistrées.</span>}
            </>
          )}
          {readOnly && draft.report_id && (
            <a className="text-sm font-medium underline" href={`${API_BASE}/organizations/${orgId}/reports/${draft.report_id}/pdf`} download>
              Télécharger le PDF final
            </a>
          )}
          {readOnly && !draft.stale && (
            <Button variant="outline" size="sm" disabled={busy} onClick={() => revise.mutate()}>
              Créer une révision
            </Button>
          )}
        </div>
        {error != null && <div className="mt-3"><ErrorBox error={error} /></div>}
      </Card>

      {draft.sections.map((s) => (
        <SectionCard
          key={s.key}
          s={s}
          edit={edits[s.key]}
          readOnly={readOnly}
          onEdit={(e) => setEdit(s.key, e)}
          onRemove={() => save.mutate({ remove_sections: [s.key] })}
        />
      ))}

      {!readOnly && (
        <Card>
          <CardTitle>Ajouter une section libre</CardTitle>
          <p className="text-xs text-slate-500">Texte de votre rédaction, placé avant « Sources, hypothèses et limites ». Aucun chiffre n&apos;y est calculé.</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <input
              aria-label="Titre de la nouvelle section"
              className={`${fieldClass} max-w-sm`}
              placeholder="Titre"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
            />
            <Button
              variant="outline"
              disabled={!newTitle.trim() || dirty || busy}
              onClick={() => save.mutate({ add_free_sections: [{ title: newTitle.trim() }] })}
            >
              Ajouter
            </Button>
            {dirty && <span className="self-center text-xs text-slate-500">Enregistrez d&apos;abord vos modifications.</span>}
          </div>
        </Card>
      )}

      {!readOnly && (
        <Card>
          <CardTitle>Finaliser</CardTitle>
          <p className="text-sm text-slate-600">
            La finalisation produit le PDF définitif, rattaché à la version V{draft.data_version.number} des données ;
            il ne pourra plus être modifié (une révision crée un nouveau brouillon).
          </p>
          {draft.stale && (
            <label className="mt-2 flex items-start gap-2 text-sm text-amber-900">
              <input type="checkbox" className="mt-1" checked={acceptStale} onChange={(e) => setAcceptStale(e.target.checked)} />
              <span>
                J&apos;émets malgré tout ce rapport sur l&apos;ancienne version V{draft.data_version.number} (mention portée sur le PDF).
              </span>
            </label>
          )}
          <div className="mt-3 flex items-center gap-3">
            <Button
              disabled={busy || dirty || (draft.stale && !acceptStale)}
              onClick={() => finalize.mutate()}
            >
              {finalize.isPending ? "Finalisation…" : "Finaliser le rapport"}
            </Button>
            {dirty && <span className="text-xs text-slate-500">Enregistrez vos modifications avant de finaliser.</span>}
          </div>
        </Card>
      )}
    </div>
  );
}

export function ReportEditor({ orgId, draftId, onBack, onOpenDraft }: {
  orgId: string;
  draftId: string;
  onBack: () => void;
  onOpenDraft: (id: string) => void;
}) {
  const q = useQuery({
    queryKey: ["report-draft", orgId, draftId],
    queryFn: () => api(`/organizations/${orgId}/report-drafts/${draftId}`, reportDraftSchema),
  });
  return (
    <div className="space-y-3">
      <Button variant="ghost" size="sm" onClick={onBack}>
        ← Retour aux rapports
      </Button>
      {q.isLoading && <Loading />}
      {q.error != null && <ErrorBox error={q.error} />}
      {q.data && <Editor key={`${q.data.id}:${q.data.revision}`} orgId={orgId} draft={q.data} onOpenDraft={onOpenDraft} />}
    </div>
  );
}
