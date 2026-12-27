import type { Exchange } from "@/types/chat/chat";

export function ChatExchange({ exchange }: { exchange: Exchange }) {
  const { question, reply } = exchange;
  return (
    <li className="space-y-2">
      <p className="ml-auto w-fit max-w-[80%] rounded-lg bg-muted px-3 py-2 text-sm whitespace-pre-wrap wrap-anywhere">
        {question}
      </p>
      <div className="rounded-lg border p-4">
        {reply.refusal === null ? (
          // Model output: shown as text, never as markup.
          <p className="text-sm whitespace-pre-wrap wrap-anywhere">
            {reply.text}
          </p>
        ) : (
          <>
            <p className="text-xs font-medium text-muted-foreground">
              It could not answer. It said:
            </p>
            <p className="text-sm whitespace-pre-wrap wrap-anywhere">
              {reply.refusal}
            </p>
          </>
        )}
        {reply.passages.length > 0 && (
          // For the business only: visitors are never told where an answer came from.
          <div className="mt-3 space-y-1">
            <p className="text-xs font-medium text-muted-foreground">
              Passages used (visitors don’t see these)
            </p>
            <ul className="space-y-1">
              {reply.passages.map((passage) => (
                <li key={passage.chunk_id}>
                  <details className="text-xs text-muted-foreground">
                    <summary className="cursor-pointer wrap-anywhere">
                      {passage.title}
                      {passage.page !== null && `, page ${passage.page}`}
                    </summary>
                    <p className="mt-1 border-l pl-3 whitespace-pre-wrap wrap-anywhere">
                      {passage.content}
                    </p>
                  </details>
                </li>
              ))}
            </ul>
          </div>
        )}
        <p className="mt-3 text-xs text-muted-foreground">
          Searched {reply.searches} {reply.searches === 1 ? "time" : "times"} ·
          cost {(reply.cost_nanos / reply.credit_nanos).toFixed(3)} credits
        </p>
      </div>
    </li>
  );
}
