import { useEffect, useState, type FormEvent } from "react";
import { Load, type Matter, type Api } from "./api";
import type { Tab } from "./main";
import { Evidence, type Citation } from "./Evidence";

type Finding = {
  code: string;
  summary: string;
  evidence_tier: string;
  statute_tag: string | null;
  workstream: number | null;
  verification_status: string;
  internal_gate_waived: boolean;
  citations: Citation[] | null;
};
type Approval = {
  finding_code: string;
  risk: string | null;
  approved: boolean;
  created_at: string;
};
type Link = { finding_code: string; rfi_code: string };
type Rfi = { code: string; request: string };
type Check = {
  id: string;
  created_at: string;
  key: string;
  outcome: { status: string };
  reason: string | null;
};
type Props = {
  matter: Matter;
  api: Api;
  tab: Tab;
  code?: string;
  go: (tab: Tab, code?: string) => void;
};
const streams = [
  "Unassigned",
  "Corporate Structure & Governance",
  "Share Capital & Ownership",
  "Financing, Debt & Security",
  "FEMA, FDI & Cross-Border",
  "Material Commercial Contracts",
  "Regulatory Licences & Competition",
  "Real Estate & Operational Assets",
  "Intellectual Property & IT",
  "Data Protection & Cybersecurity",
  "Employment & Labour",
  "Tax & Contingent Liabilities",
  "Litigation, Disputes & Insurance",
];
const risks = ["Low", "Medium", "High", "Critical"];
const stream = (f: Finding) => streams[f.workstream ?? 0];

function gate(f: Finding) {
  if (f.internal_gate_waived) return "Waived";
  if (["CONFLICTED", "MISSING", "ILLEGIBLE"].includes(f.verification_status))
    return "Blocked";
  return "Pending review";
}

async function loadRecords(
  api: Api,
  root: string,
  tab: Tab,
  signal: AbortSignal,
) {
  const get = async <T,>(name: string) =>
    (await api<{ items: T[] }>(root + "/" + name, { signal })).items;
  const [findings, approvals, links, rfis, checks] = await Promise.all([
    get<Finding>("findings"),
    get<Approval>("approvals"),
    get<Link>("finding-rfis"),
    tab === "RFIs" ? get<Rfi>("rfis") : [],
    tab === "Approval queue" ? get<Check>("check-gates") : [],
  ]);
  const latest = new Map<string, Approval>();
  for (const a of approvals) {
    const prior = latest.get(a.finding_code);
    if (!prior || a.created_at > prior.created_at)
      latest.set(a.finding_code, a);
  }
  return {
    findings: findings.sort((a, b) =>
      a.code.localeCompare(b.code, "en", { numeric: true }),
    ),
    latest,
    links,
    rfis,
    checks,
  };
}

function Filter({
  label,
  value,
  options,
  change,
}: {
  label: string;
  value: string;
  options: string[];
  change: (v: string) => void;
}) {
  return (
    <label>
      {label}
      <select value={value} onChange={(e) => change(e.target.value)}>
        <option value="">All</option>
        {options.map((option) => (
          <option key={option}>{option}</option>
        ))}
      </select>
    </label>
  );
}

