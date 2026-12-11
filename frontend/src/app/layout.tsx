import type { Metadata } from "next";
import "./globals.css";
import Link from "next/link";

export const metadata: Metadata = {
  title: "VeriClaim -- Portail de revue",
  description: "Portail de revue humaine et tableau de bord d'evaluation (VeriClaim)",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="fr" className="h-full">
      <body className="min-h-full flex flex-col bg-slate-50 text-slate-900">
        <header className="border-b border-slate-200 bg-white">
          <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
            <Link href="/" className="flex items-baseline gap-2">
              <span className="text-lg font-bold tracking-tight text-slate-900">
                VeriClaim
              </span>
              <span className="text-sm text-slate-500">portail de revue</span>
            </Link>
            <nav className="flex gap-6 text-sm font-medium text-slate-600">
              <Link href="/" className="hover:text-slate-900">
                Tableau de bord
              </Link>
              <Link href="/claims" className="hover:text-slate-900">
                Dossiers
              </Link>
            </nav>
          </div>
        </header>
        <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-8">{children}</main>
        <footer className="border-t border-slate-200 bg-white py-4 text-center text-xs text-slate-400">
          Prototype de recherche -- donnees synthetiques uniquement. Dev set only : voir{" "}
          <code>docs/limits.md</code>.
        </footer>
      </body>
    </html>
  );
}
