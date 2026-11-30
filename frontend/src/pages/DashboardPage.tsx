import { useEffect, useState } from "react";
import { apiGet, apiPost, type Health, type ModelTestResult } from "../lib/api";

const PROVIDERS = ["ollama", "vllm", "openai", "gemini"];

function StatusPill({ value }: { value: string | undefined }) {
  const ok = value === "ok";
  return (
    <span
      className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
        ok ? "bg-green-50 text-success" : "bg-red-50 text-danger"
      }`}
    >
      {value ?? "checking"}
    </span>
  );
}

export default function DashboardPage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState("");
  const [provider, setProvider] = useState("ollama");
  const [result, setResult] = useState<ModelTestResult | null>(null);
  const [testError, setTestError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    apiGet<Health>("/health")
      .then(setHealth)
      .catch(() => setHealthError("Backend is not running on the API URL."));
  }, []);

  async function runTest() {
    setLoading(true);
    setResult(null);
    setTestError("");
    try {
      setResult(await apiPost<ModelTestResult>("/models/test", { provider }));
    } catch (e) {
      setTestError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <section className="rounded-xl border border-line bg-surface p-5">
        <h2 className="mb-4 font-semibold">System status</h2>
        {healthError ? (
          <p className="text-sm text-danger">{healthError}</p>
        ) : (
          <ul className="space-y-3 text-sm">
            <li className="flex justify-between">API <StatusPill value={health?.api} /></li>
            <li className="flex justify-between">PostgreSQL <StatusPill value={health?.database} /></li>
            <li className="flex justify-between">Redis <StatusPill value={health?.redis} /></li>
          </ul>
        )}
      </section>

      <section className="rounded-xl border border-line bg-surface p-5">
        <h2 className="mb-4 font-semibold">Model test</h2>
        <div className="flex gap-3">
          <select
            value={provider}
            onChange={(e) => setProvider(e.target.value)}
            className="flex-1 rounded-lg border border-line bg-surface px-3 py-2 text-sm"
          >
            {PROVIDERS.map((p) => (
              <option key={p}>{p}</option>
            ))}
          </select>
          <button
            onClick={runTest}
            disabled={loading}
            className="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
          >
            {loading ? "Testing..." : "Send test"}
          </button>
        </div>
        {testError && <p className="mt-4 text-sm text-danger">{testError}</p>}
        {result && (
          <div className="mt-4 space-y-2 text-sm">
            <p className="rounded-lg bg-canvas p-3">{result.text}</p>
            <p className="text-muted">
              {result.model} · {result.latency_ms} ms ·{" "}
              {result.prompt_tokens + result.completion_tokens} tokens
            </p>
          </div>
        )}
      </section>
    </div>
  );
}
