import type { Metadata } from "next";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";

import "./globals.css";

export const metadata: Metadata = {
  title: "ProspectLens",
  description: "Scouting data-driven dei giovani talenti delle serie minori.",
};

// Tema e densità prima del primo disegno, per evitare il lampo di tema sbagliato.
const prefsScript = `try{var t=localStorage.getItem("pl-theme"),d=localStorage.getItem("pl-density");if(t==="dark")document.documentElement.classList.add("dark");document.documentElement.dataset.density=d==="compact"?"compact":"comfortable"}catch(e){}`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="it" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: prefsScript }} />
      </head>
      <body className="min-h-screen font-sans antialiased">
        <NextIntlClientProvider>{children}</NextIntlClientProvider>
      </body>
    </html>
  );
}
