import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";

import { AppShell } from "@/components/AppShell";
import { EmptyState, ErrorState, LoadingRows } from "@/components/DataStates";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { fetchCalls, formatDuration, outcomeLabel, type Call } from "@/lib/api";

type Search = {
  page: number;
  from?: string | undefined;
  to?: string | undefined;
  outcome?: string | undefined;
};

export const Route = createFileRoute("/calls/")({
  validateSearch: (search: Record<string, unknown>): Search => ({
    page: Number(search["page"]) > 0 ? Number(search["page"]) : 1,
    from: typeof search["from"] === "string" && search["from"] ? search["from"] : undefined,
    to: typeof search["to"] === "string" && search["to"] ? search["to"] : undefined,
    outcome:
      typeof search["outcome"] === "string" && search["outcome"] ? search["outcome"] : undefined,
  }),
  head: () => ({
    meta: [
      { title: "Calls — Voice IVR Admin" },
      {
        name: "description",
        content:
          "Review every AI voice call with duration, provider, outcome and full turn-by-turn transcripts.",
      },
      { property: "og:title", content: "Calls — Voice IVR Admin" },
      {
        property: "og:description",
        content: "Search and filter IVR call history by date range and outcome.",
      },
    ],
  }),
  component: CallsPage,
});

export function outcomeBadge(outcome: string) {
  const cls =
    outcome === "completed"
      ? "bg-success text-success-foreground"
      : outcome === "dropped"
        ? "bg-destructive text-destructive-foreground"
        : "bg-warning text-warning-foreground";
  return <Badge className={cls}>{outcomeLabel(outcome)}</Badge>;
}

function CallsPage() {
  const { page, from, to, outcome } = Route.useSearch();
  const navigate = useNavigate({ from: Route.fullPath });
  const callsQuery = useQuery({ queryKey: ["calls", page], queryFn: () => fetchCalls(page) });

  const setSearch = (patch: Partial<Search>) =>
    navigate({ search: (prev) => ({ ...prev, ...patch }) });

  const items = (callsQuery.data?.items ?? []).filter((c: Call) => {
    const started = new Date(c.started_at);
    if (from && started < new Date(`${from}T00:00:00`)) return false;
    if (to && started > new Date(`${to}T23:59:59`)) return false;
    if (outcome && c.outcome !== outcome) return false;
    return true;
  });

  const totalPages = callsQuery.data?.total_pages ?? 1;

  return (
    <AppShell title="Calls" description="Every call handled by the AI voice agent.">
      <div className="space-y-4">
        <div className="flex flex-wrap items-end gap-3 rounded-lg border border-border bg-card p-4">
          <div className="space-y-1.5">
            <Label htmlFor="from">From date</Label>
            <Input
              id="from"
              type="date"
              value={from ?? ""}
              onChange={(e) => setSearch({ from: e.target.value || undefined, page: 1 })}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="to">To date</Label>
            <Input
              id="to"
              type="date"
              value={to ?? ""}
              onChange={(e) => setSearch({ to: e.target.value || undefined, page: 1 })}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="outcome">Outcome</Label>
            <Select
              value={outcome ?? "all"}
              onValueChange={(v) => setSearch({ outcome: v === "all" ? undefined : v, page: 1 })}
            >
              <SelectTrigger id="outcome" className="w-52">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All outcomes</SelectItem>
                <SelectItem value="completed">Completed</SelectItem>
                <SelectItem value="transferred">Transferred to human</SelectItem>
                <SelectItem value="dropped">Dropped</SelectItem>
              </SelectContent>
            </Select>
          </div>
          {(from || to || outcome) && (
            <Button
              variant="ghost"
              onClick={() => setSearch({ from: undefined, to: undefined, outcome: undefined })}
            >
              Clear filters
            </Button>
          )}
        </div>

        <div className="overflow-hidden rounded-lg border border-border bg-card">
          {callsQuery.isPending ? (
            <LoadingRows />
          ) : callsQuery.isError ? (
            <ErrorState
              message={(callsQuery.error as Error).message}
              onRetry={() => callsQuery.refetch()}
            />
          ) : items.length === 0 ? (
            <EmptyState
              title="No calls to show"
              description={
                (callsQuery.data?.items.length ?? 0) > 0
                  ? "No calls on this page match your filters."
                  : "Calls will appear here as soon as your phone number starts receiving them."
              }
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Date &amp; time</TableHead>
                  <TableHead>From</TableHead>
                  <TableHead>To</TableHead>
                  <TableHead>Duration</TableHead>
                  <TableHead>Provider</TableHead>
                  <TableHead>Outcome</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((call) => (
                  <TableRow key={call.id} className="cursor-pointer">
                    <TableCell>
                      <Link
                        to="/calls/$callId"
                        params={{ callId: call.id }}
                        className="font-medium text-primary hover:underline"
                      >
                        {new Date(call.started_at).toLocaleString()}
                      </Link>
                    </TableCell>
                    <TableCell className="font-mono text-xs">{call.from_number}</TableCell>
                    <TableCell className="font-mono text-xs">{call.to_number}</TableCell>
                    <TableCell>{formatDuration(call.duration)}</TableCell>
                    <TableCell className="capitalize">{call.provider}</TableCell>
                    <TableCell>{outcomeBadge(call.outcome)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </div>

        {!callsQuery.isPending && !callsQuery.isError && totalPages > 1 ? (
          <div className="flex items-center justify-between text-sm text-muted-foreground">
            <span>
              Page {page} of {totalPages}
            </span>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={page <= 1}
                onClick={() => setSearch({ page: page - 1 })}
              >
                Previous
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={page >= totalPages}
                onClick={() => setSearch({ page: page + 1 })}
              >
                Next
              </Button>
            </div>
          </div>
        ) : null}
      </div>
    </AppShell>
  );
}
