# Nạp dữ liệu mẫu cho Kho đề

Seed Reading và Listening nằm trong `backend/src/ielts_agent/infrastructure/db/seeds/exercise-bank/`, cùng thư mục seed backend với `personalization.json`. Nội dung được lưu vào Kho đề chung của backend. Giao diện Kho đề, lượt luyện tập và phiên thi thử UC-09 đều lấy dữ liệu từ Kho đề này.

Loader dùng chung là `ielts_agent.infrastructure.db.seeds.loader`. Loader đọc JSON và audio bằng package resources, nên tự nạp seed không phụ thuộc thư mục làm việc hoặc đường dẫn checkout. CLI nạp file tùy chọn bên dưới vẫn nhận đường dẫn file như trước.

| File | Nội dung |
| --- | --- |
| `reading.json` | 6 passage đã kiểm chứng, kèm câu hỏi, đáp án, giải thích và band mục tiêu. |
| `listening.json` | 8 Part đã kiểm chứng, mỗi Part 10 câu, kèm báo cáo đối chiếu audio. |
| `listening-audio/` | 8 bản thu `.wav.gz` tương ứng. |

## Tự nạp lúc khởi động

Đặt `DATABASE_URL` trỏ vào PostgreSQL local và thêm `EXERCISE_BANK_AUTO_SEED=true` vào `.env`. Tùy chọn mặc định tắt. Backend đọc lại hai file sau migration và trước khi khởi động worker. Cấu hình `UC09_AUTO_SEED` cũ vẫn được đọc khi chưa đặt tên mới.

## Nạp bằng lệnh

Chạy từ gốc repo sau khi cấu hình `DATABASE_URL`:

```powershell
python -m ielts_agent.infrastructure.db.cli init
python -m ielts_agent.infrastructure.db.cli seed-reading backend/src/ielts_agent/infrastructure/db/seeds/exercise-bank/reading.json
python -m ielts_agent.infrastructure.db.cli seed-listening backend/src/ielts_agent/infrastructure/db/seeds/exercise-bank/listening.json
```

Bộ seed đã có đáp án kiểm chứng và bản thu sẵn, nên bước nạp dùng được với PostgreSQL local mà không cần key DeepSeek hay Azure Speech.

## Khi thêm dữ liệu seed

Mỗi bài dùng một `seed_key` ổn định để sinh UUID v5. Thêm bài mới bằng mã mới. Lệnh nạp bỏ qua bài đã có hoặc trùng nội dung. Nếu cùng ID và thay đổi đề hoặc bản thu, lệnh báo xung đột, giữ bản đang có và tiếp tục xử lý các bài còn lại.

Reading và Listening đã nạp có thể được dùng để ghép bộ thi thử theo [điều kiện UC-09](uc09.md#chuẩn-bị-dữ-liệu).
