<div align="center">

<img src="docs/assets/readme-header.svg" alt="IELTS Learning Agent — SE373 Nhóm 5" width="100%" />

<br/><br/>

[![Python](https://img.shields.io/badge/Python-3.11+-213d68?style=for-the-badge&logo=python&logoColor=fff8ec)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-4f7bc4?style=for-the-badge&logo=fastapi&logoColor=fff8ec)](https://fastapi.tiangolo.com/)
[![Next.js](https://img.shields.io/badge/Next.js-Frontend-17233c?style=for-the-badge&logo=nextdotjs&logoColor=fff8ec)](https://nextjs.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-213d68?style=for-the-badge&logo=postgresql&logoColor=fff8ec)](https://www.postgresql.org/)
[![LangGraph](https://img.shields.io/badge/LangGraph-Workflow-eba45e?style=for-the-badge&labelColor=17233c)](https://www.langchain.com/langgraph)
[![LiteLLM](https://img.shields.io/badge/LiteLLM-Multi--LLM-a8571a?style=for-the-badge&labelColor=17233c)](https://docs.litellm.ai/)

![Verification](https://img.shields.io/badge/Verification-Blind%20Solver%20%2B%20Dual%20Grader-4f7bc4?style=for-the-badge&labelColor=17233c)
![Observability](https://img.shields.io/badge/Observability-Langfuse-2f7d4f?style=for-the-badge&labelColor=17233c)

</div>

---

## ✦ Nhóm thực hiện

| Vai trò | Thành viên | Liên hệ |
| :--- | :--- | :--- |
| **Thành viên** | Lê Diễm Quỳnh Như | `23521122@gm.uit.edu.vn` |
| **Thành viên** | Trần Ngọc Hân | `23520437@gm.uit.edu.vn` |
| **Thành viên** | Hồ Huỳnh Thư Nhi | `hhthunhi0706@gmail.com` |
| **Thành viên** | Đinh Thị Quỳnh Hương | `24520640@gm.uit.edu.vn` |
| **Thành viên** | Nguyễn Trương Bảo Châu | `24520210@gm.uit.edu.vn` |

---

## ✦ Tổng quan đề tài

> Làm thế nào để xây dựng một nền tảng luyện thi IELTS tự động vừa sinh đề đáng tin cậy, vừa chấm điểm bám sát band descriptors chính thức với dẫn chứng rõ ràng, đồng thời cá nhân hóa lộ trình học cho từng người học?

**IELTS Learning Agent** là hệ thống đa tác tử (multi-agent) hợp nhất cả 4 kỹ năng **Reading, Listening, Writing, Speaking** cùng **Study Planner (UC-05)** và **Ôn tập ngắt quãng SRS (UC-06)** trên cùng một backend FastAPI (cổng `8000`), một cơ sở dữ liệu PostgreSQL 17 dùng chung (cổng `55432`) và giao diện Next.js (cổng `3000`).

> **Demo Phase 2:** xem kịch bản quay, trạng thái luồng thật và lệnh chạy tại [docs/phase2-demo.md](docs/phase2-demo.md).

---

## ✦ Các phân hệ chính

| Phân hệ | Use Case | Cơ chế nổi bật |
| :--- | :--- | :--- |
| **Reading & Listening** | `UC-04` | Sinh bài bằng LLM, qua validator quy tắc bằng code, **Blind Solver** tự giải không thấy đáp án, kiểm tra trùng lặp và kiểm chứng audio Listening bằng Azure TTS/STT. |
| **Speaking Agent** | `UC-03`, `UC-04` | Thi thử đủ 3 phần (Part 1–3) qua giọng nói (faster-whisper / Groq / Azure), RAG rubric chính thức, **2 giám khảo độc lập (A/B)** kèm dẫn chứng transcript, chấm phát âm local, workflow LangGraph có `teacher_review (interrupt)` khi lệch ≥ 1.0 band. |
| **Writing Agent** | `UC-02`, `UC-03` | Chấm Task 1 & Task 2 dựa trên RAG band descriptors chính thức, **2 giám khảo + Moderator**, lưu runs/errors và vector rubric trong PostgreSQL chung. |
| **Study Planner & SRS** | `UC-05`, `UC-06` | Lập kế hoạch học cá nhân hóa, duyệt/từ chối kế hoạch, ôn thẻ SRS, bộ nhớ dài hạn và checkpoint LangGraph để resume sau restart. |
| **Thi thử & Đánh giá** | `UC-08`, `UC-09` | Thi thử tổng hợp, bộ dữ liệu synthetic, bộ eval tự động (UC-04, UC-09, Speaking) và quy trình chấm tay mù 2 người + phân xử R3 tạo tập gold. |

---

## ✦ Cấu trúc dự án

```text
nhom-05/
├── backend/
│   ├── src/ielts_agent/
│   │   ├── main.py                      # FastAPI hợp nhất 4 kỹ năng + UC-05/UC-06 (port 8000)
│   │   ├── core/                        # Cấu hình và lỗi dùng chung
│   │   ├── api/                         # Router & middleware HTTP chung
│   │   ├── modules/                     # Nghiệp vụ: exercise_bank, practice, mock_exams, speaking,
│   │   │                                # writing, learners, learning_memory, study_planner, srs
│   │   ├── infrastructure/              # PostgreSQL (db/sql, seeds), llm (LiteLLM, cache, Langfuse),
│   │   │                                # checkpoints, azure_speech / azure_stt
│   │   ├── cli/                         # Các lệnh chạy nghiệp vụ thủ công (UC-05, UC-06, seed)
│   │   └── evals/                       # Bộ đánh giá UC-04, UC-09
│   ├── tests/                           # unit/, integration/, api/, evals/
│   ├── tools/                           # synthetic/, imports/, evaluation/, writing/
│   └── data/                            # samples/ (Git), raw/ & generated/ (gitignore)
├── frontend/
│   └── src/
│       ├── app/                         # (auth)/, (platform)/, api/
│       ├── features/                    # UI và logic theo tính năng
│       └── components/ & lib/           # Thành phần & HTTP client dùng chung
├── manual-labeling/                     # Phiếu chấm tay mù, file phân xử R3 & đồng thuận
├── docs/                                # Kiến trúc, API, database/, use-cases/, hướng dẫn demo
└── compose.yaml                         # PostgreSQL 17 (host 55432 -> container 5432)
```

### Lưu trữ PostgreSQL dùng chung

Toàn bộ các phân hệ dùng chung một `DATABASE_URL` với các schema tách biệt theo nghiệp vụ (tự động migrate khi khởi động qua `DATABASE_AUTO_MIGRATE=true`):

| Schema | Dữ liệu lưu trữ |
| :--- | :--- |
| `public` | Kho đề Reading/Listening, lượt luyện tập, thi thử UC-09, ledger migration |
| `speaking` / `speaking_workflow` | Phiên thi, transcript/audio, điểm A/B, teacher review, checkpoint LangGraph |
| `writing` | Runs, lỗi đã khử trùng lặp và vector rubric |
| `personalization` / `personalization_workflow` | Snapshot kế hoạch học, bộ nhớ, thẻ SRS và checkpoint LangGraph |
| `synthetic_demo` | Dữ liệu sinh phục vụ demo và phân tích thống kê |

---

## ✦ Cài đặt & Chạy cục bộ

Yêu cầu **Python 3.11+**, **Node.js 20+** và **Docker**.

### 1. Khởi động PostgreSQL & cài đặt Backend

```bash
cd nhom-05
docker compose up -d --wait

python -m venv .venv
source .venv/bin/activate              # Windows: .\.venv\Scripts\Activate.ps1
python -m pip install -e '.[dev,speaking]'
cp .env.example .env                   # Điền OPENAI_API_KEY / GROQ_API_KEY / DATABASE_URL
```

Nạp rubric Speaking (chạy một lần trên máy mới):

```bash
python -m ielts_agent.modules.speaking.ingest_rubric
```

### 2. Chạy Backend hợp nhất (cổng `8000`)

```bash
python -m uvicorn ielts_agent.main:app --host 127.0.0.1 --port 8000
```

### 3. Chạy Frontend Next.js (cổng `3000`)

```bash
cd frontend
npm install
npm run dev -- --hostname 127.0.0.1 --port 3000
```

### Các đường dẫn chính

| Địa chỉ | Chức năng |
| :--- | :--- |
| `http://127.0.0.1:3000` | Giao diện chính Next.js (Kho đề, Luyện tập, Thi thử, Thống kê, Duyệt điểm) |
| `http://127.0.0.1:8000/docs` | Swagger API dùng chung |
| `http://127.0.0.1:8000/` | Giao diện luyện Speaking từng câu |
| `http://127.0.0.1:8000/exam` | Giao diện thi thử Speaking 3 phần |
| `http://127.0.0.1:8000/writing` | Giao diện Writing Task 1 / Task 2 |
| `http://127.0.0.1:8000/learning` | Giao diện Study Planner (UC-05) & Ôn thẻ SRS (UC-06) |

---

## ✦ Kiểm thử & Đánh giá

```bash
# Tạo database kiểm thử (chạy một lần)
docker compose exec db psql -U ielts -d postgres -c "CREATE DATABASE ielts_test;"

# Chạy bộ test Backend (Reading/Listening/DB)
TEST_DATABASE_URL="postgresql://ielts:ielts_dev_password@localhost:55432/ielts_test" \
  python -m pytest backend/tests/unit/exercise_bank backend/tests/unit/practice backend/tests/unit/mock_exams backend/tests/api backend/tests/evals

# Chạy bộ test Speaking (không gọi API ngoài)
python -m pytest backend/tests/unit/speaking

# Chạy bộ test hạ tầng dùng chung & UC-05/UC-06
python -m pytest backend/tests/unit/infrastructure backend/tests/unit/srs backend/tests/unit/study_planner
```

> Kiểm thử model dùng agent giả lập nên không tốn phí API; kiểm thử lưu trữ cần PostgreSQL. Với Speaking, trỏ `SPEAKING_TEST_FIXTURES` tới thư mục chứa bản thu thật (`sample-01.m4a`, `part2-skill-test-01.webm`) nếu muốn chạy đầy đủ test audio.

---

## ✦ Hạ tầng LLM & Observability

Package `ielts_agent.infrastructure.llm` cung cấp lớp gọi LLM thống nhất cho các agent:

- **`ielts_agent.infrastructure.llm.llm.LLMClient`**: điểm gọi model duy nhất qua LiteLLM (`provider/model`).
- **`ielts_agent.infrastructure.llm.cache.TTLCache`**: cache TTL + LRU trong bộ nhớ theo `(operation, model, messages, params)`.
- **`ielts_agent.infrastructure.llm.observability.LangfuseTracer`**: trace request, cache hit/miss và generation lên Langfuse (best-effort; bật bằng `LANGFUSE_ENABLED=true`, gọi `client.flush()` khi shutdown).

<details>
<summary><b>Xem ví dụ tích hợp <code>LLMClient</code></b></summary>

```python
from ielts_agent.infrastructure.llm.config import Settings
from ielts_agent.infrastructure.llm.llm import LLMClient

llm = LLMClient(Settings.from_env())
answer = llm.chat(
    operation="planner.generate",
    user_id=learner_id,
    session_id=study_session_id,
    messages=planner_messages,
    metadata={"agent": "study-planner", "prompt_version": "v1"},
)
```

</details>

---

## ✦ Tài liệu liên quan

| Tài liệu | Nội dung |
| :--- | :--- |
| [docs/architecture.md](docs/architecture.md) | Kiến trúc hệ thống, server hợp nhất và persistence PostgreSQL |
| [docs/phase2-demo.md](docs/phase2-demo.md) | Kịch bản quay Demo Phase 2 và trạng thái các luồng |
| [docs/uc04.md](docs/uc04.md) | Cấu hình và API sinh bài Reading/Listening (UC-04) |
| [docs/reading-listening-practice.md](docs/reading-listening-practice.md) | Luồng làm bài, lưu nháp và chấm Reading/Listening |
| [docs/speaking/README.md](docs/speaking/README.md) | Tài liệu kỹ thuật Speaking Agent (STT, RAG, Dual Grader, Local PR) |
| [docs/use-cases/writing/README.md](docs/use-cases/writing/README.md) | Hướng dẫn cấu hình rubric và chấm Writing |
| [docs/manual-grading-guideline.md](docs/manual-grading-guideline.md) | Quy trình chấm tay mù 2 người + phân xử R3 tạo tập gold |
| [docs/database-migrations.md](docs/database-migrations.md) | Migration PostgreSQL (`001`–`011`) và CLI `import-local` |
| [docs/database/DATABASE_CONTEXT.md](docs/database/DATABASE_CONTEXT.md) | Đặc tả cấu trúc nội dung và schema dữ liệu |
| [frontend/README.md](frontend/README.md) | Hướng dẫn phát triển giao diện Next.js |

---

<div align="center">

<img src="docs/assets/readme-footer.svg" alt="IELTS Learning Agent Footer" width="100%" />

</div>
