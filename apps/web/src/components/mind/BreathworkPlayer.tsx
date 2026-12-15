"use client";

import React, { useEffect, useRef, useState } from "react";
import { Pause, Play, RotateCcw, Volume2, VolumeX } from "lucide-react";

export type BreathPatternId = "box_4444" | "relax_478";

interface BreathPhase {
  label: string;
  seconds: number;
  scale: number;
  ringOpacity: number;
  toneHz: number;
}

interface BreathPattern {
  id: BreathPatternId;
  name: string;
  subtitle: string;
  phases: BreathPhase[];
}

const FOCUS_RING =
  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink";

const PATTERNS: Record<BreathPatternId, BreathPattern> = {
  box_4444: {
    id: "box_4444",
    name: "Thở hộp 4-4-4-4",
    subtitle: "Cân bằng hệ thần kinh & lấy lại tập trung",
    phases: [
      { label: "Hít vào chậm", seconds: 4, scale: 1.0, ringOpacity: 0.9, toneHz: 432 },
      { label: "Giữ hơi", seconds: 4, scale: 1.0, ringOpacity: 0.75, toneHz: 528 },
      { label: "Thở ra đều", seconds: 4, scale: 0.62, ringOpacity: 0.45, toneHz: 396 },
      { label: "Nghỉ nhẹ", seconds: 4, scale: 0.62, ringOpacity: 0.35, toneHz: 330 },
    ],
  },
  relax_478: {
    id: "relax_478",
    name: "Thở thư giãn 4-7-8",
    subtitle: "Hạ nhịp tim, dịu lo âu & cắt cơn stress eating",
    phases: [
      { label: "Hít vào bằng mũi", seconds: 4, scale: 1.0, ringOpacity: 0.9, toneHz: 432 },
      { label: "Giữ hơi nhẹ nhàng", seconds: 7, scale: 1.0, ringOpacity: 0.75, toneHz: 528 },
      { label: "Thở ra chậm qua miệng", seconds: 8, scale: 0.58, ringOpacity: 0.4, toneHz: 360 },
    ],
  },
};

function playSoftChime(ctxRef: React.MutableRefObject<AudioContext | null>, freqHz: number) {
  if (typeof window === "undefined") return;
  const AudioCtx = window.AudioContext;
  if (!AudioCtx) return;
  try {
    if (!ctxRef.current) {
      ctxRef.current = new AudioCtx();
    }
    const ctx = ctxRef.current;
    if (ctx.state === "suspended") {
      void ctx.resume();
    }
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(freqHz, ctx.currentTime);
    gain.gain.setValueAtTime(0.001, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.06, ctx.currentTime + 0.08);
    gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.75);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.8);
  } catch {
    // Audio playback blocked or unavailable; keep visual breathwork unaffected.
  }
}

interface BreathworkPlayerProps {
  selectedPattern: BreathPatternId;
  onSelectPattern: (pattern: BreathPatternId) => void;
  autoStartSignal?: number;
}

interface BreathClock {
  phaseIndex: number;
  secondsLeft: number;
  cyclesCompleted: number;
}

