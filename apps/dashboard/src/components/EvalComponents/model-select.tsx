"use client";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { Model } from "@/types/model/model";

type Props = {
  id: string;
  models: Model[];
  value: string;
  onChange: (value: string) => void;
};

export function ModelSelect({ id, models, value, onChange }: Props) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger id={id} className="w-56">
        <SelectValue placeholder="Choose a model" />
      </SelectTrigger>
      <SelectContent>
        {models.map((model) => (
          <SelectItem key={model.model_id} value={model.model_id}>
            {model.display_name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
