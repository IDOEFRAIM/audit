"use client";

import { Check, FileText, Menu, MessageSquare, Search } from "lucide-react";
import { useState, type ReactNode } from "react";
import { EmptyState, FormRow, KeyFigures, Notice, PageTitle, Pill, SaveIndicator, SubTabs, TableShell, segClass, tabClass } from "@/components/ds";
import { AnalysisTemplate, EditorTemplate, GridTemplate, ReconciliationTemplate, ReportTemplate, Surface, Toolbar } from "@/components/templates";
import { Button } from "@/components/ui/button";
import { ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { cn } from "@/lib/utils";

/**
 * Galerie du design system (adresse /design-system, hors menu). Elle montre les fondations visuelles et les modèles de pages avec des
 * données D'ILLUSTRATION : aucune fonctionnalité des étapes IV à VII n'est développée ici, rien n'est enregistré.
 */
const COLORS: [string, string, string][] = [
  ["Marine 900", "bg-navy-900", "Titres, identité"], ["Marine 800", "bg-navy-800", "Action principale, sélection"], ["Marine 100", "bg-navy-100", "Sélection légère"], ["Marine 50", "bg-navy-50", "Ligne active"],
  ["Ardoise 700", "bg-slate-700", "Texte secondaire"], ["Ardoise 200", "bg-slate-200", "Bordures"], ["Fond", "bg-[#f6f7f9]", "Fond d'application"],
  ["Positif", "bg-emerald-600", "Terminé, concordant"], ["Attention", "bg-amber-500", "À revoir, décision attendue"], ["Erreur", "bg-red-700", "Blocage, exception, contradiction"],
];
const TEMPLATES = [["grid", "Grand tableau / feuille"], ["recon", "Rapprochement"], ["analysis", "Analyse"], ["editor", "Rédaction"], ["report", "Rapport"], ["follow", "Suivi"]] as const;
type T = (typeof TEMPLATES)[number][0];
const LINES = [["601100", "Achats de marchandises", "48 215 000", "46 980 000"], ["401100", "Fournisseurs", "12 430 500", "12 430 500"], ["521000", "Banque", "8 904 200", "8 650 000"], ["707100", "Ventes de marchandises", "71 300 000", "69 125 000"], ["411100", "Clients", "15 780 000", "15 780 000"]];

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h2 className="border-b border-slate-200 pb-1 text-sm font-semibold text-navy-900">{title}</h2>
      {children}
    </section>
  );
}
function Demo({ cols = ["Compte", "Libellé", "Exercice N", "Exercice N-1"], max = "16rem" }: { cols?: string[]; max?: string }) {
  return (
    <TableShell label="Illustration" maxHeight={max}>
      <table className="w-full">
        <thead><tr>{cols.map((c, i) => <th key={c} className={cn("py-1.5", i > 1 && "!text-right")}>{c}</th>)}</tr></thead>
        <tbody>{LINES.map((l, i) => <tr key={l[0]} className={i === 2 ? "bg-navy-50" : "hover:bg-slate-50"}>{l.slice(0, cols.length).map((v, j) => <td key={j} className={cn("py-1.5", j > 1 && "tabular text-right")}>{v}</td>)}</tr>)}</tbody>
      </table>
    </TableShell>
  );
}
const filters = (
  <>
    <input className={cn(fieldClass, "w-52")} placeholder="Rechercher…" aria-label="Recherche (illustration)" />
    <select className={cn(fieldClass, "w-40")} aria-label="Filtre (illustration)" defaultValue="all"><option value="all">Tous les cycles</option></select>
  </>
);
const actions = (<><Button size="sm" variant="outline">Exporter</Button><Button size="sm">Action principale</Button></>);
const figures = <KeyFigures items={[{ label: "Lignes", value: "1 248" }, { label: "Examinées", value: "312" }, { label: "Écarts", value: "14" }, { label: "À justifier", value: "6" }, { label: "Montant en écart", value: "2 429 200" }]} />;

