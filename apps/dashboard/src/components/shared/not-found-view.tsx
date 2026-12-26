import Link from "next/link";
import { LuSearchX } from "react-icons/lu";

import { EmptyState } from "@/components/shared/empty-state";
import { Button } from "@/components/ui/button";

export function NotFoundView() {
  return (
    <EmptyState icon={LuSearchX} title="Not found">
      <p>It does not exist, or you do not have access to it.</p>
      <Button asChild variant="outline" className="mt-3">
        <Link href="/">Go home</Link>
      </Button>
    </EmptyState>
  );
}
