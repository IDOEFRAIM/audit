"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { OrgGate } from "@/components/org-gate";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/card";
import { ErrorBox, fieldClass } from "@/components/ui/states";
import { api } from "@/lib/api";
import { aiStatusSchema, askResponseSchema, type AskResponse } from "@/lib/schemas";
import { AnswerView } from "./message-view";

const SUGGESTIONS = [
  "Pourquoi mes charges ont-elles augmenté ?",
  "Quels comptes expliquent la baisse du résultat ?",
  "Quels sont les principaux risques visibles dans mes données ?",
  "Quelles anomalies nécessitent une vérification ?",
  "Compare les performances des deux derniers mois.",
];

const formSchema = z.object({
  question: z.string().trim().min(3, "Posez une question (3 caractères minimum)").max(500, "500 caractères maximum"),
});
type Form = z.infer<typeof formSchema>;

type Turn = { id: string; question: string; useLlm: boolean; response?: AskResponse; error?: unknown };

function LlmStatus() {
  const q = useQuery({
    queryKey: ["ai-status"],
    queryFn: () => api("/ai/status", aiStatusSchema),
    refetchInterval: 30_000,
    retry: false,
  });
  if (q.isLoading) return <Badge>Vérification du LLM…</Badge>;
  if (q.data?.reachable) return <Badge tone="ok">LLM local joignable · {q.data.model}</Badge>;
  return (
    <span className="flex items-center gap-2">
      <Badge tone="warn">LLM local indisponible</Badge>
      <span className="text-xs text-slate-500">Les réponses seront des synthèses déterministes.</span>
    </span>
  );
}

function Chat({ orgId }: { orgId: string }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [conversationId, setConversationId] = useState<string | undefined>();
  // Par défaut : réponse déterministe immédiate ; la rédaction par l'IA locale est facultative.
  const [useLlm, setUseLlm] = useState(false);
  const [controller, setController] = useState<AbortController | null>(null);
  const form = useForm<Form>({ resolver: zodResolver(formSchema), defaultValues: { question: "" } });

  const ask = useMutation({
    mutationFn: ({ question, llm, signal }: { question: string; llm: boolean; signal: AbortSignal }) =>
      api(`/organizations/${orgId}/ai/ask`, askResponseSchema, {
        json: { question, use_llm: llm, conversation_id: conversationId },
        signal,
      }),
  });

  function cancel() {
    controller?.abort(); // interrompt l'ATTENTE du navigateur uniquement : le serveur peut poursuivre le calcul
  }

  function submit(question: string, llm: boolean = useLlm) {
    const id = crypto.randomUUID();
    const c = new AbortController();
    setController(c);
    setTurns((t) => [...t, { id, question, useLlm: llm }]);
    ask.mutate(
      { question, llm, signal: c.signal },
      {
        onSuccess: (response) => {
          setConversationId(response.conversation_id);
          setTurns((t) => t.map((x) => (x.id === id ? { ...x, response } : x)));
        },
        onError: (error) => setTurns((t) => t.map((x) => (x.id === id ? { ...x, error } : x))),
      },
    );
    form.reset();
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <LlmStatus />
        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input type="checkbox" checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} />
          Rédaction par l&apos;IA locale en plus (plusieurs minutes sur processeur seul)
        </label>
      </div>

      <div className="flex flex-wrap gap-2" aria-label="Questions suggérées">
        {SUGGESTIONS.map((s) => (
          <button
            key={s}
            type="button"
            disabled={ask.isPending}
            onClick={() => submit(s)}
            className="rounded-full border border-slate-300 bg-white px-3 py-1 text-xs text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            {s}
          </button>
        ))}
      </div>

      <div className="space-y-4" aria-live="polite">
        {turns.length === 0 && (
          <p className="rounded-lg border border-dashed border-slate-300 bg-white p-6 text-sm text-slate-600">
            Posez une question sur vos données importées. Les chiffres viennent toujours des calculs du serveur ; l&apos;IA ne
            fait qu&apos;expliquer, et sa réponse est rejetée si elle contient un chiffre non justifié.
          </p>
        )}
        {turns.map((t) => (
          <div key={t.id} className="space-y-2">
            <p className="ml-auto w-fit max-w-[90%] rounded-2xl bg-slate-900 px-4 py-2 text-sm text-white">{t.question}</p>
            {t.response && <AnswerView r={t.response} />}
            {t.response && t.response.mode === "deterministic" && ["llm_disabled", "llm_busy"].includes(t.response.fallback_reason ?? "") && (
              <Button variant="outline" size="sm" disabled={ask.isPending} onClick={() => submit(t.question, true)}>
                Rédiger aussi avec l&apos;IA locale
              </Button>
            )}
            {t.error != null && <ErrorBox error={t.error} />}
            {!t.response && t.error == null && (
              <div role="status" className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-500">
                <span className="animate-pulse">
                  {t.useLlm
                    ? "Calcul des faits puis rédaction par l'IA locale… cela peut prendre plusieurs minutes sur processeur seul. En cas d'échec, une synthèse déterministe sera affichée."
                    : "Calcul en cours…"}
                </span>
                {t.useLlm && <Button variant="outline" size="sm" onClick={cancel}>Annuler l&apos;attente</Button>}
                {t.useLlm && (
                  <span className="text-xs text-slate-500">
                    L&apos;annulation n&apos;arrête que l&apos;attente dans votre navigateur ; le serveur peut terminer la rédaction en cours.
                  </span>
                )}
              </div>
            )}
          </div>
        ))}
      </div>

      <form onSubmit={form.handleSubmit((v) => submit(v.question))} className="flex flex-col gap-1 sm:flex-row sm:items-start sm:gap-2">
        <div className="flex-1">
          <input
            className={fieldClass}
            placeholder="Votre question…"
            aria-label="Votre question"
            disabled={ask.isPending}
            {...form.register("question")}
          />
          <span className="text-xs text-red-700">{form.formState.errors.question?.message}</span>
        </div>
        <Button type="submit" disabled={ask.isPending}>Envoyer</Button>
      </form>
    </div>
  );
}

export function ChatView() {
  return (
    <div>
      <PageHeader
        title="Analyste IA"
        subtitle="Posez une question sur vos chiffres : le moteur comptable calcule, l'IA locale explique."
        info="Ce n'est ni un audit ni un avis professionnel : l'IA n'effectue aucun calcul et peut se tromper."
      />
      <OrgGate>{(org) => <Chat key={org.id} orgId={org.id} />}</OrgGate>
    </div>
  );
}
