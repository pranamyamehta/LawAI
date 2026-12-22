import { useState, type FormEvent } from "react";

type Matter = { id: string; name: string; role: string };

export function Login() {
  const [session, setSession] = useState<{ token: string; matters: Matter[] }>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(true);
    setError("");
    try {
      const result = await fetch("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(new FormData(form))),
      });
      if (!result.ok) {
        setError(result.status === 401 ? "Invalid username or password." : "Sign-in failed.");
        return;
      }
      const { access_token: token } = await result.json();
      const response = await fetch("/api/matters", {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) throw new Error();
      setSession({ token, matters: await response.json() });
    } catch {
      setError("Could not load your matters. Try again.");
    } finally {
      form.reset();
      setBusy(false);
    }
  }

  async function signOut() {
    if (!session) return;
    setSession(undefined);
    try {
      const response = await fetch("/api/logout", {
        method: "POST",
        headers: { Authorization: `Bearer ${session.token}` },
      });
      if (!response.ok && response.status !== 401) throw new Error();
    } catch {
      setError("Signed out locally. Server revocation could not be confirmed.");
    }
  }

  if (session) {
    return (
      <div className="mt-6">
        <h2 className="font-semibold">Your matters</h2>
        <ul className="my-3 divide-y divide-stone-200">
          {session.matters.map(({ id, name, role }) => (
            <li key={id} className="flex justify-between gap-3 py-2">
              {name}
              <span className="text-slate-600 capitalize">{role.replace("_", " ")}</span>
            </li>
          ))}
        </ul>
        {!session.matters.length && <p>No assigned matters.</p>}
        <button className="mt-3 cursor-pointer underline" onClick={signOut}>Sign out</button>
      </div>
    );
  }

  return (
    <form onSubmit={signIn} className="mt-6 grid gap-4 text-sm">
      <label>Username
        <input required name="username" autoComplete="username" maxLength={100}
          className="mt-1 w-full rounded border border-stone-300 p-2" />
      </label>
      <label>Password
        <input required type="password" name="password" autoComplete="current-password" maxLength={256}
          className="mt-1 w-full rounded border border-stone-300 p-2" />
      </label>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      <button disabled={busy} className="cursor-pointer rounded bg-slate-900 p-3 font-medium text-white disabled:opacity-60">
        {busy ? "Signing in…" : "Sign in"}
      </button>
    </form>
  );
}
