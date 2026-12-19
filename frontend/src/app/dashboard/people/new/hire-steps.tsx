"use client";

import styles from "../people.module.css";
import type { ComponentProps } from "react";

import { Field, Input, Select } from "@/components/ui/field";
import { formatDate } from "@/lib/format";
import { IDENTIFIER_LABELS, type HireOptions, type HirePrivateDetails } from "@/lib/people-api";
import { EMPLOYMENT_TYPE_LABELS } from "@/lib/team-api";

export const initialHire = {
  accountMode: "existing",
  account: "",
  firstName: "",
  lastName: "",
  email: "",
  password: "",
  employeeId: "",
  department: "",
  position: "",
  positionTitle: "",
  supervisor: "",
  dateHired: "",
  employmentType: "full_time",
};

export type HireDraft = typeof initialHire;
type SetValue = (key: keyof HireDraft, value: string) => void;
type StepProps = { draft: HireDraft; setValue: SetValue; options: HireOptions };

function TextField({ label, ...props }: ComponentProps<typeof Input> & { label: string }) {
  return (
    <Field label={label}>
      <Input aria-label={label} {...props} />
    </Field>
  );
}

export function PersonStep({ draft, setValue, options }: StepProps) {
  return (
    <div className="space-y-4">
      <fieldset className={styles.account}>
        <legend>Account setup</legend>
        {["existing", "new"].map((mode) => (
          <label key={mode}>
            <input type="radio" name="accountMode" value={mode}
              checked={draft.accountMode === mode}
              disabled={mode === "existing" && !options.accounts.length}
              onChange={() => setValue("accountMode", mode)} />
            {mode === "existing" ? "Use an existing account" : "Create a new account"}
          </label>
        ))}
      </fieldset>
      {draft.accountMode === "existing" ? (
        <Field label="Link to account">
          <Select aria-label="Link to account" value={draft.account} required
            onChange={(event) => setValue("account", event.target.value)}>
            <option value="">{options.accounts.length ? "Choose an account" : "No unassigned accounts"}</option>
            {options.accounts.map((user) => (
              <option key={user.id} value={user.id}>{user.full_name ? `${user.full_name} (${user.email})` : user.email}</option>
            ))}
          </Select>
        </Field>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="First name" required maxLength={100} value={draft.firstName}
            onChange={(event) => setValue("firstName", event.target.value)} />
          <TextField label="Last name" required maxLength={100} value={draft.lastName}
            onChange={(event) => setValue("lastName", event.target.value)} />
          <TextField label="Work email" type="email" required maxLength={254} value={draft.email}
            onChange={(event) => setValue("email", event.target.value)} />
          <TextField label="Initial password" type="password" autoComplete="new-password" required minLength={10}
            maxLength={128} value={draft.password} onChange={(event) => setValue("password", event.target.value)} />
        </div>
      )}
      <TextField label="Staff number" required maxLength={20} value={draft.employeeId}
        onChange={(event) => setValue("employeeId", event.target.value)} />
    </div>
  );
}

