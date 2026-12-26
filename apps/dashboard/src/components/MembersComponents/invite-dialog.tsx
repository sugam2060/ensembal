"use client";

import { useState } from "react";
import { LuUserPlus } from "react-icons/lu";

import { InviteForm } from "@/components/MembersComponents/invite-form";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import type { Workspace } from "@/types/workspace/workspace";

type Props = { tenantId: string; workspaces: Workspace[]; isOwner: boolean };

export function InviteDialog(props: Props) {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>
          <LuUserPlus aria-hidden="true" />
          Invite
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Invite someone</DialogTitle>
          <DialogDescription>The link we email them works once and expires.</DialogDescription>
        </DialogHeader>
        <InviteForm {...props} onSent={() => setOpen(false)} />
      </DialogContent>
    </Dialog>
  );
}
