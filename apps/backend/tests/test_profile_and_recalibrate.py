import pytest


async def _register(client, email: str, full_name: str = "Minh Anh"):
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": full_name},
    )
    assert res.status_code == 201
    return res.json()


async def _submit_baseline(client, current_weight_kg: float = 72.0, target_weight_kg: float = 65.0):
    res = await client.post(
        "/api/v1/quiz/submit",
        json={
            "session_id": "baseline-session-1234",
            "archetype": "male_strength",
            "gender": "male",
            "age": 28,
            "height_cm": 175.0,
            "current_weight_kg": current_weight_kg,
            "target_weight_kg": target_weight_kg,
            "activity_level": "moderately_active",
            "primary_goal": "lose_fat",
            "focus_areas": ["abs", "chest"],
            "obstacles": ["busy_schedule"],
            "fitness_level": "intermediate",
        },
    )
    assert res.status_code == 201
    return res.json()


@pytest.mark.asyncio
async def test_patch_me_updates_name_and_timezone(client):
    await _register(client, "profile-ok@example.com")

    res = await client.patch(
        "/api/v1/auth/me",
        json={"full_name": "Nguyen Minh", "timezone": "UTC"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["full_name"] == "Nguyen Minh"
    assert body["timezone"] == "UTC"

    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["full_name"] == "Nguyen Minh"
    assert me.json()["timezone"] == "UTC"


@pytest.mark.asyncio
async def test_patch_me_validation_and_auth(client):
    # Unauthenticated
    unauth = await client.patch("/api/v1/auth/me", json={"full_name": "Guest"})
    assert unauth.status_code == 401

    await _register(client, "profile-val@example.com")
    # Empty body
    empty = await client.patch("/api/v1/auth/me", json={})
    assert empty.status_code == 422

    # Invalid timezone
    bad_tz = await client.patch("/api/v1/auth/me", json={"timezone": "Mars/Olympus"})
    assert bad_tz.status_code == 422


@pytest.mark.asyncio
async def test_recalibrate_plan_updates_tdee_and_deactivates_old_plan(client):
    await _register(client, "recal-ok@example.com")

    # No baseline yet -> 404
    no_base = await client.post("/api/v1/quiz/recalibrate", json={"current_weight_kg": 70.0})
    assert no_base.status_code == 404

    latest_none = await client.get("/api/v1/quiz/assessments/latest")
    assert latest_none.status_code == 404

    first = await _submit_baseline(client, current_weight_kg=80.0, target_weight_kg=68.0)
    first_plan_id = first["plan"]["id"]
    first_tdee = first["plan"]["tdee"]

    recal = await client.post(
        "/api/v1/quiz/recalibrate",
        json={"current_weight_kg": 71.0, "activity_level": "lightly_active"},
    )
    assert recal.status_code == 201
    recal_body = recal.json()
    assert recal_body["current_weight_kg"] == 71.0
    assert recal_body["activity_level"] == "lightly_active"
    assert recal_body["plan"]["id"] != first_plan_id
    assert recal_body["plan"]["is_active"] is True
    assert recal_body["plan"]["tdee"] < first_tdee

    # Active plan endpoint reflects recalibrated plan
    active = await client.get("/api/v1/quiz/plans/me")
    assert active.status_code == 200
    assert active.json()["id"] == recal_body["plan"]["id"]

    # Latest assessment endpoint returns recalibrated assessment
    latest = await client.get("/api/v1/quiz/assessments/latest")
    assert latest.status_code == 200
    assert latest.json()["id"] == recal_body["id"]


@pytest.mark.asyncio
async def test_recalibrate_rejects_underweight_target_and_requires_auth(client):
    unauth = await client.post("/api/v1/quiz/recalibrate", json={"current_weight_kg": 65.0})
    assert unauth.status_code == 401

    await _register(client, "recal-bmi@example.com")
    await _submit_baseline(client, current_weight_kg=72.0, target_weight_kg=65.0)

    # Height 175cm -> BMI 18.5 floor is ~56.7 kg; 45 kg must be rejected with 422
    bad = await client.post("/api/v1/quiz/recalibrate", json={"target_weight_kg": 45.0})
    assert bad.status_code == 422
