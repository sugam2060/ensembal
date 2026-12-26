"use client";

import { useState } from "react";

import { OrganizationStep } from "@/components/SignupComponents/organization-step";
import { SignUpForm } from "@/components/SignupComponents/sign-up-form";
import { GoogleButton } from "@/components/shared/google-button";
import { Stepper } from "@/components/shared/stepper";
import { savePendingOrganization } from "@/lib/pending-organization";
import type { GoogleMode } from "@/types/auth/google";
import type { RegisterOrganizationValues } from "@/types/auth/register-organization";
import type { SignUpValues } from "@/types/auth/sign-up";

export function RegisterWizard({ next, google }: { next: string; google: GoogleMode }) {
  const [step, setStep] = useState(0);
  const [organization, setOrganization] = useState<RegisterOrganizationValues>({
    name: "",
    websiteUrl: "",
  });
  const [owner, setOwner] = useState<SignUpValues>();
  return (
    <div className="space-y-6">
      <Stepper steps={["Organization", "Owner"]} current={step} />
      {step === 0 ? (
        <OrganizationStep
          defaultValues={organization}
          onNext={(values) => {
            setOrganization(values);
            setStep(1);
          }}
        />
      ) : (
        <SignUpForm
          next={next}
          organization={organization}
          {...(owner ? { defaultValues: owner } : {})}
          alternative={
            <GoogleButton
              mode={google}
              next={next}
              onBeforeSignIn={() => savePendingOrganization(organization, null)}
            />
          }
          onBack={(values) => {
            setOwner(values);
            setStep(0);
          }}
        />
      )}
    </div>
  );
}
