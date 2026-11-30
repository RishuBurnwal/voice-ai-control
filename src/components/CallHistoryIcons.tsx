import {
  FlaskConical,
  PhoneIncoming,
  PhoneMissed,
  PhoneOff,
  PhoneOutgoing,
  Radio,
  CircleCheck,
} from "lucide-react";

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { Call } from "@/lib/api";

function Hint({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span className="inline-flex size-8 items-center justify-center rounded-full border bg-card text-foreground transition-colors hover:bg-accent">
          {children}
        </span>
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  );
}

export function DirectionIcon({ direction }: { direction?: string | undefined }) {
  const outbound = (direction || "").toLowerCase() === "outbound";
  return outbound ? (
    <Hint label="Outbound call — you placed this call">
      <PhoneOutgoing className="size-4" aria-hidden />
    </Hint>
  ) : (
    <Hint label="Inbound call — someone called your line">
      <PhoneIncoming className="size-4" aria-hidden />
    </Hint>
  );
}

export function KindIcon({
  call,
}: {
  call: Pick<Call, "kind" | "status" | "outcome" | "provider">;
}) {
  const kind = (call.kind || "").toLowerCase();
  if (kind === "live" || call.status === "in-progress") {
    return (
      <Hint label="Live call — still in progress">
        <Radio className="size-4 text-emerald-600" aria-hidden />
      </Hint>
    );
  }
  if (kind === "test") {
    return (
      <Hint label="Test session — local Live AI / browser call">
        <FlaskConical className="size-4 text-sky-600" aria-hidden />
      </Hint>
    );
  }
  if (kind === "unanswered") {
    return (
      <Hint label="Unanswered — no one picked up">
        <PhoneMissed className="size-4 text-amber-600" aria-hidden />
      </Hint>
    );
  }
  if (kind === "disconnected") {
    return (
      <Hint label="Disconnected — the call dropped or hung up unexpectedly">
        <PhoneOff className="size-4 text-destructive" aria-hidden />
      </Hint>
    );
  }
  return (
    <Hint label="Ended — the call completed">
      <CircleCheck className="size-4 text-emerald-700" aria-hidden />
    </Hint>
  );
}
