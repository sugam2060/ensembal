import { z } from "zod";

/** Prices are in nano-USD per token: 1000 is $1 per million tokens. */
export const modelSchema = z.object({
  model_id: z.string(),
  provider: z.enum(["anthropic", "openai"]),
  display_name: z.string(),
  input_nanos_per_token: z.number().int(),
  output_nanos_per_token: z.number().int(),
  long_context: z
    .object({
      over_tokens: z.number().int(),
      input_nanos_per_token: z.number().int(),
      output_nanos_per_token: z.number().int(),
    })
    .nullable(),
});
export const modelListSchema = z.array(modelSchema);

export type Model = z.infer<typeof modelSchema>;

export const usdPerMillion = (nanosPerToken: number) => `$${(nanosPerToken / 1000).toFixed(2)}`;

type Price = { input_nanos_per_token: number; output_nanos_per_token: number };

export const describePrice = (price: Price) =>
  `${usdPerMillion(price.input_nanos_per_token)} input, ` +
  `${usdPerMillion(price.output_nanos_per_token)} output per 1M tokens`;
