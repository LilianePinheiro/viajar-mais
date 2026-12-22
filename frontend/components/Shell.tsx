"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";
import { api } from "@/lib/api";

const NAV = [
  ["/", "Painel"], ["/busca", "Busca"], ["/calendario", "Calendário"], ["/oportunidades", "Oportunidades"],
  ["/milhas", "Milhas"], ["/alertas", "Alertas"], ["/historico", "Histórico"], ["/fontes", "Fontes"], ["/ajustes", "Ajustes"],
];
const Pax = createContext<{ pax: number; setPax: (n: number) => void }>({ pax: 1, setPax: () => {} });
export const usePax = () => useContext(Pax);

export default function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [pax, set] = useState(1);
  useEffect(() => {
    try { const n = Number(localStorage.getItem("pax")); if (n >= 1 && n <= 9) set(n); } catch { /* sem armazenamento */ }
  }, []);
  const setPax = (n: number) => { set(n); try { localStorage.setItem("pax", String(n)); } catch { /* idem */ } };
  if (path === "/login") return <main className="login">{children}</main>;
  return (
    <Pax.Provider value={{ pax, setPax }}>
      <header className="top">
        <div className="wrap toprow">
          <Link href="/" className="brand">Viajar mais em Família</Link>
          <label className="pax">Viajantes
            <select id="pax" value={pax} onChange={(e) => setPax(Number(e.target.value))}>
              {[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => <option key={n}>{n}</option>)}
            </select>
          </label>
          <button className="quiet" onClick={() => api("/logout", "POST").finally(() => { window.location.href = "/login"; })}>Sair</button>
        </div>
        <nav className="wrap" aria-label="Seções">
          {NAV.map(([h, t]) => <Link key={h} href={h} aria-current={path === h ? "page" : undefined}>{t}</Link>)}
        </nav>
      </header>
      <main className="wrap">{children}</main>
    </Pax.Provider>
  );
}
