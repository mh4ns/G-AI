# Digital Twin Reference Assets & Muse Prompts

Đặt ảnh tham chiếu (character sheet, ảnh mẫu gốc, ảnh test từ Muse) vào thư mục `apps/web/public/twins/reference/` này để agent có thể đọc đối chiếu khi tinh chỉnh UI hoặc ánh sáng.

Khi đã chọn được bộ ảnh ưng ý, chép đè trực tiếp vào `apps/web/public/twins/` theo đúng tên file bên dưới (4 mốc active cho mỗi `Archetype`; `day-21` hiện không còn dùng):

- `female-day-0.png`, `female-day-7.png`, `female-day-14.png`, `female-day-28.png`
- `male-day-0.png`, `male-day-7.png`, `male-day-14.png`, `male-day-28.png`

---

## Thông số kỹ thuật bắt buộc (để khớp tuyệt đối với `MorphingAvatar`)

| Thông số | Yêu cầu | Lý do |
| --- | --- | --- |
| **Tỷ lệ khung hình** | **4:5** (`1024×1280` hoặc `896×1120`) | Khớp khung card `aspect-[3/4] sm:aspect-[4/5]` với `object-cover object-top` |
| **Nền (Background)** | **Nền studio tối liền mạch `#141210` → `#0A0908`** (KHÔNG tách nền trong suốt) | Hòa liền vào nền card tối, triệt tiêu hoàn toàn viền halo/rác cắt nền |
| **Bố cục (Framing)** | Đứng chính diện toàn thân, căn giữa tuyệt đối theo trục dọc (`50%` ngang), khoảng trống trên đầu ~12%, dưới chân ~12% | Khớp trục giải phẫu `Skeleton Overlay` (`x=160`) và không bị che bởi badge trên / pill dưới |
| **Ánh sáng** | Soft overhead key light + warm subtle rim light nhẹ tông ấm (`#FF5A36` rất dịu ở viền vai), nền mịn không vật thể thừa | Đồng bộ hệ màu `bg-canvas-dark` và `brand` của G-AI |
| **Tính nhất quán** | **1 người duy nhất / 1 trang phục / 1 vị trí camera** xuyên suốt Day 0 → 7 → 14 → 28 | Khi kéo thanh timeline hoặc bật `So sánh` trước/sau không bị nhảy khung hình |

---

## Quy trình gen ảnh chuẩn trong Muse (giữ khớp 100% gương mặt & khung hình)

1. **Bước 1 — Gen Day 0 trước** bằng prompt `Day 0` bên dưới (chọn `4:5`, tắt nền phức tạp).
2. **Bước 2 — Lưu ảnh Day 0 vào `reference/`** (ví dụ `reference/female-base.png`, `reference/male-base.png`).
3. **Bước 3 — Dùng Day 0 làm Reference / Image-to-Image (strength vừa ~0.30–0.45)** để gen lần lượt `Day 7`, `Day 14`, `Day 28`: giữ khóa nhân vật (Character Lock / Pose Lock), chỉ thay đổi nhẹ độ săn chắc, tư thế thẳng vai và vòng eo.

---

## Bộ 1: `female_pilates` (Pilates & cơ lõi)

### Day 0 (`female-day-0.png`) — Khởi điểm
```text
Full-body studio portrait of a 27-year-old Southeast Asian woman standing straight facing directly forward, centered in frame, arms relaxed naturally at her sides, feet shoulder-width apart. Wearing minimalist matte charcoal-black Pilates sports bra and high-waisted leggings, barefoot. Natural everyday body type (slightly soft midsection, slightly rounded shoulders, gentle forward-head posture, healthy realistic proportions, not overly lean). Seamless solid dark warm charcoal studio background (#141210 fading to #0A0908 at the floor), zero props, zero other people, clean empty studio. Soft directional studio lighting from above with a subtle warm rim light, natural skin texture, photorealistic editorial fitness photography, 85mm lens, 4:5 vertical framing with 12% headroom above head and 12% space below feet.
```

### Day 7 (`female-day-7.png`) — Tuần 1 (dùng `female-day-0.png` làm Reference)
```text
Keep the exact same woman, identical face, hair, matte charcoal-black Pilates sports bra and leggings, identical camera distance, framing, lighting, and dark warm charcoal studio background (#141210 to #0A0908). Subtle realistic 7-day progress: slightly taller and more upright posture, shoulders gently pulled back, slightly less bloating around the waist, calm confident expression. Photorealistic editorial fitness studio photography, 4:5 vertical framing.
```

