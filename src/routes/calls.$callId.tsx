import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowLeft } from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { EmptyState, ErrorState, LoadingRows } from "@/components/DataStates";
import { DirectionIcon, KindIcon } from "@/components/CallHistoryIcons";
import { OutcomeBadge } from "@/components/OutcomeBadge";
import { SyncedCallPlayback } from "@/components/SyncedCallPlayback";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { TooltipProvider } from "@/components/ui/tooltip";
import { fetchCall, formatDuration } from "@/lib/api";

export const Route = createFileRoute("/calls/$callId")({
  head: () => ({
    meta: [
      { title: "Call transcript — AI Voice IVR Admin Dashboard" },
      {
        name: "description",
        content: "Turn-by-turn transcript of a single AI voice call with speaker labels.",
      },
      { property: "og:title", content: "Call transcript — AI Voice IVR Admin Dashboard" },
      {
        property: "og:description",
        content: "Read the full conversation between caller, AI agent and human agent.",
      },
    ],
  }),
  component: CallDetailPage,
});

function CallDetailPage() {
  const { callId } = Route.useParams();
  const callQuery = useQuery({ queryKey: ["call", callId], queryFn: () => fetchCall(callId) });
  const call = callQuery.data;

  return (
    <AppShell
      title="Call detail"
      description={`Call ${callId}`}
      actions={
        <Button asChild variant="outline" size="sm">
          <Link to="/calls" search={{ page: 1 }}>
            <ArrowLeft className="size-4" aria-hidden /> Back to calls
          </Link>
        </Button>
      }
    >
      {callQuery.isPending ? (
        <LoadingRows rows={8} cols={2} />
      ) : callQuery.isError ? (
        <ErrorState
          message={(callQuery.error as Error).message}
          onRetry={() => callQuery.refetch()}
        />
      ) : !call ? (
        <EmptyState title="Call not found" />
      ) : (
        <TooltipProvider delayDuration={80}>
        <div className="space-y-6">
          <Card>
            <CardContent className="grid gap-4 pt-6 sm:grid-cols-2 lg:grid-cols-5">
              <Meta label="Started">{new Date(call.started_at).toLocaleString()}</Meta>
              <Meta label="Direction">
                <DirectionIcon direction={call.direction} />
              </Meta>
              <Meta label="Status">
                <KindIcon call={call} />
              </Meta>
              <Meta label="From">
                <span className="font-mono text-xs">{call.from_number}</span>
              </Meta>
              <Meta label="To">
                <span className="font-mono text-xs">{call.to_number}</span>
              </Meta>
              <Meta label="Duration">{formatDuration(call.duration)}</Meta>
              <Meta label="Provider">
                <span className="capitalize">{call.provider}</span>
              </Meta>
              <Meta label="Outcome">
                <OutcomeBadge outcome={call.outcome} />
              </Meta>
            </CardContent>
          </Card>

          <section className="space-y-3">
            <h2 className="text-sm font-semibold tracking-tight text-foreground">Recording &amp; transcript</h2>
            {call.transcript.length === 0 && !call.recording_available && !call.session_date ? (
              <EmptyState
                title="No transcript available"
                description="This call has no recorded turns — it may have been dropped before the agent spoke."
              />
            ) : (
              <SyncedCallPlayback
                sessionDate={call.session_date}
                sessionCallId={call.session_call_id}
                duration={call.duration}
                startedAt={call.started_at}
                transcript={call.transcript}
              />
            )}
          </section>
        </div>
        </TooltipProvider>
      )}
    </AppShell>
  );
}

function Meta({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="text-xs uppercase tracking-wide text-muted-foreground">{label}</p>
      <div className="mt-1 text-sm text-foreground">{children}</div>
    </div>
  );
}
