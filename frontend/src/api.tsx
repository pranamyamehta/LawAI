import { useEffect, useState, type ReactNode } from "react";

export const stamp = "DRAFT – FOR ASSOCIATE/PARTNER REVIEW";
export type Session = { access_token: string; user: { username: string } };
export type Matter = { id: string; name: string; role: string };
export type Api = <T>(path: string, init?: RequestInit) => Promise<T>;

export function client(token = "", expired?: () => void): Api {
  return async function request<T>(
    path: string,
    init: RequestInit = {},
  ): Promise<T> {
    const headers = new Headers(init.headers);
    if (token) headers.set("Authorization", "Bearer " + token);
    if (typeof init.body === "string")
      headers.set("Content-Type", "application/json");
    const response = await fetch("/api" + path, {
      ...init,
      headers,
      cache: "no-store",
    });
    if (response.status === 401) expired?.();
    if (!response.ok) {
      const detail = await response.json().catch(() => null);
      if (response.status === 429 && path.endsWith("/reviews")) {
        const seconds = Number(response.headers.get("Retry-After"));
        throw new Error(
          "The AI provider is busy. Try again " +
            (seconds > 0 ? "in " + seconds + " seconds." : "later."),
        );
      }
      if (path.endsWith("/reviews") && init.method === "POST") {
        if (response.status === 503)
          throw new Error(
            "AI review is unavailable. Ask the administrator to check the provider, model and API key. You can still run manual checks.",
          );
        if (response.status === 502)
          throw new Error(
            "The response or its citations could not be validated. Nothing was saved. Try again.",
          );
      }
      if (response.status === 422 && Array.isArray(detail?.detail)) {
        const field = detail.detail[0];
        throw new Error(
          "Check " +
            field.loc.slice(1).join(" ").replaceAll("_", " ") +
            ". " +
            field.msg,
        );
      }
      throw new Error(
        typeof detail?.detail === "string"
          ? detail.detail
          : "Request failed. Check your access and try again.",
      );
    }
    if (
      response.headers
        .get("content-type")
        ?.includes("wordprocessingml.document")
    )
      return (await response.blob()) as T;
    return response.status === 204 ? (undefined as T) : response.json();
  };
}

export function Load<T>({
  load,
  children,
  label,
}: {
  load: (signal: AbortSignal) => Promise<T>;
  children: (data: T, refresh: () => void) => ReactNode;
  label: string;
}) {
  const [value, setValue] = useState<T>();
  const [error, setError] = useState("");
  const [attempt, retry] = useState(0);
  const refresh = () => {
    setValue(undefined);
    setError("");
    retry((n) => n + 1);
  };
  // Each resource is keyed by its matter and view. Discard late responses on navigation.
  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setValue(data);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, [attempt]);
  if (error)
    return (
      <div role="alert" className="notice">
        {error} <button onClick={refresh}>Retry</button>
      </div>
    );
  if (value === undefined)
    return (
      <p className="notice" role="status">
        Loading {label}…
      </p>
    );
  return children(value, refresh);
}
