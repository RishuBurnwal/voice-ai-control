import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowLeft } from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { EmptyState, ErrorState, LoadingRows } from "@/components/DataStates";
import { outcomeBadge } from "@/routes/calls.index";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { fetchCall, formatDuration, speakerLabel } from "@/lib/api";

export const Route = createFileRoute("/calls/$callId")({
  head: () => ({
    meta: [
      { title: "Call transcript — Voice IVR Admin" },
      {
        name: "description",
        content: "Turn-by-turn transcript of a single AI voice call with speaker labels.",
      },
      { property: "og:title", content: "Call transcript — Voice IVR Admin" },
      {
        property: "og:description",
        content: "Read the full conversation between caller, AI agent and human agent.",
      },
    ],
  }),
  component: CallDetailPage,
});

const SPEAKER_STYLES: Record<string, string> = {
  caller: "bg-secondary text-secondary-foreground",
  ai: "bg-accent text-accent-foreground",
  human_agent: "bg-warning/25 text-foreground",
};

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
        <div className="space-y-6">
          <Card>
            <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
              <Meta label="Started">{new Date(call.started_at).toLocaleString()}</Meta>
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
              <Meta label="Outcome">{outcomeBadge(call.outcome)}</Meta>
            </CardContent>
          </Card>

          <section className="space-y-3">
            <h2 className="text-sm font-semibold tracking-tight text-foreground">Transcript</h2>
            {call.transcript.length === 0 ? (
              <EmptyState
                title="No transcript available"
                description="This call has no recorded turns — it may have been dropped before the agent spoke."
              />
            ) : (
              <ol className="space-y-3">
                {call.transcript.map((turn, i) => (
                  <li key={i} className="rounded-lg border border-border bg-card p-4">
                    <div className="mb-1.5 flex items-center gap-2">
                      <span
                        className={`rounded px-2 py-0.5 text-xs font-medium ${
                          SPEAKER_STYLES[turn.speaker] ?? "bg-muted text-muted-foreground"
                        }`}
                      >
                        {speakerLabel(turn.speaker)}
                      </span>
                      {turn.at ? (
                        <span className="text-xs text-muted-foreground">
                          {new Date(turn.at).toLocaleTimeString()}
                        </span>
                      ) : null}
                    </div>
                    <p className="text-sm text-foreground">{turn.text}</p>
                  </li>
                ))}
              </ol>
            )}
          </section>
        </div>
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
