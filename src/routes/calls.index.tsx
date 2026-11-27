import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { Headphones, Loader2, RefreshCw, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { AppShell } from "@/components/AppShell";
import { DirectionIcon, KindIcon } from "@/components/CallHistoryIcons";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { EmptyState, ErrorState, LoadingRows } from "@/components/DataStates";
import { OutcomeBadge } from "@/components/OutcomeBadge";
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
import { Checkbox } from "@/components/ui/checkbox";
import { useActiveCapabilities } from "@/lib/use-active-capabilities";
import {
  deleteCalls,
  fetchCalls,
  formatDuration,
  normalizePage,
  syncSessions,
  type Call,
} from "@/lib/api";

type Search = {
  page: number;
  from?: string | undefined;
  to?: string | undefined;
  outcome?: string | undefined;
};

export const Route = createFileRoute("/calls/")({
  validateSearch: (search: Record<string, unknown>): Search => ({
    page: normalizePage(search["page"]),
    from: typeof search["from"] === "string" && search["from"] ? search["from"] : undefined,
    to: typeof search["to"] === "string" && search["to"] ? search["to"] : undefined,
    outcome:
      typeof search["outcome"] === "string" && search["outcome"] ? search["outcome"] : undefined,
  }),
  head: () => ({
    meta: [
      { title: "Calls — AI Voice IVR Admin Dashboard" },
      {
        name: "description",
        content:
          "Review every AI voice call with duration, provider, outcome and full turn-by-turn transcripts.",
      },
      { property: "og:title", content: "Calls — AI Voice IVR Admin Dashboard" },
      {
        property: "og:description",
        content: "Search and filter IVR call history by date range and outcome.",
      },
    ],
  }),
  component: CallsPage,
});

function CallsPage() {
  const { page, from, to, outcome } = Route.useSearch();
  const navigate = useNavigate({ from: Route.fullPath });
  const queryClient = useQueryClient();
  const { capabilities } = useActiveCapabilities();
  const [checked, setChecked] = useState<Set<string>>(new Set());
  const callsQuery = useQuery({ queryKey: ["calls", page], queryFn: () => fetchCalls(page) });
  const sync = useMutation({
    mutationFn: syncSessions,
    onSuccess: (result) => {
      toast.success(`Synced ${result.synced} call(s)`);
      void queryClient.invalidateQueries({ queryKey: ["calls"] });
    },
    onError: (error: Error) => toast.error(error.message),
  });
  const remove = useMutation({
    mutationFn: deleteCalls,
    onSuccess: (result) => {
      toast.success(`Deleted ${result.deleted} call(s)`);
      setChecked(new Set());
      void queryClient.invalidateQueries({ queryKey: ["calls"] });
    },
    onError: (error: Error) => toast.error(error.message),
  });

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
    <AppShell
      title="Call history"
      description="Transcript, recording and status for every live, test, inbound and outbound call."
      actions={
        capabilities.has("session_sync") ? (
          <Button variant="outline" disabled={sync.isPending} onClick={() => sync.mutate()}>
            {sync.isPending ? <Loader2 className="mr-2 size-4 animate-spin" /> : <RefreshCw className="mr-2 size-4" />}
            Sync now
          </Button>
        ) : null
      }
    >
      <TooltipProvider delayDuration={80}>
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
                <SelectItem value="unanswered">Unanswered</SelectItem>
                <SelectItem value="disconnected">Disconnected</SelectItem>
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
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={!items.length}
            onClick={() => {
              if (checked.size === items.length) setChecked(new Set());
              else setChecked(new Set(items.map((call) => call.id)));
            }}
          >
            {checked.size === items.length && items.length ? "Clear selection" : "Select all"}
          </Button>
          <Button
            type="button"
            variant="destructive"
            size="sm"
            disabled={!checked.size || remove.isPending}
            onClick={() => {
              if (!window.confirm(`Delete ${checked.size} call(s) and all related audio/transcripts?`)) return;
              remove.mutate([...checked]);
            }}
          >
            <Trash2 className="mr-2 size-4" />
            Delete selected ({checked.size})
          </Button>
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
                  : "Place a Live AI or VoIP.ms call, then open this page. History imports automatically."
              }
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-10"></TableHead>
                  <TableHead>Date &amp; time</TableHead>
                  <TableHead>Dir</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>From</TableHead>
                  <TableHead>To</TableHead>
                  <TableHead>Duration</TableHead>
                  <TableHead>Provider</TableHead>
                  <TableHead>Outcome</TableHead>
                  <TableHead></TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((call) => (
                  <TableRow key={call.id} className="cursor-pointer">
                    <TableCell onClick={(event) => event.stopPropagation()}>
                      <Checkbox
                        className="size-5"
                        checked={checked.has(call.id)}
                        onClick={(event) => event.stopPropagation()}
                        onCheckedChange={(value) => {
                          setChecked((current) => {
                            const next = new Set(current);
                            if (value === true) next.add(call.id);
                            else next.delete(call.id);
                            return next;
                          });
                        }}
                        aria-label={`Select ${call.id}`}
                      />
                    </TableCell>
                    <TableCell>
                      <Link
                        to="/calls/$callId"
                        params={{ callId: call.id }}
                        className="font-medium text-primary hover:underline"
                      >
                        {new Date(call.started_at).toLocaleString()}
                      </Link>
                    </TableCell>
                    <TableCell>
                      <DirectionIcon direction={call.direction} />
                    </TableCell>
                    <TableCell>
                      <KindIcon call={call} />
                    </TableCell>
                    <TableCell className="font-mono text-xs">{call.from_number}</TableCell>
                    <TableCell className="font-mono text-xs">{call.to_number}</TableCell>
                    <TableCell>{formatDuration(call.duration)}</TableCell>
                    <TableCell className="capitalize">
                      {call.provider === "local_voice" ? "Internal AI" : call.provider}
                    </TableCell>
                    <TableCell>
                      <OutcomeBadge outcome={call.outcome} />
                    </TableCell>
                    <TableCell>
                      {call.recording_available ? (
                        <Tooltip>
                          <TooltipTrigger asChild>
                            <Link
                              to="/calls/$callId"
                              params={{ callId: call.id }}
                              className="inline-flex size-8 items-center justify-center rounded-full border hover:bg-accent"
                              aria-label="Open transcript and recording"
                            >
                              <Headphones className="size-4" />
                            </Link>
                          </TooltipTrigger>
                          <TooltipContent>Play recording and follow the transcript</TooltipContent>
                        </Tooltip>
                      ) : null}
                    </TableCell>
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
      </TooltipProvider>
    </AppShell>
  );
}
