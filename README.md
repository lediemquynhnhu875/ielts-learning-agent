# IELTS Learning Agent — Nhóm 5

**Demo Phase 2:** xem [kịch bản quay, trạng thái luồng thật và lệnh chạy](docs/phase2-demo.md).
Code đang dùng nằm trong repository `nhom-05`; thư mục `ielts-learning-agent` bên ngoài là bản copy cũ.

Nền hạ tầng hiện tại là một module Python dùng chung cho Study Planner Agent và
các agent Listening, Reading, Writing, Speaking. Chưa phụ thuộc vào FastAPI hay
cơ sở dữ liệu, nên có thể tích hợp vào stack API sau này.

## Thành phần đã có

- `app.core.llm.LLMClient`: điểm gọi model duy nhất, dùng LiteLLM SDK và tên
  model dạng `provider/model`.
- `app.core.cache.TTLCache`: cache TTL + LRU trong bộ nhớ, riêng cho một process.
  Key bao gồm operation, model, messages và tham số sinh kết quả; metadata người
  dùng không ảnh hưởng cache key.
- `app.core.observability.LangfuseTracer`: trace request, cache hit/miss và model
  generation trên Langfuse. Telemetry là best-effort, không làm hỏng lời gọi AI.

## Chạy cục bộ

Yêu cầu Python 3.11+.

```powershell
cd nhom-05
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
```

Điền `OPENAI_API_KEY` và chọn `LLM_MODEL` trong `.env`, sau đó chạy smoke test:

```powershell
python -m app.demo
pytest
```

## Langfuse

Tạo project trên Langfuse Cloud, điền `LANGFUSE_PUBLIC_KEY` và
`LANGFUSE_SECRET_KEY`, rồi đổi `LANGFUSE_ENABLED=true`. Dùng `LANGFUSE_BASE_URL`
để đổi region hoặc Langfuse tự host. Prompt và output bị tắt khỏi trace mặc định;
chỉ bật hai cờ `LANGFUSE_CAPTURE_*` sau khi đã đánh giá chính sách dữ liệu.

Luôn gọi `client.flush()` trong hook graceful shutdown của API để gửi hết event
đang đợi.

## Ví dụ tích hợp agent

```python
from app.core.config import Settings
from app.core.llm import LLMClient

llm = LLMClient(Settings.from_env())
answer = llm.chat(
    operation="planner.generate",
    user_id=learner_id,
    session_id=study_session_id,
    messages=planner_messages,
    metadata={"agent": "study-planner", "prompt_version": "v1"},
)
```

Khi chuyển sang nhiều API instance, thay `TTLCache` bằng Redis để cache được dùng
chung. LiteLLM SDK dùng cấu hình global không thread-safe; ưu tiên async endpoint
trên một event loop hoặc dùng LiteLLM Proxy khi hệ thống đã tách thành nhiều dịch vụ.
# IELTS Learning Agent — Nhóm 5

Nền hạ tầng hiện tại là một module Python dùng chung cho Study Planner Agent và
các agent Listening, Reading, Writing, Speaking. Chưa phụ thuộc vào FastAPI hay
cơ sở dữ liệu, nên có thể tích hợp vào stack API sau này.

## Thành phần đã có

- `app.core.llm.LLMClient`: điểm gọi model duy nhất, dùng LiteLLM SDK và tên
  model dạng `provider/model`.
- `app.core.cache.TTLCache`: cache TTL + LRU trong bộ nhớ, riêng cho một process.
  Key bao gồm operation, model, messages và tham số sinh kết quả; metadata người
  dùng không ảnh hưởng cache key.
- `app.core.observability.LangfuseTracer`: trace request, cache hit/miss và model
  generation trên Langfuse. Telemetry là best-effort, không làm hỏng lời gọi AI.

## Chạy cục bộ

Yêu cầu Python 3.11+.

```powershell
cd nhom-05
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
```

Điền `OPENAI_API_KEY` và chọn `LLM_MODEL` trong `.env`, sau đó chạy smoke test:

```powershell
python -m app.demo
pytest
```

