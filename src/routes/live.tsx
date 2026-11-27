import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "@/components/AppShell";
import { LiveAiCall } from "@/components/LiveAiCall";

export const Route = createFileRoute("/live")({ component: LiveCallPage });

function LiveCallPage() {
  return (
    <AppShell
      title="Live AI call"
      description="Talk to the local voice agent on this page. Speech is transcribed and the saved persona replies."
    >
      <div className="mx-auto max-w-xl">
        <LiveAiCall />
      </div>
    </AppShell>
  );
}
