export type PendingRotation = {
  key: string;
  mode: "shared-bulk" | "alternative-bulk" | "alternative-individual";
  createdAt: string;
};

function storageKey(operatorId: number) {
  return `codverts:account-management:pending:${operatorId}`;
}

export function readPendingRotation(
  operatorId: number,
): PendingRotation | null {
  const raw = localStorage.getItem(storageKey(operatorId));

  if (!raw) return null;

  const value = JSON.parse(raw) as PendingRotation;

  if (
    !value ||
    typeof value.key !== "string" ||
    !/^[0-9a-f-]{36}$/i.test(value.key) ||
    ![
      "shared-bulk",
      "alternative-bulk",
      "alternative-individual",
    ].includes(value.mode) ||
    typeof value.createdAt !== "string" ||
    !Number.isFinite(Date.parse(value.createdAt))
  ) {
    throw new Error("Invalid password rotation recovery record.");
  }

  return value;
}

export function recordPendingRotation(
  operatorId: number,
  pending: PendingRotation,
) {
  if (readPendingRotation(operatorId)) {
    throw new Error("A previous password change requires verification.");
  }

  localStorage.setItem(
    storageKey(operatorId),
    JSON.stringify(pending),
  );
}

export function clearPendingRotation(
  operatorId: number,
  key: string,
) {
  const pending = readPendingRotation(operatorId);

  if (pending?.key === key) {
    localStorage.removeItem(storageKey(operatorId));
  }
}
