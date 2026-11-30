import { useNavigate } from "react-router-dom";

/** Layout only for now. Real login with JWT is connected in Stage 2. */
export default function LoginPage() {
  const navigate = useNavigate();

  return (
    <div className="grid min-h-screen place-items-center bg-canvas">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          navigate("/");
        }}
        className="w-full max-w-sm space-y-4 rounded-xl border border-line bg-surface p-8"
      >
        <div className="text-center">
          <h1 className="text-2xl font-semibold">AgentFlow</h1>
          <p className="mt-1 text-sm text-muted">Sign in to continue</p>
        </div>
        <input
          type="email"
          placeholder="Email"
          className="w-full rounded-lg border border-line px-3 py-2 text-sm"
        />
        <input
          type="password"
          placeholder="Password"
          className="w-full rounded-lg border border-line px-3 py-2 text-sm"
        />
        <button className="w-full rounded-lg bg-brand py-2 text-sm font-medium text-white">
          Sign in
        </button>
      </form>
    </div>
  );
}