### Day 14 (`female-day-14.png`) — Tuần 2 (dùng `female-day-0.png` làm Reference)
```text
Keep the exact same woman, identical face, hair, matte charcoal-black Pilates sports bra and leggings, identical camera distance, framing, lighting, and dark warm charcoal studio background (#141210 to #0A0908). Realistic 14-day Pilates progress: noticeably improved upright spinal alignment, neck aligned over shoulders, visibly trimmer waistline with subtle core engagement and gentle shoulder/arm tone. Natural realistic body, photorealistic editorial fitness studio photography, 4:5 vertical framing.
```

### Day 28 (`female-day-28.png`) — Ngày 28 mục tiêu (dùng `female-day-0.png` làm Reference)
```text
Keep the exact same woman, identical face, hair, matte charcoal-black Pilates sports bra and leggings, identical camera distance, framing, lighting, and dark warm charcoal studio background (#141210 to #0A0908). Realistic 28-day Pilates transformation: balanced, confident upright posture with open chest and aligned neck, lean toned waistline with soft natural abdominal definition, sculpted athletic shoulders and legs. Realistic achievable physique (not extreme bodybuilding), photorealistic editorial fitness studio photography, 4:5 vertical framing.
```

---

## Bộ 2: `male_strength` (Sức mạnh)

### Day 0 (`male-day-0.png`) — Khởi điểm
```text
Full-body studio portrait of a 29-year-old Southeast Asian man standing straight facing directly forward, centered in frame, arms relaxed naturally at his sides, feet shoulder-width apart. Wearing minimalist matte dark charcoal athletic training shorts and fitted sleeveless dark grey tank top, barefoot. Natural everyday untrained body type (average build, slight belly softness, slightly slouched shoulders, realistic skin and proportions). Seamless solid dark warm charcoal studio background (#141210 fading to #0A0908 at the floor), zero gym equipment, zero weights, zero other people, clean empty studio. Soft directional overhead studio lighting with subtle warm rim light, photorealistic editorial fitness photography, 85mm lens, 4:5 vertical framing with 12% headroom above head and 12% space below feet.
```

### Day 7 (`male-day-7.png`) — Tuần 1 (dùng `male-day-0.png` làm Reference)
```text
Keep the exact same man, identical face, hairstyle, matte dark charcoal athletic shorts and dark grey sleeveless tank top, identical camera distance, framing, lighting, and dark warm charcoal studio background (#141210 to #0A0908). Subtle realistic 7-day progress: slightly straighter upper-back posture, chest slightly more open, minor reduction in midsection bloating, relaxed confident stance. Photorealistic editorial fitness studio photography, 4:5 vertical framing.
```

### Day 14 (`male-day-14.png`) — Tuần 2 (dùng `male-day-0.png` làm Reference)
```text
Keep the exact same man, identical face, hairstyle, matte dark charcoal athletic shorts and dark grey sleeveless tank top, identical camera distance, framing, lighting, and dark warm charcoal studio background (#141210 to #0A0908). Realistic 14-day strength training progress: upright aligned posture, noticeably firmer shoulders and arms, slightly leaner waist and torso. Natural achievable physique, photorealistic editorial fitness studio photography, 4:5 vertical framing.
```

### Day 28 (`male-day-28.png`) — Ngày 28 mục tiêu (dùng `male-day-0.png` làm Reference)
```text
Keep the exact same man, identical face, hairstyle, matte dark charcoal athletic shorts and dark grey sleeveless tank top, identical camera distance, framing, lighting, and dark warm charcoal studio background (#141210 to #0A0908). Realistic 28-day strength transformation: strong upright posture, broader well-defined shoulders and upper arms, flatter leaner midsection with natural athletic muscle tone. Realistic achievable 4-week physique (not steroid bodybuilder), photorealistic editorial fitness studio photography, 4:5 vertical framing.
```

---

## Negative Prompt (dùng chung cho tất cả các ảnh trong Muse)
```text
multiple people, crowd, background people, gym equipment, dumbbells, yoga mat, white background, bright background, cutout halo, glowing outline, cropped head, cropped feet, side angle, sitting, kneeling, text, watermark, logo, distorted anatomy, extra limbs, plastic CGI skin
```
