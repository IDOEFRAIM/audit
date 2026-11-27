"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, CardTitle, PageHeader } from "@/components/ui/card";
import { ErrorBox, fieldClass } from "@/components/ui/states";
import { api, fetchHealth } from "@/lib/api";
import { isDemo, useOrg } from "@/lib/org-context";
import { orgSchema, type Org } from "@/lib/schemas";

const formSchema = z.object({
  name: z.string().trim().min(1, "Nom obligatoire").max(200),
  chart_of_accounts: z.string(),
  default_currency: z.string().regex(/^([A-Za-z]{3})?$/, "Code à 3 lettres (ex. XOF)"),
});
type FormValues = z.infer<typeof formSchema>;

function Field({ label, error, children }: { label: string; error?: string; children: React.ReactNode }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block text-slate-700">{label}</span>
      {children}
      {error && <span className="mt-1 block text-xs text-red-700">{error}</span>}
    </label>
  );
}

function ChartSelect(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select className={fieldClass} {...props}>
      <option value="">Non défini (indicateurs bloqués)</option>
      <option value="SYSCOHADA">SYSCOHADA (prise en charge prudente)</option>
    </select>
  );
}

function CreateOrgForm() {
  const qc = useQueryClient();
  const { setActiveId } = useOrg();
  const form = useForm<FormValues>({
    resolver: zodResolver(formSchema),
    defaultValues: { name: "", chart_of_accounts: "SYSCOHADA", default_currency: "XOF" },
  });
  const create = useMutation({
    mutationFn: (v: FormValues) =>
      api("/organizations", orgSchema, {
        json: {
          name: v.name,
          chart_of_accounts: v.chart_of_accounts || null,
          default_currency: v.default_currency || null,
        },
      }),
    onSuccess: async (org) => {
      await qc.invalidateQueries({ queryKey: ["organizations"] });
      setActiveId(org.id);
      form.reset();
    },
  });
  const e = form.formState.errors;
  return (
    <Card>
      <CardTitle>Nouvelle organisation</CardTitle>
      <form className="grid gap-3 sm:grid-cols-2" onSubmit={form.handleSubmit((v) => create.mutate(v))}>
        <Field label="Nom" error={e.name?.message}>
          <input className={fieldClass} {...form.register("name")} />
        </Field>
        <Field label="Devise par défaut" error={e.default_currency?.message}>
          <input className={fieldClass} {...form.register("default_currency")} />
        </Field>
        <Field label="Référentiel comptable (choisi explicitement)">
          <ChartSelect {...form.register("chart_of_accounts")} />
        </Field>
        <div className="flex items-end">
          <Button type="submit" disabled={create.isPending}>
            Créer
          </Button>
        </div>
      </form>
      {create.error && <div className="mt-3"><ErrorBox error={create.error} /></div>}
    </Card>
  );
}

function ActiveOrgSettings({ org }: { org: Org }) {
  const qc = useQueryClient();
  const patch = useMutation({
    mutationFn: (body: Record<string, string | null>) =>
      api(`/organizations/${org.id}`, orgSchema, { method: "PATCH", json: body }),
    onSuccess: () => qc.invalidateQueries(),
  });
  return (
    <Card>
      <CardTitle hint={org.name}>Organisation active</CardTitle>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Référentiel comptable">
          <ChartSelect
            key={org.id + (org.chart_of_accounts ?? "")}
            defaultValue={org.chart_of_accounts ?? ""}
            onChange={(e) => patch.mutate({ chart_of_accounts: e.target.value || null })}
          />
        </Field>
        <Field label="Devise par défaut">
          <input
            key={org.id + (org.default_currency ?? "")}
            className={fieldClass}
            defaultValue={org.default_currency ?? ""}
            maxLength={3}
            onBlur={(e) => {
              const v = e.target.value.trim();
              if (v !== (org.default_currency ?? "") && /^([A-Za-z]{3})?$/.test(v)) {
                patch.mutate({ default_currency: v || null });
              }
            }}
          />
        </Field>
      </div>
      <p className="mt-3 text-xs text-slate-500">
        Le référentiel n&apos;est jamais déduit du pays : sans choix explicite, les indicateurs sont bloqués.
      </p>
      {patch.error && <div className="mt-3"><ErrorBox error={patch.error} /></div>}
    </Card>
  );
}

function DemoCard() {
  const qc = useQueryClient();
  const { setActiveId } = useOrg();
  const demo = useMutation({
    mutationFn: () => api("/demo", orgSchema, { method: "POST" }),
    onSuccess: async (org) => {
      await qc.invalidateQueries();
      setActiveId(org.id);
    },
  });
  return (
    <Card>
      <CardTitle>Données de démonstration</CardTitle>
      <p className="mb-3 text-sm text-slate-600">
        Crée une organisation clairement marquée « [DÉMO] » avec un journal et une balance <strong>fictifs</strong>{" "}
        (XOF) pour découvrir l&apos;application. Rien n&apos;est chargé sans cette action.
      </p>
      <Button variant="outline" onClick={() => demo.mutate()} disabled={demo.isPending}>
        Charger les données de démonstration
      </Button>
      {demo.error && <div className="mt-3"><ErrorBox error={demo.error} /></div>}
    </Card>
  );
}

function SystemCard() {
  const { data } = useQuery({ queryKey: ["health"], queryFn: fetchHealth });
  return (
    <Card>
      <CardTitle>Système</CardTitle>
      <dl className="grid gap-1 text-sm sm:grid-cols-[14rem_1fr]">
        <dt className="text-slate-500">Mode</dt>
        <dd>Mono-utilisateur local, sans authentification ni isolation multi-tenant de production.</dd>
        <dt className="text-slate-500">LLM local (configuré)</dt>
        <dd className="font-mono text-xs">{data?.llm_configured_url ?? "—"}</dd>
      </dl>
      <p className="mt-2 text-xs text-slate-500">
        Le tableau de bord, les imports et les calculs fonctionnent sans LLM.
      </p>
    </Card>
  );
}

export function SettingsView() {
  const { active } = useOrg();
  return (
    <div className="space-y-4">
      <PageHeader title="Paramètres" subtitle="Organisations, référentiel comptable et système." />
      {active && !isDemo(active) && <ActiveOrgSettings org={active} />}
      {active && isDemo(active) && (
        <Card>
          <CardTitle>Organisation active</CardTitle>
          <p className="text-sm text-slate-600">Organisation de démonstration : réglages figés (SYSCOHADA, XOF).</p>
        </Card>
      )}
      <CreateOrgForm />
      <DemoCard />
      <SystemCard />
    </div>
  );
}
