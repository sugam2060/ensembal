import { environmentManager, QueryClient } from "@tanstack/react-query";

const makeClient = () => new QueryClient({ defaultOptions: { queries: { staleTime: 30_000 } } });

let browserClient: QueryClient | undefined;

/** A new client for every server request, so one user's data never reaches another. */
export function getQueryClient(): QueryClient {
  if (environmentManager.isServer()) return makeClient();
  return (browserClient ??= makeClient());
}
