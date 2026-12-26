"use server";

import { z } from "zod";

import { callApi } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { ticketSchema, widgetSettingsSchema } from "@/types/widget/widget";

type Target = { tenantId: string; assistantId: string };

const id = (value: string) => z.uuid().parse(value);

const base = ({ tenantId, assistantId }: Target) =>
  apiPath`/v1/tenants/${id(tenantId)}/assistants/${id(assistantId)}/widget`;

export async function saveOrigins({ origins, ...target }: Target & { origins: string[] }) {
  const body = { origins: z.array(z.string()).max(20).parse(origins) };
  return callApi("PUT", `${base(target)}/origins`, widgetSettingsSchema, body);
}

export async function saveDailyLimit({ credits, ...target }: Target & { credits: number | null }) {
  const body = {
    credits: z.number().int().min(0).max(1_000_000).nullable().parse(credits),
  };
  return callApi("PUT", `${base(target)}/limit`, widgetSettingsSchema, body);
}

export async function newWidgetKey(target: Target) {
  return callApi("POST", `${base(target)}/key`, widgetSettingsSchema);
}

export async function revokeWidgetKey(target: Target) {
  return callApi("DELETE", `${base(target)}/key`, widgetSettingsSchema);
}

export async function setTicketStatus({
  ticketId,
  status,
  ...target
}: Target & { ticketId: string; status: "open" | "closed" }) {
  const body = { status: z.enum(["open", "closed"]).parse(status) };
  return callApi("PUT", `${base(target)}/tickets/${id(ticketId)}`, ticketSchema, body);
}
