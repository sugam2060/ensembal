import { createAccount } from "@/app/actions";
import { ActionForm } from "@/components/action-form";
import { requireSession } from "@/lib/session";

export default async function NewAccount() {
  await requireSession("/accounts/new");
  return (
    <>
      <h1>Create your organization</h1>
      <ActionForm action={createAccount} submit="Create">
        <label>
          Organization name
          <input name="name" required maxLength={200} />
        </label>
        <label>
          Website (optional)
          <input name="website_url" type="url" placeholder="https://example.com" />
        </label>
      </ActionForm>
    </>
  );
}
