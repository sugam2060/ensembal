import type { ReactNode } from "react";

type Props = { title: string; description?: ReactNode; action?: ReactNode };

export function PageHeader({ title, description, action }: Props) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-3 border-b px-6 py-4">
      <div>
        <h1 className="text-base font-semibold">{title}</h1>
        {description && <p className="text-sm text-muted-foreground">{description}</p>}
      </div>
      {action}
    </header>
  );
}
