import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Brand, Login } from "./Login";
import { Upload } from "./Upload";
import { Review } from "./Review";
import {
  client,
  Load,
  stamp,
  type Api,
  type Session,
  type Matter,
} from "./api";
import { Checks } from "./Checks";
import { Landscape } from "./Landscape";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Calculator,
  ClipboardCheck,
  Download,
  FileSearch,
  FolderOpen,
  LogOut,
  MessagesSquare,
  RefreshCw,
  X,
} from "lucide-react";
import { useRef } from "react";
import "./index.css";
import "./workspace.css";

const tabs = [
  "Data room",
  "Findings",
  "Checks",
  "RFIs",
  "Approval queue",
] as const;
const icons = [
  FolderOpen,
  FileSearch,
  Calculator,
  MessagesSquare,
  ClipboardCheck,
];
const hints = {
  "Data room":
    "Upload synthetic evidence, then run a review across all 12 workstreams.",
  Findings:
    "Open an evidence link to check a passage. Request missing records from the last column.",
  Checks:
    "Compare figures, dates and records using the values you enter. No AI is involved.",
  RFIs: "Requests for information are saved as drafts for your report. Nothing is sent externally.",
  "Approval queue":
    "Review draft findings and outstanding checks. A waiver leaves the underlying defect open.",
};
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
  if (!session)
    return (
      <Login
        online={online}
        message={message}
        onLogin={(s) => {
          notify("");
          signIn(s);
        }}
      />
    );
  return (
    <>
      <header>
        <Brand />
        <span className="stamp">{stamp}</span>
        <div className="account">
          <Guide />
          <span className="avatar" aria-hidden="true">
            {session.user.username.slice(0, 1).toUpperCase()}
          </span>
          <span>{session.user.username}</span>
          <button onClick={logout}>
            <LogOut />
            Sign out
          </button>
        </div>
      </header>
      {!matter ? (
        <main className="matters">
          <div className="welcome">
            <Landscape />
            <div>
              <p className="eyebrow">Review workspace</p>
              <h1 tabIndex={-1}>Your matters</h1>
              <p>
                Choose a matter to review its documents and prepare a draft
                report.
              </p>
            </div>
          </div>
          <Load
            label="matters"
            load={(signal) => api<Matter[]>("/matters", { signal })}
          >
            {(rows, reload) => (
              <section className="card">
                <div className="bar">
                  <strong>{rows.length} assigned</strong>
                  <button onClick={reload}>
                    <RefreshCw />
                    Refresh
                  </button>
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
                      <span className="folderIcon">
                        <FolderOpen />
                      </span>
                      <strong>{m.name}</strong>
                      <span className="pill">{m.role.replace("_", " ")}</span>
                      <ArrowRight />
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
              <ArrowLeft /> All matters
            </button>
            <span>/</span>
            <strong>{matter.name}</strong>
            <span className="pill">{matter.role.replace("_", " ")}</span>
            <ExportReport api={api} id={matter.id} />
          </div>
          <nav aria-label="Matter sections">
            {tabs.map((tab, i) => {
              const Icon = icons[i];
              return (
                <button
                  key={tab}
                  aria-current={screen.tab === tab ? "page" : undefined}
                  onClick={() => go(tab)}
                >
                  <Icon />
                  {tab}
                </button>
              );
            })}
          </nav>
          <h1 tabIndex={-1}>
            {screen.tab === "RFIs" ? "Requests for information" : screen.tab}
          </h1>
          <p className="subtitle">{hints[screen.tab]}</p>
          <div hidden={screen.tab !== "Data room"}>
            <Upload matter={matter.id} api={api} go={go} />
          </div>
          {screen.tab === "Checks" ? (
            <Checks api={api} root={"/matters/" + matter.id} go={go} />
          ) : (
            screen.tab !== "Data room" && (
              <Review
                key={screen.tab + screen.code}
                matter={matter}
                api={api}
                tab={screen.tab}
                code={screen.code}
                go={go}
              />
            )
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
      <button className="ml-auto export" disabled={busy} onClick={download}>
        <Download />
        {busy ? "Exporting…" : "Export DOCX"}
      </button>
      {error && <span role="alert">{error}</span>}
    </>
  );
}

function Guide() {
  const ref = useRef<HTMLDialogElement>(null);
  return (
    <>
      <button onClick={() => ref.current?.showModal()}>
        <BookOpen />
        Quick guide
      </button>
      <dialog ref={ref} aria-label="Quick guide">
        <div className="bar">
          <h2>Quick guide</h2>
          <button onClick={() => ref.current?.close()}>
            <X />
            Close
          </button>
        </div>
        <div className="passage">
          <p className="stamp">{stamp}</p>
          {tabs.map((tab, i) => (
            <div key={tab}>
              <h2>
                {i + 1}. {tab}
              </h2>
              <p>
                {
                  [
                    "Open a matter and upload a file, or try the sample email. Ready means text was extracted. Run AI review to analyze readable text across all versions. An illegible page needs a clearer copy.",
                    "Select a citation to see the exact passage. A blocked gate means evidence is missing, unclear or contradictory. A partner assigns the risk rating.",
                    "Enter figures from the records. Check totals, ownership, loans and dates. Missing inputs remain open in the report.",
                    "Use New RFI to draft a request for information. Link it to the findings it addresses. It stays in the workspace until you export.",
                    "A partner can approve or return a draft and record a reason for a waiver. Approval does not verify the facts. Export DOCX downloads the entire matter, including past runs.",
                  ][i]
                }
              </p>
            </div>
          ))}
        </div>
      </dialog>
    </>
  );
}
