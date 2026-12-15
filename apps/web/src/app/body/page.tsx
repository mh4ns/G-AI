import type { Metadata } from "next";
import { BodyDashboard } from "@/components/body/BodyDashboard";

export const metadata: Metadata = {
  title: "Chỉ số Cơ thể & US Navy % Mỡ | G-AI Coach",
  description: "Đo % mỡ cơ thể bằng thước dây theo công thức US Navy và theo dõi biểu đồ xu hướng.",
};

export default function BodyPage() {
  return <BodyDashboard />;
}
