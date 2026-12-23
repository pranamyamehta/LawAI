import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Login } from "./Login";
import { Upload } from "./Upload";
import { Review } from "./Review";
import { client, Load, stamp, type Api, type Session, type Matter } from "./api";
import "./index.css";

const tabs = ["Data room", "Findings", "RFIs", "Approval queue"] as const;
export type Tab = (typeof tabs)[number];
function App() {
  const [session, signIn] = useState<Session>();
  const [matter, select] = useState<Matter>();
  const [screen, navigate] = useState<{ tab: Tab; code?: string }>({
    tab: "Data room",
  });
  const [message, notify] = useState("");
  const [online, status] = useState("Checking");
  useEffect(() => {
    const check = () =>
      fetch("/health", { signal: AbortSignal.timeout(5000) })
        .then((r) => r.json())
        .then((r) => status(r.status === "ok" ? "Online" : "Unavailable"))
        .catch(() => status("Unavailable"));
    check();
    const interval = setInterval(check, 30000);
    return () => clearInterval(interval);
  }, []);
  function leave() {
    select(undefined);
    signIn(undefined);
  }
  const api = client(session?.access_token, () => {
    leave();
    notify("Your session expired. Sign in again.");
  });
  function logout() {
    leave();
    api("/logout", { method: "POST" }).catch(() =>
      notify("Signed out locally. Server logout could not be confirmed."),
    );
  }
  function go(tab: Tab, code?: string) {
    navigate({ tab, code });
  }
  useEffect(() => {
    document.querySelector<HTMLElement>("main h1")?.focus();
  }, [matter, screen, session]);
  return (
    <>
      <header>
        <div className="brand">
          <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
            <rect width="32" height="32" rx="7" fill="#104941" />
            <path
              d="M7 23V13a9 9 0 0 1 18 0v10M11 23V13a5 5 0 0 1 10 0v10M5 25h22"
              stroke="#fff8e9"
              fill="none"
              strokeWidth="1.6"
            />
            <circle cx="16" cy="15" r="2.7" fill="#f3b476" />
          </svg>
          LawAI
        </div>
        <span className="stamp">{stamp}</span>
        <div className="account">
          {session ? (
            <>
              <span>{session.user.username}</span>
              <button onClick={logout}>Sign out</button>
            </>
          ) : (
            <span>Backend · {online}</span>
          )}
        </div>
      </header>
      {message && (
        <p className="notice" role="alert">
          {message}
        </p>
      )}
      {!session ? (
        <Login
          onLogin={(s) => {
            notify("");
            signIn(s);
          }}
        />
      ) : !matter ? (
        <main className="matters">
          <p className="eyebrow">Review workspace</p>
          <h1 tabIndex={-1}>Your matters</h1>
          <Load
            label="matters"
            load={(signal) => api<Matter[]>("/matters", { signal })}
          >
            {(rows, reload) => (
              <section className="card">
                <div className="bar">
                  <strong>{rows.length} assigned</strong>
                  <button onClick={reload}>Refresh</button>
                </div>
                {rows.length === 0 ? (
                  <p className="notice">No matters assigned to this account.</p>
                ) : (
                  rows.map((m) => (
                    <button
                      className="matterRow"
                      key={m.id}
                      onClick={() => {
                        go("Data room");
                        select(m);
                      }}
                    >
                      <span className="folder" aria-hidden="true" />
                      <strong>{m.name}</strong>
                      <span className="pill">{m.role.replace("_", " ")}</span>
                      <span aria-hidden="true">→</span>
                    </button>
                  ))
                )}
              </section>
            )}
          </Load>
        </main>
      ) : (
        <main className="workspace" key={matter.id}>
          <div className="crumb">
            <button className="link" onClick={() => select(undefined)}>
              ← All matters
            </button>
            <span>/</span>
            <strong>{matter.name}</strong>
            <span className="pill">{matter.role.replace("_", " ")}</span>
            <ExportReport api={api} id={matter.id} />
          </div>
          <nav aria-label="Matter sections">
            {tabs.map((tab) => (
              <button
                key={tab}
                aria-current={screen.tab === tab ? "page" : undefined}
                onClick={() => go(tab)}
              >
                {tab}
              </button>
            ))}
          </nav>
          <h1 tabIndex={-1}>{screen.tab}</h1>
          {screen.tab === "Data room" ? (
            <Upload matter={matter.id} api={api} />
          ) : (
            <Review
              key={screen.tab + screen.code}
              matter={matter}
              api={api}
              tab={screen.tab}
              code={screen.code}
              go={go}
            />
          )}
        </main>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);

function ExportReport({ api, id }: { api: Api; id: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [controller] = useState(() => new AbortController());
  useEffect(() => () => controller.abort(), [controller]);

  async function download() {
    setBusy(true);
    setError("");
    try {
      const blob = await api<Blob>(`/matters/${id}/report.docx`, {
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `LawAI-${id}.docx`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (e) {
      if (!controller.signal.aborted)
        setError(e instanceof Error ? e.message : "Report export failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button className="ml-auto" disabled={busy} onClick={download}>
        {busy ? "Exporting…" : "Export DOCX"}
      </button>
      {error && <span role="alert">{error}</span>}
    </>
  );
}
