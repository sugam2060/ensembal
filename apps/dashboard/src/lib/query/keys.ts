export const queryKeys = {
  accounts: ["accounts"] as const,
  credits: (tenantId: string) => ["accounts", tenantId, "credits"] as const,
  workspaces: (tenantId: string) => ["accounts", tenantId, "workspaces"] as const,
  members: (tenantId: string) => ["accounts", tenantId, "members"] as const,
  invitations: (tenantId: string) => ["accounts", tenantId, "invitations"] as const,
  documents: (tenantId: string, assistantId: string) =>
    ["accounts", tenantId, "workspaces", assistantId, "documents"] as const,
  evals: (tenantId: string, assistantId: string, ...rest: string[]) =>
    ["accounts", tenantId, "workspaces", assistantId, "evals", ...rest] as const,
  workspaceMembers: (tenantId: string, assistantId: string) =>
    ["accounts", tenantId, "workspaces", assistantId, "members"] as const,
};
