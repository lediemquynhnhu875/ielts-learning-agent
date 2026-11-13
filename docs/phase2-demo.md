# Demo Phase 2

Làm việc trong **nhom-05**, nhánh `feat/41-speaking-langgraph`. Không chạy bản copy
`ielts-learning-agent` bên ngoài repository này. Các kết quả dưới đây được kiểm tra
trên máy local ngày 13/11/2026; dữ liệu PostgreSQL, audio, SQLite và key không đi theo Git.

## Các màn dùng khi quay

| Địa chỉ | Dữ liệu và luồng |
|---|---|
| http://127.0.0.1:3000/exercises | Người học: Reading/Listening lấy API thật; Writing/Speaking là danh mục đề mẫu. |
| http://127.0.0.1:3000/exercises/23c3f0ef-d8a5-408f-a371-730bc0c19bbb | Reading “Borrowing More Than Books”, 10 câu đã kiểm chứng, làm và chấm thật. |
| http://127.0.0.1:3000/exercises/bdbc5bd4-7102-4895-bcee-76d06e233e33 | Listening “Community Garden Volunteering Placement”, 8 câu, WAV Azure đã kiểm chứng 8/8 câu bằng Azure STT. |
| http://127.0.0.1:3000/exercises/sp-002 | Speaking trên UI Next.js của nhóm: bắt đầu, ghi âm/chọn file hoặc luyện chữ, Part 1–3, lưu và tiếp tục, chấm và xem điểm A/B. Backend 8010 chỉ xử lý API phía sau. |
| http://127.0.0.1:8765 | Backend Writing chạy phía sau UI; không dùng giao diện prototype làm màn demo chính. |
| http://127.0.0.1:3000/writing/wr-001 | Giao diện Writing Next.js: đề mẫu, Task 2 gọi backend live; bài viết phải phù hợp đề trên màn hình. |
| http://127.0.0.1:8000/docs | API bài, lượt làm, trace; API riêng tư cần Authorize bằng token local. |

Trang chủ, Thống kê, Cài đặt, Kiểm tra đầu vào (kết quả lần trước), Duyệt điểm và trang bài làm `/history/{id}` **đọc PostgreSQL**
(schema `synthetic_demo`, xem mục dữ liệu sinh bên dưới) qua `GET :8000/api/demo/...`:
hồ sơ người học giả lập, band, bài làm, lỗi gộp thành điểm yếu và hàng đợi duyệt.
Kế hoạch tuần, thẻ ôn, tỉ lệ đúng Reading/Listening ở Thống kê vẫn là mẫu và có ghi
“mẫu giả lập”. Cài đặt lưu mục tiêu, ngày thi, giờ học mỗi tuần và ngày nghỉ vào cùng hồ sơ
(`PATCH /api/demo/learners/{id}/profile`), nên trang chủ và Thống kê đổi theo; lựa chọn lưu audio
chỉ giữ trong trình duyệt. Câu bị báo sai, đăng nhập và đăng ký vẫn là **mock**.
Quyết định Duyệt/Sửa/Từ chối trên `/reviews/{id}` chưa ghi vào DB (chưa có đăng nhập
giáo viên để kiểm quyền); không lấy thao tác này làm bằng chứng người duyệt thật.
Đổi giữa người học và giáo viên bằng nút **Xem với vai trò** ở cuối thanh bên (lưu trong cookie `demo-role`, không cần sửa code); `/reviews`, `/learners`, `/answers` chỉ hiện ở vai Giáo viên.

**Giao diện demo chính là UI/UX trong `nhom-05/frontend`**, bắt đầu tại
http://127.0.0.1:3000/exercises. Speaking đã tích hợp trực tiếp trong UI này,
không mở `/exam` hay tab khác. Thiết kế giữ thanh bên navy, thẻ kính và nút viên
thuốc của nhóm. Chọn một đề Speaking đã phát hành như `sp-002`; `sp-001` còn ở
trạng thái dự phòng nên người học không truy cập được.

## Đối chiếu tiêu chí Phase 2

