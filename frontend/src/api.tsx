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
      throw new Error(
        typeof detail?.detail === "string"
          ? detail.detail
          : "Request failed. Check your access and try again.",
      );
    }
    if (response.headers.get("content-type")?.includes("wordprocessingml.document"))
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
