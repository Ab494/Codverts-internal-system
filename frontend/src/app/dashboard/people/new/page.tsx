"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";

import { Button, buttonClass } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/toast";
import { Wizard } from "@/components/wizard";
import { firstError } from "@/lib/errors";
import { fetchHireOptions, hireEmployee, type HireOptions, type HirePrivateDetails } from "@/lib/people-api";
import { useCan } from "@/lib/use-can";

import { BankIdsStep, CheckStep, initialHire, JobStep, PersonStep, type HireDraft } from "./hire-steps";

const steps = ["Person", "Job", "Bank and IDs", "Check and create"];

function hireError(error: unknown) {
  const data = (error as { response?: { data?: Record<string, unknown> } })?.response?.data;
  for (const field of ["new_account", "private_details"] as const) {
    const detail = data?.[field];
    if (detail && typeof detail === "object" && !Array.isArray(detail)) {
      return firstError({ response: { data: detail } });
    }
  }
  return firstError(error);
}

function HireForm({ options, canAddPositions, canView }: {
  options: HireOptions;
  canAddPositions: boolean;
  canView: boolean;
}) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const toast = useToast();
  const request = useRef<AbortController | null>(null);
  const [draft, setDraft] = useState(() => ({
    ...initialHire,
    accountMode: options.accounts.length ? "existing" : "new",
  }));
  const [details, setDetails] = useState<HirePrivateDetails>({});
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [hired, setHired] = useState("");

  useEffect(() => () => request.current?.abort(), []);

  function setValue(key: keyof HireDraft, value: string) {
    setDraft((previous) => ({ ...previous, [key]: value }));
  }

  async function advance() {
    setError("");
    if (step < steps.length - 1) {
      setStep(step + 1);
      return;
    }
    if (request.current) return;

    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    try {
      const account = draft.accountMode === "existing" ? { existing_user: Number(draft.account) } : {
        new_account: {
          first_name: draft.firstName,
          last_name: draft.lastName,
          email: draft.email,
          password: draft.password,
        },
      };
      const position = draft.position === "new"
        ? { position_title: draft.positionTitle }
        : { position: Number(draft.position) };
      const person = await hireEmployee({
        ...account,
        ...position,
        employee_id: draft.employeeId,
        date_hired: draft.dateHired,
        employment_type: draft.employmentType,
        department: draft.department ? Number(draft.department) : null,
        supervisor: draft.supervisor ? Number(draft.supervisor) : null,
        private_details: details,
      }, controller.signal);

      if (controller.signal.aborted) return;
      const name = person.full_name || person.email;
      setDraft({ ...initialHire });
      setDetails({});
      setHired(name);
      void queryClient.invalidateQueries({ queryKey: ["people", "directory"] });
      void queryClient.invalidateQueries({ queryKey: ["people", "hire-options"] });
      void queryClient.invalidateQueries({ queryKey: ["self-service"] });
      if (canView) {
        toast(`Employee profile created for ${name}.`);
        router.replace(`/dashboard/people/${person.id}`);
      }
    } catch (cause) {
      if (!controller.signal.aborted) setError(hireError(cause));
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  if (hired) return <EmptyState title={`Employee profile created for ${hired}`} />;

  return (
    <Wizard steps={steps} step={step} busy={busy} error={error} submitLabel="Create employee"
      onBack={() => { setError(""); setStep(step - 1); }} onSubmit={() => void advance()}>
      {step === 0 && <PersonStep draft={draft} options={options} setValue={setValue} />}
      {step === 1 && <JobStep draft={draft} options={options} setValue={setValue} canAddPositions={canAddPositions} />}
      {step === 2 && <BankIdsStep details={details} setDetail={(key, value) => {
        setDetails((previous) => ({ ...previous, [key]: value }));
      }} />}
      {step === 3 && <CheckStep draft={draft} options={options} details={details} />}
    </Wizard>
  );
}

export default function HireEmployeePage() {
  const { ready, can } = useCan();
  const allowed = can("people.hire");
  const canView = can("people.view_records");
  const options = useQuery({
    queryKey: ["people", "hire-options"],
    queryFn: ({ signal }) => fetchHireOptions(signal),
    enabled: allowed,
  });

  if (ready && !allowed) return <EmptyState title="You don’t have access to hire employees" />;

  return (
    <div className="p-4 sm:p-8">
      {canView && (
        <Link href="/dashboard/people" className={buttonClass("ghost", "sm", "-ml-3 mb-3")}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Back to People
        </Link>
      )}
      <PageHeader title="Hire employee" />
      {options.isError ? (
        <EmptyState title="Couldn’t load hiring options" description={firstError(options.error)}
          action={<Button variant="secondary" onClick={() => void options.refetch()}>Try again</Button>} />
      ) : options.data ? (
        <HireForm options={options.data} canAddPositions={can("people.manage_positions")} canView={canView} />
      ) : (
        <Skeleton className="h-40 w-full max-w-3xl" />
      )}
    </div>
  );
}
