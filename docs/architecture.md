# Cấu trúc dự án

UC-04 Reading/Listening, UC-09 và các repository nghiệp vụ được tổ chức theo module trong package Python `backend/src/ielts_agent/`. Backend FastAPI giữ nguyên các URL và payload HTTP; frontend Next.js gọi backend chung qua lớp proxy hiện có. Việc đổi cấu trúc không thay đổi chính sách chấm điểm, migration hay dữ liệu seed.

```text
nhom-05/
├── backend/
│   ├── src/ielts_agent/
│   │   ├── main.py                         # Entrypoint FastAPI chính thức
│   │   ├── bootstrap.py                    # Kết nối provider và agent
│   │   ├── core/                           # Config và lỗi dùng chung
│   │   ├── api/
│   │   │   ├── main.py                     # Composition/lifespan, tương thích entrypoint cũ
│   │   │   └── routes/                     # Adapter Writing/demo/cá nhân hóa còn lại
│   │   ├── modules/
│   │   │   ├── exercise_bank/              # UC-04: sinh và quản lý đề Reading/Listening
│   │   │   │   ├── router.py
│   │   │   │   ├── repository.py           # Kho đề PostgreSQL
│   │   │   │   ├── agent.py
│   │   │   │   ├── pipeline.py
│   │   │   │   ├── generator.py
│   │   │   │   ├── solver.py
│   │   │   │   ├── safety.py
│   │   │   │   ├── models.py
│   │   │   │   ├── ports.py
│   │   │   │   ├── rules.py                # Kiểm tra dùng chung Reading/Listening
│   │   │   │   ├── validation.py
│   │   │   │   ├── skills/reading-item-generation/SKILL.md
│   │   │   │   └── listening/
│   │   │   │       ├── router.py
│   │   │   │       ├── rules.py
│   │   │   │       ├── turns.py
│   │   │   │       ├── verification.py
│   │   │   │       ├── publication.py
│   │   │   │       ├── repository.py       # Audio và báo cáo kiểm chứng
│   │   │   │       ├── jobs.py             # Hàng đợi audio bền vững
│   │   │   │       └── cli.py
│   │   │   ├── practice/                   # Luyện Reading/Listening
│   │   │   │   ├── router.py
│   │   │   │   ├── service.py
│   │   │   │   ├── models.py
│   │   │   │   ├── ports.py
│   │   │   │   ├── grading.py
│   │   │   │   └── repository.py
│   │   │   ├── mock_exams/                 # UC-09: thi thử và chấm bài
│   │   │   │   ├── router.py
│   │   │   │   ├── service.py
│   │   │   │   ├── grading.py
│   │   │   │   ├── catalog_repository.py
│   │   │   │   └── session_repository.py
│   │   │   ├── speaking/
│   │   │   │   └── repository.py           # Persistence PostgreSQL Speaking
│   │   │   ├── writing/
│   │   │   │   └── repository.py           # Persistence PostgreSQL Writing
│   │   │   └── learners/
│   │   │       └── synthetic_repository.py # Corpus demo đã import
│   │   ├── infrastructure/
│   │   │   ├── db/
│   │   │   │   ├── cli.py
│   │   │   │   ├── migrations.py
│   │   │   │   ├── local_import.py         # Nhập store cũ, kiểm tra xung đột
│   │   │   │   ├── sql/                    # Giữ lịch sử và checksum migration
│   │   │   │   └── seeds/
│   │   │   │       ├── loader.py           # Nạp seed qua package resources
│   │   │   │       ├── personalization.json
│   │   │   │       └── exercise-bank/      # Reading/Listening JSON và audio
│   │   │   └── llm/
│   │   ├── agents/speaking/                # Chưa refactor nội bộ trong đợt này
│   │   └── evals/                          # Bộ đánh giá UC-04 và UC-09
│   └── tests/
│       ├── api/                            # Contract HTTP UC-04, luyện tập, UC-09
│       ├── integration/                    # Repository, migration, seed PostgreSQL
│       ├── unit/                           # Agent, validator, service và audio
│       ├── evals/                          # Kiểm tra bộ đánh giá offline
│       ├── speaking/                       # Giữ bộ kiểm thử Speaking hiện có
│       ├── writing/
│       └── personalization/
├── frontend/
│   └── src/
│       ├── app/(platform)/
│       │   ├── exercises/                  # URL /exercises giữ nguyên
│       │   └── mock/                       # URL /mock giữ nguyên
│       ├── features/
│       │   ├── exercise-bank/
│       │   ├── practice/
│       │   └── mock-exams/
│       └── lib/                            # HTTP client, proxy, session chung
├── app/                                    # UC-05/UC-06, chưa chuyển module
├── prototypes/writing/                     # Logic Writing, chưa chuyển module
├── docs/
├── compose.yaml
├── pyproject.toml                          # Cấu hình cài đặt chuyển tiếp tại root
└── .env.example
```

