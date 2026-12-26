import type { ComponentProps } from "react";
import { LuLoaderCircle } from "react-icons/lu";

import { Button } from "@/components/ui/button";

type Props = ComponentProps<typeof Button> & { pending: boolean };

export function SubmitButton({ pending, children, ...props }: Props) {
  return (
    <Button type="submit" size="lg" disabled={pending} {...props}>
      {pending && <LuLoaderCircle className="animate-spin" aria-hidden="true" />}
      {children}
    </Button>
  );
}
