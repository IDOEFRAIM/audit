"use client";

import Link from "next/link";
import { EmptyBox, ErrorBox, Loading } from "@/components/ui/states";
import { useOrg } from "@/lib/org-context";
import type { Org } from "@/lib/schemas";

/** Rend les enfants avec l'organisation active, ou un état explicite (chargement, erreur, aucune organisation). */
export function OrgGate({ children }: { children: (org: Org) => React.ReactNode }) {
  const { active, isLoading, error } = useOrg();
  if (isLoading) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  if (!active)
    return (
      <EmptyBox>
        Aucune organisation. Créez-en une ou chargez les données de démonstration depuis{" "}
        <Link className="font-medium underline" href="/parametres">
          Paramètres
        </Link>
        .
      </EmptyBox>
    );
  return <>{children(active)}</>;
}