## Langfuse

Tạo project trên Langfuse Cloud, điền `LANGFUSE_PUBLIC_KEY` và
`LANGFUSE_SECRET_KEY`, rồi đổi `LANGFUSE_ENABLED=true`. Dùng `LANGFUSE_BASE_URL`
để đổi region hoặc Langfuse tự host. Prompt và output bị tắt khỏi trace mặc định;
chỉ bật hai cờ `LANGFUSE_CAPTURE_*` sau khi đã đánh giá chính sách dữ liệu.

Luôn gọi `client.flush()` trong hook graceful shutdown của API để gửi hết event
đang đợi.

## Ví dụ tích hợp agent

```python
from app.core.config import Settings
from app.core.llm import LLMClient

llm = LLMClient(Settings.from_env())
answer = llm.chat(
    operation="planner.generate",
    user_id=learner_id,
    session_id=study_session_id,
    messages=planner_messages,
    metadata={"agent": "study-planner", "prompt_version": "v1"},
)
```

Khi chuyển sang nhiều API instance, thay `TTLCache` bằng Redis để cache được dùng
chung. LiteLLM SDK dùng cấu hình global không thread-safe; ưu tiên async endpoint
trên một event loop hoặc dùng LiteLLM Proxy khi hệ thống đã tách thành nhiều dịch vụ.
# nhom-05
SE373 Đồ án cuối kỳ — Nhóm 5: IELTS Learning Agent

Backend **UC-04: sinh bài Reading / script Listening kèm đáp án đã kiểm chứng** dùng OpenAI API; có thể chuyển sang DeepSeek qua cấu hình. Bài chỉ được phát sau khi vượt validator quy tắc, solver độc lập không thấy đáp án, và kiểm tra trùng với ngân hàng.

```powershell
docker compose up -d --wait
python -m venv .venv
./.venv/Scripts/Activate.ps1
python -m pip install -e '.[dev]'
$env:DATABASE_URL = 'postgresql://ielts:ielts_dev_password@localhost:55432/ielts'
$env:OPENAI_API_KEY = 'your-api-key'
python -m uvicorn ielts_agent.main:app --host 127.0.0.1 --port 8000
```

Một tiến trình `ielts_agent.main:app` phục vụ Reading/Listening, Speaking, Writing và kế hoạch học UC-05/ôn tập UC-06 trên cổng **8000**. Trang `/` là luyện Speaking từng câu, `/exam` là thi thử Speaking, `/writing` là giao diện Writing, `/learning` là kế hoạch học và ôn thẻ, `/docs` chứa API dùng chung. Frontend Next.js chạy riêng tại cổng 3000 và gọi backend chung; không cần server Writing tại cổng 8765.

Mở Swagger tại `http://127.0.0.1:8000/docs`. Xem [hướng dẫn cấu hình và API](docs/uc04.md), [cấu trúc agent theo UC](docs/architecture.md), [skill sinh bài](backend/src/ielts_agent/modules/exercise_bank/skills/reading-item-generation/SKILL.md).

Repository PostgreSQL nằm trong module sở hữu nghiệp vụ: `modules/exercise_bank`, `modules/practice`, `modules/mock_exams`, `modules/speaking` và `modules/writing`. `modules/learners/synthetic_repository.py` chỉ quản lý corpus demo đã import. Phần dùng chung `infrastructure/db/` giữ migration, SQL, CLI, import dữ liệu cũ và `seeds/loader.py`; nội dung seed và API giữ nguyên. Test persistence/migration/import được gom tại `backend/tests/integration/`.

Backend đã có [luồng làm bài và chấm Reading/Listening](docs/reading-listening-practice.md): bắt đầu lượt, lưu nháp, mở lại và nộp để chấm theo key bằng code. Khi khởi động, API tự chạy các migration còn thiếu, bao gồm `002_practice.sql` trên CSDL đã tồn tại. Mỗi lượt dùng token riêng; bài ngắn trả số câu đúng/tỷ lệ đúng, chưa quy đổi band.

