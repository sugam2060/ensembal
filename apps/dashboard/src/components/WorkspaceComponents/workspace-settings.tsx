import { FormSection } from "@/components/WorkspaceComponents/form-section";
import { describePrice, type Model } from "@/types/model/model";
import { CORNERS, MODES, type WorkspaceDetail } from "@/types/workspace/workspace";

function Setting({ label, value }: { label: string; value: string | number }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm break-words whitespace-pre-wrap">{value === "" ? "None" : value}</dd>
    </div>
  );
}

type Props = { workspace: WorkspaceDetail; models: Model[] };

export function WorkspaceSettings({ workspace, models }: Props) {
  const { draft, greeting, position, theme } = workspace;
  // A retired model is no longer listed: its id is still worth showing.
  const model = models.find((m) => m.model_id === draft?.model);
  return (
    <>
      {draft && (
        <FormSection
          title={`Draft ${draft.number}`}
          description="Not published. A version goes live only after it passes an evaluation run."
        >
          <dl className="space-y-3">
            <Setting label="Instructions" value={draft.instructions} />
            <Setting
              label="Model"
              value={model ? `${model.display_name} (${describePrice(model)})` : draft.model}
            />
          </dl>
        </FormSection>
      )}
      <FormSection title="Widget" description="How it looks on your website.">
        <dl className="grid gap-3 sm:grid-cols-2">
          <Setting label="Greeting" value={greeting} />
          <Setting label="Heading" value={theme.title || workspace.name} />
          <Setting label="Light or dark" value={MODES[theme.mode]} />
          <Setting label="Corners" value={CORNERS[theme.corners]} />
          <Setting label="Suggested questions" value={theme.suggestions.join(", ") || "None"} />
          <Setting label="Position" value={position === "right" ? "Bottom right" : "Bottom left"} />
          <div>
            <dt className="text-xs text-muted-foreground">Primary color</dt>
            <dd className="flex items-center gap-2 text-sm">
              <span
                aria-hidden="true"
                className="size-3 rounded-sm border"
                style={{ backgroundColor: theme.primary_color }}
              />
              {theme.primary_color}
            </dd>
          </div>
        </dl>
      </FormSection>
      {draft && (
        <FormSection title="Tuning" description="Settings of this draft.">
          <dl className="grid gap-3 sm:grid-cols-2">
            <Setting label="Passages retrieved" value={draft.tuning.retrieval_top_k} />
            <Setting label="Passages kept after reranking" value={draft.tuning.rerank_top_n} />
            <Setting label="Longest answer, in words" value={draft.tuning.max_answer_words} />
            <Setting label="Passage size, in tokens" value={draft.tuning.chunk_tokens} />
            <Setting
              label="Describe figures"
              value={draft.tuning.describe_figures ? "Yes" : "No"}
            />
          </dl>
        </FormSection>
      )}
    </>
  );
}
