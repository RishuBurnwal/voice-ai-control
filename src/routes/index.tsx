import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowRight, CalendarCheck, PhoneCall, PhoneForwarded, Timer } from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { EmptyState, ErrorState, LoadingRows } from "@/components/DataStates";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchActiveProvider,
  fetchAppointments,
  fetchCalls,
  formatDuration,
  type Call,
} from "@/lib/api";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "Overview — AI Voice IVR Admin Dashboard" },
      {
        name: "description",
        content:
          "Monitor AI voice calls, transfers to humans and booked appointments from one operations dashboard.",
      },
      { property: "og:title", content: "Overview — AI Voice IVR Admin Dashboard" },
      {
        property: "og:description",
        content: "Today's call volume, appointments booked, transfers and average call duration.",
      },
    ],
  }),
  component: Overview,
});

// Summary metrics are derived from page 1 of the calls/appointments feeds; the
// contract exposes no dedicated stats endpoint, so numbers reflect the most
// recent page of records.
function Overview() {
  const activeQuery = useQuery({ queryKey: ["active-provider"], queryFn: fetchActiveProvider });
  const callsQuery = useQuery({ queryKey: ["calls", 1], queryFn: () => fetchCalls(1) });
  const apptQuery = useQuery({
    queryKey: ["appointments", 1],
    queryFn: () => fetchAppointments(1),
  });

  const calls: Call[] = callsQuery.data?.items ?? [];
  const now = Date.now();
  const dayAgo = now - 24 * 3600 * 1000;
  const weekAgo = now - 7 * 24 * 3600 * 1000;
  const today = calls.filter((c) => new Date(c.started_at).getTime() >= dayAgo).length;
  const week = calls.filter((c) => new Date(c.started_at).getTime() >= weekAgo).length;
  const transferred = calls.filter((c) => String(c.outcome).startsWith("transferred")).length;
  const avg = calls.length
    ? formatDuration(calls.reduce((s, c) => s + c.duration, 0) / calls.length)
    : "—";

  const notConfigured = !activeQuery.isPending && !activeQuery.data?.provider;

  return (
    <AppShell title="Overview" description="How your AI voice line is performing.">
      <div className="space-y-6">
        {notConfigured ? (
          <EmptyState
            title="No telephony provider connected yet"
            description="Connect your VoIP.ms number so this dashboard can report on its calls. Nothing is dialled from here."
            action={
              <Button asChild>
                <Link to="/setup">Set up a provider</Link>
              </Button>
            }
          />
        ) : null}

        {callsQuery.isError ? (
          <ErrorState
            message={(callsQuery.error as Error).message}
            onRetry={() => callsQuery.refetch()}
          />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Stat
              label="Recent calls (24 hours)"
              value={String(today)}
              hint={`${week} in 7 days, from the latest page`}
              icon={PhoneCall}
              loading={callsQuery.isPending}
            />
            <Stat
              label="Appointments booked"
              value={apptQuery.isError ? "—" : String(apptQuery.data?.total ?? 0)}
              hint={apptQuery.isError ? "Couldn't load appointments" : "All time"}
              icon={CalendarCheck}
              loading={apptQuery.isPending}
            />
            <Stat
              label="Transferred to a human"
              value={String(transferred)}
              hint="Recent calls"
              icon={PhoneForwarded}
              loading={callsQuery.isPending}
            />
            <Stat
              label="Average call duration"
              value={avg}
              hint="Recent calls"
              icon={Timer}
              loading={callsQuery.isPending}
            />
          </div>
        )}

        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <CardTitle className="text-base">Latest calls</CardTitle>
              <Button asChild variant="ghost" size="sm">
                <Link to="/calls" search={{ page: 1 }}>
                  View all <ArrowRight className="size-4" aria-hidden />
                </Link>
              </Button>
            </CardHeader>
            <CardContent>
              {callsQuery.isPending ? (
                <LoadingRows rows={4} cols={2} />
              ) : callsQuery.isError ? (
                <p className="text-sm text-muted-foreground">Calls are unavailable right now.</p>
              ) : calls.length === 0 ? (
                <p className="text-sm text-muted-foreground">No calls recorded yet.</p>
              ) : (
                <ul className="divide-y divide-border text-sm">
                  {calls.slice(0, 5).map((c) => (
                    <li key={c.id} className="flex items-center justify-between py-2">
                      <Link
                        to="/calls/$callId"
                        params={{ callId: c.id }}
                        className="font-mono text-xs text-primary hover:underline"
                      >
                        {c.from_number}
                      </Link>
                      <span className="text-muted-foreground">
                        {new Date(c.started_at).toLocaleString()}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <CardTitle className="text-base">Upcoming appointments</CardTitle>
              <Button asChild variant="ghost" size="sm">
                <Link to="/appointments" search={{ page: 1 }}>
                  View all <ArrowRight className="size-4" aria-hidden />
                </Link>
              </Button>
            </CardHeader>
            <CardContent>
              {apptQuery.isPending ? (
                <LoadingRows rows={4} cols={2} />
              ) : apptQuery.isError ? (
                <p className="text-sm text-muted-foreground">
                  Appointments are unavailable right now.
                </p>
              ) : (apptQuery.data?.items.length ?? 0) === 0 ? (
                <p className="text-sm text-muted-foreground">Nothing booked yet.</p>
              ) : (
                <ul className="divide-y divide-border text-sm">
                  {apptQuery.data!.items.slice(0, 5).map((a) => (
                    <li key={a.id} className="flex items-center justify-between py-2">
                      <span className="font-medium">{a.caller_name}</span>
                      <span className="text-muted-foreground">
                        {new Date(a.requested_at).toLocaleString()}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}

function Stat({
  label,
  value,
  hint,
  icon: Icon,
  loading,
}: {
  label: string;
  value: string;
  hint: string;
  icon: React.ElementType;
  loading: boolean;
}) {
  return (
    <Card>
      <CardContent className="space-y-1 pt-6">
        <div className="flex items-center gap-2 text-xs uppercase tracking-wide text-muted-foreground">
          <Icon className="size-4" aria-hidden />
          {label}
        </div>
        {loading ? (
          <Skeleton className="h-8 w-20" />
        ) : (
          <p className="text-3xl font-semibold tracking-tight text-foreground">{value}</p>
        )}
        <p className="text-xs text-muted-foreground">{hint}</p>
      </CardContent>
    </Card>
  );
}