export function JobStep({ draft, setValue, options, canAddPositions }: StepProps & { canAddPositions: boolean }) {
  const positions = options.positions.filter((position) => (
    !draft.department || position.department === null || String(position.department) === draft.department
  ));

  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <Field label="Department">
        <Select aria-label="Department" value={draft.department} onChange={(event) => {
          setValue("department", event.target.value);
          setValue("position", "");
        }}>
          <option value="">No department selected</option>
          {options.departments.map((department) => <option key={department.id} value={department.id}>{department.name}</option>)}
        </Select>
      </Field>
      <Field label="Position">
        <Select aria-label="Position" required value={draft.position}
          onChange={(event) => setValue("position", event.target.value)}>
          <option value="">Choose a position</option>
          {positions.map((position) => {
            const department = options.departments.find((item) => item.id === position.department);
            return <option key={position.id} value={position.id}>{position.title}{department ? ` (${department.name})` : ""}</option>;
          })}
          {canAddPositions && <option value="new">Add a position</option>}
        </Select>
        {!positions.length && !canAddPositions && (
          <p className="mt-1 text-sm text-muted">Ask someone with position access to add a position first.</p>
        )}
      </Field>
      {draft.position === "new" && (
        <TextField label="New job title" required maxLength={120} value={draft.positionTitle}
          onChange={(event) => setValue("positionTitle", event.target.value)} />
      )}
      <Field label="Supervisor">
        <Select aria-label="Supervisor" value={draft.supervisor}
          onChange={(event) => setValue("supervisor", event.target.value)}>
          <option value="">No supervisor selected</option>
          {options.supervisors.map((user) => <option key={user.id} value={user.id}>{user.full_name || user.email}</option>)}
        </Select>
      </Field>
      <Field label="Employment type">
        <Select aria-label="Employment type" value={draft.employmentType} required
          onChange={(event) => setValue("employmentType", event.target.value)}>
          {Object.entries(EMPLOYMENT_TYPE_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </Select>
      </Field>
      <TextField label="Start date" type="date" required value={draft.dateHired}
        onChange={(event) => setValue("dateHired", event.target.value)} />
    </div>
  );
}

const privateFields = [
  ["bank_name", "Bank name", 100],
  ["bank_branch", "Bank branch", 100],
  ["bank_account_name", "Account holder name", 150],
  ["bank_account_number", IDENTIFIER_LABELS.bank_account_number, 50],
  ["national_id", IDENTIFIER_LABELS.national_id, 30],
  ["kra_pin", IDENTIFIER_LABELS.kra_pin, 40],
  ["nssf_number", IDENTIFIER_LABELS.nssf_number, 40],
  ["sha_number", IDENTIFIER_LABELS.sha_number, 40],
] as const;

export function BankIdsStep({ details, setDetail }: {
  details: HirePrivateDetails;
  setDetail: (key: keyof HirePrivateDetails, value: string) => void;
}) {
  return (
    <>
      <p className="mb-4 text-sm text-muted">All fields on this step are optional.</p>
      <div className="grid gap-4 sm:grid-cols-2">
        {privateFields.map(([key, label, maxLength]) => (
          <TextField key={key} label={label} maxLength={maxLength} value={details[key] ?? ""}
            onChange={(event) => setDetail(key, event.target.value)} />
        ))}
      </div>
    </>
  );
}

export function CheckStep({ draft, options, details }: Omit<StepProps, "setValue"> & { details: HirePrivateDetails }) {
  const account = options.accounts.find((person) => String(person.id) === draft.account);
  const position = options.positions.find((item) => String(item.id) === draft.position);
  const department = options.departments.find((item) => String(item.id) === (draft.department || String(position?.department)));
  const supervisor = options.supervisors.find((person) => String(person.id) === draft.supervisor);
  const personName = draft.accountMode === "existing" ? account?.full_name || account?.email : `${draft.firstName} ${draft.lastName}`;
  const facts = [
    ["Employee", personName],
    ["Work email", draft.accountMode === "existing" ? account?.email : draft.email],
    ["Staff number", draft.employeeId],
    ["Position", position?.title ?? draft.positionTitle],
    ["Department", department?.name || "Unassigned"],
    ["Supervisor", supervisor?.full_name || supervisor?.email || "Unassigned"],
    ["Employment type", EMPLOYMENT_TYPE_LABELS[draft.employmentType]],
    ["Start date", formatDate(draft.dateHired)],
    ["Bank and ID fields provided", String(Object.values(details).filter((value) => value.trim()).length)],
  ];
  return (
    <dl className="grid gap-4 sm:grid-cols-2">
      {facts.map(([label, value]) => (
        <div key={label}>
          <dt className="text-sm text-muted">{label}</dt>
          <dd className="mt-0.5 break-words text-sm font-medium text-ink">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
