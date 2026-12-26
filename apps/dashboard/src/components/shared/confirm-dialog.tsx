"use client";

import type { ReactNode } from "react";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogMedia,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";

type Props = {
  trigger: ReactNode;
  title: string;
  description: string;
  confirm: string;
  onConfirm: () => void;
  /** What it acts on, when the name can be long: shown apart, and wrapped. */
  subject?: string;
  /** For something that cannot be undone: a red icon and a solid red button. */
  icon?: ReactNode;
};

export function ConfirmDialog({
  trigger,
  title,
  description,
  confirm,
  onConfirm,
  subject,
  icon,
}: Props) {
  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>{trigger}</AlertDialogTrigger>
      {/* min-w-0: without it one long word widens everything past the box. */}
      <AlertDialogContent className="wrap-anywhere *:min-w-0 data-[size=default]:max-w-[min(28rem,calc(100%-2rem))] data-[size=default]:sm:max-w-md">
        <AlertDialogHeader>
          {icon && (
            <AlertDialogMedia className="rounded-full bg-destructive/10 text-destructive">
              {icon}
            </AlertDialogMedia>
          )}
          <AlertDialogTitle>{title}</AlertDialogTitle>
          <AlertDialogDescription>{description}</AlertDialogDescription>
        </AlertDialogHeader>
        {subject && (
          <p className="rounded-lg border bg-muted/50 px-3 py-2 text-sm font-medium">{subject}</p>
        )}
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <AlertDialogAction
            variant="destructive"
            // Important: the variant's own colours would otherwise win.
            className={icon ? "bg-red-700! text-white! hover:bg-red-800!" : undefined}
            onClick={onConfirm}
          >
            {confirm}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