| Tiêu chí | Bằng chứng cần quay |
|---|---|
| RAG có nguồn | Speaking gọi `POST :8010/api/speaking/rubric/search` với `{"query":"fluency coherence hesitation repetition","criterion":"FC","top_k":2}`. Hiện `chunk_id`, `source_url`, `page`, `version` và điểm retrieval; khi chấm hiện descriptor refs và quote transcript. Corpus có nguồn chính thức, thuật toán là BM25 + LSA + RRF + feature rerank. |
| Lưu state, dừng và chạy tiếp | Làm Reading vài câu, reload để thấy nháp; với Speaking ngay trên Next.js bấm tạm dừng rồi tiếp tục, reload vẫn mở lại phiên theo thẻ đề. LangGraph lưu checkpoint SQLite; khi chờ giáo viên, khởi động lại **8010**, mở lại phiên rồi duyệt. Giữ nguyên DB và phiên đang chờ. |
| Nén context | Trên Speaking hiển thị `context_compression` trong kết quả chấm, gồm tokens trước/sau, budget, steps. Phiên ngắn có thể `applied=false`; không tuyên bố đã nén nếu chưa vượt budget. Test `test_context.py` kiểm tra trường hợp vượt budget. |
| LangGraph và người duyệt | `grade → teacher_review (interrupt) → publish`; `GET :8010/api/exam/sessions/{session_id}/workflow` hiện thread, next, events và checkpoints. API giáo viên có thể resume cùng thread; màn `/reviews` Next.js đọc hàng đợi thật từ PostgreSQL nhưng quyết định chưa ghi DB, chưa phải bằng chứng duyệt thật. Chỉ khi lệch điểm/dẫn chứng không đạt mới cần duyệt; không ép điểm AI để tạo ca lệch. |
| ≥3 use case | Đề xuất trình bày **sinh và kiểm chứng bài (UC04)**, **chấm và phản hồi hai giám khảo**, **giáo viên giải quyết chênh lệch (UC03)**. Đối chiếu mã UC chấm với phân công chính thức của nhóm. Reading và Listening là hai nhánh của UC04, không tự tính là hai UC độc lập. Writing Task 2 live là một luồng chấm thật bổ sung. |

Không cần liên hệ hay xin thêm key để chạy cấu hình local hiện tại. Nếu nhóm phân
công UC02/UC05 cho thành viên khác, ghép phần quay thật của họ để đáp ứng đúng danh
sách UC đã đăng ký. Study Planner ở trang Thống kê hiện chưa phải agent chạy thật.

## Chuẩn bị và chạy

Từ thư mục `nhom-05`, dùng Python 3.11+ và môi trường đã cài package.
Trên máy hiện tại, thay `python` bằng `../.venv/bin/python`; các lệnh backend cần
`PYTHONPATH=backend` nếu chưa cài editable package.

```bash
docker compose up -d --wait
python -m pip install -e '.[dev,speaking]'
python -m uvicorn ielts_agent.api.main:app --host 127.0.0.1 --port 8000
```

Terminal khác, vẫn ở `nhom-05`:

```bash
python -m uvicorn ielts_agent.agents.speaking.server:app --host 127.0.0.1 --port 8010
```

Writing và frontend, mỗi lệnh chạy trong terminal riêng:

```bash
python prototypes/writing/app.py
```

```bash
cd frontend
npm run dev -- --hostname 127.0.0.1 --port 3000
```

`nhom-05/.env` local đã cấu hình DeepSeek, Azure, Groq, `API_TOKEN`, ngân sách
generator 32768 / solver 16384 và timeout 240 giây. `frontend/.env.local` dùng cùng
`API_TOKEN` phía server; khi đổi token cần khởi động lại cả backend và Next.js.
Không quay terminal có nội dung `.env` hoặc hộp Authorize hiện token.

