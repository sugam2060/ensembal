"use client";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { accessSchema, type Access } from "@/types/member/member";

const LABELS: Record<Access, string> = { none: "No access", viewer: "Viewer", editor: "Editor" };

type Props = {
  value: Access;
  onChange: (access: Access) => void;
  label: string;
  disabled?: boolean;
};

export function AccessSelect({ value, onChange, label, disabled = false }: Props) {
  return (
    <Select
      value={value}
      onValueChange={(next) => onChange(accessSchema.parse(next))}
      disabled={disabled}
    >
      <SelectTrigger size="sm" className="w-32" aria-label={label}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {accessSchema.options.map((option) => (
          <SelectItem key={option} value={option}>
            {LABELS[option]}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