function Template({ id }: { id: T }) {
  if (id === "grid") return <GridTemplate toolbar={<Toolbar filters={filters} actions={actions} />} figures={figures} grid={<Demo />} detail={<Surface title="Détail de la ligne"><div className="space-y-1 p-3 text-[13px]"><p className="font-semibold">521000 — Banque</p><p className="text-slate-600">Pièces, explication, preuve et historique de la ligne choisie.</p></div></Surface>} footnote="La grille garde sa position quand le détail s'ouvre." />;
  if (id === "recon") return <ReconciliationTemplate toolbar={<Toolbar filters={filters} actions={actions} />} figures={figures} left={<Surface title="Source A — comptabilité"><Demo cols={["Compte", "Libellé", "Montant"]} max="11rem" /></Surface>} right={<Surface title="Source B — relevé ou tiers"><Demo cols={["Compte", "Libellé", "Montant"]} max="11rem" /></Surface>} differences={<Surface title="Écarts à expliquer" aside="jamais rapprochés automatiquement"><Demo max="9rem" /></Surface>} />;
  if (id === "analysis") return <AnalysisTemplate toolbar={<Toolbar filters={filters} actions={actions} />} figures={figures} chart={<Surface title="Évolution" aside="XOF"><div className="flex h-48 items-end gap-3 px-4 pb-3 pt-6" role="img" aria-label="Illustration de graphique : le tableau voisin donne les valeurs">{[42, 55, 48, 71, 66, 80].map((v, i) => <div key={i} className="flex flex-1 flex-col items-center gap-1"><div className="w-full rounded-sm bg-navy-700" style={{ height: `${v * 1.7}px` }} /><span className="text-[11px] text-slate-500">T{i + 1}</span></div>)}</div></Surface>} table={<Surface title="Valeurs"><Demo cols={["Compte", "Libellé", "Montant"]} max="12rem" /></Surface>} />;
  if (id === "editor") return <EditorTemplate toolbar={<Toolbar filters={<Pill tone="neutral">Brouillon</Pill>} actions={<><SaveIndicator state="saved" at="14:02" /><Button size="sm">Soumettre à revue</Button></>} />} outline={<Surface title="Plan"><ol className="p-2 text-[13px]">{["Synthèse", "Périmètre", "Travaux", "Constats", "Limites"].map((x, i) => <li key={x} className={cn("rounded px-2 py-1", i === 0 && "bg-navy-50 font-semibold text-navy-900")}>{i + 1}. {x}</li>)}</ol></Surface>} document={<Surface><article className="mx-auto max-w-[68ch] space-y-3 px-6 py-5 text-[14px] leading-relaxed"><h3 className="text-base font-semibold text-navy-900">Synthèse</h3><p>Le texte est rédigé dans une colonne de lecture limitée. Chaque affirmation peut renvoyer à une source ouverte dans le panneau de droite, sans quitter la rédaction.</p><p className="text-slate-500">Paragraphe d&apos;illustration.</p></article></Surface>} context={<Surface title="Sources et preuves"><ul className="space-y-1 p-2 text-[13px]">{["Feuille de travail", "Pièce justificative", "Constat F-001"].map((x) => <li key={x} className="flex items-center gap-2"><FileText aria-hidden className="h-3.5 w-3.5 text-slate-500" />{x}</li>)}</ul></Surface>} />;
  if (id === "report") return <ReportTemplate states={<ol className="flex flex-wrap gap-1 text-xs" aria-label="État du document">{["Brouillon", "Revu", "Préparé", "Communication enregistrée"].map((x, i) => <li key={x} className={cn("rounded px-2 py-0.5 ring-1 ring-inset", i === 0 ? "bg-navy-800 text-white ring-navy-800" : "text-slate-500 ring-slate-200")}>{x}</li>)}</ol>} preview={<Surface title="Aperçu fidèle"><div className="mx-auto my-4 h-56 w-[22rem] max-w-full border border-slate-200 bg-white p-5 text-[11px] text-slate-600"><p className="text-sm font-semibold text-navy-900">Titre du rapport</p><p className="mt-2">Document d&apos;illustration.</p></div></Surface>} side={<Surface title="Versions"><ul className="space-y-1 p-3 text-[13px]"><li>Version 2 — Brouillon</li><li className="text-slate-500">Version 1 — Revue</li></ul></Surface>} />;
  return <GridTemplate toolbar={<Toolbar filters={filters} actions={<Button size="sm">Ajouter un suivi</Button>} />} figures={<KeyFigures items={[{ label: "Ouvertes", value: 12 }, { label: "En cours", value: 5 }, { label: "Mises en œuvre", value: 8 }, { label: "Échues", value: 2 }]} />} grid={<TableShell label="Registre de suivi" maxHeight="16rem"><table className="w-full"><thead><tr><th className="py-1.5">Recommandation</th><th>Responsable</th><th>Échéance</th><th>État</th></tr></thead><tbody>{[["Formaliser le rapprochement", "DAF", "2025-03-31", "attention", "En cours"], ["Séparer saisie et paiement", "DG", "2025-01-15", "error", "Échue"], ["Archiver les bons", "Magasin", "2025-02-28", "ok", "Mise en œuvre"]].map((r) => <tr key={r[0]}><td className="py-1.5 font-medium">{r[0]}</td><td>{r[1]}</td><td className="tabular">{r[2]}</td><td><Pill tone={r[3] as "attention"}>{r[4]}</Pill></td></tr>)}</tbody></table></TableShell>} />;
}

