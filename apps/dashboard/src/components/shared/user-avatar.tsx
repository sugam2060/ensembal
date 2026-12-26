import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { cn } from "@/lib/utils";
import type { MenuUser } from "@/types/auth/menu-user";

/** The Google photo when there is one, otherwise initials (also while it loads or fails). */
export function UserAvatar({ user, className }: { user: MenuUser; className?: string }) {
  const initials = user.name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");
  return (
    <Avatar className={cn("size-6", className)}>
      {/* No referrer: Google's image host refuses some, and ours carries account ids. */}
      {user.image && <AvatarImage src={user.image} alt="" referrerPolicy="no-referrer" />}
      <AvatarFallback className="bg-primary/15 text-[0.65rem] font-medium">
        {initials}
      </AvatarFallback>
    </Avatar>
  );
}
