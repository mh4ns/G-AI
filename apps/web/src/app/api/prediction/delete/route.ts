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
    if (result.status === 401) {
      return NextResponse.json(
        {
          success: false,
          code: "AUTH_REQUIRED",
          error: "Vui lòng đăng nhập để xóa ảnh dự đoán.",
        },
        { status: 401 }
      );
    }
    if (result.status >= 500) {
      return NextResponse.json(
        {
          success: false,
          code: "BACKEND_UNAVAILABLE",
          error: "Không thể kết nối máy chủ lưu trữ dự đoán. Vui lòng thử lại sau.",
        },
        { status: 502 }
      );
    }
    return NextResponse.json(
      {
        success: false,
        code: "JOB_NOT_FOUND",
        error: "Không tìm thấy phiên tạo sinh để xóa (có thể đã hết hạn).",
      },
      { status: 404 }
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
