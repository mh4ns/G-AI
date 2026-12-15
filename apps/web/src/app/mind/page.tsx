import type { Metadata } from "next";
import { MindStudio } from "@/components/mind/MindStudio";

export const metadata: Metadata = {
  title: "Tâm trí, Breathwork & CBT AI | G-AI Coach",
  description: "Bài thở điều hòa 4-4-4-4 / 4-7-8 và chuyên gia đồng hành CBT chống Stress Eating.",
};

export default function MindPage() {
  return <MindStudio />;
}
