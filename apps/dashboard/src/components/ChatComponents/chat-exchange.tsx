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
          <p className="text-sm">
            <span className="font-medium">It could not answer.</span>{" "}
            {reply.refusal}
          </p>
        )}
        {reply.citations.length > 0 && (
          <ul className="mt-3 space-y-1">
            {reply.citations.map((citation) => (
              <li key={citation.number}>
                <details className="text-xs text-muted-foreground">
                  <summary className="cursor-pointer wrap-anywhere">
                    [{citation.number}] {citation.title}
                    {citation.page !== null && `, page ${citation.page}`}
                  </summary>
                  <p className="mt-1 border-l pl-3 whitespace-pre-wrap wrap-anywhere">
                    {citation.content}
                  </p>
                </details>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-3 text-xs text-muted-foreground">
          Searched {reply.searches} {reply.searches === 1 ? "time" : "times"} ·
          cost {(reply.cost_nanos / reply.credit_nanos).toFixed(3)} credits
        </p>
      </div>
    </li>
  );
}
