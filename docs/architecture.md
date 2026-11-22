# Cấu trúc dự án

Mỗi use case được tổ chức thành một module agent, có agent điều phối và các vai trò cần thiết cho nghiệp vụ đó. UC-04 đã có phần triển khai; các UC tiếp theo dùng cùng cách tổ chức. Frontend Next.js có khu vực riêng và gọi backend chung qua HTTP.

```text
nhom-05/
├── backend/
│   ├── ielts_agent/
│   │   ├── api/
│   │   │   ├── main.py             # FastAPI chung Reading/Listening/Speaking/cá nhân hóa
│   │   │   └── routes/uc04.py      # Route mỏng gọi UC04Agent
│   │   ├── core/
│   │   │   ├── config.py           # Cấu hình dùng chung
│   │   │   └── errors.py           # Lỗi ứng dụng dùng chung
│   │   ├── agents/
│   │   │   └── uc04/
│   │   │       ├── agent.py        # UC04Agent.run: điều phối toàn bộ UC
│   │   │       ├── generator.py    # ItemGenerationAgent.run
│   │   │       ├── solver.py       # BlindSolverAgent.run
│   │   │       ├── safety.py       # ContentSafetyAgent.run
│   │   │       ├── team.py         # UC04Agents: kết nối các vai trò
│   │   │       ├── models.py       # Schema request, draft, solver
│   │   │       ├── ports.py        # Contract dependency cho UC-04
│   │   │       ├── rules.py        # Validator quy tắc bằng code
│   │   │       ├── validation.py   # Đối chiếu kết quả solver
│   │   │       └── skills/
│   │   │           └── reading-item-generation/SKILL.md
│   │   ├── infrastructure/
│   │   │   ├── db/
│   │   │   │   ├── bank.py         # PostgreSQL repository và transaction
│   │   │   │   ├── cli.py          # Chạy migration thủ công khi cần
│   │   │   │   ├── migrations.py   # Ledger, checksum và migration theo thứ tự
│   │   │   │   └── sql/
│   │   │   └── llm/
│   │   │       └── client.py       # JsonLLMClient: OpenAI / DeepSeek
│   │   └── bootstrap.py           # Composition factory kết nối dependency
│   └── tests/
├── frontend/
│   └── README.md                  # Giao diện Next.js và cấu hình backend
├── docs/
├── compose.yaml                   # PostgreSQL 17, host 55432 → container 5432
├── pyproject.toml                 # Cài package và chạy test từ root
└── .env.example
```

`api/routes/uc04.py` chuyển request HTTP sang `UC04Agent.run` và trả kết quả; prompt, quy tắc nghiệp vụ và SQL được giữ trong các module chuyên trách. `agents/uc04` sở hữu prompt/skill, schema, điều phối và validator của UC-04. Ba agent chuyên trách chạy bằng lời gọi model stateless riêng: generator sinh bài, solver tự giải mà không nhận key, safety đánh giá chủ đề và toàn bộ ứng viên.

`infrastructure/llm/client.py` chỉ xử lý gọi provider, JSON, timeout và lỗi kết nối; client dùng chung không chứa prompt nghiệp vụ. `infrastructure/db` triển khai lưu trữ PostgreSQL và transaction. `bootstrap.py` kết nối các implementation với contract trong `ports.py`, cho phép thay bằng fake khi kiểm thử. `core` chứa cấu hình và lỗi dùng chung. Cách tách này dùng dependency injection và contract trực tiếp, không thêm một framework base-agent khi chưa có nhu cầu.

FastAPI lifespan mặc định gọi `Bank.initialize()` trong worker thread trước khi phục vụ request. `infrastructure/db/migrations.py` áp dụng các SQL còn thiếu dưới advisory lock, ghi phiên bản/checksum trong `uc04_schema_migration` cùng transaction. Migration lỗi sẽ dừng startup; tài nguyên agent được đóng cả khi startup thất bại. Có thể tắt bằng `DATABASE_AUTO_MIGRATE=false` và dùng CLI riêng; xem [migration CSDL](database-migrations.md).

Luồng [làm bài Reading/Listening](reading-listening-practice.md) có adapter `api/routes/practice.py`, schema/contract và dịch vụ trong `practice/`, cùng repository `infrastructure/db/practice.py`. `practice/grading.py` chấm theo đáp án bằng code; không gọi agent/LLM. Repository lưu bản chụp nội dung/key, nháp và kết quả qua `002_practice.sql`, dùng transaction và row lock để bảo vệ nộp đồng thời. `api/main.py` kết nối dependency mới, giữ nguyên các route UC-04.

Kế hoạch học UC-05 và ôn tập UC-06 hiện nằm trong package `app/`; adapter `api/routes/personalization.py` đưa demo hiện có vào API chung. Khi thêm UC khác, tạo module điều phối, vai trò, schema và công cụ riêng cho UC đó rồi đăng ký route và dependency tương ứng. Các phần kết nối LLM/CSDL thực sự dùng chung được tái sử dụng từ `infrastructure`, còn prompt và quyết định nghiệp vụ thuộc agent của UC. Các nghiệp vụ Writing/Speaking và cá nhân hoá không bị thay đổi để phục vụ UC-04. Schema nội dung theo [DATABASE_CONTEXT.md](../DATABASE_CONTEXT.md); phần chưa đủ đặc tả không được bổ sung ngầm.

Frontend sẽ gọi contract HTTP và không truy cập PostgreSQL hay API key của model trực tiếp. Quy ước phát triển tiếp nằm trong [frontend/README.md](../frontend/README.md). Lệnh cài đặt vẫn chạy từ root bằng `python -m pip install -e '.[dev]'`; setuptools đóng gói `ielts_agent` trong `backend/`, `app/` và `prototypes.writing` cùng template HTML; kiểm thử các phần tương ứng nằm trong `backend/tests` và `tests`.

## Server chung bốn kỹ năng và kế hoạch học

`python -m uvicorn ielts_agent.api.main:app --host 127.0.0.1 --port 8000`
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
