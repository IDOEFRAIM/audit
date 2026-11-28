"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle, PageHeader } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { api } from "@/lib/api";
import { isDemo, useOrg } from "@/lib/org-context";
import { orgSchema } from "@/lib/schemas";

const formSchema = z.object({
  name: z.string().trim().min(1, "Nom du dossier obligatoire").max(200),
  company_name: z.string().max(200),
  chart_of_accounts: z.string(),
  default_currency: z.string().regex(/^([A-Za-z]{3})?$/, "Code à 3 lettres (ex. XOF)"),
});
type Values = z.infer<typeof formSchema>;

function CreateForm() {
  const qc = useQueryClient();
  const router = useRouter();
  const { setActiveId } = useOrg();
  const form = useForm<Values>({
    resolver: zodResolver(formSchema),
    defaultValues: { name: "", company_name: "", chart_of_accounts: "SYSCOHADA", default_currency: "XOF" },
  });
  const create = useMutation({
    mutationFn: (v: Values) =>
      api("/organizations", orgSchema, {
        json: {
          name: v.name,
          company_name: v.company_name || null,
          chart_of_accounts: v.chart_of_accounts || null,
          default_currency: v.default_currency || null,
        },
      }),
    onSuccess: async (org) => {
      await qc.invalidateQueries({ queryKey: ["organizations"] });
      await qc.invalidateQueries({ queryKey: ["dossiers"] });
      setActiveId(org.id);
      form.reset();
      router.push("/imports");
    },
  });
  const e = form.formState.errors;
  return (
    <Card>
      <CardTitle>Nouveau dossier</CardTitle>
      <form className="grid gap-3 sm:grid-cols-2" onSubmit={form.handleSubmit((v) => create.mutate(v))}>
        <label className="block text-sm">
          <span className="mb-1 block text-slate-700">Nom du dossier</span>
          <input className={fieldClass} {...form.register("name")} />
          <span className="text-xs text-red-700">{e.name?.message}</span>
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-slate-700">Entreprise</span>
          <input className={fieldClass} {...form.register("company_name")} />
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-slate-700">Référentiel (choisi explicitement)</span>
          <select className={fieldClass} {...form.register("chart_of_accounts")}>
            <option value="">Non défini (indicateurs bloqués)</option>
            <option value="SYSCOHADA">SYSCOHADA (mapping simplifié, non validé)</option>
          </select>
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-slate-700">Devise</span>
          <input className={fieldClass} {...form.register("default_currency")} />
          <span className="text-xs text-red-700">{e.default_currency?.message}</span>
        </label>
        <div className="sm:col-span-2">
          <Button type="submit" disabled={create.isPending}>Créer et importer des données</Button>
        </div>
      </form>
      {create.error != null && <div className="mt-3"><ErrorBox error={create.error} /></div>}
    </Card>
  );
}

export function DossiersView() {
  const router = useRouter();
  const { active, setActiveId } = useOrg();
  const list = useQuery({
    queryKey: ["dossiers"],
    queryFn: () => api("/organizations?include_archived=true", z.array(orgSchema)),
  });
  return (
    <div className="space-y-4">
      <PageHeader
        title="Dossiers"
        subtitle="Un dossier regroupe une entreprise, ses imports versionnés, ses analyses et ses rapports."
      />
      {list.isLoading && <Loading />}
      {list.error != null && <ErrorBox error={list.error} />}
      {list.data && list.data.length === 0 && <EmptyBox>Aucun dossier. Créez-en un ci-dessous.</EmptyBox>}
      {list.data && list.data.length > 0 && (
        <Card className="overflow-x-auto">
          <CardTitle>Vos dossiers</CardTitle>
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs text-slate-500">
                <th className="px-2 py-1">Dossier</th><th className="px-2 py-1">Entreprise</th>
                <th className="px-2 py-1">Statut</th><th className="px-2 py-1" />
              </tr>
            </thead>
            <tbody>
              {list.data.map((o) => (
                <tr key={o.id} className="border-b border-slate-100">
                  <td className="px-2 py-1.5">
                    {o.name} {isDemo(o) && <Badge tone="warn">Démo fictive</Badge>}
                    {active?.id === o.id && <Badge tone="info">Ouvert</Badge>}
                  </td>
                  <td className="px-2 py-1.5">{o.company_name ?? "—"}</td>
                  <td className="px-2 py-1.5">
                    <Badge tone={o.status === "archived" ? "neutral" : "ok"}>{o.status === "archived" ? "Archivé" : "Actif"}</Badge>
                  </td>
                  <td className="px-2 py-1.5 text-right">
                    <Button variant="outline" size="sm" onClick={() => { setActiveId(o.id); router.push("/dossiers#actif"); }}>
                      Ouvrir
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
      <CreateForm />
    </div>
  );
}
