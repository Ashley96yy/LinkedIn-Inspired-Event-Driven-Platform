import { useParams } from "react-router-dom";

export function ApplicantsPage() {
  const { jobId } = useParams<{ jobId: string }>();

  return (
    <section className="linkedin-card p-6">
      <h1 className="text-2xl font-bold text-linkedin-text">Applicants</h1>
      <p className="mt-2 text-sm font-semibold text-linkedin-muted">
        Applicants shell is ready for Step 2 migration.
      </p>
      <p className="mt-4 text-sm font-semibold text-linkedin-text">
        Route test job ID: <span className="font-mono">{jobId ?? "missing"}</span>
      </p>
    </section>
  );
}
