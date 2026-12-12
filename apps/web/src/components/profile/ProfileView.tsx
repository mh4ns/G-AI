"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { KeyRound, LogOut, RefreshCw, Save, UserCheck } from "lucide-react";
import { BackLink, BrandLogo, homeUrl } from "@g-ai/ui";
import type { ActivityLevel } from "@g-ai/shared-types";
import {
  api,
  ApiError,
  getSessionUser,
  type ApiUser,
  type QuizAssessmentDTO,
} from "@/lib/api-client";
import { personalizedPlanFromDTO, planSessionStore } from "@/lib/plan-session-store";

const TIMEZONE_OPTIONS = [
  "Asia/Ho_Chi_Minh",
  "Asia/Bangkok",
  "Asia/Singapore",
  "Asia/Tokyo",
  "UTC",
  "America/New_York",
  "America/Los_Angeles",
  "Europe/London",
];

const ACTIVITY_OPTIONS: Array<{ value: ActivityLevel; label: string }> = [
  { value: "sedentary", label: "Ít vận động (văn phòng)" },
  { value: "lightly_active", label: "Nhẹ nhàng (1–3 buổi/tuần)" },
  { value: "moderately_active", label: "Vừa phải (3–5 buổi/tuần)" },
  { value: "very_active", label: "Cường độ cao (6–7 buổi/tuần)" },
];

function parseActivityLevel(value: string): ActivityLevel {
  if (
    value === "sedentary" ||
    value === "lightly_active" ||
    value === "moderately_active" ||
    value === "very_active"
  ) {
    return value;
  }
  return "moderately_active";
}

const FOCUS_RING =
  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink";
const INPUT_CLASS =
  "w-full rounded-xl border border-line bg-page px-3.5 py-2.5 text-sm text-ink transition-colors focus:border-brand-text focus:outline-none focus:ring-2 focus:ring-brand/30";
const BTN_PRIMARY =
  `inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-brand-contrast transition-colors hover:bg-brand-soft active:scale-[0.98] disabled:opacity-50 ${FOCUS_RING}`;

