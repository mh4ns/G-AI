"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Brain, Droplets, MessageSquarePlus, Send, ShieldCheck, Trash2, Wind } from "lucide-react";
import { BackLink, BrandLogo, homeUrl } from "@g-ai/ui";
import {
  api,
  getSessionUser,
  type ApiCbtMessage,
  type ApiCbtSession,
  type ApiUser,
  type TriggerMood,
} from "@/lib/api-client";
import { BreathworkPlayer, type BreathPatternId } from "./BreathworkPlayer";

const MOOD_OPTIONS: Array<{ value: TriggerMood; label: string }> = [
  { value: "stress", label: "Căng thẳng" },
  { value: "craving", label: "Thèm ăn" },
  { value: "anxiety", label: "Lo âu" },
  { value: "fatigue", label: "Mệt mỏi" },
  { value: "neutral", label: "Bình thường" },
];

export function MindStudio() {
  const [activeTab, setActiveTab] = useState<"cbt" | "breathwork">("cbt");
  const [pattern, setPattern] = useState<BreathPatternId>("box_4444");
  const [autoStartSignal, setAutoStartSignal] = useState(0);

  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<ApiUser | null>(null);
  const [sessions, setSessions] = useState<ApiCbtSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ApiCbtMessage[]>([]);
  const [mood, setMood] = useState<TriggerMood>("stress");
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [notice, setNotice] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const me = await getSessionUser();
        if (!active) return;
        setUser(me);
        if (me) {
          const list = await api.mind.listSessions(30);
          if (!active) return;
          setSessions(list);
          if (list[0]) {
            setActiveSessionId(list[0].id);
            const detail = await api.mind.getSession(list[0].id);
            if (!active) return;
            setMessages(detail.messages);
          }
        }
      } catch (err) {
        if (!active) return;
        setNotice({
          kind: "err",
          text: err instanceof Error ? err.message : "Không thể tải nhật ký CBT.",
        });
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  async function handleSelectSession(id: number) {
    setActiveSessionId(id);
    setNotice(null);
    try {
      const detail = await api.mind.getSession(id);
      setMessages(detail.messages);
    } catch (err) {
      setNotice({
        kind: "err",
        text: err instanceof Error ? err.message : "Không thể mở phiên trò chuyện.",
      });
    }
  }

  function handleNewSession() {
    setActiveSessionId(null);
    setMessages([]);
    setNotice(null);
  }

  async function handleDeleteSession(id: number) {
    try {
      await api.mind.deleteSession(id);
      setSessions((prev) => prev.filter((s) => s.id !== id));
      if (activeSessionId === id) {
        setActiveSessionId(null);
        setMessages([]);
      }
    } catch (err) {
      setNotice({
        kind: "err",
        text: err instanceof Error ? err.message : "Không thể xóa phiên.",
      });
    }
  }

  async function handleSend(e: React.FormEvent) {
    e.preventDefault();
    const cleaned = draft.trim();
    if (!cleaned || sending) return;
    setSending(true);
    setNotice(null);
    try {
      const res = await api.mind.sendChat({
        message: cleaned,
        session_id: activeSessionId,
        trigger_mood: mood,
      });
      setDraft("");
      setActiveSessionId(res.session.id);
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      setSessions((prev) => {
        const without = prev.filter((s) => s.id !== res.session.id);
        return [res.session, ...without];
      });
    } catch (err) {
      setNotice({
        kind: "err",
        text: err instanceof Error ? err.message : "Không thể gửi tin nhắn lúc này.",
      });
    } finally {
      setSending(false);
    }
  }

  async function handleQuickAction(type: string, payload: string) {
    if (type === "breathwork") {
      const nextPattern: BreathPatternId = payload === "relax_478" ? "relax_478" : "box_4444";
      setPattern(nextPattern);
      setActiveTab("breathwork");
      setAutoStartSignal((n) => n + 1);
      return;
    }
    if (type === "water") {
      const ml = Number.parseInt(payload, 10) || 250;
      try {
        await api.today.addWater(ml);
        setNotice({ kind: "ok", text: `Đã cộng +${ml}ml nước vào mục tiêu Hôm nay!` });
      } catch (err) {
        setNotice({
          kind: "err",
          text: err instanceof Error ? err.message : "Không thể cập nhật nước uống.",
        });
      }
    }
  }

  return (
    <div className="min-h-screen bg-page text-ink">
      <header className="sticky top-0 z-30 border-b border-line bg-page/85 backdrop-blur-md">
        <div className="mx-auto flex w-full max-w-3xl items-center justify-between gap-3 px-4 py-2.5">
          <div className="flex items-center gap-3">
            <Link href={homeUrl()} aria-label="G-AI – trang chủ" className="flex shrink-0 items-center">
              <BrandLogo variant="horizontal" size="sm" />
            </Link>
            <div className="border-l border-line pl-3">
              <h1 className="text-sm font-semibold leading-tight text-ink">Tâm trí & CBT</h1>
              <p className="text-xs text-ink-muted">Thở điều hòa & Đồng hành chống Stress Eating</p>
            </div>
          </div>
          <BackLink fallbackHref="/today" className="text-xs font-medium text-ink-muted hover:text-ink">
            Quay lại
          </BackLink>
        </div>
      </header>

      <main className="mx-auto w-full max-w-3xl space-y-5 px-4 py-6">
        {/* Mode switcher */}
        <div role="tablist" aria-label="Chế độ chăm sóc tâm trí" className="grid grid-cols-2 gap-2">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "cbt"}
            onClick={() => setActiveTab("cbt")}
            className={`inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
              activeTab === "cbt"
                ? "bg-accent text-white"
                : "border border-line bg-surface text-ink-muted hover:text-ink"
            }`}
          >
            <Brain className="h-4 w-4" aria-hidden />
            CBT AI Companion
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "breathwork"}
            onClick={() => setActiveTab("breathwork")}
            className={`inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
              activeTab === "breathwork"
                ? "bg-accent text-white"
                : "border border-line bg-surface text-ink-muted hover:text-ink"
            }`}
          >
            <Wind className="h-4 w-4" aria-hidden />
            Visual Breathwork
          </button>
        </div>

        {activeTab === "breathwork" ? (
          <BreathworkPlayer
            selectedPattern={pattern}
            onSelectPattern={setPattern}
            autoStartSignal={autoStartSignal}
          />
        ) : loading ? (
          <div className="h-64 animate-pulse rounded-2xl border border-line bg-surface" aria-busy="true" />
        ) : !user ? (
          <section className="rounded-2xl border border-line bg-surface p-6 text-center space-y-4">
            <ShieldCheck className="mx-auto h-8 w-8 text-accent" aria-hidden />
            <div className="space-y-1">
              <h2 className="text-lg font-semibold">Đăng nhập để trò chuyện CBT mã hóa</h2>
              <p className="text-sm text-ink-muted">
                Nhật ký cảm xúc của bạn được mã hóa AES-256-GCM tại máy chủ. Bạn vẫn có thể dùng tab{" "}
                <strong>Visual Breathwork</strong> ngay mà không cần đăng nhập.
              </p>
            </div>
            <Link
              href="/login?next=/mind"
              className="inline-flex items-center justify-center rounded-xl bg-accent px-5 py-2.5 text-sm font-semibold text-white"
            >
              Đăng nhập ngay
            </Link>
          </section>
        ) : (
          <section className="rounded-2xl border border-line bg-surface p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs text-ink-muted">
                <ShieldCheck className="h-4 w-4 text-emerald-500" aria-hidden />
                <span>Nội dung nhật ký được mã hóa AES-256-GCM</span>
              </div>
              <button
                type="button"
                onClick={handleNewSession}
                className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-page px-2.5 py-1.5 text-xs font-medium hover:text-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              >
                <MessageSquarePlus className="h-3.5 w-3.5" aria-hidden />
                Phiên mới
              </button>
            </div>

            {/* Recent sessions strip */}
            {sessions.length > 0 && (
              <div className="flex gap-2 overflow-x-auto pb-1">
                {sessions.slice(0, 8).map((s) => {
                  const isCurrent = s.id === activeSessionId;
                  return (
                    <div
                      key={s.id}
                      className={`flex shrink-0 items-center gap-1 rounded-full border px-3 py-1 text-xs ${
                        isCurrent
                          ? "border-accent bg-accent/10 text-ink font-medium"
                          : "border-line bg-page text-ink-muted"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => handleSelectSession(s.id)}
                        className="max-w-[140px] truncate focus-visible:outline-none"
                      >
                        {s.title}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteSession(s.id)}
                        aria-label={`Xóa phiên ${s.title}`}
                        className="ml-1 text-ink-muted hover:text-danger"
                      >
                        <Trash2 className="h-3 w-3" aria-hidden />
                      </button>
                    </div>
                  );
                })}
              </div>
            )}

            {/* Mood chips */}
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-xs text-ink-muted mr-1">Cảm xúc lúc này:</span>
              {MOOD_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setMood(opt.value)}
                  className={`rounded-full px-2.5 py-1 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                    mood === opt.value
                      ? "bg-accent text-white"
                      : "border border-line bg-page text-ink-muted hover:text-ink"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            {notice && (
              <p
                role="status"
                className={`text-xs font-medium ${notice.kind === "ok" ? "text-emerald-600 dark:text-emerald-400" : "text-danger"}`}
              >
                {notice.text}
              </p>
            )}

            {/* Chat thread */}
            <div className="max-h-96 space-y-3 overflow-y-auto rounded-xl border border-line bg-page p-4">
              {messages.length === 0 ? (
                <p className="text-sm text-ink-muted">
                  Bạn đang cảm thấy căng thẳng, mệt mỏi hay thèm ăn vặt? Hãy viết vài dòng để G-AI đồng hành gỡ rối cùng bạn.
                </p>
              ) : (
                messages.map((msg) => (
                  <div
                    key={msg.id}
                    className={`flex flex-col ${msg.role === "user" ? "items-end" : "items-start"}`}
                  >
                    <div
                      className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed ${
                        msg.role === "user"
                          ? "bg-accent text-white"
                          : "border border-line bg-surface text-ink"
                      }`}
                    >
                      <p className="whitespace-pre-wrap">{msg.content}</p>
                    </div>
                    {msg.role === "assistant" && msg.suggested_actions.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-2">
                        {msg.suggested_actions.map((act, idx) => (
                          <button
                            key={`${msg.id}-${idx}`}
                            type="button"
                            onClick={() => handleQuickAction(act.type, act.payload)}
                            className="inline-flex items-center gap-1.5 rounded-full border border-accent/40 bg-accent/10 px-3 py-1 text-xs font-medium text-accent hover:bg-accent/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                          >
                            {act.type === "water" ? (
                              <Droplets className="h-3.5 w-3.5" aria-hidden />
                            ) : (
                              <Wind className="h-3.5 w-3.5" aria-hidden />
                            )}
                            {act.label}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>

            {/* Composer */}
            <form onSubmit={handleSend} className="flex gap-2">
              <label htmlFor="cbt-input" className="sr-only">
                Chia sẻ cảm xúc của bạn
              </label>
              <input
                id="cbt-input"
                type="text"
                maxLength={2000}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                placeholder="VD: Mình vừa họp căng thẳng nên rất muốn đặt đồ ngọt..."
                className="flex-1 rounded-xl border border-line bg-page px-3.5 py-2.5 text-sm text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/30"
              />
              <button
                type="submit"
                disabled={sending || !draft.trim()}
                aria-label="Gửi tin nhắn CBT"
                className="inline-flex items-center gap-1.5 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white transition-transform duration-150 hover:opacity-95 active:scale-[0.98] disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              >
                <Send className="h-4 w-4" aria-hidden />
                {sending ? "Đang gửi..." : "Gửi"}
              </button>
            </form>
          </section>
        )}
      </main>
    </div>
  );
}