export function DesignSystemView() {
  const [tpl, setTpl] = useState<T>("grid");
  const [sub, setSub] = useState<"a" | "b" | "c">("a");
  return (
    <div className="space-y-6" data-testid="design-system">
      <PageTitle crumbs={[{ label: "Référence interne" }]} title="Design system FinPilot" subtitle="Fondations visuelles et modèles de pages. Données d'illustration : aucune fonctionnalité, rien n'est enregistré." />
      <Block title="Couleurs">
        <ul className="grid grid-cols-2 gap-2 sm:grid-cols-5">{COLORS.map(([n, c, u]) => <li key={n} className="overflow-hidden rounded-md border border-slate-200 bg-white"><span className={cn("block h-8", c)} /><span className="block px-2 py-1 text-xs"><b className="block text-slate-900">{n}</b><span className="text-slate-500">{u}</span></span></li>)}</ul>
      </Block>
      <div className="grid gap-6 xl:grid-cols-2">
        <Block title="Typographie (Geist)">
          <div className="space-y-1 rounded-md border border-slate-200 bg-white p-3">
            <p className="text-xl font-semibold text-navy-900">Titre d&apos;accueil — 20 px / 600</p>
            <p className="text-base font-semibold text-navy-900">Titre de page — 16 px / 600</p>
            <p className="text-sm font-semibold text-navy-900">Titre de section — 14 px / 600</p>
            <p className="text-sm">Texte courant — 14 px / 400</p>
            <p className="text-[13px]">Tableaux et formulaires — 13 px</p>
            <p className="text-xs text-slate-500">Aide et métadonnées — 12 px</p>
            <p className="tabular text-[13px]">Chiffres tabulaires : 1 111 111 · 8 888 888</p>
          </div>
        </Block>
        <Block title="Actions, icônes et navigation">
          <div className="space-y-3 rounded-md border border-slate-200 bg-white p-3">
            <div className="flex flex-wrap items-center gap-2"><Button>Principale</Button><Button variant="outline">Secondaire</Button><Button variant="ghost">Discrète</Button><Button variant="danger">Destructive</Button><Button disabled>Indisponible</Button><Button size="sm">Petite (28 px)</Button></div>
            <div className="flex items-center gap-3 text-slate-700">{[Menu, Search, FileText, Check, MessageSquare].map((I, i) => <I key={i} aria-hidden className="h-4 w-4" />)}<span className="text-xs text-slate-500">Lucide, 16 px, trait par défaut, toujours avec un libellé ou un nom accessible.</span></div>
            <div className="inline-flex gap-0.5 rounded-md border border-slate-200 p-0.5">{["Accueil", "Préparer", "Évaluer"].map((x, i) => <button key={x} type="button" className={segClass(i === 2)}>{x}</button>)}</div>
            <div className="flex gap-4 border-b border-slate-200">{["Questionnaire", "Tests", "Autorisations"].map((x, i) => <button key={x} type="button" className={tabClass(i === 0)}>{x}</button>)}</div>
            <SubTabs label="Vues (illustration)" tabs={[["a", "Tableau de bord"], ["b", "Règles"], ["c", "Appréciations"]]} value={sub} onChange={setSub} />
          </div>
        </Block>
        <Block title="Formulaires">
          <div className="grid gap-3 rounded-md border border-slate-200 bg-white p-3 sm:grid-cols-2">
            <FormRow label="Intitulé" required><input className={fieldClass} defaultValue="Rapprochement bancaire" /></FormRow>
            <FormRow label="Cycle"><select className={fieldClass} defaultValue="t"><option value="t">Trésorerie</option></select></FormRow>
            <FormRow label="Montant" error="Saisissez un nombre."><input className={cn(fieldClass, "border-red-400")} defaultValue="abc" /></FormRow>
            <FormRow label="Responsable" hint="Une valeur absente se dit « Inconnu »."><input className={fieldClass} placeholder="Inconnu" /></FormRow>
          </div>
        </Block>
        <Block title="États">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2"><Pill>Neutre</Pill><Pill tone="info">En revue</Pill><Pill tone="ok">Terminé</Pill><Pill tone="attention">À revoir</Pill><Pill tone="error">Blocage</Pill><SaveIndicator state="saving" /><SaveIndicator state="saved" at="09:12" /><SaveIndicator state="error" /></div>
            <Notice tone="attention" title="Attention">Une décision est attendue avant de poursuivre.</Notice>
            <ErrorBox error={new Error("Le serveur n'a pas répondu. Réessayez.")} />
            <Loading />
            <EmptyState title="Aucun élément" hint="Dites pourquoi c'est vide et proposez le geste suivant." action={<Button size="sm">Ajouter</Button>} />
          </div>
        </Block>
      </div>
      <Block title="Modèles de pages pour les étapes à venir">
        <SubTabs label="Modèles de pages" tabs={TEMPLATES} value={tpl} onChange={setTpl} />
        <Template id={tpl} />
      </Block>
    </div>
  );
}
