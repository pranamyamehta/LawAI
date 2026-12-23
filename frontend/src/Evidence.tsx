import { useEffect, useRef } from "react";
import { Load, stamp, type Api } from "./api";

export type Citation = {
  version_id: string;
  document_id: string;
  version: number;
  segment: number;
  reference: string;
  start: number;
  end: number;
};
type FileData = {
  id: string;
  document_id: string;
  version: number;
  filename: string;
  segments: { reference: string; text: string }[];
};

function Passage({ file, c }: { file: FileData; c: Citation }) {
  const mark = useRef<HTMLElement>(null);
  useEffect(() => {
    mark.current?.scrollIntoView({ block: "center" });
  }, []);
  const page = file.segments[c.segment - 1];
  // Python offsets count Unicode code points, not JavaScript UTF-16 units.
  const text = Array.from(page?.text ?? "");
  if (
    !page ||
    file.id !== c.version_id ||
    file.document_id !== c.document_id ||
    file.version !== c.version ||
    page.reference !== c.reference ||
    !Number.isInteger(c.start) ||
    !Number.isInteger(c.end) ||
    c.start < 0 ||
    c.end > text.length ||
    c.start >= c.end
  )
    return <p role="alert">This citation does not match the stored version.</p>;
  return (
    <>
      <h2>{file.filename}</h2>
      <p className="muted">
        Version {file.version} · {page.reference} · Untrusted source
      </p>
      <article>
        {text.slice(0, c.start).join("")}
        <mark ref={mark}>{text.slice(c.start, c.end).join("")}</mark>
        {text.slice(c.end).join("")}
      </article>
    </>
  );
}

export function Evidence({
  api,
  root,
  c,
  close,
}: {
  api: Api;
  root: string;
  c: Citation;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);
  return (
    <dialog ref={dialog} aria-labelledby="source" onClose={close}>
      <div className="bar">
        <h2 id="source">Cited passage</h2>
        <button onClick={() => dialog.current?.close()}>Close</button>
      </div>
      <div className="passage">
        <p className="stamp">{stamp}</p>
        <Load
          label="cited page"
          load={(signal) =>
            api<FileData>(root + "/files/" + encodeURIComponent(c.version_id), {
              signal,
            })
          }
        >
          {(file) => <Passage file={file} c={c} />}
        </Load>
      </div>
    </dialog>
  );
}
