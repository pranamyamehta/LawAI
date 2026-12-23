import { useState, type FormEvent } from "react";
import { Load, type Api } from "./api";

type Version = {
  id: string;
  document_id: string;
  version: number;
  kind: string;
  filename: string | null;
  processing_status: string | null;
};
type Doc = { id: string; name: string };

export function Upload({ matter, api }: { matter: string; api: Api }) {
  const root = "/matters/" + matter;
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function upload(
    event: FormEvent<HTMLFormElement>,
    refresh: () => void,
  ) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const file = fields.get("file");
    setError("");
    setMessage("");
    if (!(file instanceof File) || !file.size || file.size > 10 * 1024 ** 2) {
      setError("Choose a non-empty file up to 10 MiB.");
      return;
    }
    const params = new URLSearchParams({ kind: String(fields.get("kind")) });
    if (fields.get("document"))
      params.set("document_id", String(fields.get("document")));
    setBusy(true);
    setMessage("Uploading and extracting text…");
    try {
      const result = await api<Version>(root + "/files?" + params, {
        method: "POST",
        body: file,
        headers: {
          "X-Filename": encodeURIComponent(file.name),
          "Content-Type": "application/octet-stream",
        },
      });
      setMessage(
        result.processing_status === "ILLEGIBLE"
          ? "ILLEGIBLE / INCOMPLETE – Requisition Clear Copy"
          : "Extraction complete. Text is unverified.",
      );
      form.reset();
      refresh();
    } catch (e) {
      setMessage("");
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <p role="status">{message}</p>
      {error && <p role="alert">{error}</p>}
      <Load
        label="documents"
        load={(signal) =>
          Promise.all([
            api<{ items: Doc[] }>(root + "/documents", { signal }),
            api<{ items: Version[] }>(root + "/document-versions", { signal }),
          ])
        }
      >
        {([docs, versions], refresh) => (
          <div className="room">
            <section className="card">
              <div className="bar">
                <h2>Version history · {versions.items.length}</h2>
                <button disabled={busy} onClick={refresh}>
                  Refresh
                </button>
              </div>
              {versions.items.length === 0 ? (
                <p className="notice">
                  No documents yet. Upload a file to start the inventory.
                </p>
              ) : (
                <div className="scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Document</th>
                        <th>Record</th>
                        <th>Version</th>
                        <th>Processing</th>
                      </tr>
                    </thead>
                    <tbody>
                      {versions.items
                        .sort(
                          (a, b) =>
                            a.document_id.localeCompare(b.document_id) ||
                            b.version - a.version,
                        )
                        .map((v) => (
                          <tr key={v.id}>
                            <td>
                              {v.filename ??
                                docs.items.find((d) => d.id === v.document_id)
                                  ?.name}
                              <small>{v.document_id.slice(0, 8)}</small>
                            </td>
                            <td>{v.kind}</td>
                            <td>v{v.version}</td>
                            <td>
                              <span
                                className="pill"
                                data-tone={v.processing_status}
                              >
                                {v.processing_status ?? "No file"}
                              </span>
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
            <form className="card upload" onSubmit={(e) => upload(e, refresh)}>
              <h2>Upload document</h2>
              <fieldset disabled={busy}>
                <label>
                  Save as
                  <select name="document">
                    <option value="">New document</option>
                    {docs.items.map((d) => (
                      <option key={d.id} value={d.id}>
                        Version of {d.name} ({d.id.slice(0, 8)})
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Record type
                  <select name="kind">
                    {[
                      "draft",
                      "conformed",
                      "executed",
                      "tracker",
                      "registry",
                    ].map((k) => (
                      <option key={k}>{k}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Choose file
                  <input
                    name="file"
                    type="file"
                    required
                    accept=".pdf,.docx,.xlsx,.eml,.jpg,.jpeg,.png"
                  />
                </label>
                <small>PDF, DOCX, XLSX, EML, PNG or JPEG · 10 MiB max</small>
                <button className="primary">
                  {busy ? "Processing…" : "Upload"}
                </button>
              </fieldset>
            </form>
          </div>
        )}
      </Load>
    </>
  );
}
