"use client";

import { PageHeader } from "@/components/ui/card";
import { Section } from "@/components/ui/section";
import { DossierView } from "./dossier-view";
import { DossiersView } from "./dossiers-view";
import { SettingsView } from "@/features/settings/settings-view";

/** Dossiers & Paramètres : liste des dossiers, dossier actif (versions, historique) et réglages dans un seul écran. */
export function DossiersParametresView() {
  return (
    <div>
      <PageHeader
        title="Dossiers & Paramètres"
        subtitle="Dossiers clients, versions de données du dossier actif et réglages. Le dossier actif se change dans la barre du haut."
        info="Application locale mono-utilisateur : le dossier actif regroupe une entreprise, ses imports versionnés, ses analyses et ses rapports."
      />
      <div className="space-y-3">
        <Section id="dossiers" title="Dossiers"><DossiersView /></Section>
        <Section id="actif" title="Dossier actif : versions et historique"><DossierView /></Section>
        <Section id="parametres" title="Paramètres" defaultOpen={false}><SettingsView /></Section>
      </div>
    </div>
  );
}
