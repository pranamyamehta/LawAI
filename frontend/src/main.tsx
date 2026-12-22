import { Login } from "./Login";
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";

const colors = {
  Checking: "bg-amber-500",
  Online: "bg-emerald-600",
  Unavailable: "bg-red-600",
};

function Home() {
  const [status, setStatus] = useState<keyof typeof colors>("Checking");

  useEffect(() => {
    async function checkHealth() {
      try {
        const response = await fetch("/health", {
          signal: AbortSignal.timeout(5000),
          cache: "no-store",
        });
        const healthy = response.ok && (await response.json()).status === "ok";
        setStatus(healthy ? "Online" : "Unavailable");
      } catch {
        setStatus("Unavailable");
      }
    }

    void checkHealth();
    const timer = setInterval(checkHealth, 15000);
    return () => clearInterval(timer);
  }, []);

  return (
    <main className="grid min-h-screen place-items-center bg-stone-50 p-6 text-slate-900">
      <section className="w-full max-w-sm rounded-xl border border-stone-200 bg-white p-8 shadow-sm">
        <h1 className="font-serif text-4xl tracking-tight">LawAI</h1>
        <div className="mt-6 flex items-center justify-between border-t border-stone-200 pt-5">
          <span className="text-slate-600">Backend status</span>
          <span role="status" className="flex items-center gap-2 font-medium">
            <span className={`size-2.5 rounded-full ${colors[status]}`} />
            {status}
          </span>
        </div>
        <Login />
      </section>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<Home />);
