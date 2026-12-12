"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Plus, Ruler, Trash2 } from "lucide-react";
import { BackLink, BrandLogo, homeUrl } from "@g-ai/ui";
import type { BodyFatCategory, Gender } from "@g-ai/shared-types";
import {
  api,
  ApiError,
  getSessionUser,
  type ApiBodyMeasurement,
  type ApiUser,
} from "@/lib/api-client";
import { BodyTrendChart } from "./BodyTrendChart";
import { ProgressPhotosSection } from "./ProgressPhotosSection";

const CATEGORY_LABELS: Record<BodyFatCategory, string> = {
  essential: "Mỡ thiết yếu",
  athlete: "Vận động viên",
  fitness: "Săn chắc (Fitness)",
  average: "Trung bình",
  obese: "Cần giảm mỡ",
};

const FOCUS_RING =
  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink";
const INPUT_CLASS =
  "w-full rounded-xl border border-line bg-page px-3.5 py-2.5 text-sm text-ink transition-colors focus:border-brand-text focus:outline-none focus:ring-2 focus:ring-brand/30";
const BTN_PRIMARY =
  `inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-brand-contrast transition-colors hover:bg-brand-soft active:scale-[0.98] disabled:opacity-50 ${FOCUS_RING}`;

function parseGender(value: string): Gender {
  return value === "male" ? "male" : "female";
}

