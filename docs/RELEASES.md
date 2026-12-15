# G-AI — Quy trình Release & Chiến lược Phát hành ("Release bọc Sprint")

> **Tài liệu liên quan:** [Sprint Development Roadmap](superpowers/specs/2026-11-12-sprint-roadmap-design.md) · [CHANGELOG.md](../CHANGELOG.md) · [AGENTS.md](../AGENTS.md)  
> **Mô hình áp dụng:** Quản lý hai tầng (**Release** bọc ngoài **Sprint**), phát triển theo hướng Trunk-based trên `main`.

---

## 1. Tổng quan mô hình "Release bọc Sprint"

G-AI áp dụng kiến trúc quản lý **hai tầng tách biệt nhịp độ thực thi và ranh giới phát hành**:

1. **Tầng trong — Sprint (Nhịp độ 2 tuần/Sprint):**
   - Dùng cho thực thi kỹ thuật hằng ngày, chia nhỏ đầu việc qua GitHub Issues, mở PR và chạy Code Review / Codebase Review theo [docs/agents/team.md](agents/team.md).
   - Tuân thủ kế hoạch thực thi từ [docs/superpowers/specs/2026-11-12-sprint-roadmap-design.md](superpowers/specs/2026-11-12-sprint-roadmap-design.md) (Sprint 0 → Sprint 5+).
2. **Tầng ngoài — Release (Ranh giới sản phẩm & triển khai):**
   - Gom một hoặc nhiều Sprint đã ổn định thành một **Release** có giá trị sản phẩm trọn vẹn, gắn **SemVer Git tag** (`vX.Y.Z`), cập nhật [CHANGELOG.md](../CHANGELOG.md), đóng **GitHub Milestone**, và khóa tính tương thích xuyên suốt toàn bộ pipeline.
   - Tránh việc gắn tag/release rời rạc sau mỗi Sprint nhỏ khi DB schema, OpenAPI contract hoặc luồng End-to-End chưa khép kín một chặng sản phẩm.

### Vì sao chọn mô hình hai tầng?
- **Đồng bộ xuyên tầng (Cross-stack Alignment):** Một tính năng của G-AI đi qua nhiều workspace (`apps/hub`, `apps/site`, `apps/web`, `packages/ui`, `packages/shared-types`, `apps/backend`). Release đảm bảo migration Alembic, OpenAPI contract và frontend UI khớp nhau tại một mốc cố định.
- **Dễ kiểm soát rủi ro & Rollback:** Nếu cần vá lỗi khẩn cấp trên production, chỉ mở nhánh `hotfix/*` từ Release tag đang chạy (`v0.1.0` → `v0.1.1`) thay vì kéo theo các thay đổi dở dang của Sprint kế tiếp.

---

## 2. Ranh giới Kiến trúc & Pipeline qua từng Release

Mọi Release đều phải giữ toàn vẹn chuỗi pipeline đầu-cuối (End-to-End) của hệ sinh thái G-AI:

```mermaid
flowchart LR
    C["Client (Web: hub/site/web · Mobile: apps/mobile)"] -->|"/api/v1/* (Same-origin cookie / Bearer JWT)"| P["Next.js Proxy (apps/web, apps/site)"]
    P -->|"HTTP/JSON + OpenAPI v1"| B["FastAPI Backend (apps/backend)"]
    B -->|"Async SQLAlchemy 2.0 + Alembic"| DB["PostgreSQL / SQLite + RLS"]
    B -->|"Signed URLs / Private Bucket"| ST["Supabase Storage (Private)"]
    C -.->|"Contract & Parity"| SH["packages/shared-types (backend-v1.json, plan-vectors.json)"]
    CI["CI/CD (GitHub Actions · Vercel · Render)"] -.->|"Gate: pytest, alembic check, build, Playwright e2e"| C
    CI -.->|"Gate: OpenAPI & Security checks"| B
```

### Phạm vi khóa ổn định (Pipeline Lock) theo từng Release

