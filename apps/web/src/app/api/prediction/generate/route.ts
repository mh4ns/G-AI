import { NextRequest, NextResponse, after } from "next/server";
import {
  calculateMilestoneDeltas,
  computePredictionHash,
  GenerationError,
} from "@/lib/prediction-jobs";
import {
  MILESTONE_DAYS,
  MilestoneDay,
  detectImageMimeFromBytes,
} from "@/lib/prediction-storage";
import {
  assessPhoto,
  buildPromptFor,
  generateMilestoneImage,
  providerModelLabel,
  resolveImageProvider,
  withRequestCredentials,
} from "@/lib/image-providers";
import {
  createBackendJob,
  extractAuthHeaders,
  publicJobPayload,
  updateBackendJob,
  uploadBackendMilestoneImage,
} from "@/lib/prediction-backend";

// Three image generations can take a few minutes.
export const maxDuration = 300;
export const runtime = "nodejs";

const MAX_PHOTO_BYTES = 10 * 1024 * 1024;
const isTerminalBackendStatus = (status: number) => status === 401 || status === 404;

export async function POST(req: NextRequest) {
  try {
    const body = await req.json().catch(() => ({}));

    // 1. Verify User Consent
    if (body.consentAccepted !== true) {
      return NextResponse.json(
        {
          success: false,
          code: "CONSENT_REQUIRED",
          error: "Vui lòng xác nhận đồng ý để AI xử lý ảnh thể trạng của bạn.",
        },
        { status: 400 }
      );
    }

    const userPhotoBase64 = body.userPhotoBase64 || null;
    if (!userPhotoBase64 || typeof userPhotoBase64 !== "string") {
      return NextResponse.json(
        {
          success: false,
          code: "MISSING_PHOTO",
          error: "Thiếu ảnh Day 0 của người dùng. Vui lòng tải ảnh lên.",
        },
        { status: 400 }
      );
    }

    // Validate size (< 10MB) & MIME magic bytes
    const mimeMatch = userPhotoBase64.match(/^data:(image\/(jpeg|png|webp));base64,/i);
    if (!mimeMatch) {
      return NextResponse.json(
        {
          success: false,
          code: "INVALID_MIME",
          error: "Định dạng ảnh không hợp lệ. Vui lòng sử dụng tệp JPEG, PNG hoặc WebP.",
        },
        { status: 400 }
      );
    }

    const rawBase64 = userPhotoBase64.slice(mimeMatch[0].length);
    if (rawBase64.length === 0) {
      return NextResponse.json(
        {
          success: false,
          code: "INVALID_MIME",
          error: "Định dạng ảnh không hợp lệ. Vui lòng sử dụng tệp JPEG, PNG hoặc WebP.",
        },
        { status: 400 }
      );
    }

    if (rawBase64.length > 14 * 1024 * 1024) {
      return NextResponse.json(
        {
          success: false,
          code: "FILE_TOO_LARGE",
          error: "Kích thước ảnh vượt quá giới hạn 10MB. Vui lòng thu nhỏ ảnh trước khi gửi.",
        },
        { status: 400 }
      );
    }

    const photoBuffer = Buffer.from(rawBase64, "base64");
    if (photoBuffer.length > MAX_PHOTO_BYTES) {
      return NextResponse.json(
        {
          success: false,
          code: "FILE_TOO_LARGE",
          error: "Kích thước ảnh vượt quá giới hạn 10MB. Vui lòng thu nhỏ ảnh trước khi gửi.",
        },
        { status: 400 }
      );
    }
    const mimeType = detectImageMimeFromBytes(photoBuffer);
    if (!mimeType) {
      return NextResponse.json(
        {
          success: false,
          code: "INVALID_MIME",
          error: "Định dạng ảnh không hợp lệ. Vui lòng sử dụng tệp JPEG, PNG hoặc WebP.",
        },
        { status: 400 }
      );
    }

    const archetype: "female_pilates" | "male_strength" =
      body.archetype === "male_strength" ? "male_strength" : "female_pilates";
    const isMale = archetype === "male_strength";
    const clampKg = (v: unknown, fallback: number) => {
      const n = Number(v);
      return Number.isFinite(n) && n >= 30 && n <= 250 ? n : fallback;
    };
    const weight = clampKg(body.weight, isMale ? 76 : 56);
    const targetWeight = clampKg(body.targetWeight, isMale ? 72 : 50);
    const planSummary =
      typeof body.planSummary === "string" ? body.planSummary.slice(0, 200) : "Standard 4-week kinetic adaptation";

    const configured = resolveImageProvider();
    const provider = configured ? withRequestCredentials(configured, req.headers) : null;
    if (!provider) {
      return NextResponse.json(
        {
          success: false,
          code: "AI_GENERATION_DISABLED",
          error: "Dự đoán từ ảnh của bạn tạm thời chưa bật. Đang hiển thị ảnh minh họa.",
        },
        { status: 503 }
      );
    }

    const milestoneSpecs = calculateMilestoneDeltas(weight, targetWeight, isMale);
    const promptRecord: Record<number, string> = {
      7: buildPromptFor(provider, milestoneSpecs[7]),
      14: buildPromptFor(provider, milestoneSpecs[14]),
      28: buildPromptFor(provider, milestoneSpecs[28]),
    };

    const cacheKey = computePredictionHash(
      rawBase64,
      archetype,
      weight,
      targetWeight,
      planSummary,
      providerModelLabel(provider)
    );

    // 2. Enforce JWT Auth + Per-User DB Rate Limit + Cache Verification on FastAPI
    const authHeaders = extractAuthHeaders(req.headers);
    const created = await createBackendJob(authHeaders, {
      cacheKey,
      detectedGender: isMale ? "male" : "female",
    });

    if (!created.ok) {
      if (created.status === 401) {
        return NextResponse.json(
          {
            success: false,
            code: "AUTH_REQUIRED",
            error: "Vui lòng đăng nhập để tạo ảnh dự đoán từ ảnh thật của bạn.",
          },
          { status: 401 }
        );
      }
      if (created.status === 429) {
        const headers: Record<string, string> = {};
        if (created.retryAfter) headers["Retry-After"] = created.retryAfter;
        return NextResponse.json(
          {
            success: false,
            code: "RATE_LIMITED",
            error: "Bạn đã vượt quá giới hạn tạo ảnh (tối đa 5 lần trong 10 phút). Vui lòng thử lại sau.",
          },
          { status: 429, headers }
        );
      }
      return NextResponse.json(
        {
          success: false,
          code: "BACKEND_UNAVAILABLE",
          error: "Không thể kết nối máy chủ lưu trữ dự đoán. Vui lòng thử lại sau.",
        },
        { status: 502 }
      );
    }

    const job = created.data;
    if (job.cached) {
      return NextResponse.json({
        success: true,
        jobToken: job.jobId,
        ...publicJobPayload(job),
      });
    }

    // 3. Photo Validation & Gender Consistency Check (Vision Intake)
    let assessment: Awaited<ReturnType<typeof assessPhoto>>;
    try {
      assessment = await assessPhoto(provider, rawBase64, mimeType, archetype);
    } catch (assessErr: unknown) {
      const genErr = assessErr instanceof GenerationError ? assessErr : null;
      await updateBackendJob(authHeaders, job.jobId, {
        status: "failed",
        error: {
          code: genErr?.isSafetyFilter ? "CONTENT_SAFETY_VIOLATION" : genErr?.code ?? "ASSESSMENT_ERROR",
          message: genErr?.userMessage ?? "Không thể kiểm tra chất lượng ảnh đầu vào.",
          isSafetyFilter: Boolean(genErr?.isSafetyFilter),
        },
      }).catch(() => {});
      throw assessErr;
    }
    if (!assessment.isValid) {
      await updateBackendJob(authHeaders, job.jobId, {
        status: "failed",
        error: {
          code: "QUALITY_VALIDATION_FAILED",
          message: assessment.errorMessage || "Ảnh không đạt yêu cầu chất lượng.",
          isSafetyFilter: false,
        },
      }).catch(() => {});
      return NextResponse.json(
        {
          success: false,
          code: "QUALITY_VALIDATION_FAILED",
          error: assessment.errorMessage,
        },
        { status: 422 }
      );
    }

    await updateBackendJob(authHeaders, job.jobId, {
      detectedGender: assessment.detectedGender,
      genderMismatchWarning: assessment.genderMismatchWarning ?? null,
    }).catch(() => {});

    const jobId = job.jobId;

    // 4. Background worker persisted to FastAPI/Postgres + Supabase Private Storage
    after(async () => {
      const patchJob = async (
        label: string,
        patch: Parameters<typeof updateBackendJob>[2]
      ): Promise<boolean> => {
        const res = await updateBackendJob(authHeaders, jobId, patch).catch(() => null);
        if (res && !res.ok) {
          console.warn(`[Prediction Job ${jobId}] ${label} failed (${res.status})`);
          if (isTerminalBackendStatus(res.status)) return false;
        }
        return true;
      };

      if (
        !(await patchJob("Mark running", {
          status: "running",
          progress: {
            current: 0,
            total: 3,
            percent: 10,
            stageMessage: "Đang phân tích và khởi tạo vóc dáng mốc Tuần 1...",
          },
        }))
      ) {
        return;
      }

      const completedDays: MilestoneDay[] = [];

      try {
        for (let i = 0; i < MILESTONE_DAYS.length; i++) {
          const day = MILESTONE_DAYS[i];
          const weekNum = day === 7 ? 1 : day === 14 ? 2 : 4;

          if (
            !(await patchJob("Progress update", {
              progress: {
                current: i,
                total: 3,
                percent: Math.round((i / 3) * 90),
                stageMessage: `Đang tạo sinh ảnh Tuần ${weekNum} (${i + 1}/3)...`,
              },
            }))
          ) {
            return;
          }

          const dataUrl = await generateMilestoneImage(provider, rawBase64, mimeType, promptRecord[day]);
          const uploaded = await uploadBackendMilestoneImage(authHeaders, cacheKey, day, dataUrl);
          if (!uploaded.ok) {
            if (isTerminalBackendStatus(uploaded.status) || uploaded.status === 409) {
              console.warn(`[Prediction Job ${jobId}] Aborting after upload status ${uploaded.status}`);
              return;
            }
            throw new GenerationError(
              `Backend image upload failed (${uploaded.status}): ${uploaded.detail ?? ""}`,
              "UPSTREAM"
            );
          }

          completedDays.push(day);
          if (!(await patchJob("Completed-day update", { completedDays: [...completedDays] }))) {
            return;
          }
        }

        await patchJob("Finalize update", {
          status: "done",
          completedDays: [...completedDays],
          progress: {
            current: 3,
            total: 3,
            percent: 100,
            stageMessage: "Đã hoàn thành toàn bộ 3 mốc dự đoán.",
          },
        });
      } catch (err: unknown) {
        console.error(`[Prediction Job ${jobId}] Failed:`, err instanceof Error ? err.message : "unknown error");
        const genErr = err instanceof GenerationError ? err : null;
        await patchJob("Failure update", {
          status: "failed",
          error: {
            code: genErr?.isSafetyFilter ? "CONTENT_SAFETY_VIOLATION" : "GENERATION_ERROR",
            message:
              genErr?.userMessage ??
              "Không thể sinh ảnh dự đoán. Vui lòng kiểm tra lại ảnh chụp và thử lại.",
            isSafetyFilter: Boolean(genErr?.isSafetyFilter),
          },
        });
      }
    });

    return NextResponse.json({
      success: true,
      jobToken: job.jobId,
      ...publicJobPayload({
        ...job,
        detectedGender: assessment.detectedGender,
        genderMismatchWarning: assessment.genderMismatchWarning ?? null,
      }),
    });
  } catch (error: unknown) {
    console.error("[Prediction API] Generate error:", error instanceof Error ? error.message : "unknown error");
    if (error instanceof GenerationError) {
      const status =
        error.code === "SAFETY"
          ? 422
          : error.code === "QUOTA"
            ? 429
            : error.code === "CONFIG"
              ? 503
              : 502;
      return NextResponse.json(
        {
          success: false,
          code: error.code,
          error: error.userMessage,
        },
        { status }
      );
    }
    return NextResponse.json(
      {
        success: false,
        code: "SERVER_ERROR",
        error: "Lỗi xử lý yêu cầu sinh ảnh.",
      },
      { status: 500 }
    );
  }
}
