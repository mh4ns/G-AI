"""Tests for password reset lifecycle and unpaid store order stock expiration (#14)."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.api.v1.endpoints import auth as auth_endpoints
from app.core.config import settings
from app.core.database import async_session_maker
from app.models import Order, PasswordResetToken, Product
from app.services import store as store_service


async def _register(client, email: str, password: str = "OldPass123!"):
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Reset Tester"},
    )
    assert res.status_code == 201, res.text
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_password_reset_flow_revokes_sessions_and_blocks_reuse(client, monkeypatch):
    dispatched: list[tuple[str, str]] = []
    monkeypatch.setattr(
        auth_endpoints,
        "dispatch_password_reset_token",
        lambda email, raw_token, expires_at: dispatched.append((email, raw_token)),
    )

    old_token = await _register(client, "reset_user@example.com", "OldPass123!")
    assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_token}"})).status_code == 200

    # Non-existent email returns identical 202 (no email enumeration) and dispatches nothing
    unknown = await client.post("/api/v1/auth/password-reset/request", json={"email": "nobody@example.com"})
    assert unknown.status_code == 202
    assert len(dispatched) == 0

    # Existing email returns 202 and dispatches a single-use token (stored only as hash)
    req = await client.post("/api/v1/auth/password-reset/request", json={"email": "reset_user@example.com"})
    assert req.status_code == 202
    assert len(dispatched) == 1
    _, raw_token = dispatched[0]

    async with async_session_maker() as db:
        row = await db.scalar(select(PasswordResetToken))
        assert row is not None
        assert row.token_hash != raw_token
        assert len(row.token_hash) == 64

    # Confirm reset updates password and revokes old JWT
    confirm = await client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": "NewStrongPass456!"},
    )
    assert confirm.status_code == 200

    # Old session JWT is revoked (token_version incremented)
    assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_token}"})).status_code == 401

    # Token cannot be reused
    reuse = await client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": "AnotherPass789!"},
    )
    assert reuse.status_code == 400

    # New password works for login
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "reset_user@example.com", "password": "NewStrongPass456!"},
    )
    assert login.status_code == 200


@pytest.mark.asyncio
async def test_password_reset_rejects_expired_token_and_throttles(client, monkeypatch):
    dispatched: list[str] = []
    monkeypatch.setattr(
        auth_endpoints,
        "dispatch_password_reset_token",
        lambda email, raw_token, expires_at: dispatched.append(raw_token),
    )
    monkeypatch.setattr(settings, "PASSWORD_RESET_MAX_ATTEMPTS_PER_EMAIL", 2)

    await _register(client, "expire_user@example.com", "OldPass123!")

    r1 = await client.post("/api/v1/auth/password-reset/request", json={"email": "expire_user@example.com"})
    r2 = await client.post("/api/v1/auth/password-reset/request", json={"email": "expire_user@example.com"})
    r3 = await client.post("/api/v1/auth/password-reset/request", json={"email": "expire_user@example.com"})
    assert r1.status_code == 202
    assert r2.status_code == 202
    assert r3.status_code == 429
    assert int(r3.headers["retry-after"]) >= 1

    # Force latest token to be expired
    latest_token = dispatched[-1]
    async with async_session_maker() as db:
        row = await db.scalar(select(PasswordResetToken))
        assert row is not None
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        await db.commit()

    confirm = await client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": latest_token, "new_password": "NewStrongPass456!"},
    )
    assert confirm.status_code == 400


@pytest.mark.asyncio
async def test_store_expired_unpaid_order_releases_stock(client):
    async with async_session_maker() as db:
        db.add(
            Product(
                id="p_expire_test",
                name="Test Mat",
                subtitle="Grip mat",
                category="equipment",
                price=45.0,
                image_front="https://images.unsplash.com/photo-1",
                image_hover="https://images.unsplash.com/photo-2",
                sizes_available=["ONE SIZE"],
                stock_quantity=5,
                is_active=True,
            )
        )
        await db.commit()

    # Place order reserving 3 units -> stock drops to 2 and expires_at is set
    res = await client.post(
        "/api/v1/store/orders",
        json={
            "customer_email": "buyer@example.com",
            "customer_name": "Buyer",
            "shipping_address": "123 Nguyen Hue, Q1, HCMC",
            "items": [{"product_id": "p_expire_test", "size": "ONE SIZE", "quantity": 3}],
        },
    )
    assert res.status_code == 201, res.text
    order_data = res.json()
    assert order_data["expires_at"] is not None

    async with async_session_maker() as db:
        product = await db.get(Product, "p_expire_test")
        assert product is not None and product.stock_quantity == 2
        order_row = await db.get(Order, order_data["id"])
        assert order_row is not None
        order_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        await db.commit()

    # Fetching product automatically releases expired stock back to 5
    get_prod = await client.get("/api/v1/store/products/p_expire_test")
    assert get_prod.status_code == 200
    assert get_prod.json()["stock_quantity"] == 5

    async with async_session_maker() as db:
        order_row = await db.get(Order, order_data["id"])
        assert order_row is not None
        assert order_row.payment_status == "expired"
        assert order_row.order_status == "cancelled"

        # Paid orders are never released even if expires_at is in the past
        order_row.payment_status = "paid"
        order_row.order_status = "processing"
        await db.commit()
        released = await store_service.release_expired_orders(db)
        assert released == 0
