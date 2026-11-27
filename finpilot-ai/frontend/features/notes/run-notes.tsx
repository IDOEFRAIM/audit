"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { ErrorBox } from "@/components/ui/states";
import { api } from "@/lib/api";
import { noteSchema } from "@/lib/schemas";

/** Observations de l'utilisateur sur une analyse enregistrée. Ajout seul : le résultat calculé n'est jamais modifié. */
export function RunNotes({ orgId, runId }: { orgId: string; runId: string }) {
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const key = ["notes", orgId, runId];
  const notes = useQuery({ queryKey: key, queryFn: () => api(`/organizations/${orgId}/runs/${runId}/notes`, z.array(noteSchema)) });
  const add = useMutation({
    mutationFn: () => api(`/organizations/${orgId}/runs/${runId}/notes`, noteSchema, { json: { text } }),
    onSuccess: () => {
      setText("");
      qc.invalidateQueries({ queryKey: key });
    },
  });
  return (
    <Card>
      <CardTitle>Vos observations</CardTitle>
      <p className="text-xs text-slate-500">
        Notées avec cette analyse et reprises dans le rapport (étiquetées « non calculées par le moteur »). Elles ne
        modifient pas les résultats.
      </p>
      {notes.data && notes.data.length > 0 && (
        <ul className="mt-2 space-y-2 text-sm" aria-label="Observations enregistrées">
          {notes.data.map((n) => (
            <li key={n.id} className="rounded-md bg-slate-50 p-2">
              <span className="text-xs text-slate-500">{new Date(n.created_at).toLocaleString("fr-FR")}</span>
              <p className="whitespace-pre-wrap">{n.text}</p>
            </li>
          ))}
        </ul>
      )}
      <label className="mt-3 block text-xs text-slate-600">
        Nouvelle observation
        <textarea
          className="mt-1 min-h-20 w-full rounded-md border border-slate-300 p-2 text-sm"
          value={text}
          maxLength={5000}
          onChange={(e) => setText(e.target.value)}
        />
      </label>
      <div className="mt-2">
        <Button disabled={!text.trim() || add.isPending} onClick={() => add.mutate()}>
          {add.isPending ? "Enregistrement…" : "Enregistrer l'observation"}
        </Button>
      </div>
      {add.error != null && <div className="mt-2"><ErrorBox error={add.error} /></div>}
      {notes.error != null && <div className="mt-2"><ErrorBox error={notes.error} /></div>}
    </Card>
  );
}
