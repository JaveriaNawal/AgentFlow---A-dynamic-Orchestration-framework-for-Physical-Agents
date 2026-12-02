import { useState } from "react";
import { ArrowDown, Cloud, HardDrive, KeyRound } from "lucide-react";
import { Badge, Button, Card, Field, Input, PageHeader, Panel, StatCard, Table, type Column } from "../components/ui";
import { FALLBACK_CHAIN, MODELS, PROVIDERS, type Model } from "../data/sampleModels";

const LABELS: Record<string, string> = { openai: "OpenAI", gemini: "Google Gemini", ollama: "Ollama", vllm: "vLLM" };
const providerOf = (id: string) => PROVIDERS.find((p) => p.id === id);
const providerLabel = (id: string) => {
  const name = providerOf(id)?.name ?? id;
  return LABELS[name] ?? name;
};

const COLUMNS: Column<Model>[] = [
  {
    header: "Model",
    render: (m) => (
      <div>
        <p className="font-medium">{m.display_name}</p>
        <p className="font-mono text-xs text-muted">{m.model_name}</p>
      </div>
    ),
  },
  { header: "Provider", render: (m) => providerLabel(m.provider_id) },
  {
    header: "Type",
    render: (m) => {
      const kind = providerOf(m.provider_id)?.kind ?? "cloud";
      return <Badge tone={kind === "cloud" ? "blue" : "amber"}>{kind}</Badge>;
    },
  },
  { header: "Context", render: (m) => `${Math.round(m.context_window / 1000)}k tokens` },
  { header: "Latency", render: (m) => (m.avg_latency_ms ? `${m.avg_latency_ms} ms` : "No runs yet") },
  {
    header: "Status",
    render: (m) => <Badge tone={m.is_enabled ? "green" : "grey"}>{m.is_enabled ? "enabled" : "disabled"}</Badge>,
  },
];

export default function ModelsPage() {
  const [selected, setSelected] = useState<Model | null>(null);
  const [keys, setKeys] = useState<Record<string, string>>({});
  const [message, setMessage] = useState("");

  const cloud = MODELS.filter((m) => providerOf(m.provider_id)?.kind === "cloud").length;
  const enabled = MODELS.filter((m) => m.is_enabled).length;

  function saveKey(providerId: string) {
    // The real save goes to the backend on 8 Dec. Keys are never kept in the browser.
    setKeys((k) => ({ ...k, [providerId]: "" }));
    setMessage(`${providerLabel(providerId)} key will be saved through the API once it is ready.`);
  }

  return (
    <div>
      <PageHeader
        description="Cloud and local models that agents can use, with the provider keys and the fallback order."
        actions={<Button>Add model</Button>}
      />

      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <StatCard label="Models" value={MODELS.length} />
        <StatCard label="Enabled" value={enabled} />
        <StatCard label="Cloud and local" value={`${cloud} / ${MODELS.length - cloud}`} />
      </div>

      <div className="flex flex-col gap-6 lg:flex-row lg:items-start">
        <div className="min-w-0 flex-1 space-y-6">
          <Card title="Model registry">
            <Table columns={COLUMNS} rows={MODELS} rowKey={(m) => m.id} onRowClick={setSelected} selectedKey={selected?.id} />
          </Card>

          <Card title="Provider keys">
            <div className="space-y-4">
              {PROVIDERS.map((p) => {
                const ready = p.kind === "local" || p.has_api_key;
                return (
                  <div key={p.id} className="flex flex-wrap items-end gap-3 border-b border-line pb-4 last:border-0 last:pb-0">
                    <div className="flex min-w-48 flex-1 items-center gap-3">
                      {p.kind === "cloud" ? <Cloud size={18} className="text-muted" /> : <HardDrive size={18} className="text-muted" />}
                      <div>
                        <p className="text-sm font-medium">{LABELS[p.name] ?? p.name}</p>
                        <p className="font-mono text-xs text-muted">{p.base_url}</p>
                      </div>
                      <Badge tone={ready ? "green" : "grey"}>
                        {p.kind === "local" ? "local" : p.has_api_key ? "key saved" : "no key"}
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
                        <Button onClick={() => saveKey(p.id)} disabled={!keys[p.id]}>
                          <KeyRound size={16} /> Save
                        </Button>
                      </div>
                    )}
                  </div>
                );
              })}
              {message && <p className="text-sm text-muted">{message}</p>}
            </div>
          </Card>
        </div>

        <Panel title="Inspector" open={selected !== null} onClose={() => setSelected(null)}>
          {selected && (
            <>
              <div>
                <p className="font-medium">{selected.display_name}</p>
                <p className="text-sm text-muted">{providerLabel(selected.provider_id)}</p>
              </div>
              <Field label="Temperature" hint="Lower is more exact. Higher is more creative.">
                <Input type="number" step="0.1" min="0" max="2" defaultValue={selected.default_temperature} key={`t-${selected.id}`} />
              </Field>
              <Field label="Max output tokens">
                <Input type="number" min="1" defaultValue={selected.default_max_tokens} key={`m-${selected.id}`} />
              </Field>

              <div>
                <p className="mb-2 text-sm font-medium">Fallback chain</p>
                <ol className="space-y-1">
                  {FALLBACK_CHAIN.map((id, i) => {
                    const m = MODELS.find((x) => x.id === id);
                    if (!m) return null;
                    return (
                      <li key={id}>
                        <div
                          className={`rounded-lg border px-3 py-2 text-sm ${
                            id === selected.id ? "border-brand bg-brand-soft" : "border-line"
                          }`}
                        >
                          {i + 1}. {m.display_name} <span className="text-muted">({providerOf(m.provider_id)?.kind})</span>
                        </div>
                        {i < FALLBACK_CHAIN.length - 1 && <ArrowDown size={14} className="mx-auto my-1 text-muted" />}
                      </li>
                    );
                  })}
                </ol>
              </div>

              <Button variant="secondary" className="w-full">
                Test this model
              </Button>
            </>
          )}
        </Panel>
      </div>
    </div>
  );
}
