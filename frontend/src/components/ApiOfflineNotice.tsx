// Shown when the local analysis service is not running: says exactly how to start it.
export function ApiOfflineNotice({ what }: { what: string }) {
  return (
    <div role="alert" className="max-w-3xl rounded-lg border-2 border-wait bg-white p-6">
      <h2 className="text-xl font-bold">The analysis service is not running</h2>
      <p className="mt-2">
        {what} the analysis service must be running on this computer. In a terminal, at the
        root of the project, run:
      </p>
      <pre className="mt-3 rounded bg-paper p-3 font-bold">make api</pre>
      <p className="mt-3 text-ink-soft">Then reload this page.</p>
    </div>
  );
}
