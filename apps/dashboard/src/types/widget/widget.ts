import { z } from "zod";

export const widgetSettingsSchema = z.object({
  key: z.string().nullable(),
  script_tag: z.string().nullable(),
  origins: z.array(z.string()),
  daily_limit_credits: z.number().nullable(),
  spent_today_credits: z.number(),
});

export const ticketSchema = z.object({
  id: z.uuid(),
  email: z.string(),
  question: z.string(),
  status: z.enum(["open", "closed"]),
  created_at: z.string(),
});
export const ticketListSchema = z.array(ticketSchema);

export type WidgetSettings = z.infer<typeof widgetSettingsSchema>;
export type Ticket = z.infer<typeof ticketSchema>;
