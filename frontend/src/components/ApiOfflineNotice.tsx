// Shown when the local analysis service is not running: says exactly how to start it.
export function ApiOfflineNotice({ what }: { what: string }) {
  return (
    <div role="alert" className="max-w-3xl rounded-lg border-2 border-wait bg-white p-6">
      <h2 className="text-xl font-bold">Le service d&apos;analyse n&apos;est pas lancé</h2>
      <p className="mt-2">
        {what} il faut que le service d&apos;analyse tourne sur cet ordinateur. Dans un terminal,
        à la racine du projet, lancez :
      </p>
      <pre className="mt-3 rounded bg-paper p-3 font-bold">make api</pre>
      <p className="mt-3 text-ink-soft">Puis rechargez cette page.</p>
    </div>
  );
}