export function ProfileView() {
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<ApiUser | null>(null);
  const [assessment, setAssessment] = useState<QuizAssessmentDTO | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Profile form
  const [fullName, setFullName] = useState("");
  const [timezone, setTimezone] = useState("Asia/Ho_Chi_Minh");
  const [profileBusy, setProfileBusy] = useState(false);
  const [profileStatus, setProfileStatus] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  // Recalibrate form (UC-1.3)
  const [currentWeight, setCurrentWeight] = useState("");
  const [targetWeight, setTargetWeight] = useState("");
  const [activityLevel, setActivityLevel] = useState<ActivityLevel>("moderately_active");
  const [recalBusy, setRecalBusy] = useState(false);
  const [recalStatus, setRecalStatus] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  // Password form
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pwBusy, setPwBusy] = useState(false);
  const [pwStatus, setPwStatus] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const me = await getSessionUser();
        if (!active) return;
        setUser(me);
        if (me) {
          setFullName(me.full_name);
          setTimezone(me.timezone);
          try {
            const latest = await api.quiz.latestAssessment();
            if (!active) return;
            setAssessment(latest);
            setCurrentWeight(String(latest.current_weight_kg));
            setTargetWeight(String(latest.target_weight_kg));
            if (latest.activity_level) {
              setActivityLevel(parseActivityLevel(latest.activity_level));
            }
          } catch (err) {
            if (!(err instanceof ApiError && err.status === 404)) {
              throw err;
            }
          }
        }
      } catch (err) {
        if (!active) return;
        setLoadError(err instanceof Error ? err.message : "Không thể tải hồ sơ cá nhân.");
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = fullName.trim();
    if (trimmed.length < 2) {
      setProfileStatus({ kind: "err", text: "Họ tên hiển thị cần ít nhất 2 ký tự." });
      return;
    }
    setProfileBusy(true);
    setProfileStatus(null);
    try {
      const updated = await api.auth.updateProfile({ full_name: trimmed, timezone });
      setUser(updated);
      setProfileStatus({ kind: "ok", text: "Đã cập nhật hồ sơ cá nhân." });
    } catch (err) {
      setProfileStatus({
        kind: "err",
        text: err instanceof Error ? err.message : "Cập nhật hồ sơ thất bại.",
      });
    } finally {
      setProfileBusy(false);
    }
  }

  async function handleRecalibrate(e: React.FormEvent) {
    e.preventDefault();
    const cw = Number.parseFloat(currentWeight);
    const tw = Number.parseFloat(targetWeight);
    if (!Number.isFinite(cw) || !Number.isFinite(tw)) {
      setRecalStatus({ kind: "err", text: "Vui lòng nhập cân nặng hợp lệ (kg)." });
      return;
    }
    setRecalBusy(true);
    setRecalStatus(null);
    try {
      const updated = await api.quiz.recalibrate({
        current_weight_kg: cw,
        target_weight_kg: tw,
        activity_level: activityLevel,
      });
      setAssessment(updated);
      if (updated.plan) {
        planSessionStore.savePlan(personalizedPlanFromDTO(updated.plan));
      }
      setRecalStatus({
        kind: "ok",
        text: `Đã tái hiệu chỉnh TDEE (${Math.round(updated.plan?.tdee ?? 0)} kcal) và mục tiêu ${updated.plan?.daily_calorie_target ?? 0} kcal/ngày.`,
      });
    } catch (err) {
      setRecalStatus({
        kind: "err",
        text: err instanceof Error ? err.message : "Không thể tái hiệu chỉnh lộ trình.",
      });
    } finally {
      setRecalBusy(false);
    }
  }

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    if (newPassword.length < 8) {
      setPwStatus({ kind: "err", text: "Mật khẩu mới cần tối thiểu 8 ký tự." });
      return;
    }
    if (newPassword !== confirmPassword) {
      setPwStatus({ kind: "err", text: "Mật khẩu xác nhận không khớp." });
      return;
    }
    setPwBusy(true);
    setPwStatus(null);
    try {
      await api.auth.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setPwStatus({ kind: "ok", text: "Đã đổi mật khẩu và đăng xuất các thiết bị khác." });
    } catch (err) {
      setPwStatus({
        kind: "err",
        text: err instanceof Error ? err.message : "Đổi mật khẩu thất bại.",
      });
    } finally {
      setPwBusy(false);
    }
  }

  async function handleLogout() {
    try {
      await api.auth.logout();
    } finally {
      router.push("/login");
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
              <h1 className="text-sm font-semibold leading-tight text-ink">Hồ sơ & Lộ trình</h1>
              <p className="text-xs text-ink-muted">Tài khoản, TDEE và bảo mật</p>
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

      <main className="mx-auto w-full max-w-3xl space-y-6 px-4 py-6">
        {loading && (
          <div className="space-y-4" aria-busy="true" aria-label="Đang tải hồ sơ">
            <div className="h-36 animate-pulse rounded-2xl border border-line bg-surface" />
            <div className="h-44 animate-pulse rounded-2xl border border-line bg-surface" />
          </div>
        )}

        {!loading && loadError && (
          <div role="alert" className="rounded-2xl border border-danger/40 bg-surface p-5 text-sm text-danger">
            {loadError}
          </div>
        )}

        {!loading && !loadError && !user && (
          <section className="rounded-2xl border border-line bg-surface p-6 text-center space-y-4">
            <UserCheck className="mx-auto h-8 w-8 text-brand-text" aria-hidden />
            <div className="space-y-1">
              <h2 className="text-lg font-semibold">Đăng nhập để quản lý hồ sơ</h2>
              <p className="text-sm text-ink-muted">
                Lưu tiến độ cân nặng, tái hiệu chỉnh TDEE và đồng bộ lịch sử trên mọi thiết bị.
              </p>
            </div>
            <Link href="/login?next=/profile" className={BTN_PRIMARY}>
              Đăng nhập ngay
            </Link>
          </section>
        )}

        {!loading && user && (
          <>
            {/* Account info */}
            <section className="rounded-2xl border border-line bg-surface p-5 space-y-4">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold">Thông tin tài khoản</h2>
                  <p className="text-xs text-ink-muted">{user.email}</p>
                </div>
                <button
                  type="button"
                  onClick={handleLogout}
                  className={`inline-flex min-h-9 items-center gap-1.5 rounded-xl border border-line px-3 py-1.5 text-xs font-medium text-ink-muted hover:text-ink ${FOCUS_RING}`}
                >
                  <LogOut className="h-3.5 w-3.5" aria-hidden />
                  Đăng xuất
                </button>
              </div>

              <form onSubmit={handleSaveProfile} className="grid gap-4 sm:grid-cols-2">
                <label className="space-y-1.5 text-xs font-medium text-ink-muted">
                  <span>Họ tên hiển thị</span>
                  <input
                    type="text"
                    required
                    minLength={2}
                    maxLength={100}
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className={INPUT_CLASS}
                  />
                </label>

                <label className="space-y-1.5 text-xs font-medium text-ink-muted">
                  <span>Múi giờ (tính mốc ngày)</span>
                  <select
                    value={timezone}
                    onChange={(e) => setTimezone(e.target.value)}
                    className={INPUT_CLASS}
                  >
                    {!TIMEZONE_OPTIONS.includes(timezone) && <option value={timezone}>{timezone}</option>}
                    {TIMEZONE_OPTIONS.map((tz) => (
                      <option key={tz} value={tz}>
                        {tz}
                      </option>
                    ))}
                  </select>
                </label>

                <div className="sm:col-span-2 flex flex-wrap items-center justify-between gap-3">
                  {profileStatus ? (
                    <p
                      role="status"
                      className={`text-xs font-medium ${profileStatus.kind === "ok" ? "text-emerald-600 dark:text-emerald-400" : "text-danger"}`}
                    >
                      {profileStatus.text}
                    </p>
                  ) : (
                    <span />
                  )}
                  <button type="submit" disabled={profileBusy} className={BTN_PRIMARY}>
                    <Save className="h-4 w-4" aria-hidden />
                    {profileBusy ? "Đang lưu..." : "Lưu thông tin"}
                  </button>
                </div>
              </form>
            </section>

            {/* UC-1.3 Recalibration */}
            <section className="rounded-2xl border border-line bg-surface p-5 space-y-4">
              <div>
                <h2 className="text-base font-semibold">Tái hiệu chỉnh lộ trình & TDEE</h2>
                <p className="text-xs text-ink-muted">
                  Cập nhật cân nặng mới hoặc mức độ vận động để tính lại mục tiêu calo và nước uống hằng ngày.
                </p>
              </div>

              {!assessment ? (
                <div className="rounded-xl border border-dashed border-line p-4 text-sm text-ink-muted flex flex-wrap items-center justify-between gap-3">
                  <span>Bạn chưa có hồ sơ khảo sát ban đầu.</span>
                  <Link href="/quiz" className={BTN_PRIMARY}>
                    Làm khảo sát 2 phút
                  </Link>
                </div>
              ) : (
                <>
                  {assessment.plan && (
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                      <div className="rounded-xl border border-line bg-page p-3">
                        <p className="text-[11px] text-ink-muted">BMI hiện tại</p>
                        <p className="text-lg font-semibold tabular-nums">{assessment.plan.bmi.toFixed(1)}</p>
                      </div>
                      <div className="rounded-xl border border-line bg-page p-3">
                        <p className="text-[11px] text-ink-muted">TDEE</p>
                        <p className="text-lg font-semibold tabular-nums">
                          {Math.round(assessment.plan.tdee)} <span className="text-xs font-normal">kcal</span>
                        </p>
                      </div>
                      <div className="rounded-xl border border-line bg-page p-3">
                        <p className="text-[11px] text-ink-muted">Mục tiêu calo</p>
                        <p className="text-lg font-semibold tabular-nums">
                          {assessment.plan.daily_calorie_target} <span className="text-xs font-normal">kcal</span>
                        </p>
                      </div>
                      <div className="rounded-xl border border-line bg-page p-3">
                        <p className="text-[11px] text-ink-muted">Nước mục tiêu</p>
                        <p className="text-lg font-semibold tabular-nums">
                          {assessment.plan.daily_water_target_ml} <span className="text-xs font-normal">ml</span>
                        </p>
                      </div>
                    </div>
                  )}

                  <form onSubmit={handleRecalibrate} className="grid gap-4 sm:grid-cols-3">
                    <label className="space-y-1.5 text-xs font-medium text-ink-muted">
                      <span>Cân nặng hiện tại (kg)</span>
                      <input
                        type="number"
                        step="0.1"
                        min={30}
                        max={250}
                        required
                        value={currentWeight}
                        onChange={(e) => setCurrentWeight(e.target.value)}
                        className={INPUT_CLASS}
                      />
                    </label>
                    <label className="space-y-1.5 text-xs font-medium text-ink-muted">
                      <span>Cân nặng mục tiêu (kg)</span>
                      <input
                        type="number"
                        step="0.1"
                        min={30}
                        max={250}
                        required
                        value={targetWeight}
                        onChange={(e) => setTargetWeight(e.target.value)}
                        className={INPUT_CLASS}
                      />
                    </label>
                    <label className="space-y-1.5 text-xs font-medium text-ink-muted">
                      <span>Mức độ vận động</span>
                      <select
                        value={activityLevel}
                        onChange={(e) => setActivityLevel(parseActivityLevel(e.target.value))}
                        className={INPUT_CLASS}
                      >
                        {ACTIVITY_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                    </label>

                    <div className="sm:col-span-3 flex flex-wrap items-center justify-between gap-3">
                      {recalStatus ? (
                        <p
                          role="status"
                          className={`text-xs font-medium ${recalStatus.kind === "ok" ? "text-emerald-600 dark:text-emerald-400" : "text-danger"}`}
                        >
                          {recalStatus.text}
                        </p>
                      ) : (
                        <span className="text-xs text-ink-muted">
                          Chiều cao nền: {assessment.height_cm} cm
                        </span>
                      )}
                      <button type="submit" disabled={recalBusy} className={BTN_PRIMARY}>
                        <RefreshCw className="h-4 w-4" aria-hidden />
                        {recalBusy ? "Đang tính lại..." : "Tái hiệu chỉnh lộ trình"}
                      </button>
                    </div>
                  </form>
                </>
              )}
            </section>

            {/* Change password */}
            <section className="rounded-2xl border border-line bg-surface p-5 space-y-4">
              <div className="flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-brand-text" aria-hidden />
                <h2 className="text-base font-semibold">Đổi mật khẩu</h2>
              </div>

              <form onSubmit={handleChangePassword} className="grid gap-4 sm:grid-cols-3">
                <label className="space-y-1.5 text-xs font-medium text-ink-muted">
                  <span>Mật khẩu hiện tại</span>
                  <input
                    type="password"
                    required
                    autoComplete="current-password"
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                    className={INPUT_CLASS}
                  />
                </label>
                <label className="space-y-1.5 text-xs font-medium text-ink-muted">
                  <span>Mật khẩu mới</span>
                  <input
                    type="password"
                    required
                    minLength={8}
                    autoComplete="new-password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    className={INPUT_CLASS}
                  />
                </label>
                <label className="space-y-1.5 text-xs font-medium text-ink-muted">
                  <span>Nhập lại mật khẩu mới</span>
                  <input
                    type="password"
                    required
                    minLength={8}
                    autoComplete="new-password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    className={INPUT_CLASS}
                  />
                </label>

                <div className="sm:col-span-3 flex flex-wrap items-center justify-between gap-3">
                  {pwStatus ? (
                    <p
                      role="status"
                      className={`text-xs font-medium ${pwStatus.kind === "ok" ? "text-emerald-600 dark:text-emerald-400" : "text-danger"}`}
                    >
                      {pwStatus.text}
                    </p>
                  ) : (
                    <span className="text-xs text-ink-muted">Tối thiểu 8 ký tự.</span>
                  )}
                  <button type="submit" disabled={pwBusy} className={BTN_PRIMARY}>
                    {pwBusy ? "Đang cập nhật..." : "Đổi mật khẩu"}
                  </button>
                </div>
              </form>
            </section>
          </>
        )}
      </main>
    </div>
  );
}
