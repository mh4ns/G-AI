# Changelog

Tài liệu này ghi nhận các thay đổi đáng chú ý của dự án **G-AI** theo chuẩn [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) và tuân thủ quy ước [Semantic Versioning (SemVer)](https://semver.org/) gắn với quy trình hai tầng trong [docs/RELEASES.md](docs/RELEASES.md).

---

## [Unreleased]

### Planned — Release 1 (`v1.0.0` · Sprint 3: Web Production & Monetization)
- **Workout (`UC-2.1`):** Nâng cấp `LiveWorkoutStudio` với Video Workout Player đồng bộ bộ đếm tập/nghỉ và **Audio Ducking** qua Web Audio API.
- **Monetization (`UC-7.1`):** Tích hợp **Stripe Checkout & Webhook** (`/api/v1/payments/checkout/order`, `/api/v1/payments/checkout/subscription`, `/api/v1/payments/webhook`) với xác thực `Stripe-Signature`, idempotency key, bảng `subscriptions` và quyền VIP `User.is_premium`.
- **AI Digital Twin VIP Gate:** Áp dụng quota và paywall cho người dùng VIP.
- **Production Hardening:** Kiểm thử E2E đầy đủ, rà soát cấu hình CSP/CORS/cookie và xác minh quy trình deploy Vercel + Render.

---

## [0.1.0] - Release 0: Web Core (Pending merge to `main`)

> **Nhánh nguồn:** `feat/s1-s2-profile-body-mind` · **Sprints:** `Sprint 0` + `Hardening` + `Sprint 1` + `Sprint 2` · **Issues:** `#1`–`#5`, `#13`–`#28`.  
> Hoàn thiện trọn vẹn trải nghiệm **Hardware-Free Web Core** trên `apps/hub`, `apps/site`, `apps/web`, `packages/ui`, `packages/shared-types` và `apps/backend` (chưa bao gồm thanh toán Stripe/VIP và `apps/mobile`).

### Added
- **Quiz Dual-Archetype & Digital Twin Bridge (`#1`–`#5`):** Luồng Onboarding Quiz phân nhóm Dual-Archetype, tính BMI/BMR/TDEE chuẩn parity với `packages/shared-types/fixtures/plan-vectors.json` và cầu nối dữ liệu sang AI Digital Twin.
- **Forgot & Reset Password (`#13`–`#23`):** API và giao diện quên/đặt lại mật khẩu sử dụng token hết hạn ngắn.
- **Daily Loop — Nutrition, Fasting & Streak (Sprint 1):** Theo dõi bữa ăn (`food_items`, `meal_logs`, macro Protein/Carbs/Fat), đồng hồ nhịn ăn sinh học (`fasting_started_at`, `fasting_protocol`) và hệ thống tính chuỗi ngày thành tích (`streak_days`).
- **Profile & TDEE Recalibration (`#24`–`#28`, `UC-1.3`):** Trang `/profile` hỗ trợ quản lý hồ sơ, đổi mật khẩu, cập nhật cân nặng/mục tiêu và tái hiệu chỉnh TDEE tự động.
- **Body Tracking (`#24`–`#28`, `UC-4.1`, `UC-4.2`):** Trang `/body` tính % mỡ cơ thể theo công thức **US Navy** (tách riêng Nam/Nữ), biểu đồ xu hướng số đo cổ/eo/hông và album ảnh tiến độ 3 góc (chính diện, nghiêng, sau lưng) kèm thanh trượt so sánh Before/After.
- **Mind & CBT AI Companion (`#24`–`#28`, `UC-5.1`, `UC-5.2`):** Trang `/mind` tích hợp **Visual Breathwork** (`4-4-4-4` Box Breathing, `4-7-8` với Web Audio API) và **CBT AI Companion** hỗ trợ giải tỏa cảm xúc, chống ăn vặt theo stress.

### Changed
- **AI Digital Twin Backend Migration (`#13`–`#23`):** Di chuyển toàn bộ pipeline Digital Twin từ Next.js route về FastAPI (`apps/backend`), lưu trữ trạng thái trong PostgreSQL và ảnh trên Supabase Private Storage.
- **Store Stock Expiry (`#13`–`#23`):** Áp dụng cơ chế tự động giải phóng giữ kho sau 30 phút cho các đơn hàng Store chưa hoàn tất thanh toán.
- **Contract & Docs Synchronization (`#13`–`#23`):** Cập nhật đồng bộ OpenAPI contract (`packages/shared-types/openapi/backend-v1.json`) và các tài liệu đặc tả liên quan.
- **Review Refinements (`#28`):** Áp dụng các chỉnh sửa chất lượng mã nguồn, typing và edge-case handling từ kết quả rà soát Sprint 1–2.

### Security
- **AEAD Encryption for CBT Journals (`#24`–`#28`):** Mã hóa nội dung nhật ký/hội thoại CBT bằng thuật toán AEAD trước khi lưu trữ, kết hợp rate limiting và xử lý lỗi LLM an toàn.
- **Private Storage & RLS Isolation (`#13`–`#28`):** Lưu trữ ảnh tiến độ cơ thể 3 góc và ảnh Digital Twin trong Supabase Private Storage với cơ chế kiểm tra quyền sở hữu/RLS, ngăn truy cập chéo user.

### Removed
- **3D & Remotion Bloat (`#13`–`#23`):** Gỡ bỏ các thành phần `three.js` và Remotion chưa cần thiết khỏi bundle chính để giữ giao diện nhẹ, mượt và nhất quán với định hướng CSS/SVG.
