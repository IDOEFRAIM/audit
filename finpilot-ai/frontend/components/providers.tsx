"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { ProvenanceProvider } from "@/components/provenance";
import { MissionProvider } from "@/lib/mission-context";
import { WorkModeProvider } from "@/lib/work-mode";
import { OrgProvider } from "@/lib/org-context";

export function Providers({ children }: { children: React.ReactNode }) {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: 1 } } }));
  return (
    <QueryClientProvider client={client}>
      <OrgProvider>
        <MissionProvider><WorkModeProvider><ProvenanceProvider>{children}</ProvenanceProvider></WorkModeProvider></MissionProvider>
      </OrgProvider>
    </QueryClientProvider>
  );
}
