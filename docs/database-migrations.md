# Migration PostgreSQL tự động

Backend tự thêm bảng và áp dụng SQL migration còn thiếu khi khởi động, trước khi
nhận request. Chỉ cần PostgreSQL đang chạy, database đã được tạo và `DATABASE_URL`
đúng; không cần chạy `init` trước mỗi lần mở ứng dụng. Docker Compose tạo database
và giữ volume; schema do API quản lý.

## Cấu hình và chạy

```powershell
docker compose up -d --wait
python -m uvicorn ielts_agent.main:app --host 127.0.0.1 --port 8000
```

`DATABASE_AUTO_MIGRATE` mặc định `true`. Giá trị bật: `true`, `1`, `yes`, `on`;
giá trị tắt: `false`, `0`, `no`, `off`, không phân biệt hoa/thường. Rỗng dùng mặc
định; giá trị khác bị từ chối.

Khi muốn chạy migration bằng bước riêng:

```powershell
$env:DATABASE_AUTO_MIGRATE = 'false'
python -m ielts_agent.infrastructure.db.cli init
python -m uvicorn ielts_agent.main:app --host 127.0.0.1 --port 8000
```

Tắt tự động không tự tạo bảng; phải chạy CLI trước khi sử dụng API cần database.

## Cách áp dụng

File SQL nằm trong `backend/src/ielts_agent/infrastructure/db/sql/`, chạy theo tên:
`001_uc04.sql`, `002_practice.sql`, các migration Listening/UC-09 hiện có, rồi
`008_speaking_postgres.sql` đến `011_langgraph_checkpoints.sql`. Số 005 không được
thêm lại: phần adaptive placement local trước đó đã được loại khỏi nhánh này.

Các repository nghiệp vụ nằm trong `modules/`: kho đề, luyện tập, thi thử, Speaking, Writing và corpus demo trong `learners/synthetic_repository.py`. `infrastructure/db/` giữ runner migration, `sql/`, CLI, `local_import.py` và `seeds/loader.py`; việc chuyển repository không thay đổi lịch sử migration hoặc nội dung SQL. Bộ kiểm thử PostgreSQL, migration và import nằm trong `backend/tests/integration/`.

Bảng `uc04_schema_migration` lưu tên file, SHA-256 nội dung và `applied_at`.
Runner kiểm tra lịch sử, chạy file chưa áp dụng và ghi nhận trong cùng transaction.
Một advisory lock bảo đảm các process/worker không áp dụng trùng. Không mở kết
nối database lúc import module; việc migration diễn ra trong lifespan startup.

CSDL cũ chưa có ledger được tiếp nhận bằng hai file `001`/`002` hiện có dùng
`CREATE ... IF NOT EXISTS`; nội dung và lượt làm đã lưu được giữ nguyên.
Không mount lại thư mục SQL vào Docker entrypoint vì việc đó có thể chạy trùng
migration với API trên database mới.

## Thêm migration và xử lý lỗi

Thêm file đánh số mới để đổi schema. Không chỉnh sửa/xóa file đã ghi nhận; runner
sẽ từ chối checksum thay đổi hoặc thiếu file lịch sử. Khác biệt CRLF/LF giữa
Windows và Linux không làm đổi checksum.

Migration SQL lỗi sẽ rollback cả batch chưa áp dụng, gồm DDL và ledger. Backend
dừng startup nếu kết nối thất bại, SQL lỗi, file không đọc được, checksum lệch
hoặc gói không chứa migration. Sửa nguyên nhân rồi khởi động lại; CLI `init` dùng
cùng runner và giúp xem lỗi cụ thể. Runner không tạo lại database hay xóa dữ liệu.

## Tất cả module dùng cùng database

Backend chung truyền `DATABASE_URL` của chính nó vào các adapter Speaking,
Writing và cá nhân hóa. PostgreSQL host mặc định `127.0.0.1:55432`, database
`ielts`; không phải một database riêng cho từng module. Các bảng được phân schema
để giữ contract nghiệp vụ và tránh trùng tên:

