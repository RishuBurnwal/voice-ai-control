import { Badge } from "@/components/ui/badge";
import { outcomeLabel } from "@/lib/api";
export function OutcomeBadge({ outcome }: { outcome: string }) {
  const cls =
    outcome === "completed"
      ? "bg-success text-success-foreground"
      : outcome === "dropped"
        ? "bg-destructive text-destructive-foreground"
        : "bg-warning text-warning-foreground";
  return <Badge className={cls}>{outcomeLabel(outcome)}</Badge>;
}
