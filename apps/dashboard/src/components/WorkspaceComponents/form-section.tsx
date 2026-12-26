import type { ReactNode } from "react";

type Props = { title: string; description: string; children: ReactNode };

export function FormSection({ title, description, children }: Props) {
  return (
    <section className="grid gap-4 border-b px-6 py-6 lg:grid-cols-[14rem_minmax(0,32rem)] lg:gap-8">
      <div>
        <h2 className="text-sm font-medium">{title}</h2>
        <p className="text-sm text-muted-foreground">{description}</p>
      </div>
      <div className="space-y-4">{children}</div>
    </section>
  );
}
