import { z } from "zod";

export const workspaceSchema = z.object({ id: z.uuid(), name: z.string(), can_edit: z.boolean() });
export const workspaceListSchema = z.array(workspaceSchema);

export type Workspace = z.infer<typeof workspaceSchema>;
