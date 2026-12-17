import { ShieldCheck } from "lucide-react";
import { useState, type ChangeEvent, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { ErrorBox } from "../components/Feedback";
import { Button } from "../components/ui/button";
import { Card } from "../components/ui/card";
import { Input, Label } from "../components/ui/input";
import { useAuth } from "../context/AuthContext";
import { errorMessage } from "../services/api";

export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const { user, login, register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ full_name: "", email: "", password: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;

  const set = (key: keyof typeof form) => (e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, [key]: e.target.value });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "login") await login(form.email, form.password);
      else await register(form);
      navigate("/");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-900 p-4">
      <Card className="w-full max-w-md p-8">
        <div className="mb-6 flex items-center gap-2">
          <div className="rounded-lg bg-brand-600 p-1.5 text-white">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <span className="text-xl font-semibold">FraudShield</span>
        </div>
        <h1 className="text-xl font-semibold">{mode === "login" ? "Analyst sign in" : "Create an account"}</h1>
        <p className="mb-6 mt-1 text-sm text-slate-500">
          {mode === "login" ? "Real-time transaction risk monitoring." : "The first account becomes admin; others start read-only."}
        </p>
        <form onSubmit={submit} className="space-y-4">
          {mode === "register" && (
            <div>
              <Label htmlFor="name">Full name</Label>
              <Input id="name" required value={form.full_name} onChange={set("full_name")} />
            </div>
          )}
          <div>
            <Label htmlFor="email">Email</Label>
            <Input id="email" type="email" required value={form.email} onChange={set("email")} />
          </div>
          <div>
            <Label htmlFor="password">Password</Label>
            <Input id="password" type="password" minLength={8} required value={form.password} onChange={set("password")} />
          </div>
          <ErrorBox message={error} />
          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}
          </Button>
        </form>
        <p className="mt-6 text-center text-sm text-slate-500">
          {mode === "login" ? (
            <>
              No account? <Link className="font-medium text-brand-600" to="/register">Register</Link>
            </>
          ) : (
            <>
              Have an account? <Link className="font-medium text-brand-600" to="/login">Sign in</Link>
            </>
          )}
        </p>
      </Card>
    </div>
  );
}
