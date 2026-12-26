import type { ReactNode } from "react";
import type { IconType } from "react-icons";

type Props = { icon: IconType; title: string; children?: ReactNode };

export function EmptyState({ icon: Icon, title, children }: Props) {
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-12 text-center">
      <span className="rounded-lg border bg-card p-2.5 text-muted-foreground">
        <Icon className="size-4" aria-hidden="true" />
      </span>
      <p className="text-sm font-medium">{title}</p>
      {children && <div className="max-w-sm text-sm text-muted-foreground">{children}</div>}
    </div>
  );
}
