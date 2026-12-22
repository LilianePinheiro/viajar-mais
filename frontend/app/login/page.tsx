"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Fail, Field } from "@/components/ui";

export default function Login() {
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api<{ logged: boolean }>("/session").then((s) => { if (s.logged) window.location.href = "/"; }, () => {}); }, []);
  return (
    <form onSubmit={async (e) => {
      e.preventDefault(); setBusy(true); setErr(null);
      try { await api("/login", "POST", { password: new FormData(e.currentTarget).get("password") }); window.location.href = "/"; }
      catch (x) { setErr((x as Error).message); setBusy(false); }
    }}>
      <h1>Viajar mais em Família</h1>
      <Field label="Senha do painel"><input id="password" name="password" type="password" autoComplete="current-password" required autoFocus /></Field>
      <button className="primary" disabled={busy}>{busy ? "Entrando…" : "Entrar"}</button>
      {err && <Fail>{err}</Fail>}
    </form>
  );
}
