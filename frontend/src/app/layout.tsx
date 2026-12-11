import type { Metadata } from "next";
import { Atkinson_Hyperlegible, Source_Serif_4 } from "next/font/google";
import Link from "next/link";
import "./globals.css";

const atkinson = Atkinson_Hyperlegible({
  weight: ["400", "700"],
  subsets: ["latin", "latin-ext"],
  variable: "--font-atkinson",
});

const serif = Source_Serif_4({
  subsets: ["latin", "latin-ext"],
  variable: "--font-serif",
});

export const metadata: Metadata = {
  title: "VeriClaim, l'examen des sinistres auto expliqué",
  description:
    "Démonstration : comment VeriClaim lit un dossier de sinistre auto et justifie chaque décision.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="fr" className={`${atkinson.variable} ${serif.variable}`}>
      <body className="flex min-h-screen flex-col">
        <a
          href="#contenu"
          className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:bg-white focus:p-2"
        >
          Aller au contenu
        </a>
        <header className="border-b border-rule bg-white">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-8 gap-y-2 px-5 py-4">
            <Link href="/" className="text-xl font-bold tracking-tight">
              VeriClaim
            </Link>
            <nav aria-label="Navigation principale" className="flex flex-wrap gap-x-6 gap-y-1">
              <Link href="/" className="underline-offset-4 hover:underline">
                Les dossiers
              </Link>
              <Link href="/deposer" className="underline-offset-4 hover:underline">
                Déposer un dossier
              </Link>
              <Link href="/fonctionnement" className="underline-offset-4 hover:underline">
                Comment ça marche
              </Link>
              <Link href="/confiance" className="underline-offset-4 hover:underline">
                Peut-on s&apos;y fier ?
              </Link>
            </nav>
          </div>
        </header>
        <main id="contenu" className="mx-auto w-full max-w-6xl flex-1 px-5 py-10">
          {children}
        </main>
        <footer className="border-t border-rule px-5 py-6 text-center text-sm text-ink-soft">
          Démonstration réalisée pour le HackShield Graduate Hackathon 2026. Tous les dossiers
          sont fictifs ; aucune donnée personnelle réelle.
        </footer>
      </body>
    </html>
  );
}
