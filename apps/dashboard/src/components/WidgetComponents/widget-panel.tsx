"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { LuCopy, LuRefreshCw } from "react-icons/lu";
import { toast } from "sonner";

import { newWidgetKey, revokeWidgetKey, saveDailyLimit, saveOrigins } from "@/app/actions/widget";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { LoadError } from "@/components/shared/query-state";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { TicketList } from "@/components/WidgetComponents/ticket-list";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import { widgetSettingsSchema, type WidgetSettings } from "@/types/widget/widget";

type Props = { tenantId: string; assistantId: string; canEdit: boolean };

export function WidgetPanel({ tenantId, assistantId, canEdit }: Props) {
  const settings = useQuery({
    queryKey: queryKeys.widget(tenantId, assistantId),
    queryFn: () =>
      getJson(`/v1/tenants/${tenantId}/assistants/${assistantId}/widget`, widgetSettingsSchema),
  });
  if (settings.isPending) return <Skeleton className="m-6 h-24" />;
  if (settings.isError) return <LoadError onRetry={() => void settings.refetch()} />;
  return (
    <section className="space-y-6 border-b p-6" aria-labelledby="widget-heading">
      <div>
        <h2 id="widget-heading" className="font-medium">
          Website widget
        </h2>
        <p className="text-sm text-muted-foreground">
          Add your websites below, then paste the script tag before the end of their pages.
        </p>
      </div>
      <ScriptTag
        tenantId={tenantId}
        assistantId={assistantId}
        canEdit={canEdit}
        settings={settings.data}
      />
      {canEdit && (
        <>
          <div className="grid gap-6 lg:grid-cols-2">
            <Origins tenantId={tenantId} assistantId={assistantId} saved={settings.data.origins} />
            <DailyLimit tenantId={tenantId} assistantId={assistantId} settings={settings.data} />
          </div>
          <TicketList tenantId={tenantId} assistantId={assistantId} />
        </>
      )}
    </section>
  );
}

function ScriptTag({ settings, canEdit, ...target }: Props & { settings: WidgetSettings }) {
  const invalidate = queryKeys.widget(target.tenantId, target.assistantId);
  const rotate = useApiMutation(newWidgetKey, {
    success: "New key made",
    invalidate,
  });
  const revoke = useApiMutation(revokeWidgetKey, {
    success: "Key removed",
    invalidate,
  });
  const tag = settings.script_tag;

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      toast.success("Copied");
    } catch {
      toast.error("Could not copy. Select the text instead.");
    }
  }

  return (
    <div className="space-y-2">
      {tag ? (
        <code className="block rounded-lg border bg-muted/50 px-3 py-2 text-xs break-all">
          {tag}
        </code>
      ) : (
        <p className="text-sm text-muted-foreground">
          No key yet. One is made when the assistant is first published.
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {tag && (
          <Button variant="outline" size="sm" onClick={() => void copy(tag)}>
            <LuCopy aria-hidden="true" />
            Copy script tag
          </Button>
        )}
        {canEdit && tag && (
          <>
            <ConfirmDialog
              trigger={
                <Button variant="ghost" size="sm" disabled={rotate.isPending}>
                  <LuRefreshCw aria-hidden="true" />
                  New key
                </Button>
              }
              title="Replace the key?"
              description="The old script tag stops working at once. Paste the new one on your website."
              confirm="Replace key"
              onConfirm={() => rotate.mutate(target)}
            />
            <ConfirmDialog
              trigger={
                <Button variant="ghost" size="sm" disabled={revoke.isPending}>
                  Remove key
                </Button>
              }
              title="Remove the key?"
              description="The widget stops working on every website until a new key is made."
              confirm="Remove key"
              onConfirm={() => revoke.mutate(target)}
            />
          </>
        )}
        {canEdit && !tag && (
          <Button variant="outline" size="sm" onClick={() => rotate.mutate(target)}>
            Make a key
          </Button>
        )}
      </div>
    </div>
  );
}

function Origins({
  tenantId,
  assistantId,
  saved,
}: {
  tenantId: string;
  assistantId: string;
  saved: string[];
}) {
  const [text, setText] = useState(saved.join("\n"));
  const save = useApiMutation(saveOrigins, {
    success: "Websites saved",
    invalidate: queryKeys.widget(tenantId, assistantId),
    onSuccess: (data) => setText(data.origins.join("\n")),
  });
  return (
    <form
      className="space-y-2"
      onSubmit={(event) => {
        event.preventDefault();
        const origins = text.split("\n").map((line) => line.trim());
        save.mutate({
          tenantId,
          assistantId,
          origins: origins.filter(Boolean),
        });
      }}
    >
      <Label htmlFor="origins">Websites that may show the widget</Label>
      <Textarea
        id="origins"
        rows={3}
        value={text}
        placeholder="https://www.example.com"
        onChange={(event) => setText(event.target.value)}
        aria-describedby="origins-help"
      />
      <p id="origins-help" className="text-xs text-muted-foreground">
        One address a line, without a path. With none listed, no website can use it.
      </p>
      <Button type="submit" size="sm" disabled={save.isPending}>
        Save websites
      </Button>
    </form>
  );
}

function DailyLimit({
  tenantId,
  assistantId,
  settings,
}: {
  tenantId: string;
  assistantId: string;
  settings: WidgetSettings;
}) {
  const [value, setValue] = useState(settings.daily_limit_credits?.toString() ?? "");
  const save = useApiMutation(saveDailyLimit, {
    success: "Limit saved",
    invalidate: queryKeys.widget(tenantId, assistantId),
  });
  return (
    <form
      className="space-y-2"
      onSubmit={(event) => {
        event.preventDefault();
        const credits = value.trim() === "" ? null : Number(value);
        save.mutate({ tenantId, assistantId, credits });
      }}
    >
      <Label htmlFor="daily-limit">Most visitors may spend a day, in credits</Label>
      <Input
        id="daily-limit"
        type="number"
        min={0}
        max={1000000}
        step={1}
        value={value}
        onChange={(event) => setValue(event.target.value)}
        aria-describedby="limit-help"
      />
      <p id="limit-help" className="text-xs text-muted-foreground">
        Spent today: {settings.spent_today_credits.toFixed(2)}. Empty means no limit. Only an owner
        or admin can change it.
      </p>
      <Button type="submit" size="sm" disabled={save.isPending}>
        Save limit
      </Button>
    </form>
  );
}
