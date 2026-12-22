import type { Metadata, Viewport } from "next";
import "@fontsource/b612/latin-400.css";
import "@fontsource/b612/latin-700.css";
import "@fontsource/b612-mono/latin-700.css";
import "./globals.css";
import Shell from "@/components/Shell";

export const metadata: Metadata = { title: "Viajar mais em Família", description: "Passagens em dinheiro e milhas", robots: "noindex" };
export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#ffc800" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="pt-BR"><body><Shell>{children}</Shell></body></html>;
}
