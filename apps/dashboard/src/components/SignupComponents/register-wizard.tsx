"use client";

import { useState } from "react";

import { OrganizationStep } from "@/components/SignupComponents/organization-step";
import { SignUpForm } from "@/components/SignupComponents/sign-up-form";
import { GoogleButton } from "@/components/shared/google-button";
import { Stepper } from "@/components/shared/stepper";
import { savePendingOrganization } from "@/lib/pending-organization";
import type { GoogleMode } from "@/types/auth/google";
import type { SignUpValues } from "@/types/auth/sign-up";

export function RegisterWizard({ next, google }: { next: string; google: GoogleMode }) {
  const [step, setStep] = useState(0);
  const [organization, setOrganization] = useState("");
  const [owner, setOwner] = useState<SignUpValues>();
  return (
    <div className="space-y-6">
      <Stepper steps={["Organization", "Owner"]} current={step} />
      {step === 0 ? (
        <OrganizationStep
          defaultName={organization}
          onNext={(name) => {
            setOrganization(name);
            setStep(1);
          }}
        />
      ) : (
        <SignUpForm
          next={next}
          organizationName={organization}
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
