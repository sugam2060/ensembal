import { Badge } from "@/components/ui/badge";

export function RoleBadge({ role }: { role: string }) {
  return (
    <Badge variant="outline" className="text-muted-foreground capitalize">
      {role}
    </Badge>
  );
}