[Dữ liệu seed cho Kho đề](docs/exercise-bank-seed.md) dùng chung cho luyện tập và thi thử, gồm passage Reading, câu hỏi Listening và audio đã kiểm chứng.

[DATABASE_CONTEXT.md](DATABASE_CONTEXT.md) quy định cấu trúc nội dung và nhóm câu hỏi. PostgreSQL 17 chạy bằng Docker Compose, lưu dữ liệu trong volume. Schema phát triển chỉ triển khai phần UC-04 đã rõ; không tự bổ sung `EXAM`, `EXAM_ITEM` hoặc `answer_sets` còn thiếu đặc tả.

Có thể sao chép [.env.example](.env.example) thành `.env` và điền cấu hình thay cho các biến PowerShell; biến đã có trong shell được ưu tiên. [Migration tự động](docs/database-migrations.md) mặc định bật qua `DATABASE_AUTO_MIGRATE=true`; Docker tạo database, API quản lý schema. PostgreSQL được ánh xạ ra cổng host **55432**, giữ cổng container 5432.

Mã backend và test nằm trong `backend/`. UC-04 có agent điều phối và các agent chuyên trách sinh bài, giải độc lập, kiểm tra an toàn; UC mới được thêm dưới `agents/`. `frontend/` chứa giao diện Next.js; xem [hướng dẫn frontend](frontend/README.md).

```powershell
docker compose exec db psql -U ielts -d postgres -c "CREATE DATABASE ielts_test;"
$env:TEST_DATABASE_URL = 'postgresql://ielts:ielts_dev_password@localhost:55432/ielts_test'
python -m pytest backend/tests --ignore=backend/tests/speaking
```

Kiểm thử model dùng agent giả lập, không tốn phí API; kiểm thử lưu trữ cần PostgreSQL. Cần API key để sinh bài thật. Ngưỡng phát hiện sai đáp án ≥85% và loại nhầm ≤15% phải được đo riêng trên bộ ít nhất 40 câu do người kiểm; kết quả kiểm thử giả lập không chứng minh hai ngưỡng này.

## Agent Speaking (thi thử Speaking ba phần)

`backend/src/ielts_agent/agents/speaking` chạy trọn một phiên IELTS Speaking bằng
giọng nói: Part 1, cue card Part 2 và Part 3 đào sâu từ chính câu trả lời của
người học. Sau phiên, hai giám khảo chạy trên hai model khác nhau chấm độc lập
bốn tiêu chí trên nền band descriptor chính thức; mọi band đều kèm dẫn chứng
trích nguyên văn transcript, và lệch từ 1.0 band thì chuyển giáo viên theo UC-03.

```powershell
python -m pip install -e '.[speaking,dev]'
python -m ielts_agent.agents.speaking.ingest_rubric   # nạp band descriptors, chạy một lần
python -m uvicorn ielts_agent.main:app --host 127.0.0.1 --port 8000
python -m pytest backend/tests/speaking
```

Mở `http://127.0.0.1:8000/exam`. Cần `GROQ_API_KEY` và `SPEAKING_GRADER_MODEL`
trong `.env`; thiếu thì phiên thi vẫn chạy nhưng mọi band là null kèm lý do.

Xem [tài liệu agent Speaking](docs/speaking/README.md) và
[hướng dẫn demo UC-04](docs/speaking/demo-uc04.md). Bộ test không gọi Groq.
Test cần bản thu thật sẽ tự bỏ qua; trỏ `SPEAKING_TEST_FIXTURES` tới thư mục
chứa `sample-01.m4a` và `part2-skill-test-01.webm` nếu muốn chạy đủ.

## Kế hoạch học và ôn tập UC-05/UC-06

Mở `http://127.0.0.1:8000/learning` (hoặc `/learning/`) để dùng giao diện kế hoạch học, duyệt/từ chối kế hoạch, ôn thẻ SRS, chat và tạo thẻ. Không cần khởi động thêm `app.demo_uc05_uc06`: router `api/routes/personalization.py` chuyển các API hiện có của demo vào cùng FastAPI, gồm `/api/uc05/*`, `/api/uc06/*`, `/api/dashboard`, `/api/overview` và các endpoint chat/thẻ.

