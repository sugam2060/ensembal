import { Badge } from "@/components/ui/badge";
import type { SearchResult } from "@/types/search/search";

const rank = (value: number | null) =>
  value === null ? "not found" : `#${value}`;

export function SearchResults({ result }: { result: SearchResult }) {
  const { passages, cost_nanos, credit_nanos } = result;
  return (
    <section aria-live="polite" className="px-6 py-4">
      <p className="text-xs text-muted-foreground">
        {passages.length === 0
          ? "Nothing to show"
          : `${passages.length} ${passages.length === 1 ? "passage" : "passages"}, best first`}
        . This search cost {(cost_nanos / credit_nanos).toFixed(4)} credits.
      </p>
      <ol className="mt-3 space-y-3">
        {passages.map((passage, index) => (
          <li key={passage.chunk_id} className="rounded-lg border p-4">
            <div className="flex flex-wrap items-center gap-2 text-sm font-medium wrap-anywhere">
              <span>
                {index + 1}. {passage.title}
                {passage.page !== null && `, page ${passage.page}`}
              </span>
              <Badge variant="secondary">{passage.kind}</Badge>
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              Score {passage.score.toFixed(3)} · by meaning{" "}
              {rank(passage.vector_rank)} · by words{" "}
              {rank(passage.keyword_rank)}
            </p>
            {/* Text from an uploaded file: shown as text, never as markup. */}
            <p className="mt-2 text-sm whitespace-pre-wrap wrap-anywhere">
              {passage.content}
            </p>
          </li>
        ))}
      </ol>
    </section>
  );
}
