import { useRef, useState } from "react";
import { Phone, PhoneOff } from "lucide-react";
import { Button } from "@/components/ui/button";

const VOICE_OFFER = "http://127.0.0.1:7860/api/offer";

type CallState = "idle" | "connecting" | "live" | "error";

async function waitForIce(pc: RTCPeerConnection) {
  if (pc.iceGatheringState === "complete") return;
  await Promise.race([
    new Promise<void>((resolve) => {
      pc.addEventListener("icegatheringstatechange", () => {
        if (pc.iceGatheringState === "complete") resolve();
      });
    }),
    new Promise<void>((resolve) => setTimeout(resolve, 2500)),
  ]);
}

function attachRemoteAudio(el: HTMLAudioElement | null, track: MediaStreamTrack, stream?: MediaStream) {
  if (!el) return;
  el.srcObject = stream ?? new MediaStream([track]);
  el.muted = false;
  el.volume = 1;
  void el.play().catch(() => undefined);
}

export function LiveAiCall() {
  const pcRef = useRef<RTCPeerConnection | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [state, setState] = useState<CallState>("idle");
  const [error, setError] = useState("");

  async function hangUp() {
    pcRef.current?.getSenders().forEach((sender) => sender.track?.stop());
    pcRef.current?.close();
    pcRef.current = null;
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (audioRef.current) audioRef.current.srcObject = null;
    setState("idle");
  }

  async function startCall() {
    setError("");
    setState("connecting");
    const speaker = audioRef.current;
    try {
      if (speaker) {
        speaker.muted = false;
        speaker.volume = 1;
        void speaker.play().catch(() => undefined);
      }
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false });
      streamRef.current = stream;
      const pc = new RTCPeerConnection({ iceServers: [] });
      pcRef.current = pc;
      const audioTrack = stream.getAudioTracks()[0];
      if (audioTrack) pc.addTransceiver(audioTrack, { direction: "sendrecv" });
      else pc.addTransceiver("audio", { direction: "sendrecv" });
      pc.ontrack = (event) => {
        if (event.track.kind !== "audio") return;
        attachRemoteAudio(audioRef.current, event.track, event.streams[0]);
      };
      const offer = await pc.createOffer({ offerToReceiveAudio: true, offerToReceiveVideo: false });
      await pc.setLocalDescription(offer);
      await waitForIce(pc);
      const local = pc.localDescription;
      if (!local?.sdp) throw new Error("Could not create a call offer.");
      const res = await fetch(VOICE_OFFER, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sdp: local.sdp, type: local.type, restart_pc: false }),
      });
      if (!res.ok) {
        const detail = await res.text().catch(() => "");
        if (res.status === 409) {
          throw new Error("Configure the AI model and speech keys in Settings, then try again.");
        }
        throw new Error(detail.slice(0, 180) || `Voice worker returned ${res.status}.`);
      }
      const payload = (await res.json()) as { sdp?: string; type?: RTCSdpType };
      if (!payload.sdp || !payload.type) throw new Error("Voice worker did not return a call answer.");
      await pc.setRemoteDescription({ type: payload.type, sdp: payload.sdp });
      setState("live");
    } catch (caught) {
      await hangUp();
      const message =
        caught instanceof DOMException && caught.name === "NotAllowedError"
          ? "Microphone permission was denied."
          : caught instanceof Error
            ? caught.message
            : "Could not start the call.";
      const unreachable = message.includes("Failed to fetch") || message.includes("NetworkError");
      setError(
        unreachable
          ? "Voice worker is not running. Start the local stack (python main.py), then try again."
          : message,
      );
      setState("error");
    }
  }

  return (
    <div className="space-y-3 rounded-xl border bg-card p-4">
      <p className="font-medium">Live AI call</p>
      <p className="text-sm text-muted-foreground">
        You speak; Deepgram transcribes; the saved AI Persona replies with TTS. After hang up, check
        Call history for transcript and recording.
      </p>
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
      <div className="flex flex-wrap items-center gap-3">
        {state === "live" ? (
          <Button type="button" size="lg" variant="destructive" className="h-12 px-6 text-base" onClick={() => void hangUp()}>
            <PhoneOff className="size-5" />
            Hang up
          </Button>
        ) : (
          <Button
            type="button"
            size="lg"
            className="h-12 px-6 text-base"
            disabled={state === "connecting"}
            onClick={() => void startCall()}
          >
            <Phone className="size-5" />
            {state === "connecting" ? "Connecting…" : "Start calling"}
          </Button>
        )}
        {state === "live" ? (
          <p className="text-sm text-muted-foreground">Connected. You should hear the greeting.</p>
        ) : null}
      </div>
      <audio ref={audioRef} autoPlay playsInline className="sr-only" />
    </div>
  );
}
