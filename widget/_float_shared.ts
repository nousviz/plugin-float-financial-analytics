/// <reference path="./nousviz_widget_types.d.ts" />
/**
 * _float_shared.ts — colours and panel chrome for the Home widget.
 *
 * The underscore keeps it out of build.sh's `[A-Z]*.tsx` glob, so it is
 * bundled into the widget rather than built as a component of its own.
 *
 * Colours come from the host's theme tokens (`hsl(var(--primary))`), never a
 * hardcoded hex, so the widget reads in both the light and the dark theme.
 * The same values as the Wise plugin's Home, on purpose: the two pages are
 * meant to look like one product.
 */

export const T = {
  card: "hsl(var(--card))",
  cardForeground: "hsl(var(--card-foreground))",
  foreground: "hsl(var(--foreground))",
  muted: "hsl(var(--muted-foreground))",
  border: "hsl(var(--border))",
  primary: "hsl(var(--primary))",
} as const;

export const POSITIVE = "hsl(152 55% 45%)";
export const NEGATIVE = "hsl(358 62% 56%)";
export const WARN = "hsl(38 80% 48%)";
export const SOFT = "hsl(var(--primary) / 0.14)";
export const FILL = "hsl(var(--muted-foreground) / 0.12)";

export const panelStyle: Record<string, string> = {
  background: T.card,
  color: T.cardForeground,
  border: `1px solid ${T.border}`,
  borderRadius: "0.5rem",
  padding: "1rem",
  colorScheme: "light dark",
};
