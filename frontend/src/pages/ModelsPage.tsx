import { useEffect, useState } from "react";
import { ArrowDown, Cloud, HardDrive, KeyRound, RefreshCw } from "lucide-react";
import { Badge, Button, Card, Field, Input, PageHeader, Panel, StatCard, Table, type Column } from "../components/ui";
import { apiGet, apiPatch, apiPost, type LLMModel, type ModelTestResult, type Provider } from "../lib/api";

const LABELS: Record<string, string> = { openai: "OpenAI", gemini: "Google Gemini", ollama: "Ollama", vllm: "vLLM" };
const label = (name: string) => LABELS[name] ?? name;

export default function ModelsPage() {
  const [providers, setProviders] = useState<Provider[]>([]);
  const [models, setModels] = useState<LLMModel[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<LLMModel | null>(null);
  const [keys, setKeys] = useState<Record<string, string>>({});
  const [keyMessage, setKeyMessage] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [p, m] = await Promise.all([
        apiGet<Provider[]>("/registry/providers"),
        apiGet<LLMModel[]>("/registry/models"),
      ]);
      setProviders(p);
      setModels(m);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  const kindOf = (m: LLMModel) => providers.find((p) => p.id === m.provider_id)?.kind ?? "cloud";
  const cloud = models.filter((m) => kindOf(m) === "cloud").length;
  const enabled = models.filter((m) => m.is_enabled).length;
  // Suggested fallback order: enabled cloud models first, then local ones.
  const chain = models
    .filter((m) => m.is_enabled)
    .sort((a, b) => Number(kindOf(a) === "local") - Number(kindOf(b) === "local"));

  async function saveKey(p: Provider) {
    setKeyMessage("");
    try {
      const updated = await apiPatch<Provider>(`/registry/providers/${p.id}`, { api_key: keys[p.id] });
      setProviders((list) => list.map((x) => (x.id === p.id ? updated : x)));
      setKeys((k) => ({ ...k, [p.id]: "" }));
      setKeyMessage(`${label(p.name)} key saved. It is stored encrypted on the backend.`);
    } catch (e) {
      setKeyMessage((e as Error).message);
    }
  }

  const columns: Column<LLMModel>[] = [
    {
      header: "Model",
      render: (m) => (
        <div>
          <p className="font-medium">{m.display_name}</p>
          <p className="font-mono text-xs text-muted">{m.model_name}</p>
        </div>
      ),
    },
    { header: "Provider", render: (m) => label(m.provider_name) },
    {
      header: "Type",
      render: (m) => <Badge tone={kindOf(m) === "cloud" ? "blue" : "amber"}>{kindOf(m)}</Badge>,
    },
    { header: "Context", render: (m) => `${Math.round(m.context_window / 1000)}k tokens` },
    { header: "Temperature", render: (m) => m.default_temperature },
    {
      header: "Status",
      render: (m) => <Badge tone={m.is_enabled ? "green" : "grey"}>{m.is_enabled ? "enabled" : "disabled"}</Badge>,
    },
  ];

  return (
    <div>
      <PageHeader
        description="Cloud and local models that agents can use, with the provider keys and the fallback order."
        actions={
          <Button variant="secondary" onClick={load}>
            <RefreshCw size={16} /> Refresh
          </Button>
        }
      />

      {error && <p className="mb-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-danger">{error}</p>}

      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <StatCard label="Models" value={models.length} />
        <StatCard label="Enabled" value={enabled} />
        <StatCard label="Cloud and local" value={`${cloud} / ${models.length - cloud}`} />
      </div>

      <div className="flex flex-col gap-6 lg:flex-row lg:items-start">
        <div className="min-w-0 flex-1 space-y-6">
          <Card title="Model registry">
            {loading ? (
              <p className="py-8 text-center text-sm text-muted">Loading models...</p>
            ) : (
              <Table
                columns={columns}
                rows={models}
                rowKey={(m) => m.id}
                onRowClick={setSelected}
                selectedKey={selected?.id}
                empty="No models yet. Run python -m scripts.seed_registry in the backend folder."
              />
            )}
          </Card>

          <Card title="Provider keys">
            <div className="space-y-4">
              {providers.map((p) => (
                <div key={p.id} className="flex flex-wrap items-end gap-3 border-b border-line pb-4 last:border-0 last:pb-0">
                  <div className="flex min-w-48 flex-1 items-center gap-3">
                    {p.kind === "cloud" ? <Cloud size={18} className="text-muted" /> : <HardDrive size={18} className="text-muted" />}
                    <div>
                      <p className="text-sm font-medium">{label(p.name)}</p>
                      <p className="font-mono text-xs text-muted">{p.base_url}</p>
                    </div>
                    <Badge tone={p.kind === "local" || p.has_api_key ? "green" : "grey"}>
                      {p.kind === "local" ? "local" : p.has_api_key ? `key ${p.api_key_masked ?? "saved"}` : "no key saved"}
                    </Badge>
                  </div>
                  {p.kind === "cloud" && (
                    <div className="flex flex-1 gap-2">
                      <Input
                        type="password"
                        placeholder={p.has_api_key ? "Paste a new key to replace it" : "Paste API key"}
                        value={keys[p.id] ?? ""}
                        onChange={(e) => setKeys((k) => ({ ...k, [p.id]: e.target.value }))}
                      />
                      <Button onClick={() => saveKey(p)} disabled={!keys[p.id]}>
                        <KeyRound size={16} /> Save
                      </Button>
                    </div>
                  )}
                </div>
              ))}
              {!loading && providers.length === 0 && <p className="text-sm text-muted">No providers yet.</p>}
              {keyMessage && <p className="text-sm text-muted">{keyMessage}</p>}
              <p className="text-xs text-muted">
                Cloud models without a saved key use the key in backend/.env.
              </p>
            </div>
          </Card>
        </div>

        {selected && (
          <ModelInspector
            key={selected.id}
            model={selected}
            chain={chain}
            kindOf={kindOf}
            onClose={() => setSelected(null)}
            onSaved={(m) => {
              setModels((list) => list.map((x) => (x.id === m.id ? m : x)));
              setSelected(m);
            }}
          />
        )}
      </div>
    </div>
  );
}

type InspectorProps = {
  model: LLMModel;
  chain: LLMModel[];
  kindOf: (m: LLMModel) => string;
  onClose: () => void;
  onSaved: (m: LLMModel) => void;
};

function ModelInspector({ model, chain, kindOf, onClose, onSaved }: InspectorProps) {
  const [temperature, setTemperature] = useState(String(model.default_temperature));
  const [maxTokens, setMaxTokens] = useState(String(model.default_max_tokens));
  const [message, setMessage] = useState("");
  const [testing, setTesting] = useState(false);
  const [result, setResult] = useState<ModelTestResult | null>(null);

  async function save() {
    setMessage("");
    try {
      const updated = await apiPatch<LLMModel>(`/registry/models/${model.id}`, {
        default_temperature: Number(temperature),
        default_max_tokens: Number(maxTokens),
      });
      onSaved(updated);
      setMessage("Saved.");
    } catch (e) {
      setMessage((e as Error).message);
    }
  }

  async function test() {
    setTesting(true);
    setResult(null);
    setMessage("");
    try {
      setResult(await apiPost<ModelTestResult>(`/registry/models/${model.id}/test`, {}));
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setTesting(false);
    }
  }

  return (
    <Panel title="Inspector" open onClose={onClose}>
      <div>
        <p className="font-medium">{model.display_name}</p>
        <p className="text-sm text-muted">{label(model.provider_name)}</p>
      </div>
      <Field label="Temperature" hint="0 to 2. Lower is more exact. Higher is more creative.">
        <Input type="number" step="0.1" min="0" max="2" value={temperature} onChange={(e) => setTemperature(e.target.value)} />
      </Field>
      <Field label="Max output tokens">
        <Input type="number" min="1" value={maxTokens} onChange={(e) => setMaxTokens(e.target.value)} />
      </Field>
      <Button onClick={save} className="w-full">
        Save settings
      </Button>

      <div>
        <p className="mb-2 text-sm font-medium">Fallback order</p>
        <ol className="space-y-1">
          {chain.map((m, i) => (
            <li key={m.id}>
              <div
                className={`rounded-lg border px-3 py-2 text-sm ${m.id === model.id ? "border-brand bg-brand-soft" : "border-line"}`}
              >
                {i + 1}. {m.display_name} <span className="text-muted">({kindOf(m)})</span>
              </div>
              {i < chain.length - 1 && <ArrowDown size={14} className="mx-auto my-1 text-muted" />}
            </li>
          ))}
        </ol>
      </div>

      <Button variant="secondary" className="w-full" onClick={test} disabled={testing}>
        {testing ? "Testing..." : "Test this model"}
      </Button>
      {result && (
        <div className="space-y-1 text-sm">
          <p className="rounded-lg bg-canvas p-3">{result.text}</p>
          <p className="text-muted">
            {result.latency_ms} ms · {result.prompt_tokens + result.completion_tokens} tokens
          </p>
        </div>
      )}
      {message && <p className="text-sm text-muted">{message}</p>}
    </Panel>
  );
}
