import { useState, type FormEvent } from "react";
import { Calculator, Plus, Trash2 } from "lucide-react";
import type { Api } from "./api";
import type { Tab } from "./main";
import { History } from "./History";

type Ratio = { numerator: string; denominator: string };
type Result = {
  status: string;
  gate: string;
  expected?: string;
  actual?: string;
  days_remaining?: number;
  reason?: string;
  values?: Record<string, string | null>;
  buffer_pp?: Ratio;
  dilution_pct?: Ratio;
};
type Run = { id: string; created_at: string; checks: Record<string, Result> };
const counts = ["issued_shares", "new_shares", "holder_shares", "shares"];
function Field({ name, label }: { name: string; label: string }) {
  const date = ["expiry", "review_date", "closing_date"].includes(name);
  const count = counts.includes(name);
  return (
    <label>
      {label}
      <input
        name={name}
        type={date ? "date" : "text"}
        inputMode={date ? undefined : count ? "numeric" : "decimal"}
        pattern={
          date ? undefined : count ? "[0-9]+" : "[0-9]{1,36}([.][0-9]{1,18})?"
        }
        title={
          count
            ? "Enter a non-negative whole number"
            : "Use a positive amount or zero, without commas"
        }
      />
    </label>
  );
}
function Rows({ kind }: { kind: "lot" | "loan" | "record" }) {
  const [ids, set] = useState([0]);
  return (
    <>
      {ids.map((id) => (
        <div className="fields rowFields" key={id}>
          {kind === "lot" ? (
            <>
              <Field name="shares" label="Shares in lot" />
              <Field name="paid_per_share" label="Paid per share" />
            </>
          ) : kind === "loan" ? (
            <Field name="principal" label="Outstanding principal" />
          ) : (
            <>
              <label>
                Record ID
                <input
                  name="record"
                  maxLength={100}
                  pattern="[a-zA-Z0-9_.\-]+"
                  title="Letters, numbers, dots, hyphens and underscores"
                />
              </label>
              {["Tracker", "Registry", "Agreement"].map((s) => (
                <label key={s}>
                  {s}
                  <input maxLength={250} name={s.toLowerCase()} />
                </label>
              ))}
            </>
          )}
          {ids.length > 1 && (
            <button
              type="button"
              aria-label={"Remove " + kind + " " + (id + 1)}
              onClick={() => set(ids.filter((i) => i !== id))}
            >
              <Trash2 />
            </button>
          )}
        </div>
      ))}
      <button
        type="button"
        onClick={() => set([...ids, ids[ids.length - 1] + 1])}
      >
        <Plus />
        Add {kind}
      </button>
    </>
  );
}
function facts(data: FormData) {
  function count(value: string | null) {
    if (!value) return null;
    if (!Number.isSafeInteger(Number(value)))
      throw Error(
        "Share counts must be whole numbers up to 9,007,199,254,740,991.",
      );
    return Number(value);
  }
  const all = (name: string) =>
    data.getAll(name).map((v) => String(v).trim() || null);
  const payload: Record<string, unknown> = {};
  if (!Array.from(data.values()).some((v) => String(v).trim()))
    throw Error("Enter at least one value to run checks.");
  for (const key of [
    "paid_up_capital",
    "issued_shares",
    "holder_shares",
    "new_shares",
    "max_dilution_pct",
    "control_pct",
    "required_buffer_pp",
    "debt",
    "review_date",
    "closing_date",
    "expiry",
  ]) {
    const value = all(key)[0];
    if (value) payload[key] = counts.includes(key) ? count(value) : value;
  }
  const amounts = all("paid_per_share");
  payload.lots = all("shares").map((n, i) => ({
    shares: count(n),
    paid_per_share: amounts[i],
  }));
  const balances = all("principal");
  if (balances.some((v) => v !== null)) payload.outstanding_principals = balances;
  const keys = all("record");
  if (new Set(keys).size !== keys.length)
    throw Error("Use a different ID for each record.");
  for (const name of ["tracker", "registry", "agreement"]) {
    const values = all(name);
    payload[name] = Object.fromEntries(
      keys.flatMap((k, i) => {
        if (!k && (values[i] || keys.length > 1))
          throw Error("Enter an ID for each record.");
        return k ? [[k, values[i]]] : [];
      }),
    );
  }
  return payload;
}
function detail(r: Result) {
  if (r.values)
    return Object.entries(r.values)
      .map(([k, v]) => k + " · " + (v || "Missing"))
      .join(" / ");
  if (r.expected !== undefined)
    return "Reported " + r.expected + " · Calculated " + r.actual;
  if (r.days_remaining !== undefined)
    return r.days_remaining + " days remaining";
  const ratio = r.buffer_pp || r.dilution_pct;
  if (ratio)
    return (
      ratio.numerator +
      " / " +
      ratio.denominator +
      (r.buffer_pp ? " percentage points" : " %")
    );
  return r.reason || (r.status === "MISSING" ? "More evidence needed" : "—");
}
export function Checks({
  api,
  root,
  go,
}: {
  api: Api;
  root: string;
  go: (t: Tab) => void;
}) {
  const [saved, set] = useState<Run>(),
    [busy, pending] = useState(false),
    [error, warn] = useState("");
  async function run(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    warn("");
    try {
      const body = JSON.stringify(facts(new FormData(e.currentTarget)));
      pending(true);
      set(await api<Run>(root + "/checks", { method: "POST", body }));
    } catch (e) {
      warn((e as Error).message);
    } finally {
      pending(false);
    }
  }
  return (
    <>
      <form className="card checkForm" onSubmit={run}>
        <fieldset disabled={busy}>
          <h2>
            <Calculator />
            New comparison
          </h2>
          <p className="muted">
            Use one currency throughout. Each run saves a separate result. Leave
            unknowns blank. Missing inputs keep those checks blocked.
          </p>
          <details open>
            <summary>Debt and outstanding loans</summary>
            <Field name="debt" label="Reported debt" />
            <Rows kind="loan" />
          </details>
          <details>
            <summary>Share capital, dilution and control</summary>
            <div className="fields">
              <Field name="issued_shares" label="Issued shares" />
              <Field name="paid_up_capital" label="Paid-up capital" />
              <Field name="holder_shares" label="Holder’s shares" />
              <Field name="new_shares" label="New shares" />
              <Field name="max_dilution_pct" label="Maximum dilution (%)" />
              <Field name="control_pct" label="Control threshold (%)" />
              <Field
                name="required_buffer_pp"
                label="Required buffer (percentage points)"
              />
            </div>
            <Rows kind="lot" />
          </details>
          <details>
            <summary>Expiry and deal dates</summary>
            <div className="fields">
              <Field name="review_date" label="Review date" />
              <Field name="closing_date" label="Closing date" />
              <Field name="expiry" label="Expiry date" />
            </div>
          </details>
          <details>
            <summary>Tracker, registry and agreement</summary>
            <Rows kind="record" />
          </details>
          <button className="primary">
            {busy ? "Checking…" : "Run checks"}
          </button>
        </fieldset>
      </form>
      {error && <p role="alert">{error}</p>}
      {saved && (
        <p role="status">
          Checks saved ·{" "}
          {
            Object.values(saved.checks).filter((c) => c.status !== "PASS")
              .length
          }{" "}
          blocked.{" "}
          <button onClick={() => go("Approval queue")}>
            View approval queue
          </button>
        </p>
      )}
      <History<Run>
        key={saved?.id}
        label="Check"
        path={root + "/checks"}
        api={api}
      >
        {(run) => (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Check</th>
                  <th>Result</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(run.checks).map(([key, r]) => (
                  <tr key={key}>
                    <th>
                      {key.startsWith("record.")
                        ? key.slice(7)
                        : key.replaceAll("_", " ")}
                    </th>
                    <td>
                      <span className="pill" data-tone={r.status}>
                        {r.status}
                      </span>
                      <small>
                        {r.gate === "CLEAR"
                          ? "Clear"
                          : "Blocked pending evidence"}
                      </small>
                    </td>
                    <td>{detail(r)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </History>
    </>
  );
}