export function BodyDashboard() {
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<ApiUser | null>(null);
  const [measurements, setMeasurements] = useState<ApiBodyMeasurement[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Form state
  const [weightKg, setWeightKg] = useState("");
  const [heightCm, setHeightCm] = useState("");
  const [gender, setGender] = useState<Gender>("female");
  const [neckCm, setNeckCm] = useState("");
  const [waistCm, setWaistCm] = useState("");
  const [hipCm, setHipCm] = useState("");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formStatus, setFormStatus] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const me = await getSessionUser();
        if (!active) return;
        setUser(me);
        if (me) {
          const [list, latestAssessment] = await Promise.all([
            api.body.listMeasurements(30),
            api.quiz.latestAssessment().catch((err) => {
              if (err instanceof ApiError && err.status === 404) return null;
              throw err;
            }),
          ]);
          if (!active) return;
          setMeasurements(list);
          if (latestAssessment) {
            setHeightCm(String(latestAssessment.height_cm));
            setGender(parseGender(latestAssessment.gender));
          }
          if (list[0]) {
            setWeightKg(String(list[0].weight_kg));
          } else if (latestAssessment) {
            setWeightKg(String(latestAssessment.current_weight_kg));
          }
        }
      } catch (err) {
        if (!active) return;
        setLoadError(err instanceof Error ? err.message : "Không thể tải dữ liệu chỉ số cơ thể.");
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const w = Number.parseFloat(weightKg);
    if (!Number.isFinite(w)) {
      setFormStatus({ kind: "err", text: "Vui lòng nhập cân nặng hợp lệ (kg)." });
      return;
    }

    const optNum = (raw: string) => {
      const trimmed = raw.trim();
      if (!trimmed) return undefined;
      const n = Number.parseFloat(trimmed);
      return Number.isFinite(n) ? n : undefined;
    };

    const neck = optNum(neckCm);
    const waist = optNum(waistCm);
    const hip = gender === "female" ? optNum(hipCm) : undefined;
    const height = optNum(heightCm);

    setSubmitting(true);
    setFormStatus(null);
    try {
      const created = await api.body.createMeasurement({
        weight_kg: w,
        neck_cm: neck,
        waist_cm: waist,
        hip_cm: hip,
        height_cm: height,
        gender,
        notes: notes.trim() || undefined,
      });
      setMeasurements((prev) => [created, ...prev]);
      setNotes("");
      setFormStatus({
        kind: "ok",
        text:
          created.body_fat_pct !== null && created.body_fat_category
            ? `Đã lưu: ${created.weight_kg} kg • Mỡ cơ thể ${created.body_fat_pct}% (${CATEGORY_LABELS[created.body_fat_category]}).`
            : `Đã lưu cân nặng ${created.weight_kg} kg.`,
      });
    } catch (err) {
      setFormStatus({
        kind: "err",
        text: err instanceof Error ? err.message : "Không thể lưu số đo.",
      });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete(id: number) {
    try {
      await api.body.deleteMeasurement(id);
      setMeasurements((prev) => prev.filter((item) => item.id !== id));
    } catch (err) {
      setFormStatus({
        kind: "err",
        text: err instanceof Error ? err.message : "Không thể xóa bản ghi.",
      });
    }
  }

  const latest = measurements[0] ?? null;

  return (
    <div className="min-h-screen bg-page text-ink">
      <header className="sticky top-0 z-30 border-b border-line bg-page/85 backdrop-blur-md">
        <div className="mx-auto flex w-full max-w-3xl items-center justify-between gap-3 px-4 py-2.5">
          <div className="flex items-center gap-3">
            <Link href={homeUrl()} aria-label="G-AI – trang chủ" className={`flex shrink-0 items-center rounded-lg ${FOCUS_RING}`}>
              <BrandLogo variant="horizontal" isLight size="sm" />
            </Link>
            <div className="border-l border-line pl-3">
              <h1 className="text-sm font-semibold leading-tight text-ink">Chỉ số Cơ thể</h1>
              <p className="text-xs text-ink-muted">US Navy % mỡ & Nhật ký vóc dáng</p>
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
          <div className="space-y-4" aria-busy="true" aria-label="Đang tải chỉ số cơ thể">
            <div className="h-32 animate-pulse rounded-2xl border border-line bg-surface" />
            <div className="h-56 animate-pulse rounded-2xl border border-line bg-surface" />
          </div>
        )}

        {!loading && loadError && (
          <div role="alert" className="rounded-2xl border border-danger/40 bg-surface p-5 text-sm text-danger">
            {loadError}
          </div>
        )}

        {!loading && !loadError && !user && (
          <section className="rounded-2xl border border-line bg-surface p-6 text-center space-y-4">
            <Ruler className="mx-auto h-8 w-8 text-brand-text" aria-hidden />
            <div className="space-y-1">
              <h2 className="text-lg font-semibold">Đăng nhập để theo dõi % mỡ US Navy</h2>
              <p className="text-sm text-ink-muted">
                Đo % mỡ cơ thể chính xác chỉ với thước dây và lưu biểu đồ tiến độ bảo mật cho riêng bạn.
              </p>
            </div>
            <Link href="/login?next=/body" className={BTN_PRIMARY}>
              Đăng nhập ngay
            </Link>
          </section>
        )}

        {!loading && user && (
          <>
            {/* Summary cards */}
            <section className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <div className="rounded-2xl border border-line bg-surface p-4">
                <p className="text-xs text-ink-muted">Cân nặng gần nhất</p>
                <p className="mt-1 text-2xl font-semibold tabular-nums">
                  {latest ? `${latest.weight_kg.toFixed(1)} kg` : "—"}
                </p>
              </div>
              <div className="rounded-2xl border border-line bg-surface p-4">
                <p className="text-xs text-ink-muted">% Mỡ (US Navy)</p>
                <p className="mt-1 text-2xl font-semibold tabular-nums">
                  {latest?.body_fat_pct !== null && latest?.body_fat_pct !== undefined
                    ? `${latest.body_fat_pct.toFixed(1)}%`
                    : "—"}
                </p>
              </div>
              <div className="col-span-2 sm:col-span-1 rounded-2xl border border-line bg-surface p-4">
                <p className="text-xs text-ink-muted">Phân loại thể trạng</p>
                <p className="mt-1 text-base font-semibold">
                  {latest?.body_fat_category ? CATEGORY_LABELS[latest.body_fat_category] : "Chưa đo thước dây"}
                </p>
              </div>
            </section>

            {/* Form */}
            <section className="rounded-2xl border border-line bg-surface p-5 space-y-4">
              <div>
                <h2 className="text-base font-semibold">Ghi nhận số đo mới</h2>
                <p className="text-xs text-ink-muted">
                  Đo buổi sáng trước khi ăn: cổ dưới yết hầu, eo ngang rốn (Nam) hoặc điểm nhỏ nhất (Nữ), hông ở điểm rộng nhất (Nữ).
                </p>
              </div>

              <form onSubmit={handleSubmit} className="grid gap-4 sm:grid-cols-3">
                <label className="space-y-1.5 text-xs font-medium text-ink-muted">
                  <span>Cân nặng (kg) *</span>
                  <input
                    type="number"
                    step="0.1"
                    min={21}
                    max={399}
                    required
                    value={weightKg}
                    onChange={(e) => setWeightKg(e.target.value)}
                    className={INPUT_CLASS}
                  />
                </label>

                <label className="space-y-1.5 text-xs font-medium text-ink-muted">
                  <span>Chiều cao (cm)</span>
                  <input
                    type="number"
                    step="0.5"
                    min={100}
                    max={250}
                    value={heightCm}
                    onChange={(e) => setHeightCm(e.target.value)}
                    placeholder="VD: 170"
                    className={INPUT_CLASS}
                  />
                </label>

                <label className="space-y-1.5 text-xs font-medium text-ink-muted">
                  <span>Công thức theo giới tính</span>
                  <select
                    value={gender}
                    onChange={(e) => setGender(parseGender(e.target.value))}
                    className={INPUT_CLASS}
                  >
                    <option value="female">Nữ (Cổ + Eo + Hông)</option>
                    <option value="male">Nam (Cổ + Eo)</option>
                  </select>
                </label>

                <label className="space-y-1.5 text-xs font-medium text-ink-muted">
                  <span>Vòng cổ (cm)</span>
                  <input
                    type="number"
                    step="0.1"
                    min={16}
                    max={79}
                    value={neckCm}
                    onChange={(e) => setNeckCm(e.target.value)}
                    placeholder="VD: 34"
                    className={INPUT_CLASS}
                  />
                </label>

                <label className="space-y-1.5 text-xs font-medium text-ink-muted">
                  <span>Vòng eo (cm)</span>
                  <input
                    type="number"
                    step="0.1"
                    min={36}
                    max={219}
                    value={waistCm}
                    onChange={(e) => setWaistCm(e.target.value)}
                    placeholder="VD: 74"
                    className={INPUT_CLASS}
                  />
                </label>

                {gender === "female" ? (
                  <label className="space-y-1.5 text-xs font-medium text-ink-muted">
                    <span>Vòng hông (cm)</span>
                    <input
                      type="number"
                      step="0.1"
                      min={46}
                      max={239}
                      value={hipCm}
                      onChange={(e) => setHipCm(e.target.value)}
                      placeholder="VD: 94"
                      className={INPUT_CLASS}
                    />
                  </label>
                ) : (
                  <label className="space-y-1.5 text-xs font-medium text-ink-muted">
                    <span>Ghi chú</span>
                    <input
                      type="text"
                      maxLength={500}
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      placeholder="VD: Sau 2 tuần tập"
                      className={INPUT_CLASS}
                    />
                  </label>
                )}

                {gender === "female" && (
                  <label className="sm:col-span-3 space-y-1.5 text-xs font-medium text-ink-muted">
                    <span>Ghi chú (tùy chọn)</span>
                    <input
                      type="text"
                      maxLength={500}
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      placeholder="VD: Đo sáng sớm"
                      className={INPUT_CLASS}
                    />
                  </label>
                )}

                <div className="sm:col-span-3 flex flex-wrap items-center justify-between gap-3">
                  {formStatus ? (
                    <p
                      role="status"
                      className={`text-xs font-medium ${formStatus.kind === "ok" ? "text-emerald-600 dark:text-emerald-400" : "text-danger"}`}
                    >
                      {formStatus.text}
                    </p>
                  ) : (
                    <span className="text-xs text-ink-muted">
                      Bỏ trống số đo thước dây nếu chỉ muốn ghi cân nặng.
                    </span>
                  )}
                  <button type="submit" disabled={submitting} className={BTN_PRIMARY}>
                    <Plus className="h-4 w-4" aria-hidden />
                    {submitting ? "Đang tính..." : "Lưu số đo"}
                  </button>
                </div>
              </form>
            </section>

            {/* Trend chart */}
            <section className="rounded-2xl border border-line bg-surface p-5">
              <BodyTrendChart measurements={measurements} />
            </section>

            {/* Progress photos (UC-4.2) */}
            <ProgressPhotosSection />

            {/* History */}
            <section className="rounded-2xl border border-line bg-surface p-5 space-y-3">
              <h2 className="text-base font-semibold">Lịch sử đo ({measurements.length})</h2>
              {measurements.length === 0 ? (
                <p className="text-sm text-ink-muted">Chưa có bản ghi nào. Hãy lưu số đo đầu tiên ở trên.</p>
              ) : (
                <ul className="divide-y divide-line">
                  {measurements.map((m) => (
                    <li key={m.id} className="flex items-center justify-between gap-3 py-3 text-sm">
                      <div className="min-w-0">
                        <p className="font-medium tabular-nums">
                          {m.weight_kg.toFixed(1)} kg
                          {m.body_fat_pct !== null && (
                            <span className="ml-2 text-brand-text">
                              • {m.body_fat_pct.toFixed(1)}%
                              {m.body_fat_category ? ` (${CATEGORY_LABELS[m.body_fat_category]})` : ""}
                            </span>
                          )}
                        </p>
                        <p className="text-xs text-ink-muted">
                          {m.local_date}
                          {m.waist_cm ? ` • Eo ${m.waist_cm}cm` : ""}
                          {m.neck_cm ? ` • Cổ ${m.neck_cm}cm` : ""}
                          {m.hip_cm ? ` • Hông ${m.hip_cm}cm` : ""}
                          {m.notes ? ` • ${m.notes}` : ""}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleDelete(m.id)}
                        aria-label={`Xóa bản ghi ngày ${m.local_date}`}
                        className={`inline-flex h-9 w-9 items-center justify-center rounded-lg text-ink-muted hover:text-danger ${FOCUS_RING}`}
                      >
                        <Trash2 className="h-4 w-4" aria-hidden />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </>
        )}
      </main>
    </div>
  );
}