| Release | Thành phần Pipeline được khóa & đảm bảo tương thích |
| :--- | :--- |
| **Release 0 (`v0.1.0`)** | Khóa trọn vẹn Web Core trên 3 Next.js apps (`hub`, `site`, `web`), proxy `/api/v1/*`, FastAPI + Alembic migrations (`FoodItem`, `MealLog`, `BodyMeasurement`, `ProgressPhoto`, `CbtSession`, `CbtMessage`, `PasswordResetToken`, `PredictionJob`), Supabase Private Storage cho ảnh tiến độ & Digital Twin, và OpenAPI contract `backend-v1.json` / `plan-vectors.json`. |
| **Release 1 (`v1.0.0`)** | Khóa thêm lớp Monetization (`Stripe Checkout`, `Stripe-Signature` webhook idempotent, bảng `subscriptions`, `User.is_premium`), Video Workout Player + Web Audio API Audio Ducking, và Production Hardening (CSP, CORS, cookie flags, Vercel/Render deploy). |
| **Release 2 (`v2.0.0`)** | Khóa hợp đồng Bearer JWT + refresh flow cho `apps/mobile` (Expo/React Native), Push Notifications, Mobile Camera Pose + Barcode Scanner và đồng bộ Apple/Google IAP vào cùng bảng `subscriptions`. |
| **Release 3 (`v3.0.0`)** | Mở rộng pipeline sang BLE/IoT telemetry ingestion, streaming audio/voice latency thấp cho AI Voice Companion và Computer Vision meal scanning. |

---

## 3. Ma trận Release tổng thể (Release Matrix)

| Release | SemVer Tag | Sprints bao gồm | Phạm vi chính (Key Scope) | Tác động Pipeline & DB | Trạng thái |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Release 0** — *Web Core* | `v0.1.0` | `Sprint 0` + `Hardening` + `Sprint 1` + `Sprint 2` | Hệ sinh thái Web Hardware-Free hoàn chỉnh: Hub, Brand/Store, Quiz Dual-Archetype, AI Digital Twin (Backend + Private Storage), Today (Nutrition, Fasting, Streak), Profile + TDEE Recalibration (`UC-1.3`), Body (US Navy + 3-angle Progress Photos), Mind (Visual Breathwork + CBT AI Companion AEAD), Forgot/Reset Password. Loại trừ Stripe/VIP và Mobile app. | Mở rộng schema Postgres/Alembic (Nutrition, Fasting, Body, Mind, Password Reset, Digital Twin); đồng bộ OpenAPI `backend-v1.json`, RLS policies và Supabase Private Storage. | **Ready for merge to `main`** *(trên nhánh `feat/s1-s2-profile-body-mind`)* |
| **Release 1** — *Web Production & Monetization* | `v1.0.0` | `Sprint 3` | `UC-2.1` Video Workout Player + Web Audio API Audio Ducking; `UC-7.1` Stripe Checkout & Webhook (đơn hàng Store + gói VIP `subscriptions` / `is_premium`); Digital Twin VIP quota/paywall; kiểm thử E2E đầy đủ & Production Hardening (CSP/CORS/deploy verification). | Thêm endpoints `/api/v1/payments/*`, bảng `subscriptions`, cột/cờ `is_premium`, xác thực webhook chữ ký & idempotency key; cập nhật cấu hình bảo mật production trên Vercel/Render. | **Planned** |
| **Release 2** — *Mobile App (`apps/mobile`)* | `v2.0.0` | `Sprint 4` + `Sprint 5` | **Sprint 4:** Khởi tạo Expo/React Native, SecureStore JWT Bearer, đồng bộ Auth/Quiz/Today/Nutrition/Fasting, Expo Push Notifications.<br>**Sprint 5:** Mobile Camera Pose + Audio Ducking (`UC-2.4`), ML Kit/Expo Camera Barcode Scanner (`UC-3.1`), Mobile IAP đồng bộ `subscriptions.is_premium` (`UC-7.1`). | Thêm workspace `apps/mobile` tái sử dụng `packages/shared-types`; chuẩn hóa Bearer JWT + refresh/expiry và endpoint xác thực biên lai Apple/Google IAP về cùng nguồn chân lý `subscriptions`. | **Planned** |
| **Release 3** — *Ecosystem & Hardware/AI Scale* | `v3.0.0` | `Sprint 6+` | Tích hợp IoT/BLE (Smart BIA Scale, cảm biến nhịp tim), AI Voice Companion hai chiều độ trễ thấp, Computer Vision quét ảnh bữa ăn. | Bổ sung luồng dữ liệu thiết bị ngoại vi, kênh real-time/audio streaming và pipeline AI vision cho dinh dưỡng. | **Planned** |

