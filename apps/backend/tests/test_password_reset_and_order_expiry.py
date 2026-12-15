"""Tests for password reset lifecycle and unpaid store order stock expiration (#14)."""

import asyncio
from datetime import datetime, timedelta, timezone
import logging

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


@pytest.mark.asyncio
async def test_password_reset_confirm_atomic_concurrency_and_throttling(client, monkeypatch):
    dispatched: list[str] = []
    monkeypatch.setattr(
        auth_endpoints,
        "dispatch_password_reset_token",
        lambda email, raw_token, expires_at: dispatched.append(raw_token),
    )
    monkeypatch.setattr(settings, "PASSWORD_RESET_MAX_ATTEMPTS_PER_IP", 3)

    await _register(client, "race_user@example.com", "OldPass123!")
    assert (
        await client.post("/api/v1/auth/password-reset/request", json={"email": "race_user@example.com"})
    ).status_code == 202
    raw_token = dispatched[-1]

    # Concurrent confirms with the same token: strictly one succeeds (200) and one fails (400).
    r1, r2 = await asyncio.gather(
        client.post("/api/v1/auth/password-reset/confirm", json={"token": raw_token, "new_password": "NewPassword1!"}),
        client.post("/api/v1/auth/password-reset/confirm", json={"token": raw_token, "new_password": "NewPassword2!"}),
    )
    assert sorted([r1.status_code, r2.status_code]) == [200, 400]

    # Repeated invalid confirm attempts hit per-IP throttling (429 with Retry-After).
    for _ in range(2):
        bad = await client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": "invalid-reset-token-123456", "new_password": "NewPassword3!"},
        )
        assert bad.status_code == 400

    throttled = await client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": "invalid-reset-token-123456", "new_password": "NewPassword3!"},
    )
    assert throttled.status_code == 429
    assert int(throttled.headers["Retry-After"]) >= 1


def test_dispatch_password_reset_token_never_logs_plaintext_and_warns_in_prod(monkeypatch, caplog):
    secret_token = "super-secret-raw-token-value-12345"
    expires = datetime.now(timezone.utc) + timedelta(minutes=30)

    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    with caplog.at_level(logging.INFO, logger="app.api.v1.endpoints.auth"):
        auth_endpoints.dispatch_password_reset_token("alice@example.com", secret_token, expires)
    assert secret_token not in caplog.text
    assert "alice@example.com" not in caplog.text
    assert "a***@example.com" in caplog.text

    caplog.clear()
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    with caplog.at_level(logging.WARNING, logger="app.api.v1.endpoints.auth"):
        auth_endpoints.dispatch_password_reset_token("alice@example.com", secret_token, expires)
    assert secret_token not in caplog.text
    assert any(rec.levelno == logging.WARNING for rec in caplog.records)


@pytest.mark.asyncio
async def test_store_list_user_orders_releases_expired_and_ignores_bool_quantity(client):
    token = await _register(client, "orders_me@example.com", "PassWord123!")
    headers = {"Authorization": f"Bearer {token}"}

    async with async_session_maker() as db:
        db.add(
            Product(
                id="p_bool_guard",
                name="Guard Block",
                subtitle="Foam block",
                category="equipment",
                price=20.0,
                image_front="https://images.unsplash.com/photo-1",
                image_hover="https://images.unsplash.com/photo-2",
                sizes_available=["ONE SIZE"],
                stock_quantity=5,
                is_active=True,
            )
        )
        await db.commit()

    created = await client.post(
        "/api/v1/store/orders",
        json={
            "customer_email": "orders_me@example.com",
            "customer_name": "Buyer",
            "shipping_address": "123 Nguyen Hue, Q1, HCMC",
            "items": [{"product_id": "p_bool_guard", "size": "ONE SIZE", "quantity": 2}],
        },
        headers=headers,
    )
    assert created.status_code == 201
    order_id = created.json()["id"]

    # Insert another expired synthetic order with a boolean quantity (True) -> must NOT restock +1
    async with async_session_maker() as db:
        row = await db.get(Order, order_id)
        assert row is not None
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.add(
            Order(
                id="ORD-BOOLGUARD01",
                customer_email="bool@example.com",
                customer_name="Bool",
                total_amount=0.0,
                shipping_address="Nowhere Street",
                payment_status="pending",
                order_status="awaiting_payment",
                expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
                items=[{"product_id": "p_bool_guard", "size": "ONE SIZE", "quantity": True}],
            )
        )
        await db.commit()

    mine = await client.get("/api/v1/store/orders/me", headers=headers)
    assert mine.status_code == 200
    orders = mine.json()
    assert len(orders) == 1
    assert orders[0]["payment_status"] == "expired"
    assert orders[0]["order_status"] == "cancelled"

    async with async_session_maker() as db:
        product = await db.get(Product, "p_bool_guard")
        assert product is not None
        assert product.stock_quantity == 5  # 3 + 2 restored, NOT 3 + 2 + 1!
