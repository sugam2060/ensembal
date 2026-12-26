"use client";

import { useState } from "react";

import { testChat } from "@/app/actions/chat";
import { ChatExchange } from "@/components/ChatComponents/chat-exchange";
import { SubmitButton } from "@/components/shared/submit-button";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useApiMutation } from "@/hooks/use-api-mutation";
import type { ChatRequest, Exchange } from "@/types/chat/chat";

type Props = { tenantId: string; assistantId: string };

/** What the assistant is sent of the conversation: the last few turns, cut to size. */
function historyOf(exchanges: Exchange[]): ChatRequest["history"] {
  return exchanges
    .flatMap(({ question, reply }) => [
      { role: "user" as const, text: question },
      {
        role: "assistant" as const,
        text: (reply.refusal ?? reply.text).slice(0, 8000),
      },
    ])
    .slice(-10);
}

export function TestChat({ tenantId, assistantId }: Props) {
  const [question, setQuestion] = useState("");
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const send = useApiMutation((input: ChatRequest) =>
    testChat(tenantId, assistantId, input),
  );
  const asked = question.trim();

  function submit(event?: React.FormEvent) {
    event?.preventDefault();
    if (!asked || send.isPending) return;
    send.mutate(
      { question: asked, history: historyOf(exchanges) },
      {
        onSuccess: (reply) => {
          setExchanges((earlier) => [...earlier, { question: asked, reply }]);
          setQuestion("");
        },
      },
    );
  }

  return (
    <div className="px-6 py-4">
      {exchanges.length > 0 && (
        <ol aria-live="polite" className="mb-4 space-y-4">
          {exchanges.map((exchange, index) => (
            <ChatExchange key={index} exchange={exchange} />
          ))}
        </ol>
      )}
      <form noValidate onSubmit={submit}>
        <label htmlFor="message" className="sr-only">
          Your question
        </label>
        <Textarea
          id="message"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (
              event.key !== "Enter" ||
              event.shiftKey ||
              event.nativeEvent.isComposing
            )
              return;
            event.preventDefault();
            submit();
          }}
          placeholder="Ask what a visitor would ask"
          rows={2}
          maxLength={2000}
        />
        <div className="mt-3 flex gap-2">
          <SubmitButton
            pending={send.isPending}
            disabled={!asked || send.isPending}
          >
            Send
          </SubmitButton>
          {exchanges.length > 0 && (
            <Button
              type="button"
              variant="ghost"
              size="lg"
              onClick={() => setExchanges([])}
            >
              Start over
            </Button>
          )}
        </div>
        <p className="mt-2 text-xs text-muted-foreground">
          Uses the draft and this assistant&apos;s credit. Nothing is saved.
        </p>
      </form>
    </div>
  );
}