---

## 4. Chi tiết Release 0 (`v0.1.0` — Web Core)

Release 0 đóng gói toàn bộ 4 chặng nền tảng Web (**Sprint 0**, **Hardening**, **Sprint 1**, **Sprint 2**) với **21 GitHub Issues đã hoàn tất** (`#1`–`#5` và `#13`–`#28`) trên nhánh `feat/s1-s2-profile-body-mind`, sẵn sàng gộp vào `main`:

### 4.1. Quiz Dual-Archetype & Digital Twin Bridge (`#1`–`#5`)
- Hoàn thiện luồng Onboarding Quiz Dual-Archetype, tính toán lộ trình BMI/BMR/TDEE đồng nhất với `packages/shared-types/fixtures/plan-vectors.json` và cầu nối dữ liệu sang AI Digital Twin.

### 4.2. Architecture & Security Hardening (`#13`–`#23`)
- Gỡ bỏ code/asset dư thừa của 3D (`three.js`) và Remotion video khỏi bundle chính theo định hướng `docs/agents/motion-media.md`.
- Bổ sung luồng Quên & Đặt lại mật khẩu (Forgot/Reset Password) với token ngắn hạn.
- Bổ sung cơ chế hết hạn giữ kho 30 phút (30-min stock expiry) cho đơn hàng Store chưa thanh toán.
- Di chuyển toàn bộ pipeline AI Digital Twin về `apps/backend` (FastAPI + PostgreSQL + Supabase Private Storage) thay cho route xử lý rời trên Next.js.
- Đồng bộ hóa OpenAPI contract (`packages/shared-types/openapi/backend-v1.json`), kiểm tra RLS policies và cập nhật tài liệu kiến trúc liên quan.

### 4.3. Core Daily Loop, Body & Mind (`#24`–`#28`)
- **`/profile` & Tái hiệu chỉnh lộ trình (`UC-1.3`):** Quản lý hồ sơ cá nhân, đổi mật khẩu, cập nhật cân nặng/mục tiêu và tự động tính lại TDEE.
- **`/body` (`UC-4.1`, `UC-4.2`):** Tính % mỡ cơ thể theo công thức US Navy (riêng Nam/Nữ), theo dõi xu hướng số đo cổ/eo/hông và album ảnh tiến độ 3 góc (chính diện, nghiêng, sau lưng) kèm so sánh Before/After lưu trên private storage.
- **`/mind` (`UC-5.1`, `UC-5.2`):** Visual Breathwork (Box Breathing `4-4-4-4`, `4-7-8` với Web Audio API) và CBT AI Companion mã hóa dữ liệu nhật ký bằng AEAD, tích hợp rate limit và xử lý lỗi an toàn.
- **Review Fixes (`#28`):** Xử lý toàn bộ góp ý code review và codebase review trước khi cắt Release 0.

---

## 5. Quy ước Versioning, Branching & Quy trình cắt Release

### 5.1. Quy ước Versioning (SemVer)
- **Product Release Tag:** `v0.1.0` (Release 0), `v1.0.0` (Release 1), `v2.0.0` (Release 2), `v3.0.0` (Release 3).
- **Hotfix:** Tăng số patch (`v0.1.1`, `v1.0.1`, ...) cho các bản vá lỗi khẩn cấp trên production.
- **Tách biệt với API Contract Version:** Phiên bản OpenAPI contract của FastAPI cho `/api/v1/*` (`packages/shared-types/openapi/backend-v1.json` và `FastAPI(version="1.0.0")` trong `apps/backend/app/main.py`) **giữ nguyên `1.0.0`** để ổn định đường dẫn `/api/v1`. Số phiên bản Release sản phẩm trên Git tags và các JS workspace theo dõi vòng đời Release độc lập với major path `/api/v1`.

### 5.2. Mô hình Branching (Trunk-based on `main`)
- Nhánh `main` luôn ở trạng thái sẵn sàng deploy (deployable trunk).
- Các nhánh tính năng/sprint (ví dụ `feat/s1-s2-*`, `feat/s3-*`) được tạo từ `main` và merge vào `main` thông qua Pull Request sau khi pass CI.
- Chỉ mở nhánh `hotfix/*` trực tiếp từ Release tag đang vận hành (`git checkout -b hotfix/v0.1.1 v0.1.0`) khi có sự cố production không thể chờ Sprint hiện tại; sau khi phát hành patch tag cần cherry-pick/merge ngược về `main`.

