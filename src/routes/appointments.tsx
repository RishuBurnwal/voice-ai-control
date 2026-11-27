import { useMutation, useQuery } from "@tanstack/react-query";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { Download, Loader2 } from "lucide-react";
import { toast } from "sonner";

import { AppShell } from "@/components/AppShell";
import { EmptyState, ErrorState, LoadingRows } from "@/components/DataStates";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { normalizePage, downloadAppointmentsExport, fetchAppointments } from "@/lib/api";

type Search = { page: number; from?: string | undefined; to?: string | undefined };

export const Route = createFileRoute("/appointments")({
  validateSearch: (search: Record<string, unknown>): Search => ({
    page: normalizePage(search["page"]),
    from: typeof search["from"] === "string" && search["from"] ? search["from"] : undefined,
    to: typeof search["to"] === "string" && search["to"] ? search["to"] : undefined,
  }),
  head: () => ({
    meta: [
      { title: "Appointments — AI Voice IVR Admin Dashboard" },
      {
        name: "description",
        content:
          "Appointments the AI voice agent extracted from calls, with Excel export and links to transcripts.",
      },
      { property: "og:title", content: "Appointments — AI Voice IVR Admin Dashboard" },
      {
        property: "og:description",
        content: "Browse booked appointments and export them to Excel.",
      },
    ],
  }),
  component: AppointmentsPage,
});

function AppointmentsPage() {
  const { page, from, to } = Route.useSearch();
  const navigate = useNavigate({ from: Route.fullPath });
  const query = useQuery({
    queryKey: ["appointments", page],
    queryFn: () => fetchAppointments(page),
  });

  const setSearch = (patch: Partial<Search>) =>
    navigate({ search: (prev) => ({ ...prev, ...patch }) });

  const exportMutation = useMutation({
    mutationFn: downloadAppointmentsExport,
    onSuccess: () => toast.success("Excel file downloaded."),
    onError: (e: Error) => toast.error(e.message),
  });

  const items = (query.data?.items ?? []).filter((a) => {
    const at = new Date(a.requested_at);
    if (from && at < new Date(`${from}T00:00:00`)) return false;
    if (to && at > new Date(`${to}T23:59:59`)) return false;
    return true;
  });
  const totalPages = query.data?.total_pages ?? 1;

  return (
    <AppShell
      title="Appointments"
      description="Bookings the AI agent captured during calls."
      actions={
        <Button onClick={() => exportMutation.mutate()} disabled={exportMutation.isPending}>
          {exportMutation.isPending ? (
            <Loader2 className="size-4 animate-spin" aria-hidden />
          ) : (
            <Download className="size-4" aria-hidden />
          )}
          Export to Excel
        </Button>
      }
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-end gap-3 rounded-lg border border-border bg-card p-4">
          <div className="space-y-1.5">
            <Label htmlFor="from">Requested from</Label>
            <Input
              id="from"
              type="date"
              value={from ?? ""}
              onChange={(e) => setSearch({ from: e.target.value || undefined, page: 1 })}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="to">Requested to</Label>
            <Input
              id="to"
              type="date"
              value={to ?? ""}
              onChange={(e) => setSearch({ to: e.target.value || undefined, page: 1 })}
            />
          </div>
          {(from || to) && (
            <Button variant="ghost" onClick={() => setSearch({ from: undefined, to: undefined })}>
              Clear filters
            </Button>
          )}
        </div>

        <div className="overflow-hidden rounded-lg border border-border bg-card">
          {query.isPending ? (
            <LoadingRows cols={5} />
          ) : query.isError ? (
            <ErrorState message={(query.error as Error).message} onRetry={() => query.refetch()} />
          ) : items.length === 0 ? (
            <EmptyState
              title="No appointments yet"
              description={
                (query.data?.items.length ?? 0) > 0
                  ? "No appointments on this page match your date filter."
                  : "Appointments show up here once the AI agent books one during a call."
              }
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Caller</TableHead>
                  <TableHead>Phone</TableHead>
                  <TableHead>Requested for</TableHead>
                  <TableHead>Purpose</TableHead>
                  <TableHead>Call</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((a) => (
                  <TableRow key={a.id}>
                    <TableCell className="font-medium">{a.caller_name}</TableCell>
                    <TableCell className="font-mono text-xs">{a.phone}</TableCell>
                    <TableCell>{new Date(a.requested_at).toLocaleString()}</TableCell>
                    <TableCell>{a.purpose}</TableCell>
                    <TableCell>
                      <Link
                        to="/calls/$callId"
                        params={{ callId: a.call_id }}
                        className="text-primary hover:underline"
                      >
                        View transcript
                      </Link>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </div>

        {!query.isPending && !query.isError && totalPages > 1 ? (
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
