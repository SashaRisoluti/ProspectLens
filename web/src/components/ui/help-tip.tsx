"use client";

import { CircleHelp } from "lucide-react";
import { useTranslations } from "next-intl";
import { Popover } from "radix-ui";
import type { ReactNode } from "react";

/** Icona "?" con spiegazione. Popover e non tooltip: funziona anche al tocco (tablet) e
 * da tastiera. I testi arrivano dal YAML tramite /api/config. */
export function HelpTip({
  term,
  description,
  howToRead,
  formula,
  source,
  children,
}: {
  term: string;
  description: ReactNode;
  howToRead?: string;
  formula?: string;
  source?: string;
  children?: ReactNode;
}) {
  const t = useTranslations("help");
  return (
    <Popover.Root>
      <Popover.Trigger
        aria-label={t("label", { term })}
        className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-muted hover:text-fg"
      >
        <CircleHelp aria-hidden className="h-4 w-4" />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          sideOffset={6}
          collisionPadding={16}
          className="z-50 w-80 max-w-[calc(100vw-32px)] rounded-lg border border-border bg-surface p-3 text-sm text-fg shadow-lg"
        >
          <p className="font-semibold">{term}</p>
          <p className="mt-1">{description}</p>
          {howToRead && (
            <p className="mt-2">
              <span className="font-medium">{t("how_to_read")}: </span>
              {howToRead}
            </p>
          )}
          {source && <p className="mt-2 text-xs text-muted">{source}</p>}
          {formula && (
            <details className="mt-2">
              <summary className="cursor-pointer text-xs font-medium text-muted">{t("formula")}</summary>
              <p className="mt-1 font-mono text-xs">{formula}</p>
            </details>
          )}
          {children}
          <Popover.Arrow className="fill-surface" />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
