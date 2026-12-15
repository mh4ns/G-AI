import uuid
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import PersonalizedPlan, QuizAssessment
from app.schemas.quiz import HEALTHY_BMI_MIN, QuizRecalibrateRequest, QuizSubmitRequest
from app.services.plan_calculator import AGE_GROUP_MIDPOINTS, PlanInputs, calculate_plan


def age_group_for(age: int) -> str:
    if age < 30:
        return "18-29"
    if age < 40:
        return "30-39"
    if age < 50:
        return "40-49"
    return "50+"


async def submit_quiz(
    db: AsyncSession,
    payload: QuizSubmitRequest,
    *,
    user_id: Optional[int] = None,
) -> QuizAssessment:
    age = payload.age if payload.age is not None else AGE_GROUP_MIDPOINTS[payload.age_group]
    age_group = payload.age_group or age_group_for(age)
    is_male = payload.archetype == "male_strength" or payload.gender == "male"

    metrics = calculate_plan(
        PlanInputs(
            is_male=is_male,
            age=age,
            height_cm=payload.height_cm,
            current_weight_kg=payload.current_weight_kg,
            target_weight_kg=payload.target_weight_kg,
            activity_level=payload.activity_level,
        )
    )

    if user_id is not None:
        # Only the newest plan is active for a user.
        previous = await db.scalars(
            select(PersonalizedPlan).where(
                PersonalizedPlan.user_id == user_id, PersonalizedPlan.is_active.is_(True)
            )
        )
        for plan in previous:
            plan.is_active = False

    assessment = QuizAssessment(
        user_id=user_id,
        session_id=payload.session_id,
        age=age,
        age_group=age_group,
        gender=payload.gender,
        height_cm=payload.height_cm,
        current_weight_kg=payload.current_weight_kg,
        target_weight_kg=payload.target_weight_kg,
        activity_level=payload.activity_level,
        primary_goal=payload.primary_goal,
        focus_areas=payload.focus_areas,
        obstacles=payload.obstacles,
        fitness_level=payload.fitness_level,
    )
    db.add(assessment)
    await db.flush()

    db.add(
        PersonalizedPlan(
            assessment_id=assessment.id,
            user_id=user_id,
            bmi=metrics.bmi,
            bmr=metrics.bmr,
            tdee=metrics.tdee,
            daily_calorie_target=metrics.daily_calorie_target,
            daily_water_target_ml=metrics.daily_water_target_ml,
            estimated_duration_weeks=metrics.estimated_weeks,
            projected_weight_milestones=metrics.projected_milestones,
            focus_routine="Calisthenics & Strength" if is_male else "Pilates Core & Posture",
            recommended_diet_type="Balanced, protein-forward whole foods",
            is_active=True,
        )
    )
    await db.commit()

    result = await db.execute(
        select(QuizAssessment).where(QuizAssessment.id == assessment.id).options(selectinload(QuizAssessment.plan))
    )
    return result.scalar_one()


async def get_active_plan(db: AsyncSession, user_id: int) -> Optional[PersonalizedPlan]:
    return await db.scalar(
        select(PersonalizedPlan)
        .where(PersonalizedPlan.user_id == user_id, PersonalizedPlan.is_active.is_(True))
        .order_by(PersonalizedPlan.created_at.desc(), PersonalizedPlan.id.desc())
        .limit(1)
    )


async def get_latest_assessment(db: AsyncSession, user_id: int) -> Optional[QuizAssessment]:
    return await db.scalar(
        select(QuizAssessment)
        .where(QuizAssessment.user_id == user_id)
        .options(selectinload(QuizAssessment.plan))
        .order_by(QuizAssessment.created_at.desc(), QuizAssessment.id.desc())
        .limit(1)
    )


async def recalibrate_plan(
    db: AsyncSession,
    *,
    user_id: int,
    payload: QuizRecalibrateRequest,
) -> Optional[QuizAssessment]:
    """Recomputes TDEE and milestones from the user's latest assessment plus updated inputs."""
    latest = await get_latest_assessment(db, user_id)
    if latest is None:
        return None

    height_cm = payload.height_cm if payload.height_cm is not None else latest.height_cm
    current_weight_kg = (
        payload.current_weight_kg if payload.current_weight_kg is not None else latest.current_weight_kg
    )
    target_weight_kg = (
        payload.target_weight_kg if payload.target_weight_kg is not None else latest.target_weight_kg
    )
    age = payload.age if payload.age is not None else (latest.age or AGE_GROUP_MIDPOINTS.get(latest.age_group, 30))
    activity_level = payload.activity_level if payload.activity_level is not None else latest.activity_level
    primary_goal = payload.primary_goal if payload.primary_goal is not None else latest.primary_goal

    floor_kg = HEALTHY_BMI_MIN * (height_cm / 100) ** 2
    if target_weight_kg < floor_kg:
        raise ValueError(
            f"target_weight_kg must be at least {floor_kg:.1f} kg (BMI {HEALTHY_BMI_MIN}) for this height"
        )

    submit_payload = QuizSubmitRequest(
        session_id=f"recal-{uuid.uuid4()}",
        gender=latest.gender if latest.gender in ("female", "male") else "female",
        age=age,
        age_group=age_group_for(age),
        height_cm=height_cm,
        current_weight_kg=current_weight_kg,
        target_weight_kg=target_weight_kg,
        activity_level=activity_level,
        primary_goal=primary_goal,
        focus_areas=list(latest.focus_areas or []),
        obstacles=list(latest.obstacles or []),
        fitness_level=latest.fitness_level or "beginner",
    )
    return await submit_quiz(db, submit_payload, user_id=user_id)
