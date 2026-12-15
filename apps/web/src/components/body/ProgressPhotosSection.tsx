"use client";

import React, { useEffect, useMemo, useState } from "react";
import { Camera, SlidersHorizontal, Trash2, Upload } from "lucide-react";
import { api, type ApiProgressPhoto, type ProgressPhotoAngle } from "@/lib/api-client";

const ANGLE_LABELS: Record<ProgressPhotoAngle, string> = {
  front: "Chính diện",
  side: "Nghiêng",
  back: "Sau lưng",
};

const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
const FOCUS_RING =
  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink";

export function ProgressPhotosSection() {
  const [photos, setPhotos] = useState<ApiProgressPhoto[]>([]);
  const [loading, setLoading] = useState(true);
  const [filterAngle, setFilterAngle] = useState<ProgressPhotoAngle | "all">("all");
  const [uploadAngle, setUploadAngle] = useState<ProgressPhotoAngle>("front");
  const [uploading, setUploading] = useState(false);
  const [status, setStatus] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  // Before / After comparison state
  const [beforeId, setBeforeId] = useState<number | null>(null);
  const [afterId, setAfterId] = useState<number | null>(null);
  const [splitPct, setSplitPct] = useState(50);

  useEffect(() => {
    let active = true;
    api.body
      .listProgressPhotos(undefined, 60)
      .then((items) => {
        if (!active) return;
        setPhotos(items);
      })
      .catch((err) => {
        if (!active) return;
        setStatus({
          kind: "err",
          text: err instanceof Error ? err.message : "Không thể tải thư viện ảnh tiến độ.",
        });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const filteredPhotos = useMemo(
    () => (filterAngle === "all" ? photos : photos.filter((p) => p.angle === filterAngle)),
    [photos, filterAngle]
  );

  // Auto-pick oldest as Before and newest as After when >= 2 photos exist in current view
  const effectiveBefore = useMemo(() => {
    if (filteredPhotos.length < 2) return null;
    return filteredPhotos.find((p) => p.id === beforeId) ?? filteredPhotos[filteredPhotos.length - 1];
  }, [filteredPhotos, beforeId]);

  const effectiveAfter = useMemo(() => {
    if (filteredPhotos.length < 2) return null;
    return filteredPhotos.find((p) => p.id === afterId) ?? filteredPhotos[0];
  }, [filteredPhotos, afterId]);

  async function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (file.size > MAX_UPLOAD_BYTES) {
      setStatus({ kind: "err", text: "Ảnh vượt quá giới hạn 10MB." });
      return;
    }
    setUploading(true);
    setStatus(null);
    try {
      const created = await api.body.uploadProgressPhoto(file, uploadAngle);
      setPhotos((prev) => [created, ...prev]);
      setStatus({ kind: "ok", text: `Đã lưu ảnh góc ${ANGLE_LABELS[created.angle]} vào kho riêng tư.` });
    } catch (err) {
      setStatus({
        kind: "err",
        text: err instanceof Error ? err.message : "Tải ảnh thất bại.",
      });
    } finally {
      setUploading(false);
    }
  }

  async function handleDelete(id: number) {
    try {
      await api.body.deleteProgressPhoto(id);
      setPhotos((prev) => prev.filter((p) => p.id !== id));
    } catch (err) {
      setStatus({
        kind: "err",
        text: err instanceof Error ? err.message : "Không thể xóa ảnh.",
      });
    }
  }

  return (
    <section className="rounded-2xl border border-line bg-surface p-5 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold flex items-center gap-2">
            <Camera className="h-4 w-4 text-brand-text" aria-hidden />
            Nhật ký ảnh 3 góc (Kho riêng tư)
          </h2>
          <p className="text-xs text-ink-muted">
            Ảnh lưu trữ private theo tài khoản (PNG/JPEG/WebP, tối đa 10MB). Không công khai ra ngoài.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor="progress-upload-angle">
            Chọn góc chụp
          </label>
          <select
            id="progress-upload-angle"
            value={uploadAngle}
            onChange={(e) => {
              const v = e.target.value;
              if (v === "front" || v === "side" || v === "back") setUploadAngle(v);
            }}
            className="min-h-10 rounded-xl border border-line bg-page px-3 py-2 text-xs font-medium text-ink focus:border-brand-text focus:outline-none focus:ring-2 focus:ring-brand/30"
          >
            <option value="front">Chính diện</option>
            <option value="side">Nghiêng</option>
            <option value="back">Sau lưng</option>
          </select>

          <label className="inline-flex min-h-10 cursor-pointer items-center gap-1.5 rounded-xl bg-brand px-3.5 py-2 text-xs font-semibold text-brand-contrast transition-colors hover:bg-brand-soft active:scale-[0.98] focus-within:outline focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-ink">
            <Upload className="h-3.5 w-3.5" aria-hidden />
            {uploading ? "Đang tải..." : "Tải ảnh lên"}
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp"
              disabled={uploading}
              onChange={handleFileChange}
              className="sr-only"
            />
          </label>
        </div>
      </div>

      {status && (
        <p
          role="status"
          className={`text-xs font-medium ${status.kind === "ok" ? "text-emerald-600 dark:text-emerald-400" : "text-danger"}`}
        >
          {status.text}
        </p>
      )}

      {/* Angle filter tabs */}
      <div role="tablist" aria-label="Lọc ảnh theo góc chụp" className="flex flex-wrap gap-2">
        {(["all", "front", "side", "back"] as const).map((tab) => {
          const active = filterAngle === tab;
          return (
            <button
              key={tab}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setFilterAngle(tab)}
              className={`min-h-9 rounded-full px-3 py-1 text-xs font-medium transition-colors ${FOCUS_RING} ${
                active
                  ? "bg-brand text-brand-contrast"
                  : "border border-line bg-page text-ink-muted hover:text-ink"
              }`}
            >
              {tab === "all" ? `Tất cả (${photos.length})` : ANGLE_LABELS[tab]}
            </button>
          );
        })}
      </div>

      {/* Before / After Comparison Slider */}
      {effectiveBefore && effectiveAfter && filteredPhotos.length >= 2 && (
        <div className="space-y-3 rounded-xl border border-line bg-page p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold">
              <SlidersHorizontal className="h-3.5 w-3.5 text-brand-text" aria-hidden />
              So sánh Trước / Sau
            </span>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <select
                aria-label="Chọn ảnh Trước"
                value={effectiveBefore.id}
                onChange={(e) => {
                  const nextBefore = Number(e.target.value);
                  if (nextBefore === effectiveAfter.id) {
                    setAfterId(effectiveBefore.id);
                  }
                  setBeforeId(nextBefore);
                }}
                className="rounded-lg border border-line bg-surface px-2 py-1 text-xs"
              >
                {filteredPhotos.map((p) => (
                  <option key={p.id} value={p.id}>
                    Trước: {p.local_date} ({ANGLE_LABELS[p.angle]})
                  </option>
                ))}
              </select>
              <select
                aria-label="Chọn ảnh Sau"
                value={effectiveAfter.id}
                onChange={(e) => {
                  const nextAfter = Number(e.target.value);
                  if (nextAfter === effectiveBefore.id) {
                    setBeforeId(effectiveAfter.id);
                  }
                  setAfterId(nextAfter);
                }}
                className="rounded-lg border border-line bg-surface px-2 py-1 text-xs"
              >
                {filteredPhotos.map((p) => (
                  <option key={p.id} value={p.id}>
                    Sau: {p.local_date} ({ANGLE_LABELS[p.angle]})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="relative aspect-[3/4] max-h-96 w-full overflow-hidden rounded-xl border border-line bg-surface">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={effectiveAfter.image_url}
              alt={`Ảnh sau ngày ${effectiveAfter.local_date}`}
              className="absolute inset-0 h-full w-full object-cover"
            />
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={effectiveBefore.image_url}
              alt={`Ảnh trước ngày ${effectiveBefore.local_date}`}
              className="absolute inset-0 h-full w-full object-cover"
              style={{ clipPath: `inset(0 ${100 - splitPct}% 0 0)` }}
            />
            <div
              aria-hidden
              className="pointer-events-none absolute inset-y-0 w-0.5 bg-white shadow"
              style={{ left: `${splitPct}%` }}
            />
            <span className="pointer-events-none absolute left-2 top-2 rounded-md bg-black/60 px-2 py-0.5 text-[11px] font-medium text-white">
              Trước · {effectiveBefore.local_date}
            </span>
            <span className="pointer-events-none absolute right-2 top-2 rounded-md bg-black/60 px-2 py-0.5 text-[11px] font-medium text-white">
              Sau · {effectiveAfter.local_date}
            </span>
          </div>

          <label className="block space-y-1">
            <span className="sr-only">Kéo thanh trượt so sánh trước và sau</span>
            <input
              type="range"
              min={5}
              max={95}
              value={splitPct}
              onChange={(e) => setSplitPct(Number(e.target.value))}
              className="w-full accent-brand"
            />
          </label>
        </div>
      )}

      {/* Gallery grid */}
      {loading ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3" aria-busy="true">
          <div className="aspect-[3/4] animate-pulse rounded-xl border border-line bg-page" />
          <div className="aspect-[3/4] animate-pulse rounded-xl border border-line bg-page" />
        </div>
      ) : filteredPhotos.length === 0 ? (
        <p className="rounded-xl border border-dashed border-line p-4 text-sm text-ink-muted">
          Chưa có ảnh tiến độ nào ở góc này. Tải lên ít nhất 2 ảnh để bật thanh trượt so sánh Trước/Sau.
        </p>
      ) : (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {filteredPhotos.map((photo) => (
            <figure
              key={photo.id}
              className="group relative overflow-hidden rounded-xl border border-line bg-page"
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={photo.image_url}
                alt={`Ảnh tiến độ góc ${ANGLE_LABELS[photo.angle]} ngày ${photo.local_date}`}
                loading="lazy"
                className="aspect-[3/4] w-full object-cover"
              />
              <figcaption className="flex items-center justify-between gap-2 px-2.5 py-2 text-xs">
                <div className="min-w-0">
                  <p className="truncate font-medium">{ANGLE_LABELS[photo.angle]}</p>
                  <p className="text-[11px] text-ink-muted">{photo.local_date}</p>
                </div>
                <button
                  type="button"
                  onClick={() => handleDelete(photo.id)}
                  aria-label={`Xóa ảnh ngày ${photo.local_date}`}
                  className={`inline-flex h-8 w-8 items-center justify-center rounded-lg text-ink-muted hover:text-danger ${FOCUS_RING}`}
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden />
                </button>
              </figcaption>
            </figure>
          ))}
        </div>
      )}
    </section>
  );
}
