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
<<<<<<< Updated upstream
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

UC-04 có `ItemGenerationAgent` sinh passage Reading hoặc script Listening theo
chủ đề và band mục tiêu, trả về dữ liệu có cấu trúc bằng Pydantic.
Hỗ trợ OpenAI/DeepSeek, cấu hình model qua biến môi trường; metadata ghi lại
model, phiên bản prompt và hash nội dung skill.

```powershell
python -m venv .venv
./.venv/Scripts/Activate.ps1
python -m pip install -e '.[dev]'
Copy-Item .env.example .env
# Điền API key trong .env trước khi gọi provider thật.
python -m pytest
```

Xem [cấu hình và cách gọi agent](docs/item-generation.md) và
[skill sinh bài](backend/ielts_agent/agents/uc04/skills/reading-item-generation/SKILL.md).
Tests dùng provider giả lập, không cần API key hoặc kết nối mạng.

Prompt yêu cầu Reading 600–900 từ hoặc Listening 400–700 từ, 8–13 câu với ít
nhất ba dạng câu. Đầu ra được parse và kiểm tra schema; validator quy tắc,
solver độc lập, API, PostgreSQL và tổng hợp audio thuộc các phần tiếp theo.
=======
>>>>>>> Stashed changes