UI Writing dùng `WRITING_MODE=live` trong `frontend/.env.local`. Backend Writing đọc `prototypes/writing/.env`: A=`deepseek-flash`, B=`deepseek-v4-pro`,
moderator=`deepseek-flash`; các vai trò dùng `WRITING_*_BASE_URL=https://api.deepseek.com`
và key local. `WRITING_DEEPSEEK_THINKING=disabled` tránh dùng hết ngân sách JSON vào
thinking. Tham khảo [hướng dẫn DeepSeek](https://api-docs.deepseek.com/guides/thinking_mode/).
Vẫn có thể dùng [OpenRouter](../prototypes/writing/OPENROUTER.md) theo cấu hình cũ.

Rubric Writing local được nhập từ trang 7–9 của
[Writing Band Descriptors chính thức](https://ielts.org/cdn/ielts-guides/ielts-writing-band-descriptors.pdf),
đã kiểm tra hình ảnh ba bảng Task 2. PDF và rubric không commit. Khi cài trên máy
khác, làm lại bước import theo README Writing. Speaking cũng cần ingest rubric
trên máy mới: `python -m ielts_agent.agents.speaking.ingest_rubric`.

Kiểm tra trước khi quay (chỉ đọc, không tốn lượt chấm AI):

```bash
python scripts/check_phase2.py
```

Script kiểm tra kho bài, WAV, cấu hình Speaking/Writing và proxy Next.js. PASS
không thay thế việc thử micro hoặc chấm AI live trước buổi quay.

## Kịch bản 8–10 phút

1. **30 giây:** giới thiệu ba luồng và nhãn mock. Tránh dành nhiều thời gian cho dashboard.
2. **2 phút:** Kho đề → Reading đã tạo → nhập vài đáp án → reload → nộp → xem đúng/sai,
   đáp án và evidence. Bài ngắn hiển thị raw score, không tự quy band IELTS.
3. **1 phút:** Listening → nghe WAV → làm/nộp; giải thích audio đã qua TTS → STT → kiểm chứng
   theo câu. Khi thi thử audio chỉ phát một lần; dùng chế độ Luyện nếu cần tua khi quay.
4. **2 phút:** từ Kho đề ở cổng 3000 chọn Speaking đã phát hành → Bắt đầu Speaking → trả lời
   micro (hoặc Luyện gõ chữ, ghi rõ điểm tạm tính) → tạm dừng/reload/tiếp tục → chấm → xem A/B
   và bấm dẫn chứng để tô sáng trong transcript. Part 2 có ghi chú và thời gian chuẩn bị.
   Cùng một giao diện Next.js suốt phiên; không mở trang Speaking standalone.
5. **2 phút:** trang chủ/Thống kê của người học giả lập (điểm yếu gộp từ lỗi, bấm sang bài làm
   có lỗi tô sáng), rồi đổi sang giáo viên mở Duyệt điểm: hàng đợi bài Writing có band model
   độc lập lệch kịch bản, đọc từ PostgreSQL; nói rõ quyết định chưa ghi DB. Khi chứng minh kỹ thuật
   LangGraph, dùng workflow API/test interrupt–restart–resume; ghi rõ grader trong test là stub.
   Không nói thao tác duyệt mock đã cập nhật điểm thật. Bản tích hợp Speaking lần này gồm luồng
   người học; chưa mở quyền duyệt giáo viên qua proxy khi chưa có đăng nhập thật.
6. **1–2 phút:** từ Kho đề mở Writing Task 2, dùng bài phù hợp đề → xem kết quả A/B, moderator
   và sửa lỗi ngay trong UI Next.js (server đã đặt chế độ Live).
   Luồng live đã thử bằng bài sinh giả lập về làm việc tại nhà, 329 từ, trả `final` trong lần kiểm tra.
   Điểm đó là kết quả AI của bài thử, chưa có nhãn giáo viên để đánh giá độ chính xác.

## Bộ dữ liệu sinh và PostgreSQL

Đã sao chép dữ liệu từ `../data` vào `nhom-05/data` local (Git ignore).
Đây là dữ liệu sinh có lỗi được chủ động cài vào, không phải bài chuẩn hoặc nhãn
gold của giáo viên, không đưa vào bảng bài đã verified.

```bash
python scripts/import_synthetic.py --check
python scripts/import_synthetic.py
```

Có thể dùng `--data-dir ../data` để đọc trực tiếp thư mục ban đầu. Importer hỗ trợ
JSON array và JSONL, kiểm khóa và quan hệ trước khi nhập, chạy trong một transaction
và dùng schema riêng **synthetic_demo**. Chạy lại cập nhật cột chuẩn hóa lẫn raw,
không tạo bản ghi trùng. Không xóa các bản ghi cũ nếu lần nhập mới không chứa chúng.

| Bảng trong synthetic_demo | Số hàng đã nhập |
|---|---:|
| learners | 200 |
| grid_cells | 93 |
| gen_jobs (lần thử cuối của mỗi job) | 93 |
| gen_job_attempts (toàn bộ lịch sử retry) | 168 |
| answers | 87 |

Schema gốc ngoài repo vẫn giữ nguyên. Bản dùng cho importer nằm ở
`scripts/synthetic/schema.sql`, cập nhật upsert và chọn retry cuối. Không dùng
ví dụ `\copy` text của schema gốc với JSON có ký tự escape; importer dùng Jsonb
parameter để bảo toàn nội dung.

Giáo viên xem **toàn bộ** dataset: `/learners` (200 học viên, lọc có bài làm/chờ duyệt, bấm vào xem hồ sơ),
`/answers` (87 bài Writing/Speaking), `/stats` (tỉ lệ lệch band theo tiêu chí trên 69 bài Writing, học viên
theo band, pipeline sinh: job đạt, tỉ lệ đạt lần đầu, số lượt, độ trễ, token, lý do validator loại),
và mục "Nguồn sinh" ở `/history/{id}` (ô kịch bản, kế hoạch cài lỗi, từng lượt chạy). Như vậy mọi bảng
`learners`, `answers`, `grid_cells`, `gen_jobs`, `gen_job_attempts` đều có trên giao diện.

Backend 8000 đọc dataset qua các endpoint, cần cùng `API_TOKEN` (thêm `GET /api/demo/stats`):
`GET /api/demo/learners`, `/api/demo/learners/{learner_id}` (hồ sơ, bài làm, `error_summary`),
`/api/demo/answers?skill=&learner_id=&review=` và `/api/demo/answers/{answer_id}` (bài, lỗi, band
theo tiêu chí của kịch bản và model độc lập). `review=true` lấy bài có
`band_validation.status = drift_exceeded_review` (26 bài Writing). Trang chủ/Thống kê dùng
`DEMO_LEARNER_ID` trong `frontend/.env.local` nếu có, mặc định người có nhiều bài nhất.
Bài Speaking sinh không gắn learner và không có band model, nên không vào hàng đợi duyệt;
dữ liệu không có mốc thời gian từng bài nên Thống kê không vẽ đường xu hướng band.
Agent lập kế hoạch chưa đọc dataset này.

## Kiểm thử và bằng chứng local

```bash
python -m pytest backend/tests -q
python -m pytest backend/tests/speaking/test_workflow.py backend/tests/speaking/test_context.py -v
python -m unittest discover -s prototypes/writing -p 'test_*.py' -q
cd frontend
npm test
npm run lint
npm run build
```

Trong lần chuẩn bị: backend 880 passed, 67 skipped, 15 subtests passed; frontend
275 test passed, Writing 29 test passed, lint và production build qua. Các test skip cần DB test riêng hoặc
fixture audio, không được tính là đã chạy. Import PostgreSQL đã chạy hai lần có cùng
số hàng. Smoke test Reading/Listening dùng key chuẩn đạt 10/10 và 8/8, xác minh lưu
nháp/mở lại/nộp/chấm; không phải benchmark chất lượng sinh hay khả năng người học.

`.cache/demo` chứa JSON local của bài sinh, kết quả audio, lượt smoke test và Writing
live; file có hậu tố `private` chứa token lượt làm. Không commit hoặc chia sẻ nguyên
thư mục này. Corpus, session SQLite và audio cũng chỉ lưu local. Kiểm thử giao diện dùng Playwright local: bắt đầu/gửi câu trả lời/tạm dừng/reload/tiếp tục
qua API thật; ghi âm/dừng/nghe thử bằng thiết bị micro giả lập (không gửi audio giả tới provider);
điểm A/B và tô sáng evidence dùng replay bản ghi đã có trong browser context riêng.
Đã kiểm tra ảnh desktop/mobile. Cần thử micro thật trước buổi quay.
