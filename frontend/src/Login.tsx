import { useState, type FormEvent } from "react";
import { client, type Session } from "./api";

function Print() {
  return (
    <svg className="print" aria-hidden="true" viewBox="0 0 520 400" fill="none">
      <circle cx="270" cy="159" r="106" fill="#e4a96e" />
      <g stroke="#f4e6c3" strokeWidth="1.4">
        {Array.from({ length: 34 }, (_, i) => (
          <path
            key={i}
            d={`M${12 + i * 6} 400V214a${239 - i * 6} ${204 - i * 5} 0 0 1 ${478 - i * 12} 0V400`}
          />
        ))}
      </g>
      <path d="M0 276 255 352 520 244V400H0Z" fill="#103e39" />
      {Array.from({ length: 22 }, (_, i) => (
        <path
          key={i}
          d={`M0 ${276 + i * 6} 255 ${352 + i * 6} 520 ${244 + i * 6}`}
          stroke="#f4e6c3"
        />
      ))}
    </svg>
  );
}

export function Login({ onLogin }: { onLogin: (s: Session) => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      onLogin(
        await client()<Session>("/login", {
          method: "POST",
          body: JSON.stringify(
            Object.fromEntries(new FormData(event.currentTarget)),
          ),
        }),
      );
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }
  return (
    <main className="signin">
      <aside aria-hidden="true">
        <span className="eyebrow">LawAI &nbsp; / &nbsp; Due diligence</span>
        <p>Matter review</p>
        <Print />
      </aside>
      <form onSubmit={submit}>
        <p className="eyebrow">Private workspace</p>
        <h1>Sign in</h1>
        <p className="muted">Use your assigned LawAI account.</p>
        <label>
          Username
          <input
            required
            name="username"
            autoComplete="username"
            maxLength={100}
          />
        </label>
        <label>
          Password
          <input
            required
            name="password"
            type="password"
            autoComplete="current-password"
            maxLength={256}
          />
        </label>
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"} <span aria-hidden="true">→</span>
        </button>
      </form>
    </main>
  );
}
