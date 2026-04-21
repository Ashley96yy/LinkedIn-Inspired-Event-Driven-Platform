export function EmptyState({ children }: { children: string }) {
  return (
    <p className="rounded border border-dashed border-linkedin-border bg-neutral-50 p-5 text-center text-sm font-semibold text-linkedin-muted">
      {children}
    </p>
  );
}
