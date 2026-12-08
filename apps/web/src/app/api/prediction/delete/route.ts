import { NextRequest, NextResponse } from "next/server";
import { deleteBackendJob, extractAuthHeaders } from "@/lib/prediction-backend";

/**
 * Deletes a signed-in user's generated images and durable job on FastAPI.
 */
export async function DELETE(request: NextRequest) {
  const body = await request.json().catch(() => ({}));
  const jobId = typeof body.jobId === "string" ? body.jobId : "";
  if (!jobId) {
    return NextResponse.json(
      {
        success: false,
        code: "JOB_NOT_FOUND",
        error: "Không tìm thấy phiên tạo sinh để xóa (có thể đã hết hạn).",
      },
      { status: 404 }
    );
  }

  const result = await deleteBackendJob(extractAuthHeaders(request.headers), jobId);
  if (!result.ok) {
    const status = result.status === 401 ? 401 : 404;
    return NextResponse.json(
      {
        success: false,
        code: status === 401 ? "AUTH_REQUIRED" : "JOB_NOT_FOUND",
        error:
          status === 401
            ? "Vui lòng đăng nhập để xóa ảnh dự đoán."
            : "Không tìm thấy phiên tạo sinh để xóa (có thể đã hết hạn).",
      },
      { status }
    );
  }

  return NextResponse.json({
    success: true,
    message: "Ảnh dự đoán và phiên tạo sinh đã được xóa khỏi máy chủ.",
  });
}

export async function POST(request: NextRequest) {
  return DELETE(request);
}
