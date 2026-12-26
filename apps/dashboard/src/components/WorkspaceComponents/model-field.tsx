"use client";

import type { Control, FieldPath, FieldValues } from "react-hook-form";

import {
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { describePrice, usdPerMillion, type Model } from "@/types/model/model";

const PROVIDERS = [
  { id: "anthropic", label: "Anthropic" },
  { id: "openai", label: "OpenAI" },
] as const;

type Props<V extends FieldValues> = {
  control: Control<V>;
  name: FieldPath<V>;
  models: Model[];
};

/** The API lists each provider's models cheapest first. */
export function ModelField<V extends FieldValues>({ control, name, models }: Props<V>) {
  return (
    <FormField
      control={control}
      name={name}
      render={({ field }) => {
        const chosen = models.find((model) => model.model_id === field.value);
        return (
          <FormItem>
            <FormLabel>Model</FormLabel>
            <Select value={field.value} onValueChange={field.onChange}>
              <FormControl>
                <SelectTrigger className="w-full">
                  <SelectValue placeholder="Choose a model" />
                </SelectTrigger>
              </FormControl>
              <SelectContent>
                {PROVIDERS.map((provider) => (
                  <SelectGroup key={provider.id}>
                    <SelectLabel>{provider.label} (input / output per 1M tokens)</SelectLabel>
                    {models
                      .filter((model) => model.provider === provider.id)
                      .map((model) => (
                        <SelectItem key={model.model_id} value={model.model_id}>
                          {model.display_name}
                          <span className="text-muted-foreground">
                            {usdPerMillion(model.input_nanos_per_token)} /{" "}
                            {usdPerMillion(model.output_nanos_per_token)}
                          </span>
                        </SelectItem>
                      ))}
                  </SelectGroup>
                ))}
              </SelectContent>
            </Select>
            {chosen && (
              <FormDescription>
                {describePrice(chosen)}.
                {chosen.long_context &&
                  ` A prompt over ${chosen.long_context.over_tokens.toLocaleString("en-US")} tokens` +
                    ` costs ${describePrice(chosen.long_context)}.`}
              </FormDescription>
            )}
            <FormMessage />
          </FormItem>
        );
      }}
    />
  );
}
