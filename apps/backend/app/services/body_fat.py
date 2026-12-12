"""US Navy metric body-fat percentage calculator and ACE categorization (UC-4.1)."""

import math
from dataclasses import dataclass
from typing import Literal, Optional

Gender = Literal["female", "male"]
BodyFatCategory = Literal["essential", "athlete", "fitness", "average", "obese"]

MIN_BODY_FAT_PCT = 2.0
MAX_BODY_FAT_PCT = 75.0


@dataclass(frozen=True)
class BodyFatResult:
    body_fat_pct: float
    category: BodyFatCategory


def classify_body_fat(body_fat_pct: float, gender: Gender) -> BodyFatCategory:
    """ACE body-fat classification thresholds."""
    if gender == "male":
        if body_fat_pct < 6.0:
            return "essential"
        if body_fat_pct < 14.0:
            return "athlete"
        if body_fat_pct < 18.0:
            return "fitness"
        if body_fat_pct < 25.0:
            return "average"
        return "obese"

    if body_fat_pct < 14.0:
        return "essential"
    if body_fat_pct < 21.0:
        return "athlete"
    if body_fat_pct < 25.0:
        return "fitness"
    if body_fat_pct < 32.0:
        return "average"
    return "obese"


def calculate_us_navy_body_fat(
    *,
    gender: Gender,
    height_cm: float,
    neck_cm: float,
    waist_cm: float,
    hip_cm: Optional[float] = None,
) -> BodyFatResult:
    """Computes body-fat % using the Hodgdon-Beckett US Navy metric formula."""
    if height_cm <= 0 or neck_cm <= 0 or waist_cm <= 0:
        raise ValueError("Height, neck, and waist measurements must be positive.")

    if gender == "male":
        diff = waist_cm - neck_cm
        if diff <= 0:
            raise ValueError("Waist measurement must be greater than neck measurement for male US Navy formula.")
        denom = 1.0324 - 0.19077 * math.log10(diff) + 0.15456 * math.log10(height_cm)
    else:
        if hip_cm is None or hip_cm <= 0:
            raise ValueError("Hip measurement is required for female US Navy body-fat calculation.")
        span = waist_cm + hip_cm - neck_cm
        if span <= 0:
            raise ValueError("Waist + hip must be greater than neck measurement for female US Navy formula.")
        denom = 1.29579 - 0.35004 * math.log10(span) + 0.22100 * math.log10(height_cm)

    if denom <= 0:
        raise ValueError("Measurements produce an invalid body-fat denominator.")

    raw_pct = 495.0 / denom - 450.0
    rounded = round(raw_pct, 1)
    if rounded < MIN_BODY_FAT_PCT or rounded > MAX_BODY_FAT_PCT:
        raise ValueError(
            f"Computed body fat ({rounded}%) is outside physiological bounds ({MIN_BODY_FAT_PCT}%–{MAX_BODY_FAT_PCT}%)."
        )

    return BodyFatResult(body_fat_pct=rounded, category=classify_body_fat(rounded, gender))