type Action = { name: string; path: string; waiver: boolean; risk?: string };
function ActionForm({
  action,
  api,
  cancel,
  done,
}: {
  action: Action;
  api: Api;
  cancel: () => void;
  done: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fields = new FormData(e.currentTarget);
    const body = action.waiver
      ? { reason: String(fields.get("reason")).trim() }
      : {
          approved: fields.get("decision") === "approve",
          risk: fields.get("risk"),
        };
    if (action.waiver && !body.reason) {
      setError("Enter a reason.");
      return;
    }
    setBusy(true);
    try {
      await api(action.path, { method: "POST", body: JSON.stringify(body) });
      done();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }
  return (
    <form className="decision" onSubmit={submit}>
      <h2>
        {action.waiver ? "Waive internal gate" : "Review draft"} · {action.name}
      </h2>
      {action.waiver ? (
        <>
          <p>
            The defect remains open. Your reason will be recorded in the audit
            log.
          </p>
          <label>
            Waiver reason
            <textarea name="reason" autoFocus required maxLength={1000} />
          </label>
        </>
      ) : (
        <>
          <p>
            Approval covers the draft wording only. Evidence status stays
            unchanged.
          </p>
          <label>
            Risk rating
            <select
              name="risk"
              required
              autoFocus
              defaultValue={action.risk ?? ""}
            >
              <option value="">Choose risk</option>
              {risks.map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
          </label>
          <label>
            Decision
            <select name="decision" required defaultValue="">
              <option value="">Choose decision</option>
              <option value="approve">Approve draft</option>
              <option value="return">Return for revision</option>
            </select>
          </label>
        </>
      )}
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button type="button" disabled={busy} onClick={cancel}>
          Cancel
        </button>
        <button className="primary" disabled={busy}>
          {busy
            ? "Saving…"
            : action.waiver
              ? "Confirm waiver"
              : "Save decision"}
        </button>
      </div>
    </form>
  );
}

export function Review({ matter, api, tab, code, go }: Props) {
  const root = "/matters/" + matter.id;
  const [draft, setDraft] = useState<string>();
  const partner = matter.role === "partner";
  const [work, setWork] = useState("");
  const [risk, setRisk] = useState("");
  const [hold, setHold] = useState("");
  const [citation, show] = useState<Citation>();
  const [action, setAction] = useState<Action>();
  const [message, setMessage] = useState("");
  return (
    <>
      {citation && (
        <Evidence
          api={api}
          root={root}
          c={citation}
          close={() => show(undefined)}
        />
      )}
      <p role="status">{message}</p>
      <Load
        label={tab.toLowerCase()}
        load={(signal) => loadRecords(api, root, tab, signal)}
      >
        {({ findings, latest, links, rfis, checks }, refresh) => {
          const rating = (f: Finding) => latest.get(f.code)?.risk ?? "Unrated";
          const visible = findings.filter(
            (f) =>
              (!code || f.code === code) &&
              (!work || stream(f) === work) &&
              (!risk || rating(f) === risk) &&
              (!hold || gate(f) === hold),
          );
          const requests = rfis.filter((r) => !code || code === r.code);
          const queue = tab === "Approval queue";
          const submit = (item: Action) => {
            setMessage("");
            setAction(item);
            window.scrollTo(0, 0);
          };
          const sources = (f: Finding) =>
            f.citations?.length
              ? f.citations.map((c, i) => (
                  <button key={i} className="link" onClick={() => show(c)}>
                    {c.reference} · v{c.version}
                  </button>
                ))
              : "No citation";
          return (
            <>
              {code && (
                <p className="notice">
                  Showing {code}{" "}
                  <button onClick={() => go(tab)}>Show all</button>
                </p>
              )}
              {queue && !partner && (
                <p className="notice">
                  Read only. Matter partners can review drafts and waive
                  internal gates.
                </p>
              )}
              {action && (
                <ActionForm
                  api={api}
                  key={action.path}
                  action={action}
                  cancel={() => setAction(undefined)}
                  done={() => {
                    setMessage(
                      action.waiver
                        ? "Internal gate waived. Underlying defect unchanged."
                        : "Draft decision saved.",
                    );
                    setAction(undefined);
                    refresh();
                  }}
                />
              )}
              {draft !== undefined ? (
                <DraftRFI
                  api={api}
                  root={root}
                  initial={draft}
                  findings={findings}
                  close={() => setDraft(undefined)}
                  done={(id) => {
                    setDraft(undefined);
                    setMessage("Request saved as a draft.");
                    go("RFIs", id);
                  }}
                />
              ) : (
                tab === "RFIs" && (
                  <div className="draftAction">
                    {findings.length ? (
                      <button className="primary" onClick={() => setDraft("")}>
                        New RFI
                      </button>
                    ) : (
                      <button onClick={() => go("Data room")}>
                        Run a review to get findings first
                      </button>
                    )}
                  </div>
                )
              )}
              <section className="card">
                <div className="bar">
                  {tab === "Findings" ? (
                    <div className="filters">
                      <Filter
                        label="Workstream"
                        value={work}
                        options={streams}
                        change={setWork}
                      />
                      <Filter
                        label="Risk"
                        value={risk}
                        options={[...risks, "Unrated"]}
                        change={setRisk}
                      />
                      <Filter
                        label="Gate"
                        value={hold}
                        options={["Blocked", "Pending review", "Waived"]}
                        change={setHold}
                      />
                      <button
                        className="link"
                        onClick={() => {
                          setWork("");
                          setRisk("");
                          setHold("");
                        }}
                      >
                        Reset
                      </button>
                    </div>
                  ) : (
                    <h2>
                      {queue ? "Draft decisions" : "Requests for information"}
                    </h2>
                  )}
                  <button
                    onClick={() => {
                      setAction(undefined);
                      refresh();
                    }}
                  >
                    Refresh
                  </button>
                </div>
                {tab === "RFIs" ? (
                  requests.length === 0 ? (
                    <p className="notice">No requests for information found.</p>
                  ) : (
                    <div className="scroll">
                      <table>
                        <thead>
                          <tr>
                            <th>RFI</th>
                            <th>Request</th>
                            <th>Linked findings · Risk / gate</th>
                          </tr>
                        </thead>
                        <tbody>
                          {requests.map((r) => {
                            const linked = links.filter(
                              (l) => l.rfi_code === r.code,
                            );
                            return (
                              <tr key={r.code}>
                                <th scope="row">{r.code}</th>
                                <td>{r.request}</td>
                                <td>
                                  {linked.length === 0
                                    ? "No linked findings"
                                    : linked.map((l) => {
                                        const f = findings.find(
                                          (row) => row.code === l.finding_code,
                                        );
                                        return (
                                          <div key={l.finding_code}>
                                            <button
                                              className="link"
                                              onClick={() =>
                                                go("Findings", l.finding_code)
                                              }
                                            >
                                              {l.finding_code}
                                            </button>{" "}
                                            {f && (
                                              <span>
                                                {rating(f)} / {gate(f)}
                                              </span>
                                            )}
                                          </div>
                                        );
                                      })}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )
                ) : visible.length === 0 ? (
                  <p className="notice">
                    {findings.length
                      ? "No findings match this view."
                      : "No findings in this matter."}
                  </p>
                ) : (
                  <div className="scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Finding</th>
                          <th>Workstream</th>
                          <th>Risk</th>
                          <th>Gate</th>
                          <th>Evidence</th>
                          <th>{queue ? "Decision" : "Linked RFIs"}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {visible.map((f) => {
                          const decision = latest.get(f.code);
                          const linked = links.filter(
                            (l) => l.finding_code === f.code,
                          );
                          const path =
                            root + "/findings/" + encodeURIComponent(f.code);
                          return (
                            <tr key={f.code}>
                              <td className="summary">
                                <strong>{f.code}</strong>
                                <p>{f.summary}</p>
                              </td>
                              <td>{stream(f)}</td>
                              <td>
                                <span className="pill" data-tone={rating(f)}>
                                  {rating(f)}
                                </span>
                              </td>
                              <td>
                                <span className="pill" data-tone={gate(f)}>
                                  {gate(f)}
                                </span>
                                <small>{f.verification_status}</small>
                              </td>
                              <td>
                                {sources(f)}
                                <small>{f.evidence_tier}</small>
                                <small>{f.statute_tag}</small>
                              </td>
                              <td>
                                {queue ? (
                                  <div className="stack">
                                    <span>
                                      {!decision
                                        ? "Awaiting decision"
                                        : decision.approved
                                          ? "Draft approved"
                                          : "Returned"}
                                    </span>
                                    {partner && (
                                      <button
                                        disabled={!!action}
                                        onClick={() =>
                                          submit({
                                            name: f.code,
                                            path: path + "/decisions",
                                            waiver: false,
                                            risk: decision?.risk ?? undefined,
                                          })
                                        }
                                      >
                                        Review {f.code}
                                      </button>
                                    )}
                                    {partner &&
                                      gate(f) === "Blocked" &&
                                      f.verification_status !== "ILLEGIBLE" && (
                                        <button
                                          disabled={!!action}
                                          onClick={() =>
                                            submit({
                                              name: f.code,
                                              path: path + "/waive",
                                              waiver: true,
                                            })
                                          }
                                        >
                                          Waive {f.code}
                                        </button>
                                      )}
                                  </div>
                                ) : (
                                  <div>
                                    {linked.map((l) => (
                                      <button
                                        key={l.rfi_code}
                                        className="link"
                                        onClick={() => go("RFIs", l.rfi_code)}
                                      >
                                        {l.rfi_code}
                                      </button>
                                    ))}
                                    <button
                                      disabled={draft !== undefined}
                                      onClick={() => setDraft(f.code)}
                                    >
                                      Request info
                                    </button>
                                  </div>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
              {queue && (
                <section className="card gates">
                  <div className="bar">
                    <h2>Internal check gates</h2>
                  </div>
                  {!checks.length ? (
                    <p className="notice">No blocked checks.</p>
                  ) : (
                    checks.map((c) => {
                      const name = c.key + " · " + c.id.slice(0, 8);
                      return (
                        <div className="bar" key={name + c.id}>
                          <div>
                            <strong>{name}</strong>
                            <small>
                              {new Date(c.created_at).toLocaleString()} ·{" "}
                              {c.outcome.status}
                            </small>
                          </div>
                          {c.reason ? (
                            <span>Waived · {c.reason}</span>
                          ) : partner ? (
                            <button
                              disabled={!!action}
                              onClick={() =>
                                submit({
                                  name,
                                  path:
                                    root +
                                    "/checks/" +
                                    c.id +
                                    "/" +
                                    encodeURIComponent(c.key) +
                                    "/waive",
                                  waiver: true,
                                })
                              }
                            >
                              Waive {c.key}
                            </button>
                          ) : (
                            <span>Blocked</span>
                          )}
                        </div>
                      );
                    })
                  )}
                </section>
              )}
            </>
          );
        }}
      </Load>
    </>
  );
}

function DraftRFI({
  api,
  root,
  initial,
  findings,
  close,
  done,
}: {
  api: Api;
  root: string;
  initial: string;
  findings: Finding[];
  close: () => void;
  done: (id: string) => void;
}) {
  const [busy, pending] = useState(false),
    [error, warn] = useState("");
  const [controller] = useState(() => new AbortController());
  useEffect(() => () => controller.abort(), [controller]);
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const request = String(data.get("request")).trim(),
      links = data.getAll("code");
    if (!request || !links.length || links.length > 100) {
      warn("Enter a request and select 1 to 100 findings.");
      return;
    }
    pending(true);
    warn("");
    try {
      const result = await api<{ code: string }>(root + "/rfis", {
        signal: controller.signal,
        method: "POST",
        body: JSON.stringify({ request, findings: links }),
      });
      if (!controller.signal.aborted) done(result.code);
    } catch (e) {
      warn((e as Error).message);
      pending(false);
    }
  }
  return (
    <form className="card draftForm" onSubmit={save}>
      <fieldset disabled={busy}>
        <h2>Draft a request for information</h2>
        <label>
          Request text
          <textarea
            autoFocus
            required
            maxLength={2000}
            name="request"
            placeholder="Please provide a copy of…"
          />
        </label>
        <fieldset className="options">
          <legend>Link to findings</legend>
          {findings.map((f) => (
            <label key={f.code}>
              <input
                type="checkbox"
                name="code"
                value={f.code}
                defaultChecked={f.code === initial}
              />
              {f.code} · {f.summary}
            </label>
          ))}
        </fieldset>
        <p className="muted">
          Saved to this matter and included in exports. Nothing will be sent.
        </p>
        {error && <p role="alert">{error}</p>}
        <div className="actions">
          <button className="primary">{busy ? "Saving…" : "Save draft"}</button>
          <button type="button" onClick={close}>
            Cancel
          </button>
        </div>
      </fieldset>
    </form>
  );
}