`modules/exercise_bank/router.py` chuyển request HTTP sang `UC04Agent.run`. Module sở hữu schema, prompt/skill, pipeline, validator và repository kho đề. Generator tạo passage/script, solver tự giải không nhận đáp án, safety kiểm tra nội dung. Các quy tắc dùng cho cả Reading và Listening ở module gốc; quy tắc thoại, kiểm chứng audio và publication nằm trong `listening/`.

Luồng [luyện Reading/Listening](reading-listening-practice.md) nằm trong `modules/practice/`. `grading.py` chấm theo đáp án bằng code. Repository lưu snapshot đề/key, nháp và kết quả với transaction và row lock như trước. Đáp án và dữ liệu kiểm chứng nội bộ không được đưa vào payload dành cho người học.

UC-09 nằm trong `modules/mock_exams/`: `service.py` điều phối thời gian, tiếp tục phiên, nộp bài và kết quả; `grading.py` kết nối bộ chấm Writing/Speaking; hai repository quản lý catalog và phiên thi. Các lời gọi lắp ghép catalog khi lưu đề hoặc audio vẫn nằm trong transaction hiện có.

`infrastructure/llm/client.py` xử lý provider, JSON, timeout và lỗi kết nối. Prompt nghiệp vụ vẫn thuộc module. `bootstrap.py` kết nối implementation với contract để test có thể dùng fake. SQL migration và seed được giữ ở `infrastructure/db/`; việc chuyển repository không đổi nội dung SQL hay reset dữ liệu.

Persistence Speaking và Writing nằm lần lượt trong `modules/speaking/repository.py` và `modules/writing/repository.py`. `modules/learners/synthetic_repository.py` phục vụ corpus demo đã import; đây chưa phải backend tài khoản hoặc hồ sơ người học thực. `infrastructure/db/` chỉ giữ cơ chế dùng chung: migration, SQL, CLI, import dữ liệu cũ và seed. Loader seed nằm tại `infrastructure/db/seeds/loader.py`; dữ liệu được đọc bằng package resources để dùng được sau khi cài đặt wheel.

FastAPI lifespan gọi `Bank.initialize()` trong worker thread trước khi phục vụ request. Migration được áp dụng dưới advisory lock và lưu phiên bản/checksum trong `uc04_schema_migration`. Migration lỗi dừng startup; có thể tắt tự migrate bằng `DATABASE_AUTO_MIGRATE=false` và chạy CLI. Xem [migration CSDL](database-migrations.md) và [seed kho đề](exercise-bank-seed.md).

Đợt refactor tổ chức lại UC-04 Reading/Listening, luyện tập liên quan, UC-09 và vị trí các repository còn lại. Logic Speaking vẫn ở `agents/speaking/`; UC-05/UC-06 vẫn ở `app/`; Writing vẫn dùng `prototypes.writing`. Việc chuyển persistence không thay đổi các agent, chính sách chấm hay API của những phần này. Root `pyproject.toml` tiếp tục đóng gói cả ba package để không làm gián đoạn các phần chưa chuyển.

Cài đặt từ root bằng `python -m pip install -e '.[dev]'`. Entrypoint chính là `ielts_agent.main:app`; `ielts_agent.api.main:app` vẫn hoạt động. Sau khi cập nhật source, cài lại editable package nếu môi trường cũ còn trỏ vào `backend/ielts_agent`. Frontend chạy riêng và không truy cập PostgreSQL hoặc key provider trực tiếp.


## Server chung bốn kỹ năng và kế hoạch học

`python -m uvicorn ielts_agent.main:app --host 127.0.0.1 --port 8000`
khởi động một tiến trình FastAPI cho Reading/Listening, Speaking, Writing và cá nhân hóa. `agents/speaking/server.py`
khai báo `APIRouter`; `install_speaking(app)` đăng ký router, thư mục `/static`
và middleware giới hạn audio. `/` giữ giao diện luyện Speaking, `/exam` giữ
thi thử, `/writing` và `/writing/` phục vụ Writing, `/learning` và `/learning/`
phục vụ giao diện kế hoạch học/ôn thẻ,
còn `/docs` liệt kê chung API. Entrypoint Speaking riêng được giữ cho script cũ.
Vòng đời migration PostgreSQL và worker audio Listening vẫn thuộc `api/main.py`;
Speaking dùng PostgreSQL được truyền từ cấu hình `DATABASE_URL` của API chung.

`api/routes/personalization.py:create_personalization_router` giữ 14 endpoint
của demo UC-05/UC-06: overview/dashboard, bắt đầu và quyết định kế hoạch,
trạng thái phiên, ôn SRS, chat, gợi ý từ bài mẫu, tạo/thêm thẻ, chấm câu và
restart/reset. Adapter gọi `app.demo_uc05_uc06.DemoService` trong cùng process,
khởi tạo khi có request đầu tiên và đóng dịch vụ trong lifespan. Các graph
LangGraph, LiteLLM và template HTML được đóng gói cùng ứng dụng.

