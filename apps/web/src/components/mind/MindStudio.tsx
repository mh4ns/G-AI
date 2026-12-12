"use client";

import React, { useEffect, useRef, useState } from "react";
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

const FOCUS_RING =
  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink";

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
  const [allowCloudAi, setAllowCloudAi] = useState(false);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [notice, setNotice] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const selectSeqRef = useRef(0);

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
    if (sending) return;
    const seq = ++selectSeqRef.current;
    setActiveSessionId(id);
    setNotice(null);
    try {
      const detail = await api.mind.getSession(id);
      if (seq !== selectSeqRef.current) return;
      setMessages(detail.messages);
    } catch (err) {
      if (seq !== selectSeqRef.current) return;
      setNotice({
        kind: "err",
        text: err instanceof Error ? err.message : "Không thể mở phiên trò chuyện.",
      });
    }
  }

  function handleNewSession() {
    if (sending) return;
    selectSeqRef.current += 1;
    setActiveSessionId(null);
    setMessages([]);
    setNotice(null);
  }

  async function handleDeleteSession(id: number) {
    if (sending) return;
    try {
      await api.mind.deleteSession(id);
      setSessions((prev) => prev.filter((s) => s.id !== id));
      if (activeSessionId === id) {
        selectSeqRef.current += 1;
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
    const targetSessionId = activeSessionId;
    setSending(true);
    setNotice(null);
    try {
      const res = await api.mind.sendChat({
        message: cleaned,
        session_id: targetSessionId,
        trigger_mood: mood,
        allow_cloud_ai: allowCloudAi,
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
            <Link href={homeUrl()} aria-label="G-AI – trang chủ" className={`flex shrink-0 items-center rounded-lg ${FOCUS_RING}`}>
              <BrandLogo variant="horizontal" isLight size="sm" />
            </Link>
            <div className="border-l border-line pl-3">
              <h1 className="text-sm font-semibold leading-tight text-ink">Tâm trí & CBT</h1>
              <p className="text-xs text-ink-muted">Thở điều hòa & Đồng hành chống Stress Eating</p>
            </div>
          </div>
          <BackLink
            fallbackHref="/today"
            aria-label="Quay lại trang trước"
            title="Quay lại trang trước"
            className={`inline-flex min-h-11 items-center rounded-lg px-2 text-xs font-medium text-ink-muted hover:text-ink ${FOCUS_RING}`}
          >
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
            className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition-colors ${FOCUS_RING} ${
              activeTab === "cbt"
                ? "bg-brand text-brand-contrast"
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
            className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition-colors ${FOCUS_RING} ${
              activeTab === "breathwork"
                ? "bg-brand text-brand-contrast"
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
            <ShieldCheck className="mx-auto h-8 w-8 text-brand-text" aria-hidden />
            <div className="space-y-1">
              <h2 className="text-lg font-semibold">Đăng nhập để trò chuyện CBT mã hóa</h2>
              <p className="text-sm text-ink-muted">
                Nhật ký cảm xúc của bạn được mã hóa AES-256-GCM tại máy chủ. Bạn vẫn có thể dùng tab{" "}
                <strong>Visual Breathwork</strong> ngay mà không cần đăng nhập.
              </p>
            </div>
            <Link
              href="/login?next=/mind"
              className={`inline-flex min-h-11 items-center justify-center rounded-xl bg-brand px-5 py-2.5 text-sm font-semibold text-brand-contrast hover:bg-brand-soft ${FOCUS_RING}`}
            >
              Đăng nhập ngay
            </Link>
          </section>
        ) : (
          <section className="rounded-2xl border border-line bg-surface p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs text-ink-muted">
                <ShieldCheck className="h-4 w-4 text-positive" aria-hidden />
                <span>Nội dung nhật ký được mã hóa AES-256-GCM</span>
              </div>
              <button
                type="button"
                disabled={sending}
                onClick={handleNewSession}
                className={`inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-line bg-page px-2.5 py-1.5 text-xs font-medium hover:text-brand-text disabled:opacity-50 ${FOCUS_RING}`}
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
                      className={`flex shrink-0 items-center gap-1 rounded-full border pl-3 pr-1 py-0.5 text-xs ${
                        isCurrent
                          ? "border-brand-text bg-brand/10 text-ink font-medium"
                          : "border-line bg-page text-ink-muted"
                      }`}
                    >
                      <button
                        type="button"
                        disabled={sending}
                        onClick={() => handleSelectSession(s.id)}
                        className={`max-w-[140px] min-h-8 truncate rounded-full px-1 disabled:opacity-50 ${FOCUS_RING}`}
                      >
                        {s.title}
                      </button>
                      <button
                        type="button"
                        disabled={sending}
                        onClick={() => handleDeleteSession(s.id)}
                        aria-label={`Xóa phiên ${s.title}`}
                        className={`inline-flex h-7 w-7 items-center justify-center rounded-full text-ink-muted hover:text-danger disabled:opacity-50 ${FOCUS_RING}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden />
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
                  className={`min-h-8 rounded-full px-2.5 py-1 text-xs font-medium transition-colors ${FOCUS_RING} ${
                    mood === opt.value
                      ? "bg-brand text-brand-contrast"
                      : "border border-line bg-page text-ink-muted hover:text-ink"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            {/* Explicit opt-in consent for Cloud AI processing */}
            <label className="flex items-start gap-2 rounded-xl border border-line bg-page px-3 py-2 text-xs text-ink-muted">
              <input
                type="checkbox"
                checked={allowCloudAi}
                onChange={(e) => setAllowCloudAi(e.target.checked)}
                className="mt-0.5 h-4 w-4 accent-brand"
              />
              <span>
                Cho phép gửi tin nhắn tới Gemini AI để nhận phản hồi cá nhân hóa hơn (mặc định tắt — chỉ dùng phản hồi CBT nội bộ tại máy chủ).
              </span>
            </label>

            {notice && (
              <p
                role="status"
                className={`text-xs font-medium ${notice.kind === "ok" ? "text-positive" : "text-danger"}`}
              >
                {notice.text}
              </p>
            )}

            {/* Chat thread */}
            <div
              role="log"
              aria-live="polite"
              aria-label="Hội thoại CBT"
              className="max-h-96 space-y-3 overflow-y-auto rounded-xl border border-line bg-page p-4"
            >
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
                          ? "bg-brand text-brand-contrast"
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
                            className={`inline-flex min-h-9 items-center gap-1.5 rounded-full border border-brand-text/40 bg-brand/10 px-3 py-1 text-xs font-medium text-brand-text hover:bg-brand/20 ${FOCUS_RING}`}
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
                className="flex-1 rounded-xl border border-line bg-page px-3.5 py-2.5 text-sm text-ink focus:border-brand-text focus:outline-none focus:ring-2 focus:ring-brand/30"
              />
              <button
                type="submit"
                disabled={sending || !draft.trim()}
                aria-label="Gửi tin nhắn CBT"
                className={`inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-brand-contrast transition-colors hover:bg-brand-soft active:scale-[0.98] disabled:opacity-50 ${FOCUS_RING}`}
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
