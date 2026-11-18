# Seed UC-05 + UC-06 (v3)

Dữ liệu 100% giả lập, sinh bằng `make_seed_v2.py` (random seed cố định, chạy lại ra y hệt). Ngày "hôm nay" cố định = **2026-10-24**.
CSV khớp **`app/db/schema.sql`** (tên cột + thứ tự cột), nạp thẳng bằng `psql`, không cần script chuyển đổi.

## Chạy

```powershell
python make_seed_v2.py                       # 30 người học, ghi cạnh script
python make_seed_v2.py --learners 100        # bộ lớn hơn (tối thiểu 25)
python make_seed_v2.py --with-plans          # thêm study_plan/plan_item/plan_item_target cho learner 1,3,4,6 (test replan)
python make_seed_v2.py --out D:\tmp\seed --schema ..\app\db\schema.sql
```

Chỉ dùng thư viện chuẩn. Nếu tìm thấy `app/agents/*/models.py` và `app/db/schema.sql` (tự dò quanh script/cwd), validator còn dựng thử
`StudyPlanRequest`/`SRSCard` bằng Pydantic thật và so cột CSV với schema. Fail thì exit code 1.

## Nạp vào PostgreSQL

```powershell
$env:PGCLIENTENCODING = "UTF8"
psql -d "$env:DATABASE_URL" -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"   # chỉ khi muốn làm lại từ đầu
python -m app.db.init_db                                                              # tạo schema của app
cd <thư mục chứa csv/>                                                                # import.sql dùng đường dẫn csv/<bảng>.csv
psql -d "$env:DATABASE_URL" -f import.sql
```

`import.sql` chạy trong 1 transaction, `ON_ERROR_STOP`: có dòng vi phạm ràng buộc thì dừng và rollback toàn bộ.
Thứ tự: learner → taxonomy_error → learner_goal → content_item → study_session → attempt → placement_result → placement_skill_result →
memory_entry → memory_evidence → srs_card → srs_review → (study_plan → plan_item → plan_item_target nếu có `--with-plans`).

`csv/deleted_memory_key.csv` **không có bảng trong schema** nên không được import (dùng để test chính sách xoá, `key_hash` = sha256 của `weakness_key`).

## File sinh ra

| File | Dùng cho |
|---|---|
| `csv/<bảng>.csv`, `import.sql` | nạp DB |
| `seed.json` | mỗi learner: `request` (đúng `StudyPlanRequest`), mọi goal, thẻ SRS, lịch sử review, evidence |
| `expected.json` | điều kiện đúng/sai kiểm tra bằng code, do code tính (giờ/tuần, ngày nghỉ, target hợp lệ, thẻ đến hạn...) |
| `uc06_answer_grading.csv`, `human_eval/*.csv` | tập chấm câu trả lời và mẫu phiếu đánh giá thủ công |

## Edge case → learner_id (`00000000-0000-0000-0000-0000000000NN`)

| NN | Case |
|---|---|
| 01 | lịch sử đầy đủ (6 điểm yếu, 12 thẻ) |
| 02 | người mới, 0 mục memory, 0 thẻ |
| 03 / 04 | lặp lại cùng lỗi (merge) / improving → resolved |
| 05 | có mục bị xoá (`WRT.TSK.OFF_TOPIC`) |
| 06 | thi trong 14 ngày, 3 giờ/tuần |
| 07 | không hoạt động ≥ 12 tháng (mọi timestamp cách hôm nay ≥ 365 ngày) |
| 08 | 0 thẻ đến hạn |
| 09 | 24 thẻ đến hạn cùng lúc |
| 10 | không có placement |
| 11, 14, 15 | bỏ dở Speaking (confidence 0.2, khoảng band 2.0) |
| 12 | target = band hiện tại (maintenance) |
| 13 | 1 goal duy nhất đã quá hạn (`exam_date` < hôm nay) |
| 16, 17 | 0 mục memory (cùng 02 → đúng 3 người) |
| 18, 19, 20 | người mới, 1-2 mục memory |
| 21, 22, 23 | có mục bị xoá (cùng 05 → đúng 4 người) |
| 24, 25 | 2 goal, `updated_at` mới nhất thắng |
| 26+ | ngẫu nhiên có phân tầng |

## Quy ước dữ liệu

- UUID cố định theo loại: learner `00000000`, memory_entry `00000001`, srs_card `00000002`, srs_review `00000003`, learner_goal `00000004`,
  placement_result `00000005`, placement_skill_result `00000006`, memory_evidence `00000007`, attempt `00000008`, study_session `00000009`,
  content_item `0000000a`, study_plan `0000000b`, plan_item `0000000c`.
- SM-2 khớp `app/agents/uc06_srs/sm2.py`: q < 3 thì reset repetitions/interval và **giữ nguyên ease**; q ≥ 3 thì interval 1 → 6 → `round(interval * ease_trước_khi_cập_nhật)`, ease ≥ 1.3, làm tròn 3 chữ số (`NUMERIC(5,3)`).
  Trạng thái `srs_card` được **tính từ review cuối**, không ghi đè tay.
- Phân bố thẻ (ước lượng theo số thẻ): ~30% mới, ~40% đang học (đến hạn hôm nay hoặc trong 3 ngày tới), ~20% quá hạn, ~10% chưa đến hạn (> 3 ngày).
- `memory_evidence.attempt_id` trỏ tới `attempt` thật của cùng learner và cùng skill (khoảng 10% dòng để NULL, chỉ tham chiếu item).
- Taxonomy: 34 mã (32 hiện hành + 2 deprecated có `replaced_by`). Mã deprecated không bao giờ xuất hiện trong `memory_entry`.
- `memory_entry.weakness` giữ tiếng Anh như seed cũ; `taxonomy_error.label/description` là tiếng Việt.