Điền `OPENAI_API_KEY` và `LLM_MODEL=openai/gpt-4.1-mini` trong `.env` để dùng model cho kế hoạch học và ôn tập; tên model theo dạng `provider/model` của LiteLLM. Backend chung lưu kế hoạch, thẻ, memory và checkpoint vào PostgreSQL theo `DATABASE_URL`. `PERSONALIZATION_DATA_DIR` chỉ còn là nguồn dữ liệu cũ cần import hoặc fixture local được chọn rõ trong test; không chọn nơi lưu của API chung.

Phần cá nhân hóa vẫn dùng `demo-learner`, memory và bài làm mẫu của demo. Việc dùng chung server chưa nối các bài làm Reading/Listening hay đánh giá Speaking thật vào hồ sơ học này. Speaking vẫn cung cấp `GET /api/exam/sessions/{id}/weakness-profile` để tích hợp sau. Entrypoint `ielts_agent.agents.speaking.server:app` vẫn được giữ cho script cũ cần chạy Speaking độc lập.

## Writing trên server chung

Mở `http://127.0.0.1:8000/writing` (hoặc `/writing/`). Các endpoint `GET /api/status`, `POST /api/assess` và `POST /api/suggested-answer` dùng lại logic và validator của `prototypes/writing`; runs, errors và vector rubric được lưu trong PostgreSQL chung. Demo dùng dữ liệu mô phỏng, không phải band đánh giá người học. Chấm live vẫn cần rubric Task 2 (`rubric.json`), Task 1 (`rubric-task1.json`) và cấu hình model/key trong `prototypes/writing/.env`; xem [hướng dẫn Writing](prototypes/writing/README.md).

Frontend và backend thi thử UC-09 mặc định gọi Writing qua server chung. Để `WRITING_BACKEND_URL` trống; chỉ điền khi chủ động chạy Writing riêng. Nếu `.env.local` cũ trỏ Writing tới cổng 8765, xóa giá trị đó rồi khởi động lại Next.js. Entrypoint `python app.py` trong `prototypes/writing` được giữ cho cách chạy độc lập.

HTML Writing được đóng gói cùng ứng dụng; `.env`, rubric chính thức và file dữ liệu local cũ không đi kèm wheel. Dùng chung server chưa đồng bộ lỗi Writing vào hồ sơ Planning và chưa hiệu chỉnh band với giáo viên.

## PostgreSQL dùng chung

Reading/Listening, Speaking, Writing và cá nhân hóa dùng đúng một `DATABASE_URL` của backend chung. Migration startup thêm các schema riêng cho từng nghiệp vụ; không gộp hoặc đổi contract nghiệp vụ thành một bảng chung. Speaking lưu phiên, transcript/audio và chấm điểm; Writing lưu runs/errors/vector; cá nhân hóa lưu snapshot kế hoạch/SRS và checkpoint PostgreSQL. API không tự chuyển sang SQLite/file nếu PostgreSQL lỗi.

Các migration mới `008`–`011` chạy qua cơ chế hiện có. Seed cá nhân hóa được version hóa cùng backend, giữ 10 điểm yếu mẫu, baseline plan và hai thẻ của `demo-learner`. Cờ `EXERCISE_BANK_AUTO_SEED` hiện có tiếp tục dùng loader backend để seed; không có lệnh seed riêng mới. Khởi tạo lần đầu của cá nhân hóa chỉ thêm seed khi chưa có trạng thái.

Dữ liệu SQLite/file cũ không tự xóa. Dùng CLI `import-local` để nhập vào cùng database; xem [migration và chuyển dữ liệu](docs/database-migrations.md). Chỉ dùng `--trust-local-checkpoints` cho checkpoint pickle do chính ứng dụng này tạo và bạn tin cậy. Rubric chính thức vẫn là file cấu hình nội dung; vector truy xuất của Writing nằm trong PostgreSQL. Việc chuyển persistence không thêm đồng bộ bài đánh giá vào Planning hay thay đổi chính sách band.