export function BreathworkPlayer({
  selectedPattern,
  onSelectPattern,
  autoStartSignal = 0,
}: BreathworkPlayerProps) {
  const pattern = PATTERNS[selectedPattern];
  const [running, setRunning] = useState(false);
  const [clock, setClock] = useState<BreathClock>({
    phaseIndex: 0,
    secondsLeft: pattern.phases[0].seconds,
    cyclesCompleted: 0,
  });
  const [soundEnabled, setSoundEnabled] = useState(true);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const lastAutoStartRef = useRef(0);
  const soundEnabledRef = useRef(soundEnabled);
  soundEnabledRef.current = soundEnabled;

  // Reset clock when pattern changes
  useEffect(() => {
    setClock({
      phaseIndex: 0,
      secondsLeft: PATTERNS[selectedPattern].phases[0].seconds,
      cyclesCompleted: 0,
    });
  }, [selectedPattern]);

  // Only auto-start when autoStartSignal strictly increments (not when switching pattern manually)
  useEffect(() => {
    if (autoStartSignal > lastAutoStartRef.current) {
      lastAutoStartRef.current = autoStartSignal;
      setClock({
        phaseIndex: 0,
        secondsLeft: PATTERNS[selectedPattern].phases[0].seconds,
        cyclesCompleted: 0,
      });
      setRunning(true);
    }
  }, [autoStartSignal, selectedPattern]);

  // Close Web Audio context on unmount
  useEffect(() => {
    return () => {
      if (audioCtxRef.current) {
        void audioCtxRef.current.close();
        audioCtxRef.current = null;
      }
    };
  }, []);

  // Pure StrictMode-safe 1s ticker (no side effects inside state updater)
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => {
      setClock((prev) => {
        if (prev.secondsLeft > 1) {
          return { ...prev, secondsLeft: prev.secondsLeft - 1 };
        }
        const nextIdx = (prev.phaseIndex + 1) % pattern.phases.length;
        return {
          phaseIndex: nextIdx,
          secondsLeft: pattern.phases[nextIdx].seconds,
          cyclesCompleted: nextIdx === 0 ? prev.cyclesCompleted + 1 : prev.cyclesCompleted,
        };
      });
    }, 1000);
    return () => window.clearInterval(timer);
  }, [running, pattern]);

  // Play soft chime cleanly as an effect whenever phaseIndex changes while running
  const prevPhaseRef = useRef(clock.phaseIndex);
  useEffect(() => {
    if (running && prevPhaseRef.current !== clock.phaseIndex && soundEnabledRef.current) {
      playSoftChime(audioCtxRef, pattern.phases[clock.phaseIndex].toneHz);
    }
    prevPhaseRef.current = clock.phaseIndex;
  }, [clock.phaseIndex, running, pattern]);

  const currentPhase = pattern.phases[clock.phaseIndex];

  function handleToggleRun() {
    setRunning((prev) => {
      const next = !prev;
      if (next && soundEnabled) {
        playSoftChime(audioCtxRef, currentPhase.toneHz);
      }
      return next;
    });
  }

  function handleReset() {
    setRunning(false);
    setClock({
      phaseIndex: 0,
      secondsLeft: pattern.phases[0].seconds,
      cyclesCompleted: 0,
    });
  }

  return (
    <section className="rounded-2xl border border-line bg-surface p-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">{pattern.name}</h2>
          <p className="text-xs text-ink-muted">{pattern.subtitle}</p>
        </div>

        <div className="flex items-center gap-2">
          {(["box_4444", "relax_478"] as const).map((id) => {
            const active = selectedPattern === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => {
                  setRunning(false);
                  onSelectPattern(id);
                }}
                className={`min-h-9 rounded-full px-3 py-1 text-xs font-medium transition-colors ${FOCUS_RING} ${
                  active
                    ? "bg-brand text-brand-contrast"
                    : "border border-line bg-page text-ink-muted hover:text-ink"
                }`}
              >
                {id === "box_4444" ? "4-4-4-4" : "4-7-8"}
              </button>
            );
          })}
        </div>
      </div>

      {/* Hardware-accelerated SVG Breathing Orb */}
      <div className="flex flex-col items-center justify-center py-4 space-y-5">
        <div className="relative flex h-56 w-56 items-center justify-center">
          <svg viewBox="0 0 220 220" className="h-full w-full" aria-hidden>
            <circle
              cx="110"
              cy="110"
              r="96"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
              className="text-line"
            />
            <g
              className="motion-reduce:transition-none"
              style={{
                transformOrigin: "110px 110px",
                transform: `scale(${running ? currentPhase.scale : 0.72})`,
                opacity: running ? currentPhase.ringOpacity : 0.55,
                transitionProperty: "transform, opacity",
                transitionDuration: `${(running ? clock.secondsLeft : currentPhase.seconds) * 1000}ms`,
                transitionTimingFunction: "cubic-bezier(0.4, 0, 0.2, 1)",
              }}
            >
              <circle cx="110" cy="110" r="88" className="fill-brand/20" />
              <circle cx="110" cy="110" r="64" className="fill-brand/40" />
            </g>
          </svg>

          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
            <span className="text-3xl font-semibold tabular-nums">
              {running ? clock.secondsLeft : currentPhase.seconds}s
            </span>
            <span className="mt-1 text-xs font-medium text-ink-muted">
              {running ? currentPhase.label : "Sẵn sàng"}
            </span>
          </div>
        </div>

        {/* Polite announcement only on phase changes, not every second */}
        <p className="sr-only" aria-live="polite">
          {running ? `${currentPhase.label}, ${currentPhase.seconds} giây` : "Đã tạm dừng bài thở"}
        </p>

        <div className="flex flex-wrap items-center justify-center gap-3">
          <button
            type="button"
            onClick={handleToggleRun}
            className={`inline-flex min-h-11 items-center gap-2 rounded-xl bg-brand px-5 py-2.5 text-sm font-semibold text-brand-contrast transition-colors hover:bg-brand-soft active:scale-[0.98] ${FOCUS_RING}`}
          >
            {running ? <Pause className="h-4 w-4" aria-hidden /> : <Play className="h-4 w-4" aria-hidden />}
            {running ? "Tạm dừng" : "Bắt đầu thở"}
          </button>

          <button
            type="button"
            onClick={handleReset}
            aria-label="Đặt lại nhịp thở"
            className={`inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-line bg-page px-3.5 py-2.5 text-xs font-medium text-ink-muted hover:text-ink ${FOCUS_RING}`}
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden />
            Đặt lại
          </button>

          <button
            type="button"
            onClick={() => setSoundEnabled((prev) => !prev)}
            aria-pressed={soundEnabled}
            aria-label={soundEnabled ? "Tắt chuông chuyển nhịp" : "Bật chuông chuyển nhịp"}
            className={`inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-line bg-page px-3.5 py-2.5 text-xs font-medium text-ink-muted hover:text-ink ${FOCUS_RING}`}
          >
            {soundEnabled ? (
              <Volume2 className="h-3.5 w-3.5 text-brand-text" aria-hidden />
            ) : (
              <VolumeX className="h-3.5 w-3.5" aria-hidden />
            )}
            Chuông
          </button>
        </div>

        <p className="text-xs text-ink-muted tabular-nums">
          Chu kỳ hoàn thành: <strong className="text-ink">{clock.cyclesCompleted}</strong>
        </p>
      </div>
    </section>
  );
}