| Migration | Phạm vi |
|---|---|
| `008_speaking_postgres.sql` | Sáu bảng trong `speaking`, bao gồm audio BYTEA, thứ tự answer/history, grading/review và link UC-09. |
| `009_personalization_postgres.sql` | Snapshot JSONB `personalization.runtime_state` theo learner. |
| `010_writing_postgres.sql` | `writing.runs`, `writing.errors`, `writing.rubric_vectors`. |
| `011_langgraph_checkpoints.sql` | DDL chính thức `PostgresSaver` 3.2.1 trong `speaking_workflow` và `personalization_workflow`. |

DDL checkpoint chạy qua migration runner, không gọi `setup()` để tạo bảng trong
request. Startup áp dụng một lần theo ledger/checksum; restart không tạo lại hay
xóa dữ liệu. API không chuyển sang file/SQLite nếu PostgreSQL lỗi. Entrypoint Speaking riêng
cũng mặc định PostgreSQL; local adapter chỉ được inject rõ trong test offline. Khi tắt auto
migration, chạy `init` trước như hướng dẫn ở trên.

## Seed bằng cơ chế backend hiện có

Không thêm lệnh hoặc cờ seed riêng. Loader `load_exercise_bank_seeds` dưới cờ
`EXERCISE_BANK_AUTO_SEED=true` hiện có được mở rộng để seed cá nhân hóa cùng luồng
backend. Các lệnh `seed-reading`, `seed-listening` và dữ liệu ngân hàng giữ nguyên.
`infrastructure/db/seeds/personalization.json` version hóa nội dung demo hiện có:
10 điểm yếu mẫu, baseline plan và hai thẻ của `demo-learner`. Chỉ thêm trạng thái
khi chưa tồn tại; lần truy cập cá nhân hóa đầu tiên cũng seed-if-absent như hành
vi demo cũ. Seed không reset kế hoạch đã duyệt, lịch SRS hay bài làm đã lưu.

## Nhập SQLite/file cũ vào PostgreSQL

Import là bước chuyển dữ liệu chủ động; startup không tự đọc hoặc xóa các kho
cũ. Đặt đúng `DATABASE_URL`, chạy `init`, rồi chọn các nguồn thực sự đang dùng:

```powershell
python -m ielts_agent.infrastructure.db.cli import-local --speaking-db "PATH_TO_SESSIONS.sqlite3" --speaking-checkpoints "PATH_TO_GRADING_WORKFLOW.sqlite3" --writing-db "PATH_TO_WRITING.sqlite3" --writing-vectors "PATH_TO_VECTORS.sqlite3" --personalization-dir "PATH_TO_DEMO_DIRECTORY" --trust-local-checkpoints
```

Có thể bỏ tùy chọn nguồn không có dữ liệu. Dùng `--help` để kiểm tra các đường dẫn
cần truyền trước khi chạy. `--trust-local-checkpoints` chỉ dành cho checkpoint
pickle do chính ứng dụng này tạo mà bạn tin cậy; pickle có thể thực thi mã khi
được nạp. Không import checkpoint không rõ nguồn gốc.

Lệnh giữ nguyên file gốc, khóa/ID, payload, audio, thứ tự lịch sử và tiến độ graph.
Chạy lại cùng nguồn không nhân bản; cùng khóa khác nội dung bị từ chối thay vì
ghi đè dữ liệu đích. Khi gặp xung đột, giữ cả hai bản để kiểm tra; không xóa hoặc
reset database để ép import. Bản import không đổi nội dung seed, điểm/band, plan
approval hay lịch SRS. Kiểm tra số bản ghi/kết quả và resume trên database đích
trước khi ngừng sử dụng kho cũ.

Rubric Task 1/2 chính thức và key provider vẫn là file cấu hình bên ngoài database;
Writing lưu vector truy xuất trong PostgreSQL. Dùng chung database không thêm
đồng bộ assessment-to-Planning hay nhập file rubric vào seed. Test offline có
thể chọn store local bằng fixture rõ ràng; đây không phải fallback của API chung.
