import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { cn } from "@/lib/utils";

export function InitialsAvatar({ name, className }: { name: string; className?: string }) {
  const initials = name
    .split(/[\s@.]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");
  return (
    <Avatar className={cn("size-6", className)}>
      <AvatarFallback className="bg-primary/15 text-[0.65rem] font-medium">{initials}</AvatarFallback>
    </Avatar>
  );
}
