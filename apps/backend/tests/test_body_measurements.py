import pytest

from app.services.body_metrics import _classify_ace_body_fat, calculate_us_navy_body_fat


def test_us_navy_male_and_female_accuracy_and_categories():
    # Male: height 178 cm, neck 38 cm, waist 85 cm -> ~15.8% (fitness)
    male_pct, male_cat = calculate_us_navy_body_fat(
        gender="male", height_cm=178.0, neck_cm=38.0, waist_cm=85.0
    )
    assert 14.0 <= male_pct <= 18.0
    assert male_cat == "fitness"

    # Female: height 165 cm, neck 32 cm, waist 70 cm, hip 95 cm -> ~23.5% (fitness)
    female_pct, female_cat = calculate_us_navy_body_fat(
        gender="female", height_cm=165.0, neck_cm=32.0, waist_cm=70.0, hip_cm=95.0
    )
    assert 21.0 <= female_pct <= 25.0
    assert female_cat == "fitness"

    # Boundary category checks
    assert _classify_ace_body_fat("male", 5.5) == "essential"
    assert _classify_ace_body_fat("male", 12.0) == "athlete"
    assert _classify_ace_body_fat("male", 20.0) == "average"
    assert _classify_ace_body_fat("male", 28.0) == "obese"
    assert _classify_ace_body_fat("female", 13.0) == "essential"
    assert _classify_ace_body_fat("female", 19.0) == "athlete"
    assert _classify_ace_body_fat("female", 29.0) == "average"
    assert _classify_ace_body_fat("female", 35.0) == "obese"


def test_us_navy_rejects_invalid_geometry():
    # Male waist <= neck
    with pytest.raises(ValueError, match="waist_cm"):
        calculate_us_navy_body_fat(gender="male", height_cm=175.0, neck_cm=40.0, waist_cm=40.0)

    # Female missing hip
    with pytest.raises(ValueError, match="hip_cm"):
        calculate_us_navy_body_fat(gender="female", height_cm=165.0, neck_cm=32.0, waist_cm=70.0, hip_cm=None)


async def _register(client, email: str):
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": "Body Tester"},
    )
    assert res.status_code == 201


@pytest.mark.asyncio
async def test_body_measurements_crud_and_isolation(client):
    # Unauthenticated -> 401
    assert (await client.get("/api/v1/body/measurements")).status_code == 401
    assert (await client.post("/api/v1/body/measurements", json={"weight_kg": 70.0})).status_code == 401

    await _register(client, "body-u1@example.com")

    # Weight-only entry succeeds without tape measurements
    w_only = await client.post("/api/v1/body/measurements", json={"weight_kg": 72.5, "notes": "Morning"})
    assert w_only.status_code == 201
    assert w_only.json()["body_fat_pct"] is None

    # Tape measurement with explicit height & gender computes US Navy BF%
    with_tape = await client.post(
        "/api/v1/body/measurements",
        json={
            "weight_kg": 72.0,
            "neck_cm": 38.0,
            "waist_cm": 85.0,
            "height_cm": 178.0,
            "gender": "male",
        },
    )
    assert with_tape.status_code == 201
    body = with_tape.json()
    assert body["body_fat_pct"] is not None
    assert body["body_fat_category"] == "fitness"
    m_id = body["id"]

    # Invalid tape geometry -> 422
    bad = await client.post(
        "/api/v1/body/measurements",
        json={
            "weight_kg": 72.0,
            "neck_cm": 45.0,
            "waist_cm": 40.0,
            "height_cm": 178.0,
            "gender": "male",
        },
    )
    assert bad.status_code == 422

    # List returns both entries
    listed = await client.get("/api/v1/body/measurements")
    assert listed.status_code == 200
    assert len(listed.json()) == 2

    # Cross-user isolation: second user cannot see or delete u1's measurement
    await client.post("/api/v1/auth/logout")
    await _register(client, "body-u2@example.com")
    assert (await client.get("/api/v1/body/measurements")).json() == []
    assert (await client.delete(f"/api/v1/body/measurements/{m_id}")).status_code == 404

    # Original user can delete own measurement
    await client.post("/api/v1/auth/logout")
    await client.post(
        "/api/v1/auth/login",
        json={"email": "body-u1@example.com", "password": "Password123!"},
    )
    assert (await client.delete(f"/api/v1/body/measurements/{m_id}")).status_code == 204
    assert len((await client.get("/api/v1/body/measurements")).json()) == 1
