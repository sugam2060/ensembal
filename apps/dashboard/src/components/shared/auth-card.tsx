import type { ReactNode } from "react";

type Props = { title: string; description?: ReactNode; children: ReactNode; footer?: ReactNode };

export function AuthCard({ title, description, children, footer }: Props) {
  return (
    <div className="w-full max-w-sm space-y-6">
      <div className="space-y-1.5 text-center">
        <h1 className="text-xl font-semibold">{title}</h1>
        {description && <p className="text-sm text-muted-foreground">{description}</p>}
      </div>
      {children}
      {footer && (
        <div className="flex flex-wrap justify-center gap-x-4 gap-y-1 text-sm text-muted-foreground [&_a]:hover:text-foreground">
          {footer}
        </div>
      )}
    </div>
  );
}
