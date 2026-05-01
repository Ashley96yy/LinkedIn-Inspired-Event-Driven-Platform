export function ProfilePage() {
  return (
    <div className="grid gap-6">
      <section className="linkedin-card p-6">
        <p className="text-xs font-bold uppercase text-linkedin-blue">Recruiter Settings</p>
        <h1 className="mt-1 text-2xl font-bold text-linkedin-text">Profile</h1>
        <p className="mt-2 text-sm font-semibold text-linkedin-muted">
          Recruiter profile shell is ready for Step 2 migration.
        </p>
      </section>
      <section className="linkedin-card p-6">
        <h2 className="text-lg font-bold text-linkedin-text">Profile details placeholder</h2>
        <p className="mt-1 text-sm font-semibold text-linkedin-muted">
          Company and recruiter profile fields will be wired in Step 2.
        </p>
      </section>
    </div>
  );
}
