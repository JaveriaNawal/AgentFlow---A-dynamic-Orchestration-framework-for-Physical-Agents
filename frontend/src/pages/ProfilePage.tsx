import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import { Badge, Button, Card, Field, Input, Modal, Select, Table, type Column } from "../components/ui";
import { apiGet, apiPost, currentUser, type User } from "../lib/api";

const ROLES = ["admin", "developer", "viewer"];

const USER_COLUMNS: Column<User>[] = [
  { header: "Name", render: (u) => <span className="font-medium">{u.full_name}</span> },
  { header: "Email", render: (u) => u.email },
  { header: "Role", render: (u) => <Badge tone={u.role === "admin" ? "green" : "grey"}>{u.role}</Badge> },
  { header: "Last sign in", render: (u) => (u.last_login_at ? new Date(u.last_login_at).toLocaleString() : "Never") },
];

/** The signed in user's account, password change and, for an admin, the user list. */
export default function ProfilePage() {
  const signedIn = currentUser();
  const [me, setMe] = useState<User | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!signedIn) return;
    apiGet<User>("/auth/me")
      .then(setMe)
      .catch((e) => setError((e as Error).message));
  }, [signedIn?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!signedIn) {
    return (
      <Card title="Profile" className="max-w-lg">
        <p className="text-sm text-muted">You are not signed in.</p>
        <Link to="/login" className="mt-3 inline-block text-sm font-medium text-brand hover:underline">
          Sign in
        </Link>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      {error && <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-danger">{error}</p>}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="My account">
          {!me ? (
            <p className="text-sm text-muted">Loading...</p>
          ) : (
            <dl className="space-y-3 text-sm">
              <div className="flex justify-between gap-3">
                <dt className="text-muted">Name</dt>
                <dd className="font-medium">{me.full_name}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-muted">Email</dt>
                <dd>{me.email}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-muted">Role</dt>
                <dd>
                  <Badge tone={me.role === "admin" ? "green" : "grey"}>{me.role}</Badge>
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-muted">Member since</dt>
                <dd>{new Date(me.created_at).toLocaleDateString()}</dd>
              </div>
            </dl>
          )}
        </Card>
        <ChangePasswordCard />
      </div>
      {me?.role === "admin" && <UsersCard />}
    </div>
  );
}

function ChangePasswordCard() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setMessage(null);
    if (next.length < 8) return setMessage({ ok: false, text: "The new password needs at least 8 characters." });
    if (next !== repeat) return setMessage({ ok: false, text: "The two new passwords are not the same." });
    setBusy(true);
    try {
      await apiPost<void>("/auth/change-password", { current_password: current, new_password: next });
      setCurrent("");
      setNext("");
      setRepeat("");
      setMessage({ ok: true, text: "Password changed." });
    } catch (err) {
      setMessage({ ok: false, text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Change password">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Current password">
          <Input type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required />
        </Field>
        <Field label="New password" hint="At least 8 characters.">
          <Input type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} required />
        </Field>
        <Field label="New password again">
          <Input type="password" autoComplete="new-password" value={repeat} onChange={(e) => setRepeat(e.target.value)} required />
        </Field>
        {message && <p className={`text-sm ${message.ok ? "text-success" : "text-danger"}`}>{message.text}</p>}
        <Button type="submit" disabled={busy}>
          {busy ? "Saving..." : "Change password"}
        </Button>
      </form>
    </Card>
  );
}

const EMPTY_USER = { full_name: "", email: "", password: "", role: "developer" };

function UsersCard() {
  const [users, setUsers] = useState<User[]>([]);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(EMPTY_USER);
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    apiGet<User[]>("/auth/users")
      .then(setUsers)
      .catch((e) => setError((e as Error).message));
  }, []);

  const set = (field: keyof typeof EMPTY_USER) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [field]: e.target.value }));

  function close() {
    setForm(EMPTY_USER);
    setFormError("");
    setOpen(false);
  }

  async function add() {
    setFormError("");
    if (form.full_name.trim().length < 2) return setFormError("Write the full name.");
    if (form.password.length < 8) return setFormError("The password needs at least 8 characters.");
    setSaving(true);
    try {
      const user = await apiPost<User>("/auth/users", { ...form, full_name: form.full_name.trim(), email: form.email.trim() });
      setUsers((list) => [...list, user]);
      close();
    } catch (e) {
      setFormError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card
      title="Users"
      action={
        <Button onClick={() => setOpen(true)}>
          <Plus size={16} /> Add user
        </Button>
      }
    >
      {error && <p className="mb-3 text-sm text-danger">{error}</p>}
      <Table columns={USER_COLUMNS} rows={users} rowKey={(u) => u.id} empty="No users yet." />

      <Modal
        title="Add user"
        open={open}
        onClose={close}
        footer={
          <>
            <Button variant="secondary" onClick={close}>
              Cancel
            </Button>
            <Button onClick={add} disabled={saving}>
              {saving ? "Adding..." : "Add user"}
            </Button>
          </>
        }
      >
        <Field label="Full name">
          <Input value={form.full_name} onChange={set("full_name")} />
        </Field>
        <Field label="Email">
          <Input type="email" value={form.email} onChange={set("email")} />
        </Field>
        <Field label="Password" hint="At least 8 characters. Share it with the person, who can change it later.">
          <Input type="password" autoComplete="new-password" value={form.password} onChange={set("password")} />
        </Field>
        <Field label="Role" hint="Admin can add users. Developer can build and run agents. Viewer can look only.">
          <Select value={form.role} onChange={set("role")}>
            {ROLES.map((r) => (
              <option key={r}>{r}</option>
            ))}
          </Select>
        </Field>
        {formError && <p className="text-sm text-danger">{formError}</p>}
      </Modal>
    </Card>
  );
}
