"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { updateProject } from "@/lib/projects-api";
import { firstError } from "@/lib/errors";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/modal";
import {
  EMPTY_SYSTEM_CHOICE,
  SystemPicker,
  systemPayload,
  type SystemChoice,
} from "@/components/system-picker";

export function ChangeSystemModal({
  projectId,
  currentSystemId,
  onClose,
}: {
  projectId: number;
  currentSystemId: number | null;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [choice, setChoice] = useState<SystemChoice>(
    currentSystemId
      ? { ...EMPTY_SYSTEM_CHOICE, mode: "existing", systemId: String(currentSystemId) }
      : EMPTY_SYSTEM_CHOICE,
  );
  const [error, setError] = useState("");

  const mutation = useMutation({
    mutationFn: () => updateProject(projectId, choice.mode === "none" ? { system: null } : systemPayload(choice)),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["systems"] });
      onClose();
    },
    onError: (e) => setError(firstError(e)),
  });

  function save() {
    setError("");
    if (choice.mode === "new" && !choice.name.trim()) {
      setError("Enter a name for the new system.");
      return;
    }
    mutation.mutate();
  }

  return (
    <Modal
      title="Change system"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={save} disabled={mutation.isPending}>
            {mutation.isPending ? "Saving…" : "Save"}
          </Button>
        </>
      }
    >
      <div className="space-y-3 text-[15px]">
        <SystemPicker value={choice} onChange={setChoice} />
        {error && <p className="text-[14px] text-red-600">{error}</p>}
      </div>
    </Modal>
  );
}
