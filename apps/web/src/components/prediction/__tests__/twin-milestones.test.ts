import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  formatMilestoneLabel,
  isPrivateImage,
  resolveActiveMilestoneDay,
  resolveCompareTarget,
  resolveTwinMilestoneImages,
} from "../twin-milestones";

describe("twin-milestones", () => {
  it("falls back to archetype studio portraits when no user photo or milestones exist", () => {
    const female = resolveTwinMilestoneImages({ archetype: "female_pilates" });
    assert.deepEqual(female, {
      0: "/twins/female-day-0.png",
      7: "/twins/female-day-7.png",
      14: "/twins/female-day-14.png",
      28: "/twins/female-day-28.png",
    });

    const male = resolveTwinMilestoneImages({ archetype: "male_strength" });
    assert.equal(male[0], "/twins/male-day-0.png");
    assert.equal(male[28], "/twins/male-day-28.png");
  });

  it("prioritizes userPhoto and completedMilestones over legacy customMilestones and defaults", () => {
    const resolved = resolveTwinMilestoneImages({
      archetype: "female_pilates",
      userPhoto: "data:image/jpeg;base64,abc",
      completedMilestones: { 7: "/api/prediction/image/k/7?sig=1" },
      customMilestones: ["d0", "legacy-7", "legacy-14", "legacy-28"],
    });

    assert.equal(resolved[0], "data:image/jpeg;base64,abc");
    assert.equal(resolved[7], "/api/prediction/image/k/7?sig=1");
    assert.equal(resolved[14], "legacy-14");
    assert.equal(resolved[28], "legacy-28");
  });

  it("snaps currentDay to nearest milestone and picks compare target", () => {
    assert.equal(resolveActiveMilestoneDay(0), 0);
    assert.equal(resolveActiveMilestoneDay(5), 7);
    assert.equal(resolveActiveMilestoneDay(12), 14);
    assert.equal(resolveActiveMilestoneDay(25), 28);

    assert.deepEqual(resolveCompareTarget(0), { day: 28, title: "Tuần 4 (Mục tiêu)" });
    assert.deepEqual(resolveCompareTarget(7), { day: 7, title: "Tuần 1" });
    assert.equal(formatMilestoneLabel(14), "Tuần 2");
  });

  it("marks data URLs, backend image routes, and signed prediction links as private images", () => {
    assert.equal(isPrivateImage("data:image/png;base64,xyz"), true);
    assert.equal(isPrivateImage(`/api/v1/prediction/images/${"a".repeat(64)}/28`), true);
    assert.equal(isPrivateImage("/api/prediction/image/abc/28?exp=1&sig=2"), true);
    assert.equal(isPrivateImage("/twins/female-day-0.png"), false);
    assert.equal(isPrivateImage(undefined), false);
  });
});
