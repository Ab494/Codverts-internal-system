"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiErrorText, updateProject } from "@/lib/projects-api";
import { SkillPicker } from "@/components/skill-picker";
import type { ProjectDetail } from "@/lib/types";

function inline(text: string) {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4 ? (
      <strong key={i} className="font-semibold text-ink">
        {part.slice(2, -2)}
      </strong>
    ) : (
      <span key={i}>{part}</span>
    ),
  );
}

function RichText({ text }: { text: string }) {
  const blocks: React.ReactNode[] = [];
  let bullets: string[] = [];
  const flush = () => {
    if (bullets.length) {
      blocks.push(
        <ul key={`ul-${blocks.length}`} className="list-disc space-y-1 pl-5">
          {bullets.map((b, i) => (
            <li key={i}>{inline(b)}</li>
          ))}
        </ul>,
      );
      bullets = [];
    }
  };
  for (const line of text.split("\n")) {
    const m = line.match(/^\s*[-*\u2022]\s+(.*)$/);
    if (m) {
      bullets.push(m[1]);
    } else {
      flush();
      if (line.trim()) blocks.push(<p key={`p-${blocks.length}`}>{inline(line.trim())}</p>);
    }
  }
  flush();
  return <div className="space-y-2 text-gray-800">{blocks}</div>;
}

export function ProjectRequirements({ project }: { project: ProjectDetail }) {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState("");
  const [techs, setTechs] = useState<number[]>([]);

  const save = useMutation({
    mutationFn: () => updateProject(project.id, { requirements: text, technologies: techs }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["project", project.id] });
      setEditing(false);
    },
  });

  return (
    <div className="rounded-card border border-line bg-surface p-5 text-sm">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="font-semibold text-gray-900">Requirements &amp; technologies</h2>
        {!editing && (
          <button
            type="button"
            onClick={() => {
              setText(project.requirements);
              setTechs(project.technologies);
              setEditing(true);
            }}
            className="text-xs text-blue-600 hover:underline"
          >
            Edit
          </button>
        )}
      </div>

      {editing ? (
        <div className="space-y-4">
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={6}
            className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
            placeholder="What the client needs this project to do. Use - for bullets and **bold** for emphasis."
          />
          <div>
            <p className="mb-2 text-gray-500">Technologies</p>
            <SkillPicker value={techs} onChange={setTechs} />
          </div>
          {save.isError && <p className="text-xs text-red-600">{apiErrorText(save.error)}</p>}
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => save.mutate()}
              disabled={save.isPending}
              className="rounded-md bg-gray-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-gray-800 disabled:opacity-50"
            >
              {save.isPending ? "Saving…" : "Save"}
            </button>
            <button
              type="button"
              onClick={() => setEditing(false)}
              className="rounded-md border border-gray-300 px-3 py-1.5 text-xs text-gray-700 hover:bg-gray-50"
            >
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <>
          {project.requirements ? (
            <RichText text={project.requirements} />
          ) : (
            <p className="text-gray-400">No requirements recorded yet.</p>
          )}
          <div className="mt-4">
            <p className="mb-2 text-gray-500">Technologies</p>
            {project.technology_names.length === 0 ? (
              <p className="text-gray-400">None recorded.</p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {project.technology_names.map((t) => (
                  <span key={t} className="rounded-full bg-gray-100 px-2.5 py-1 text-xs text-gray-700">
                    {t}
                  </span>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
