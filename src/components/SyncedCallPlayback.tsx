import { useEffect, useMemo, useRef, useState } from "react";
import { Download, Pause, Play, RotateCcw, RotateCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { downloadRecording, fetchRecordingObjectUrl, type TranscriptTurn } from "@/lib/api";

const RATES = [0.75, 1, 1.25, 1.5, 2];

export function turnOffsets(
  turns: TranscriptTurn[],
  duration: number,
  startedAt?: string,
): number[] {
  if (!turns.length) return [];
  const length = Math.max(duration, 0.001);
  const fromStart = turns.map((turn) => (typeof turn.start === "number" ? turn.start : Number.NaN));
  if (fromStart.every((value) => Number.isFinite(value))) {
    return fromStart.map((value) => Math.max(0, value));
  }
  const parsed = turns.map((turn) => (turn.at ? Date.parse(turn.at) : Number.NaN));
  const origin = startedAt ? Date.parse(startedAt) : Number.NaN;
  const allStamped = parsed.every((value) => Number.isFinite(value));
  if (allStamped) {
    const zero = Number.isFinite(origin) ? origin : parsed[0]!;
    const offsets = parsed.map((value) => Math.max(0, (value - zero) / 1000));
    const span = Math.max(...offsets) - Math.min(...offsets);
    if (span >= Math.max(2, length * 0.25) || turns.length === 1) {
      return offsets;
    }
  }
  const weights = turns.map((turn) => Math.max(8, turn.text.length));
  const total = weights.reduce((sum, weight) => sum + weight, 0);
  let cursor = 0;
  return weights.map((weight) => {
    const start = (cursor / total) * length;
    cursor += weight;
    return start;
  });
}

function activeIndex(offsets: number[], ends: number[], time: number): number {
  if (!offsets.length || time < (offsets[0] ?? 0) - 0.05) return -1;
  for (let i = 0; i < offsets.length; i += 1) {
    if (time + 0.05 < (ends[i] ?? 0) && time + 0.05 >= (offsets[i] ?? 0)) return i;
  }
  return -1;
}

function speakerName(speaker: string): string {
  if (speaker === "caller" || speaker === "user" || speaker === "you") return "you";
  if (speaker === "them" || speaker === "remote") return "them";
  if (speaker === "ai" || speaker === "assistant") return "ai";
  return "log";
}

export function SyncedCallPlayback({
  sessionDate,
  sessionCallId,
  duration,
  startedAt,
  transcript,
}: {
  sessionDate?: string | undefined;
  sessionCallId?: string | undefined;
  duration: number;
  startedAt?: string | undefined;
  transcript: TranscriptTurn[];
}) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [src, setSrc] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [rate, setRate] = useState(1);
  const [length, setLength] = useState(duration || 0);

  useEffect(() => {
    if (!sessionDate || !sessionCallId) return;
    let cancelled = false;
    let url = "";
    void fetchRecordingObjectUrl(sessionDate, sessionCallId)
      .then((objectUrl) => {
        if (cancelled) {
          URL.revokeObjectURL(objectUrl);
          return;
        }
        url = objectUrl;
        setSrc(objectUrl);
      })
      .catch((caught: Error) => {
        if (!cancelled) setError(caught.message);
      });
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [sessionDate, sessionCallId]);

  const audioLength = length || duration || 1;
  const offsets = useMemo(
    () => turnOffsets(transcript, audioLength, startedAt),
    [transcript, audioLength, startedAt],
  );
  const ends = useMemo(
    () =>
      offsets.map((_, index) => (index + 1 < offsets.length ? offsets[index + 1]! : audioLength)),
    [offsets, audioLength],
  );
  const current = playing || time > 0.05 ? activeIndex(offsets, ends, time) : -1;
  const turnStart = current >= 0 ? (offsets[current] ?? 0) : 0;
  const turnEnd = current >= 0 ? (ends[current] ?? audioLength) : 0;
  const progress =
    current >= 0
      ? Math.min(1, Math.max(0, (time - turnStart) / Math.max(0.05, turnEnd - turnStart)))
      : 0;

  function seek(delta: number) {
    const el = audioRef.current;
    if (!el) return;
    el.currentTime = Math.max(0, Math.min(el.duration || audioLength, el.currentTime + delta));
    setTime(el.currentTime);
  }

  function jumpTo(index: number) {
    const el = audioRef.current;
    if (!el) return;
    el.currentTime = offsets[index] ?? 0;
    setTime(el.currentTime);
  }

  return (
    <div className="space-y-4">
      {src ? (
        <div className="space-y-3 rounded-lg border bg-card p-4">
          <audio
            ref={audioRef}
            src={src}
            onTimeUpdate={(event) => setTime(event.currentTarget.currentTime)}
            onSeeked={(event) => setTime(event.currentTarget.currentTime)}
            onLoadedMetadata={(event) => setLength(event.currentTarget.duration || duration)}
            onDurationChange={(event) => setLength(event.currentTarget.duration || duration)}
            onPlay={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            className="hidden"
          />
          <input
            type="range"
            min={0}
            max={Math.max(audioLength, 0.1)}
            step={0.05}
            value={Math.min(time, audioLength)}
            aria-label="Playback position"
            className="w-full accent-primary"
            onChange={(event) => {
              const next = Number(event.target.value);
              const el = audioRef.current;
              if (el) el.currentTime = next;
              setTime(next);
            }}
          />
          <p className="text-xs tabular-nums text-muted-foreground">
            {Math.floor(time / 60)}:{String(Math.floor(time % 60)).padStart(2, "0")} /{" "}
            {Math.floor(audioLength / 60)}:{String(Math.floor(audioLength % 60)).padStart(2, "0")}
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" variant="outline" size="sm" onClick={() => seek(-10)}>
              <RotateCcw className="size-4" />
              10s
            </Button>
            <Button
              type="button"
              size="sm"
              onClick={() => {
                const el = audioRef.current;
                if (!el) return;
                if (el.paused) void el.play();
                else el.pause();
              }}
            >
              {playing ? <Pause className="size-4" /> : <Play className="size-4" />}
              {playing ? "Pause" : "Play"}
            </Button>
            <Button type="button" variant="outline" size="sm" onClick={() => seek(10)}>
              <RotateCw className="size-4" />
              10s
            </Button>
            {RATES.map((value) => (
              <Button
                key={value}
                type="button"
                size="sm"
                variant={rate === value ? "default" : "outline"}
                onClick={() => {
                  setRate(value);
                  if (audioRef.current) audioRef.current.playbackRate = value;
                }}
              >
                {value}×
              </Button>
            ))}
            {sessionDate && sessionCallId ? (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => void downloadRecording(sessionDate, sessionCallId)}
              >
                <Download className="size-4" />
                Download
              </Button>
            ) : null}
          </div>
        </div>
      ) : error ? (
        <p className="text-sm text-muted-foreground">{error}</p>
      ) : sessionDate ? (
        <p className="text-sm text-muted-foreground">Loading recording…</p>
      ) : (
        <p className="text-sm text-muted-foreground">No recording stored for this call.</p>
      )}

      <div className="max-h-[32rem] space-y-1 overflow-y-auto rounded-md border border-border bg-muted/40 p-3 font-mono text-xs leading-relaxed">
        {transcript.length === 0 ? (
          <p className="text-muted-foreground">No transcript</p>
        ) : (
          transcript.map((turn, index) => {
            const active = Boolean(src) && current >= 0 && index === current;
            const label = speakerName(turn.speaker);
            const words = turn.text.split(/(\s+)/);
            const spokenUntil = active
              ? Math.ceil(progress * words.filter((part) => part.trim()).length)
              : 0;
            let seen = 0;
            return (
              <button
                key={`${turn.at ?? "t"}-${index}`}
                type="button"
                onClick={() => jumpTo(index)}
                className={`block w-full rounded px-1 py-0.5 text-left ${active ? "bg-yellow-200 text-yellow-950" : ""}`}
              >
                <span className="mr-2 select-none tabular-nums text-[10px] opacity-60">
                  {Math.floor((offsets[index] ?? 0) / 60)}:
                  {String(Math.floor((offsets[index] ?? 0) % 60)).padStart(2, "0")}
                </span>
                <span className="mr-2 select-none text-[10px] uppercase tracking-wide opacity-60">
                  {label}
                </span>
                {words.map((part, wordIndex) => {
                  if (!part.trim()) return <span key={wordIndex}>{part}</span>;
                  seen += 1;
                  const lit = active && seen <= spokenUntil;
                  return (
                    <span key={wordIndex} className={lit ? "bg-yellow-300" : undefined}>
                      {part}
                    </span>
                  );
                })}
              </button>
            );
          })
        )}
      </div>
    </div>
  );
}
