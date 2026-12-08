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
    const status = result.status === 401 ? 401 : 404;
    return NextResponse.json(
      {
        success: false,
        code: status === 401 ? "AUTH_REQUIRED" : "JOB_NOT_FOUND",
        error:
          status === 401
            ? "Vui lòng đăng nhập để xem tiến độ dự đoán ảnh."
            : "Không tìm thấy tác vụ tạo sinh này hoặc tác vụ đã hết hạn.",
      },
      { status }
    );
  }

  return NextResponse.json(
    { success: true, ...publicJobPayload(result.data) },
    { headers: { "Cache-Control": "no-store" } }
  );
}
