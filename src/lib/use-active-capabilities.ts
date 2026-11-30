import { useQuery } from "@tanstack/react-query";

import { fetchActiveProvider, fetchProviders } from "@/lib/api";

/**
 * Capabilities of the provider that is actually configured.
 *
 * Screens use this to hide controls the active provider cannot honour, so a control that is
 * never offered cannot fail when clicked. An unconfigured or unrecognised provider yields an
 * empty set, which hides every gated control rather than assuming one is available.
 */
export function useActiveCapabilities() {
  const activeQuery = useQuery({ queryKey: ["active-provider"], queryFn: fetchActiveProvider });
  const providersQuery = useQuery({ queryKey: ["providers"], queryFn: fetchProviders });

  const activeId = activeQuery.data?.provider;
  const capabilities = new Set(
    providersQuery.data?.find((provider) => provider.id === activeId)?.capabilities ?? [],
  );

  return { capabilities, activeId, isLoading: activeQuery.isLoading || providersQuery.isLoading };
}