### 5.3. Các bước cắt Release trên `main` (Release Cut Procedure)

1. **Chuyển về `main` mới nhất và kiểm tra cây làm việc sạch:**
   ```bash
   git checkout main
   git pull origin main
   git status
   ```
2. **Chạy đầy đủ bộ kiểm tra CI cục bộ theo [AGENTS.md](../AGENTS.md):**
   - Backend (`apps/backend`):
     ```bash
     pip install -r requirements.txt
     python -m pytest -q
     alembic upgrade head
     alembic check
     ```
   - Web workspaces (chạy cài đặt ở repo root, sau đó kiểm tra trên `apps/hub`, `apps/site`, `apps/web`):
     ```bash
     npm ci
     npm run typecheck
     npm run lint
     npm test        # trên apps/web và apps/site
     npm run build
     ```
   - Playwright E2E (tại repo root):
     ```bash
     npm run e2e
     ```
3. **Cập nhật phiên bản & CHANGELOG:**
   - Đồng bộ số phiên bản mục tiêu (`X.Y.Z`) trong `package.json` của các JS workspace liên quan khi cần.
   - Chuyển mục từ `## [Unreleased]` sang `## [X.Y.Z] - YYYY-MM-DD` trong [CHANGELOG.md](../CHANGELOG.md), cập nhật ngày phát hành và liên kết issue/PR.
   - Commit thay đổi chuẩn bị release lên `main` (hoặc qua PR release prep).
4. **Tạo annotated Git tag và đẩy lên remote:**
   ```bash
   git tag -a vX.Y.Z -m "Release vX.Y.Z — <Tên Release>"
   git push origin main --follow-tags
   ```
5. **Tạo GitHub Release & đóng GitHub Milestone:**
   ```bash
   gh release create vX.Y.Z --title "vX.Y.Z — <Tên Release>" --notes-file <release-notes.md>
   gh api repos/mh4ns/G-AI/milestones/<milestone_number> -X PATCH -f state=closed
   ```

---

## 6. Definition of Release (DoR) Checklist

Trước khi gắn tag `vX.Y.Z` và công bố Release, tất cả các hạng mục sau phải đạt **PASS**:

- [ ] **Backend Tests:** `python -m pytest -q` trong `apps/backend` pass 100%, không có test bị skip bất thường.
- [ ] **Database Migrations:** `alembic upgrade head` và `alembic check` không báo sai lệch giữa SQLAlchemy models và migration scripts.
- [ ] **Web Typecheck & Lint:** `npm run typecheck` và `npm run lint` pass sạch trên `apps/hub`, `apps/site`, `apps/web`.
- [ ] **Web Unit Tests & Build:** `npm test` (trên `apps/web`, `apps/site`) và `npm run build` (trên cả 3 Next.js apps) pass với 0 lỗi.
- [ ] **End-to-End Tests:** `npm run e2e` (`e2e/playwright.config.ts`) pass toàn bộ luồng lõi (bao gồm `e2e/navigation.spec.ts`).
- [ ] **Contract & Math Parity:** `packages/shared-types/openapi/backend-v1.json` khớp với FastAPI schema hiện tại; `packages/shared-types/fixtures/plan-vectors.json` pass parity giữa Frontend và Backend.
- [ ] **Security, RLS & Zero-Secrets:**
  - Không commit secrets, API keys, hoặc token thật vào repo.
  - Mọi dữ liệu nhạy cảm (ảnh tiến độ cơ thể, Digital Twin, dữ liệu CBT AEAD) có kiểm tra quyền sở hữu / RLS và lưu trên private storage.
  - Các endpoint xác thực, thanh toán và AI gateway có validation đầu vào (Pydantic v2), rate limiting và xử lý lỗi an toàn.
- [ ] **Tài liệu & Milestone:** [CHANGELOG.md](../CHANGELOG.md) đã cập nhật đầy đủ, GitHub Issues thuộc Release đã đóng và sẵn sàng đóng GitHub Milestone tương ứng.
