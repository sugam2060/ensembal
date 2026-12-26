"use client";

import type { ComponentProps } from "react";
import type { Control, FieldPath, FieldValues } from "react-hook-form";

import {
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form";
import { Textarea } from "@/components/ui/textarea";

type Props<V extends FieldValues> = Omit<ComponentProps<typeof Textarea>, "name"> & {
  control: Control<V>;
  name: FieldPath<V>;
  label: string;
  hint?: string;
};

export function TextareaField<V extends FieldValues>({
  control,
  name,
  label,
  hint,
  ...textarea
}: Props<V>) {
  return (
    <FormField
      control={control}
      name={name}
      render={({ field }) => (
        <FormItem>
          <FormLabel>{label}</FormLabel>
          <FormControl>
            <Textarea {...textarea} {...field} />
          </FormControl>
          {hint && <FormDescription>{hint}</FormDescription>}
          <FormMessage />
        </FormItem>
      )}
    />
  );
}
