import { CreateAccountForm } from "@/components/dashboard/create-account-form";
import { requireSession } from "@/lib/session";

export default async function NewAccount() {
  await requireSession("/accounts/new");
  return (
    <>
      <div>
        <h1 className="text-xl font-semibold">Create your organization</h1>
        <p className="text-sm text-muted-foreground">You will be its owner.</p>
      </div>
      <CreateAccountForm />
    </>
  );
}
