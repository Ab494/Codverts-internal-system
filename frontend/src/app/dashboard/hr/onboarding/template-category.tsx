const colors: Record<string, string> = {
  general: "bg-violet-800",
  technical: "bg-blue-800",
  support: "bg-cyan-800",
  sales: "bg-amber-800",
};

export function TemplateCategory({ category }: { category: string }) {
  return (
    <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold text-white ${colors[category.toLowerCase()] ?? "bg-slate-700"}`}>
      {category}
    </span>
  );
}
