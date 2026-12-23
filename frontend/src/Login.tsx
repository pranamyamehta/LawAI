import { useState, type FormEvent } from "react";
import {
  ArrowRight,
  Eye,
  EyeOff,
  LockKeyhole,
  UserRound,
  Landmark,
  ShieldCheck,
} from "lucide-react";
import { client, stamp, type Session } from "./api";
import { Landscape } from "./Landscape";

export function Brand() {
  return (
    <div className="brand">
      <Landmark aria-hidden="true" />
      LawAI
    </div>
  );
}

export function Login({
  onLogin,
  online,
  message,
}: {
  onLogin: (s: Session) => void;
  online: string;
  message: string;
}) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [show, setShow] = useState(false);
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
    <main className="loginPage">
      <aside>
        <Brand />
        <div className="pitch">
          <p>
            Legal due diligence,
            <br />
            <em>in one place.</em>
          </p>
          <span>Review evidence, flag risks and prepare your report.</span>
        </div>
        <Landscape />
      </aside>
      <section className="access">
        <div className="connection">
          <i data-online={online} />
          {online === "Online"
            ? "System online"
            : online === "Checking"
              ? "Connecting…"
              : "Server offline"}
        </div>
        <form onSubmit={submit}>
          <div className="loginIcon">
            <LockKeyhole />
          </div>
          <h1>Welcome back</h1>
          <p className="muted">Sign in to your review workspace.</p>
          {message && <p role="alert">{message}</p>}
          <label htmlFor="username">Username</label>
          <div className="inputIcon">
            <UserRound />
            <input
              id="username"
              required
              name="username"
              placeholder="Enter your username"
              autoComplete="username"
              maxLength={100}
            />
          </div>
          <label htmlFor="password">Password</label>
          <div className="inputIcon">
            <LockKeyhole />
            <input
              id="password"
              required
              name="password"
              type={show ? "text" : "password"}
              placeholder="Enter your password"
              autoComplete="current-password"
              maxLength={256}
            />
            <button
              type="button"
              aria-label={show ? "Mask characters" : "Reveal characters"}
              onClick={() => setShow(!show)}
            >
              {show ? <EyeOff /> : <Eye />}
            </button>
          </div>
          {error && <p role="alert">{error}</p>}
          <button className="primary submit" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"} <ArrowRight />
          </button>
          <details>
            <summary>Need help signing in?</summary>Use the account assigned to
            your matter. For the local demo, use <b>reviewer</b> and the
            password chosen during setup. If the server is offline, start LawAI
            and refresh.
          </details>
        </form>
        <footer>
          <ShieldCheck /> <span>{stamp}</span>
        </footer>
      </section>
    </main>
  );
}
