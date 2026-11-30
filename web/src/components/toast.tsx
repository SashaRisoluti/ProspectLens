"use client";

import { X } from "lucide-react";
import { useTranslations } from "next-intl";
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

interface Toast {
  id: number;
  text: string;
  undo?: () => void;
}

const Ctx = createContext<(text: string, undo?: () => void) => void>(() => {});

/** Messaggi brevi in basso, letti dagli screen reader; con "Annulla" quando l'azione si
 * può disfare. Restano 6 secondi. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const t = useTranslations("shortlist");
  const tc = useTranslations("common");
  const [toasts, setToasts] = useState<Toast[]>([]);
  const close = (id: number) => setToasts((all) => all.filter((x) => x.id !== id));
  const show = useCallback((text: string, undo?: () => void) => {
    const id = Date.now() + Math.random();
    setToasts((all) => [...all.slice(-2), { id, text, undo }]);
    setTimeout(() => setToasts((all) => all.filter((x) => x.id !== id)), 6000);
  }, []);
  return (
    <Ctx.Provider value={show}>
      {children}
      <div aria-live="polite" className="fixed inset-x-4 bottom-4 z-50 flex flex-col items-center gap-2 sm:left-auto sm:items-end">
        {toasts.map((x) => (
          <div key={x.id} role="status" className="flex max-w-md items-center gap-3 rounded-lg border border-border bg-surface px-4 py-3 text-sm shadow-lg">
            <span>{x.text}</span>
            {x.undo && (
              <button
                type="button"
                className="font-semibold text-accent underline-offset-2 hover:underline"
                onClick={() => {
                  x.undo?.();
                  close(x.id);
                }}
              >
                {t("undo")}
              </button>
            )}
            <button type="button" aria-label={tc("close")} className="text-muted" onClick={() => close(x.id)}>
              <X aria-hidden className="h-4 w-4" />
            </button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}

export const useToast = () => useContext(Ctx);
