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