Cá nhân hóa lưu repository snapshot JSONB, memory, thẻ và checkpoint PostgreSQL
để resume sau restart; thư mục local cũ chỉ là nguồn import/fixture. `LLM_MODEL` chọn model theo
dạng `provider/model`, mặc định `openai/gpt-4.1-mini`; key provider đọc từ `.env`.
Demo vẫn dùng `demo-learner` và dữ liệu mẫu, không tự nhận kết quả Reading/Listening
hay Speaking thật. `GET /api/exam/sessions/{id}/weakness-profile` vẫn là contract
xuất thông tin điểm yếu của Speaking; việc nối vào hồ sơ UC-05 chưa thuộc thay đổi này.

Writing được đưa vào cùng FastAPI qua adapter giữ các endpoint `GET /api/status`,
`POST /api/assess` và `POST /api/suggested-answer`. Adapter gọi lại logic Task 1/2,
RAG rubric và hai grader/moderator trong `prototypes.writing`; runs/errors/vector
dùng adapter PostgreSQL cùng `DATABASE_URL`; không tạo
server HTTP ngầm. Import Writing được trì hoãn tới khi sử dụng, để `.env` riêng
và quy tắc ưu tiên model của prototype không chạy khi khởi động module khác.
Body JSON có giới hạn kích thước và POST giữ kiểm tra Origin cùng server.

HTML được đóng gói; rubric Task 1/2 chính thức, `.env` và file dữ liệu local cũ
không được đưa vào wheel. Live dùng `prototypes/writing/.env`, các biến
`WRITING_A_*`, `WRITING_B_*`, `WRITING_MODERATOR_*` hoặc key/base URL OpenRouter.
Việc dùng chung database không nối errors Writing vào Planning, không thay DTO prototype
hay chính sách chấm band. Standalone `prototypes/writing/app.py` vẫn có thể chạy
riêng khi cần tương thích.

Frontend mặc định dùng `BACKEND_URL` cho Reading/Listening, Speaking và Writing;
`SPEAKING_BACKEND_URL`, `WRITING_BACKEND_URL` là ghi đè tùy chọn. Backend thi thử
UC-09 mặc định gọi Speaking và Writing tại server chung cổng 8000. Next.js tiếp tục
chạy cổng 3000, PostgreSQL host 55432. Đổi cấu hình frontend cần khởi động lại Next.js.

## Persistence PostgreSQL chung

`api/main.py` truyền cùng giá trị cấu hình `DATABASE_URL` vào Speaking, Writing và
cá nhân hóa. Reading/Listening, thi thử và `synthetic_demo` giữ schema/logic cũ.
Các schema mới tách nghiệp vụ trong cùng database:

| Schema | Dữ liệu |
|---|---|
| `speaking` | Sáu bảng phiên, câu trả lời/audio BYTEA, grading, review, UC-09 link và lịch sử chấm; thứ tự trả lời/lịch sử ổn định. |
| `speaking_workflow` | Checkpoint chính thức cho workflow chấm Speaking. |
| `personalization` | `runtime_state`: snapshot JSONB theo learner, giữ ID và semantics repository/memory/SRS hiện có. |
| `personalization_workflow` | Checkpoint chính thức cho graph UC-05/UC-06. |
| `writing` | Runs, lỗi dedup theo attempt/code/quote và vector rubric. |

Migration `008`–`011` quản lý schema và DDL của `PostgresSaver` 3.2.1 qua ledger
hiện có; request không tự chạy DDL. Advisory lock giữ việc cập nhật đồng thời
như serialization cũ; snapshot cá nhân hóa và checkpoint được ghi trong cùng
transaction nghiệp vụ. Không có fallback im lặng sang file/SQLite.

Seed cá nhân hóa nằm trong `infrastructure/db/seeds/personalization.json`, giữ
10 điểm yếu mẫu, baseline plan và hai thẻ. Loader seed backend hiện có dưới
`EXERCISE_BANK_AUTO_SEED` được mở rộng để dùng seed này; lần truy cập cá nhân hóa
đầu tiên cũng chỉ seed nếu chưa có trạng thái. Seed Reading/Listening và dữ liệu
đã có không thay đổi. CLI `import-local` chuyển dữ liệu cũ, idempotent, từ chối
xung đột và giữ nguyên file gốc; checkpoint pickle cần opt-in tin cậy rõ ràng.

Shared database không đồng nghĩa hợp nhất schema nghiệp vụ hoặc tự kết nối mọi
điểm chấm vào Planning. Learner demo, taxonomy, payload API, band policy và nội
dung seed giữ nguyên; chỉ adapter persistence thay đổi. Local store chỉ dùng khi
được chọn rõ cho test offline. Xem [vận hành migration/import](database-migrations.md).
