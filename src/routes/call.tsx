import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Delete, Mic, MicOff, Phone, PhoneOff } from "lucide-react";
import { getCountryCallingCode, type CountryCode } from "libphonenumber-js";
import { playHangupTones } from "@/lib/call-tones";
import { dialCountries, formatDialInput, validDialNumber } from "@/lib/phone-number";
import { AppShell } from "@/components/AppShell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { LiveAiCall } from "@/components/LiveAiCall";
import { Softphone, type SoftphoneCall } from "@/lib/voipms-softphone";
import {
  fetchManualPhoneStatus,
  getAdminToken,
  getApiBaseUrl,
  logManualCall,
  registerManualPhone,
  saveLiveTranscript,
  syncSessions,
  uploadCallRecording,
} from "@/lib/api";

export const Route = createFileRoute("/call")({ component: ManualCallPage });

const KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"] as const;
const VOICE_OFFER = "http://127.0.0.1:7860/api/offer";

function ManualCallPage() {
  const status = useQuery({
    queryKey: ["manual-phone"],
    queryFn: fetchManualPhoneStatus,
    retry: false,
  });

  const phone = useRef<Softphone | null>(null);
  const session = useRef<SoftphoneCall | null>(null);
  const agentPc = useRef<RTCPeerConnection | null>(null);
  const generation = useRef(0);
  const lock = useRef(false);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const hungUp = useRef(false);
  const logId = useRef("");
  const dialed = useRef("");
  const startedAt = useRef(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const mixCtx = useRef<AudioContext | null>(null);
  const recordTries = useRef(0);
  const liveTurns = useRef<{ speaker: string; text: string; start: number }[]>([]);
  const sttStop = useRef<(() => void)[]>([]);
  const [captions, setCaptions] = useState<{ speaker: string; text: string }[]>([]);
  const [number, setNumber] = useState("+1");
  const [country, setCountry] = useState<CountryCode>("US");
  const input = useRef<HTMLInputElement>(null);
  const selection = useRef<{ start: number; end: number } | null>(null);
  const [phase, setPhase] = useState("Not connected");
  const [error, setError] = useState("");
  const [invalidEntry, setInvalidEntry] = useState(false);
  const [muted, setMuted] = useState(false);
  const [enabled, setEnabled] = useState(false);
  const [busy, setBusy] = useState(false);
  const [calling, setCalling] = useState(false);
  const [talkSeconds, setTalkSeconds] = useState<number | null>(null);
  const talkTick = useRef<ReturnType<typeof setInterval> | undefined>(undefined);
  const usOnly = status.data !== undefined && !status.data.international_calling;
  const formatted = formatDialInput(number, country, usOnly)?.display ?? "+1";
  const countryNames = new Intl.DisplayNames(["en"], { type: "region" });

  function updateNumber(value: string, digitsBeforeCaret?: number) {
    const next = formatDialInput(value, country, usOnly);
    if (!next) {
      setInvalidEntry(true);
      setError(
        usOnly
          ? "International calling is disabled. Only +1 numbers can be entered."
          : "Enter digits and a country code only.",
      );
      return;
    }
    setNumber(next.number);
    setInvalidEntry(false);
    setCountry(next.country);
    setError("");
    if (digitsBeforeCaret !== undefined)
      requestAnimationFrame(() => {
        const field = input.current;
        if (!field) return;
        let seen = 0,
          caret = 0;
        const wanted =
          digitsBeforeCaret +
          (value.trim().startsWith("+") ? 0 : getCountryCallingCode(country).length);
        while (caret < field.value.length && seen < wanted) {
          if (/\d/.test(field.value[caret]!)) seen++;
          caret++;
        }
        field.setSelectionRange(caret, caret);
        selection.current = { start: caret, end: caret };
      });
  }

  function editNumber(key: string) {
    if (key === "+" && !usOnly) {
      setNumber("+");
      setInvalidEntry(false);
      setError("");
      return;
    }
    const start = selection.current?.start ?? formatted.length;
    const end = selection.current?.end ?? formatted.length;
    if (key === "Backspace" || key === "Delete") {
      let from = start,
        to = end;
      if (from === to) {
        if (key === "Backspace") {
          while (from > 0 && !/\d/.test(formatted[from - 1]!)) from--;
          from = Math.max(0, from - 1);
        } else {
          while (to < formatted.length && !/\d/.test(formatted[to]!)) to++;
          to = Math.min(formatted.length, to + 1);
        }
      }
      if (usOnly && from < 2) from = 2;
      to = Math.max(from, to);
      updateNumber(
        formatted.slice(0, from) + formatted.slice(to),
        formatted.slice(0, from).replace(/\D/g, "").length,
      );
    } else {
      const value = formatted.slice(0, start) + key + formatted.slice(end);
      updateNumber(value, (formatted.slice(0, start) + key).replace(/\D/g, "").length);
    }
  }

  useEffect(
    () => () => {
      generation.current++;
      clearTimeout(timer.current);
      clearInterval(talkTick.current);
      const current = phone.current;
      phone.current = null;
      void current?.stop().catch(() => {});
      session.current?.mediaStream?.getTracks().forEach((track) => track.stop());
    },
    [],
  );

  function farPartyStream(outgoing: SoftphoneCall | null): MediaStream | undefined {
    return outgoing?.remoteStream;
  }

  function stopLiveStt() {
    sttStop.current.forEach((stop) => stop());
    sttStop.current = [];
  }

  function listenTrack(track: MediaStreamTrack | undefined, speaker: "you" | "them") {
    if (!track) return;
    const base = getApiBaseUrl().replace(/^http/, "ws");
    const token = encodeURIComponent(getAdminToken());
    const ctx = new AudioContext();
    const source = ctx.createMediaStreamSource(new MediaStream([track]));
    const processor = ctx.createScriptProcessor(4096, 1, 1);
    const silent = ctx.createMediaStreamDestination();
    source.connect(processor);
    processor.connect(silent);
    const socket = new WebSocket(
      `${base}/api/calls/stt-live?token=${token}&speaker=${speaker}&sample_rate=${Math.round(ctx.sampleRate)}`,
    );
    socket.binaryType = "arraybuffer";
    processor.onaudioprocess = (event) => {
      if (socket.readyState !== WebSocket.OPEN) return;
      const input = event.inputBuffer.getChannelData(0);
      const pcm = new Int16Array(input.length);
      for (let i = 0; i < input.length; i += 1) {
        const sample = Math.max(-1, Math.min(1, input[i] ?? 0));
        pcm[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
      }
      socket.send(pcm.buffer);
    };
    socket.onmessage = (event) => {
      try {
        const turn = JSON.parse(String(event.data)) as {
          speaker: string;
          text: string;
          start: number;
        };
        if (!turn.text) return;
        const elapsed = startedAt.current
          ? Math.max(0, (Date.now() - startedAt.current) / 1000)
          : Number(turn.start) || 0;
        const stamped = {
          speaker: turn.speaker || speaker,
          text: turn.text,
          start: elapsed,
        };
        liveTurns.current.push(stamped);
        setCaptions((current) => [
          ...current.slice(-8),
          { speaker: stamped.speaker, text: stamped.text },
        ]);
      } catch {
        /* ignore */
      }
    };
    sttStop.current.push(() => {
      processor.disconnect();
      source.disconnect();
      void ctx.close().catch(() => {});
      if (socket.readyState === WebSocket.OPEN) socket.close();
    });
  }

  function startTalkClock() {
    if (talkTick.current) return;
    startedAt.current = Date.now();
    setTalkSeconds(0);
    talkTick.current = setInterval(() => {
      setTalkSeconds(Math.floor((Date.now() - startedAt.current) / 1000));
    }, 250);
  }

  async function startRecording() {
    if (recorder.current) return;
    const outgoing = session.current;
    const far = farPartyStream(outgoing);
    const near = outgoing?.mediaStream;
    if (!far?.getAudioTracks().length && recordTries.current < 40) {
      recordTries.current += 1;
      window.setTimeout(() => void startRecording(), 250);
      return;
    }
    chunks.current = [];
    const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : "audio/webm";
    try {
      const ctx = new AudioContext();
      if (ctx.state === "suspended") await ctx.resume();
      const dest = ctx.createMediaStreamDestination();
      if (far?.getAudioTracks().length) ctx.createMediaStreamSource(far).connect(dest);
      if (near?.getAudioTracks().length) ctx.createMediaStreamSource(near).connect(dest);
      mixCtx.current = ctx;
      if (!dest.stream.getAudioTracks().length) throw new Error("no mix");
      const rec = new MediaRecorder(dest.stream, { mimeType: mime });
      rec.ondataavailable = (event) => {
        if (event.data.size) chunks.current.push(event.data);
      };
      recorder.current = rec;
      rec.start(250);
    } catch {
      recorder.current = null;
    }
  }

  async function finishRecording(callId: string) {
    const rec = recorder.current;
    recorder.current = null;
    if (rec && rec.state !== "inactive") {
      await Promise.race([
        new Promise<void>((resolve) => {
          rec.onstop = () => resolve();
          rec.stop();
        }),
        new Promise<void>((resolve) => window.setTimeout(resolve, 1500)),
      ]);
    }
    void mixCtx.current?.close().catch(() => {});
    mixCtx.current = null;
    const blob = new Blob(chunks.current, { type: "audio/webm" });
    chunks.current = [];
    if (blob.size > 0) await uploadCallRecording(callId, blob);
  }

  async function connectAgent(live: SoftphoneCall) {
    const far = farPartyStream(live);
    const farTrack = far?.getAudioTracks()[0];
    const pc = new RTCPeerConnection({ iceServers: [] });
    agentPc.current?.close();
    agentPc.current = pc;
    if (farTrack) pc.addTransceiver(farTrack, { direction: "sendrecv" });
    else pc.addTransceiver("audio", { direction: "sendrecv" });
    pc.ontrack = (event) => {
      if (event.track.kind !== "audio") return;
      const sender = live.peerConnection?.getSenders().find((item) => item.track?.kind === "audio");
      void sender?.replaceTrack(event.track);
    };
    const offer = await pc.createOffer({
      offerToReceiveAudio: true,
      offerToReceiveVideo: false,
    });
    await pc.setLocalDescription(offer);
    await new Promise<void>((resolve) => {
      if (pc.iceGatheringState === "complete") {
        resolve();
        return;
      }
      pc.addEventListener("icegatheringstatechange", () => {
        if (pc.iceGatheringState === "complete") resolve();
      });
      window.setTimeout(resolve, 2500);
    });
    const local = pc.localDescription;
    if (!local?.sdp) throw new Error("Could not reach the local voice agent.");
    const res = await fetch(VOICE_OFFER, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        sdp: local.sdp,
        type: local.type,
        restart_pc: false,
      }),
    });
    if (!res.ok) throw new Error("Voice agent is not running. Start python main.py.");
    const answer = (await res.json()) as RTCSessionDescriptionInit;
    await pc.setRemoteDescription(answer);
  }

  async function enablePhone() {
    if (phone.current && enabled) return phone.current;
    const run = ++generation.current;
    setPhase("Requesting microphone and registering…");
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true }).catch(() => {
      throw new Error(
        "Microphone access is blocked. Allow the mic for this page, then press Connect again.",
      );
    });
    stream.getTracks().forEach((track) => track.stop());
    const registration = await registerManualPhone().catch(() => {
      throw new Error(
        "Could not read the SIP credentials from the bot. Check that python main.py is running and the admin token is set.",
      );
    });
    if (run !== generation.current) throw new Error("Cancelled");
    void status.refetch();
    let current: Awaited<ReturnType<typeof Softphone.start>>;
    try {
      current = await Softphone.start(registration.sip_info, {
      onInbound: () => {
        hungUp.current = false;
        setCalling(true);
        setError("");
        setPhase("Inbound — connecting the AI agent");
        logId.current = crypto.randomUUID();
        dialed.current = "inbound";
        startedAt.current = 0;
        recordTries.current = 0;
        setTalkSeconds(null);
        liveTurns.current = [];
        setCaptions([]);
      },
      onAnswered: (active) => {
        if (run !== generation.current) return;
        session.current = active;
        clearTimeout(timer.current);
        setCalling(true);
        setPhase(dialed.current === "inbound" ? "Inbound AI live" : "Connected");
        recordTries.current = 0;
        liveTurns.current = [];
        setCaptions([]);
        startTalkClock();
        // Order matters: the mic track is captured before the agent replaces the sender.
        listenTrack(active.mediaStream?.getAudioTracks()[0], "you");
        void startRecording();
        void connectAgent(active).catch(() => {
          setError("Voice agent is not running. Start python main.py.");
        });
        const far = farPartyStream(active)?.getAudioTracks()[0];
        if (far) listenTrack(far, "them");
        else {
          const wait = window.setInterval(() => {
            const later = farPartyStream(session.current)?.getAudioTracks()[0];
            if (!later) return;
            window.clearInterval(wait);
            listenTrack(later, "them");
          }, 250);
          window.setTimeout(() => window.clearInterval(wait), 15000);
        }
        timer.current = setTimeout(
          () => {
            void endCall();
          },
          15 * 60 * 1000,
        );
      },
      onFailed: (message) => {
        if (run === generation.current) setError(message);
      },
      onEnded: () => {
        if (!hungUp.current) void endCall();
      },
    });
    } catch {
      throw new Error(
        `SIP registration failed. The browser could not open ${registration.sip_info.websocket} — check that this network allows it and that the subaccount has a password.`,
      );
    }
    if (run !== generation.current) {
      await current.stop().catch(() => {});
      throw new Error("Cancelled");
    }
    phone.current = current;
    setEnabled(true);
    setPhase("Ready to dial");
    return current;
  }

  async function connect() {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      await enablePhone();
    } catch (error) {
      setError(
        error instanceof Error && error.message && error.message !== "Cancelled"
          ? error.message
          : "Could not enable the line. Allow microphone access and check the VoIP.ms SIP subaccount.",
      );
      setPhase("Not connected");
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  async function dial(event?: React.FormEvent) {
    event?.preventDefault();
    if (lock.current || session.current || invalidEntry) return;
    const target = validDialNumber(usOnly && !number.startsWith("+1") ? "+1" : number);
    if (!target) {
      setError("Enter a valid phone number, for example +1 (415) 555-0123.");
      return;
    }
    const permissions = status.data;
    if (!permissions?.voip_calling) {
      setError("Connect first and wait until the VoIP.ms line loads.");
      return;
    }
    if (
      !permissions.international_calling &&
      (!permissions.domestic_prefix || !target.startsWith(permissions.domestic_prefix))
    ) {
      setError(
        "International calling is disabled on this account. Enable it in VoIP.ms or dial a domestic number.",
      );
      return;
    }
    lock.current = true;
    setCalling(true);
    hungUp.current = false;
    setMuted(false);
    setError("");
    logId.current = crypto.randomUUID();
    dialed.current = target;
    startedAt.current = 0;
    recordTries.current = 0;
    setTalkSeconds(null);
    const fromNumber = permissions.from_number;
    void logManualCall({
      call_id: logId.current,
      from_number: fromNumber,
      to_number: target,
      status: "in-progress",
      created_at: new Date().toISOString(),
    }).catch(() => {});
    try {
      const current = await enablePhone();
      lock.current = false;
      setBusy(false);
      setPhase("Dialing…");
      timer.current = setTimeout(() => {
        void endCall();
      }, 45000);
      void current.placeCall(target).catch(() => {
        setError(
          "Call could not be completed. Check the SIP subaccount and the destination number.",
        );
        void endCall();
      });
    } catch {
      lock.current = false;
      setBusy(false);
      setError("Call could not be completed. Check the SIP subaccount and the destination number.");
      await endCall();
    }
  }

  async function endCall() {
    if (hungUp.current) return;
    hungUp.current = true;
    generation.current++;
    clearTimeout(timer.current);
    clearInterval(talkTick.current);
    const outgoing = session.current;
    const savedId = logId.current;
    const seconds = startedAt.current
      ? Math.max(0, Math.round((Date.now() - startedAt.current) / 1000))
      : 0;
    lock.current = false;
    setCalling(false);
    setBusy(false);
    setMuted(false);
    setTalkSeconds(null);
    setPhase(phone.current ? "Line open — waiting for inbound" : "Call ended");
    try {
      await outgoing?.hangup();
    } catch {
      /* already gone */
    }
    agentPc.current?.close();
    agentPc.current = null;
    session.current = null;
    void playHangupTones(3);
    stopLiveStt();
    void (async () => {
      if (savedId && liveTurns.current.length) {
        await saveLiveTranscript(savedId, liveTurns.current).catch(() => {});
      }
      if (savedId) await finishRecording(savedId).catch(() => {});
      if (savedId) {
        await logManualCall({
          call_id: savedId,
          from_number: status.data?.inbound_number || status.data?.from_number || "",
          to_number: dialed.current,
          status: "ended",
          duration_seconds: seconds,
          ended_reason: "completed",
          ended_at: new Date().toISOString(),
        }).catch(() => {});
        await syncSessions().catch(() => {});
      }
    })();
  }

  function toggleMute() {
    if (!session.current) return;
    session.current.setMuted(!muted);
    setMuted(!muted);
  }

  return (
    <AppShell
      title="Make a call"
      description="VoIP.ms SIP line. Connect it to answer the agent number and place calls from it."
    >
      <div className="mx-auto max-w-md space-y-6">
        <LiveAiCall />
        <form className="space-y-6" onSubmit={(event) => void dial(event)}>
          {status.isError ? (
            <p role="alert" className="text-sm text-destructive">
              Could not check the VoIP.ms line.{" "}
              <button type="button" className="underline" onClick={() => void status.refetch()}>
                Retry
              </button>
            </p>
          ) : status.data ? (
            <p className="text-sm text-muted-foreground">
              Agent line {status.data.inbound_number || status.data.from_number}
              {status.data.registration ? ` · SIP ${status.data.registration}` : ""}
              {status.data.voip_calling ? " · subaccount ready" : " · SIP subaccount missing"}
              {status.data.international_calling
                ? " · international on"
                : " · +1 destinations only"}
            </p>
          ) : (
            <p className="text-sm text-muted-foreground">Checking the VoIP.ms line…</p>
          )}

          {error ? (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          ) : null}
          <p className="text-sm text-muted-foreground">{phase}</p>
          {calling && talkSeconds === null ? (
            <p className="text-center text-sm text-muted-foreground">Calling…</p>
          ) : null}
          {talkSeconds !== null ? (
            <p className="text-center text-4xl font-light tabular-nums tracking-wide">
              {Math.floor(talkSeconds / 60)}:{String(talkSeconds % 60).padStart(2, "0")}
            </p>
          ) : null}
          {captions.length ? (
            <ul className="max-h-32 space-y-1 overflow-y-auto rounded-md border bg-muted/40 p-2 text-xs">
              {captions.map((line, index) => (
                <li key={`${line.speaker}-${index}`}>
                  <span className="mr-2 uppercase text-muted-foreground">{line.speaker}</span>
                  {line.text}
                </li>
              ))}
            </ul>
          ) : null}

          <div className="space-y-2">
            <Label htmlFor="country">Country / calling code</Label>
            <select
              id="country"
              className="flex h-9 w-full rounded-md border border-input bg-transparent px-3 text-sm"
              disabled={usOnly || calling}
              value={country}
              onChange={(event) => {
                const next = event.target.value as CountryCode;
                setCountry(next);
                updateNumber(`+${getCountryCallingCode(next)}`);
              }}
            >
              {(usOnly ? (["US"] as CountryCode[]) : dialCountries).map((code) => (
                <option key={code} value={code}>
                  {countryNames.of(code)} (+{getCountryCallingCode(code)})
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-2">
            <Label htmlFor="dial">Phone number</Label>
            <Input
              id="dial"
              ref={input}
              className="h-10"
              value={formatted}
              disabled={calling}
              onSelect={(event) => {
                const el = event.currentTarget;
                selection.current = {
                  start: el.selectionStart ?? 0,
                  end: el.selectionEnd ?? 0,
                };
              }}
              onChange={(event) => updateNumber(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Backspace" || event.key === "Delete") {
                  event.preventDefault();
                  editNumber(event.key);
                }
              }}
              autoComplete="tel"
              inputMode="tel"
            />
          </div>

          <div className="grid grid-cols-3 gap-2">
            {KEYS.map((key) => (
              <Button
                key={key}
                type="button"
                variant="outline"
                className="h-14 text-lg"
                disabled={calling}
                onClick={() => editNumber(key)}
              >
                {key}
              </Button>
            ))}
          </div>

          <ul className="grid list-none grid-cols-3 items-center gap-2 p-0">
            <li className="flex justify-start">
              <Button
                type="button"
                variant="outline"
                className="h-14"
                disabled={busy || enabled}
                onClick={() => void connect()}
              >
                {enabled ? "Ready" : "Connect"}
              </Button>
            </li>
            <li className="flex justify-center">
              <button
                type="button"
                aria-label={calling ? "Hang up" : "Call"}
                disabled={!calling && (busy || invalidEntry)}
                onClick={() => {
                  if (calling) void endCall();
                  else void dial();
                }}
                className={`inline-flex size-16 items-center justify-center rounded-full text-white shadow-md transition disabled:opacity-40 ${
                  calling ? "bg-red-500 hover:bg-red-600" : "bg-green-500 hover:bg-green-600"
                }`}
              >
                {calling ? <PhoneOff className="size-7" /> : <Phone className="size-7" />}
              </button>
            </li>
            <li className="flex justify-end">
              <Button
                type="button"
                variant="outline"
                className="h-14"
                disabled={calling}
                aria-label="Delete last digit"
                onClick={() => editNumber("Backspace")}
              >
                <Delete />
              </Button>
            </li>
          </ul>
          {calling ? (
            <div className="flex justify-center">
              <Button
                type="button"
                variant="secondary"
                className="h-12 min-w-28"
                onClick={toggleMute}
              >
                {muted ? <MicOff /> : <Mic />}
                {muted ? "Unmute" : "Mute"}
              </Button>
            </div>
          ) : null}
        </form>
      </div>
    </AppShell>
  );
}
