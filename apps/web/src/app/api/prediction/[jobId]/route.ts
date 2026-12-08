import { NextRequest, NextResponse } from "next/server";
import { extractAuthHeaders, getBackendJob, publicJobPayload } from "@/lib/prediction-backend";

export async function GET(request: NextRequest, context: { params: Promise<{ jobId: string }> }) {
  const { jobId } = await context.params;
  if (!jobId) {
    return NextResponse.json(
      {
        success: false,
        code: "JOB_NOT_FOUND",
        error: "Không tìm thấy tác vụ tạo sinh này hoặc tác vụ đã hết hạn.",
      },
      { status: 404 }
    );
  }

  const result = await getBackendJob(extractAuthHeaders(request.headers), jobId);
  if (!result.ok) {
    if (result.status === 401) {
      return NextResponse.json(
        {
          success: false,
          code: "AUTH_REQUIRED",
          error: "Vui lòng đăng nhập để xem tiến độ dự đoán ảnh.",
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
        error: "Không tìm thấy tác vụ tạo sinh này hoặc tác vụ đã hết hạn.",
      },
      { status: 404 }
    );
  }

  return NextResponse.json(
    { success: true, ...publicJobPayload(result.data) },
    { headers: { "Cache-Control": "no-store" } }
  );
}
