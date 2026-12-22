import { useEffect, useState, type FormEvent } from "react";

type Version = {
  id: string;
  document_id: string;
  version: number;
  filename: string | null;
  processing_status: string | null;
};

type DocumentRow = { id: string; name: string };

export function Upload({ matter, token }: { matter: string; token: string }) {
  const [documents, setDocuments] = useState<DocumentRow[]>([]);
  const [versions, setVersions] = useState<Version[]>([]);
  const [message, setMessage] = useState("Loading documents…");
  const [busy, setBusy] = useState(true);
  const root = `/api/matters/${matter}`;
  const authorization = `Bearer ${token}`;

  useEffect(() => {
    const controller = new AbortController();
    async function load(path: string) {
      const result = await fetch(root + path, {
        headers: { authorization }, signal: controller.signal,
      });
      if (!result.ok) throw new Error();
      return (await result.json()).items;
    }
    Promise.all([load("/documents"), load("/document-versions")])
      .then(([docs, rows]) => {
        setDocuments(docs);
        setVersions(rows);
        setMessage("");
        setBusy(false);
      })
      .catch(() => setMessage("Unable to load documents. Check your access and sign in again."));
    return () => controller.abort();
  }, [root, authorization]);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const file = fields.get("file");
    if (!(file instanceof File) || !file.size || file.size > 10 * 1024 ** 2) {
      setMessage("Choose a non-empty file up to 10 MiB.");
      return;
    }
    const params = new URLSearchParams({ kind: String(fields.get("kind")) });
    const id = String(fields.get("document"));
    if (id) params.set("document_id", id);
    setBusy(true);
    setMessage("Uploading and extracting text…");
    try {
      const response = await fetch(`${root}/files?${params}`, {
        method: "POST",
        headers: { authorization, "X-Filename": encodeURIComponent(file.name),
          "Content-Type": "application/octet-stream" },
        body: file,
      });
      const result = await response.json();
      if (!response.ok) {
        setMessage(typeof result.detail === "string" ? result.detail : "Upload rejected.");
        return;
      }
      if (!id) setDocuments(prev => [...prev, { id: result.document_id, name: file.name }]);
      setVersions(prev => [result, ...prev]);
      setMessage(result.processing_status === "ILLEGIBLE"
        ? "ILLEGIBLE / INCOMPLETE – Requisition Clear Copy"
        : "Extraction complete. Text is unverified.");
      form.reset();
    } catch {
      setMessage("Upload could not be confirmed. Check version history before retrying.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="my-5 border-y border-stone-200 py-5 text-sm">
      <h2 className="mb-3 font-semibold">Upload document</h2>
      <form onSubmit={upload}>
        <fieldset disabled={busy} className="grid min-w-0 gap-3">
          <label>Save as
            <select name="document" className="mt-1 w-full rounded border border-stone-300 p-2">
              <option value="">New document</option>
              {documents.map(doc => (
                <option key={doc.id} value={doc.id}>New version · {doc.name} ({doc.id.slice(0, 8)})</option>
              ))}
            </select>
          </label>
          <label>Record type
            <select name="kind" className="mt-1 w-full rounded border border-stone-300 p-2">
              {["draft", "conformed", "executed", "tracker", "registry"].map(kind =>
                <option key={kind} value={kind}>{kind}</option>)}
            </select>
          </label>
          <label className="rounded border border-dashed border-stone-400 p-3">
            PDF, DOCX, XLSX, EML, PNG or JPEG · 10 MiB
            <input type="file" required name="file" accept=".pdf,.docx,.xlsx,.eml,.png,.jpg,.jpeg"
              className="mt-2 block w-full file:mr-2 file:rounded file:bg-stone-100 file:p-2" />
          </label>
          <button className="cursor-pointer rounded bg-slate-900 p-3 text-white disabled:opacity-60">
            Upload
          </button>
        </fieldset>
      </form>
      <p role="status" className="mt-3 text-slate-700">{message}</p>
      {versions.length > 0 && <h3 className="mt-4 font-semibold">Version history</h3>}
      <ul className="max-h-64 divide-y divide-stone-200 overflow-auto">
        {versions.map(v => (
          <li key={v.id} className="py-2 break-all">
            {v.filename ?? documents.find(d => d.id === v.document_id)?.name}
            <div className="text-xs text-slate-600">
              {v.document_id.slice(0, 8)} · v{v.version} · {v.processing_status ?? "No file"}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
