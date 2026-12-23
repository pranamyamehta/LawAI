import { useState, type ReactNode } from "react";
import { Load, type Api } from "./api";
import { History as Clock } from "lucide-react";
type Run = { id: string; created_at: string };

export function History<T extends Run>({
  api,
  path,
  label,
  children,
}: {
  api: Api;
  path: string;
  label: string;
  children: (run: T) => ReactNode;
}) {
  const [selected, select] = useState("");
  return (
    <Load
      label={label + " history"}
      load={(signal) => api<{ items: Run[] }>(path, { signal })}
    >
      {({ items }) => {
        if (!items.length) return null;
        const id = selected || items[0].id;
        return (
          <section className="card history">
            <div className="bar">
              <h2>
                <Clock />
                {label} history
              </h2>
              <select
                aria-label={"Choose " + label + " run"}
                value={id}
                onChange={(e) => select(e.target.value)}
              >
                {items.map((r, i) => (
                  <option key={r.id} value={r.id}>
                    Run {items.length - i} ·{" "}
                    {new Date(r.created_at).toLocaleString()}
                  </option>
                ))}
              </select>
            </div>
            <Load<T>
              key={id}
              label="results"
              load={(signal) => api<T>(path + "/" + id, { signal })}
            >
              {children}
            </Load>
          </section>
        );
      }}
    </Load>
  );
}
