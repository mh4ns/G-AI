import type { Metadata } from "next";
import { ProfileView } from "@/components/profile/ProfileView";

export const metadata: Metadata = {
  title: "Hồ sơ & Tái hiệu chỉnh TDEE | G-AI Coach",
  description: "Quản lý tài khoản, cập nhật cân nặng để tái hiệu chỉnh TDEE và đổi mật khẩu.",
};

export default function ProfilePage() {
  return <ProfileView />;
}
