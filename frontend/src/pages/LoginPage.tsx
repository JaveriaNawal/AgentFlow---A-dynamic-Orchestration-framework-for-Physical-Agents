import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Network } from "lucide-react";
import { Button, Field, Input } from "../components/ui";
import { apiPost, saveLogin, type TokenOut } from "../lib/api";

/** Sign in with email and password. The backend returns a token that lasts 12 hours. */
export default function LoginPage() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const login = await apiPost<TokenOut>("/auth/login", { email, password });
      saveLogin(login);
      navigate("/");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-screen place-items-center bg-canvas p-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-xl border border-line bg-surface p-8">
        <div className="flex flex-col items-center text-center">
          <div className="mb-3 grid h-11 w-11 place-items-center rounded-lg bg-brand text-white">
            <Network size={22} />
          </div>
          <h1 className="text-2xl font-semibold">AgentFlow</h1>
          <p className="mt-1 text-sm text-muted">Sign in to continue</p>
        </div>
        <Field label="Email">
          <Input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Password">
          <Input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        {error && <p className="text-sm text-danger">{error}</p>}
        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? "Signing in..." : "Sign in"}
        </Button>
      </form>
    </div>
  );
}
