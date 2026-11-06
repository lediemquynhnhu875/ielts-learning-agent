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

## Agent Speaking (thi thử Speaking ba phần)

`backend/ielts_agent/agents/speaking` chạy trọn một phiên IELTS Speaking bằng
giọng nói: Part 1, cue card Part 2 và Part 3 đào sâu từ chính câu trả lời của
người học. Sau phiên, hai giám khảo chạy trên hai model khác nhau chấm độc lập
bốn tiêu chí trên nền band descriptor chính thức; mọi band đều kèm dẫn chứng
trích nguyên văn transcript, và lệch từ 1.0 band thì chuyển giáo viên theo UC-03.

```powershell
python -m pip install -e '.[speaking,dev]'
python -m ielts_agent.agents.speaking.ingest_rubric   # nạp band descriptors, chạy một lần
python -m uvicorn ielts_agent.agents.speaking.server:app --host 127.0.0.1 --port 8010
python -m pytest backend/tests/speaking
```

Mở `http://127.0.0.1:8010/exam`. Cần `GROQ_API_KEY` và `SPEAKING_GRADER_MODEL`
trong `.env`; thiếu thì phiên thi vẫn chạy nhưng mọi band là null kèm lý do.

Xem [tài liệu agent Speaking](docs/speaking/README.md) và
[hướng dẫn demo UC-04](docs/speaking/demo-uc04.md). Bộ test không gọi Groq.
Test cần bản thu thật sẽ tự bỏ qua; trỏ `SPEAKING_TEST_FIXTURES` tới thư mục
chứa `sample-01.m4a` và `part2-skill-test-01.webm` nếu muốn chạy đủ.
