/** Badge variant for app values: IPO status, AI/rule verdicts, checklist rows, GMP. */

import type { VariantProps } from "class-variance-authority";

import type { badgeVariants } from "@/components/ui/badge";

export type BadgeVariant = NonNullable<VariantProps<typeof badgeVariants>["variant"]>;

export function statusTone(status: string | null | undefined): BadgeVariant {
  switch (status?.toLowerCase()) {
    case "open":
      return "success";
    case "upcoming":
      return "warning";
    case "listed":
      return "info";
    default:
      return "secondary";
  }
}

export function verdictTone(verdict: string | null | undefined): BadgeVariant {
  switch (verdict) {
    case "Strong":
      return "success";
    case "Watch":
      return "warning";
    case "Avoid":
      return "destructive";
    default:
      return "secondary";
  }
}

export function checklistTone(status: string): BadgeVariant {
  switch (status) {
    case "pass":
      return "success";
    case "warn":
      return "warning";
    case "fail":
      return "destructive";
    default:
      return "secondary";
  }
}

export function gmpTone(percent: number | null | undefined): BadgeVariant {
  if (percent == null) return "secondary";
  if (percent >= 20) return "success";
  if (percent > 0) return "warning";
  return "destructive";
}
