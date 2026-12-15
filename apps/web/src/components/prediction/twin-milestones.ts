import type { AthleticArchetype } from "@/types/quiz";

export const TWIN_MILESTONE_DAYS = [0, 7, 14, 28] as const;
export type TwinMilestoneDay = (typeof TWIN_MILESTONE_DAYS)[number];
export type TwinMilestoneImageMap = Record<TwinMilestoneDay, string>;

const DEFAULT_STUDIO_PORTRAITS: Record<AthleticArchetype, TwinMilestoneImageMap> = {
  male_strength: {
    0: "/twins/male-day-0.png",
    7: "/twins/male-day-7.png",
    14: "/twins/male-day-14.png",
    28: "/twins/male-day-28.png",
  },
  female_pilates: {
    0: "/twins/female-day-0.png",
    7: "/twins/female-day-7.png",
    14: "/twins/female-day-14.png",
    28: "/twins/female-day-28.png",
  },
};

/** User photos and private prediction links must bypass Next's shared image-optimizer cache. */
export function isPrivateImage(src: string | undefined): boolean {
  return (
    !!src &&
    (src.startsWith("data:") ||
      src.startsWith("/api/v1/prediction/images/") ||
      src.startsWith("/api/prediction/image/"))
  );
}

export interface ResolveTwinMilestonesInput {
  archetype: AthleticArchetype;
  userPhoto?: string | null;
  completedMilestones?: Record<number, string>;
  customMilestones?: string[];
}

export function resolveTwinMilestoneImages({
  archetype,
  userPhoto,
  completedMilestones,
  customMilestones,
}: ResolveTwinMilestonesInput): TwinMilestoneImageMap {
  const defaults = DEFAULT_STUDIO_PORTRAITS[archetype] ?? DEFAULT_STUDIO_PORTRAITS.female_pilates;
  const legacyDay28 =
    customMilestones &&
    (customMilestones.length === 4 ? customMilestones[3] : customMilestones[4] || customMilestones[3]);

  return {
    0: userPhoto || defaults[0],
    7: completedMilestones?.[7] || customMilestones?.[1] || defaults[7],
    14: completedMilestones?.[14] || customMilestones?.[2] || defaults[14],
    28: completedMilestones?.[28] || legacyDay28 || defaults[28],
  };
}

export function resolveActiveMilestoneDay(currentDay: number): TwinMilestoneDay {
  return TWIN_MILESTONE_DAYS.reduce<TwinMilestoneDay>(
    (closest, day) => (Math.abs(day - currentDay) < Math.abs(closest - currentDay) ? day : closest),
    0,
  );
}

export function resolveCompareTarget(activeMilestoneDay: TwinMilestoneDay): {
  day: TwinMilestoneDay;
  title: string;
} {
  const day: TwinMilestoneDay = activeMilestoneDay === 0 ? 28 : activeMilestoneDay;
  const title = day === 7 ? "Tuần 1" : day === 14 ? "Tuần 2" : "Tuần 4 (Mục tiêu)";
  return { day, title };
}

export function formatMilestoneLabel(day: TwinMilestoneDay): string {
  switch (day) {
    case 0:
      return "Khởi điểm";
    case 7:
      return "Tuần 1";
    case 14:
      return "Tuần 2";
    case 28:
      return "Ngày 28";
  }
}
