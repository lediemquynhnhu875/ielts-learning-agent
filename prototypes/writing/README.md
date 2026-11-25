# Writing — MVP Task 1/2 trên server chung

## Chạy ngay

Từ root của repo, dùng Python 3.11+ và môi trường backend:

```powershell
docker compose up -d --wait
python -m pip install -e '.[dev]'
python -m uvicorn ielts_agent.api.main:app --host 127.0.0.1 --port 8000
```

Mở `http://127.0.0.1:8000/writing` (hoặc `/writing/`), nhập bài và chọn Demo. Demo dùng điểm cố định để kiểm
hai giám khảo, validator, moderator và log. **Không đánh giá band của người học.**

Backend chung phục vụ `GET /api/status`, `POST /api/assess` và
`POST /api/suggested-answer`; không cần tiến trình Writing tại cổng 8765.
`/docs` của server chung liệt kê các API. Logic demo/live và cấu hình model của prototype được giữ nguyên; API chung lưu
runs/errors/vector vào PostgreSQL theo `DATABASE_URL` được backend truyền vào. Writing chỉ nạp khi sử dụng, không thay biến môi
trường của các module khác ngay lúc API chung khởi động.

Cách chạy độc lập cũ vẫn dùng được: `cd prototypes/writing`, rồi `python app.py`
(Python 3.10+, thư viện chuẩn), mở `http://127.0.0.1:8765`. Đây là lựa chọn tương
thích; không chạy thêm tiến trình này khi đã dùng backend chung.

## Chấm thật

1. Tải Writing Band Descriptors từ nguồn chính thức:
   https://ielts.org/cdn/ielts-guides/ielts-writing-band-descriptors.pdf
2. Kiểm tra trang bảng Task 2 (bản May 2023: trang PDF 7–9).
3. Nhập PDF trên máy:

```powershell
python -m pip install pypdf
python import_rubric.py "C:\duong-dan\ielts-writing-band-descriptors.pdf" --license "<điều khoản đã được nhóm rà soát>"
```

Để nhập Task 1, dùng cùng PDF và chỉ rõ các trang có bảng Task Achievement:

```powershell
python import_rubric.py "C:\duong-dan\ielts-writing-band-descriptors.pdf" --task 1 --pages <trang> --license "<điều khoản đã được nhóm rà soát>"
```

PDF importer giữ nguyên bảng gốc và đánh dấu `band=all`; do PDF không đảm bảo trích
đúng từng ô, đây là chế độ dự phòng, cần rà soát thủ công thứ tự cột. Để dùng chunk
đúng `test_part × criterion × band`, chuẩn bị JSON đã rà soát gồm 9 chunk mỗi tiêu chí
(band 1–9), mỗi chunk có `test_part`, `criterion`, `band`, `version`, `text`, rồi nhập:

```powershell
python import_rubric.py --task 1 --chunks-json .\task1-rubric-chunks.json --license "<điều khoản đã được nhóm rà soát>"
```

Importer lưu rubric Task 1 riêng ở `rubric-task1.json`. Không công bố raw
PDF/rubric lên repo khi chưa kiểm tra điều kiện sử dụng. Thiếu rubric đúng task thì
backend từ chối chấm, không dùng rubric Task 2 thay cho Task 1.

4. Từ thư mục `prototypes/writing`, với OpenRouter, làm theo OPENROUTER.md: chạy setup_openrouter.py để tạo .env.
   App tự đọc .env. Một OPENROUTER_API_KEY dùng chung cho ba model.
   Hoặc cấu hình biến môi trường riêng từng provider như ví dụ dưới.
   Ví dụ (không ghi key thật vào source hoặc commit):

```powershell
$env:WRITING_A_BASE_URL = 'https://your-provider.example/v1'
$env:WRITING_A_MODEL = 'your-model-id'
$env:WRITING_A_API_KEY = '<your-key>'
```

Làm tương tự cho B và MODERATOR, khởi động lại backend chung, chọn Live. Adapter dùng giao thức
Chat Completions tương thích với JSON response_format. Provider không hỗ trợ giao
thức này cần adapter riêng. Feedback dùng model A. Chưa chạy kiểm chứng provider thật.

## Chức năng đã triển khai

- Giao diện prototype nhập đề/bài, đếm từ, xem điểm tiêu chí và evidence, tải JSON/trace.
- API nhận Task 1 kèm mô tả số liệu/biểu đồ, dùng ngưỡng 150 từ và rubric Task 1;
  Task 2 dùng ngưỡng 250 từ và rubric Task 2. Frontend nhóm gửi Task 1 cùng dữ liệu
  bảng số liệu sang API thật, không dùng kết quả mẫu.
- Hai giám khảo độc lập; tối đa 1 lượt đầu + 2 lần sửa đầu ra không hợp lệ.
- Local RAG: lọc task/criterion/band, embed feature-hash và xếp hạng qua vector PostgreSQL trong API chung; ghi chunk IDs/version/score vào trace; thiếu rubric phù hợp thì dừng, không fallback sang Task khác.
- Bài mẫu gợi ý cho cả Task 1 và Task 2: endpoint riêng truy xuất rubric đúng task qua RAG; Task 1 nhận dữ liệu biểu đồ, tạo report 150–190 từ và nêu overview/comparisons, Task 2 tạo essay 250–320 từ; cả hai kiểm alignment TR/CC/LR/GRA với chunk IDs và tối đa 3 lần sinh/sửa.
- Bài mẫu và trace được lưu trong runs, không ghi vào bảng errors/hồ sơ người học; UI ghi rõ đây là ví dụ AI tham khảo, không phải đáp án chính thức.
- Kiểm đủ tiêu chí, band, quote/vị trí trong bài và descriptor quote/ID đúng rubric đã truy xuất.
- Gắn cờ bài dưới độ dài, prompt injection, bài có dấu hiệu lạc đề; chặn Task Response/
  Task Achievement ở tối đa 5.0 khi hai giám khảo đồng ý lạc đề (hoặc moderator kết luận).
- Tool so khớp 5-gram với `plagiarism_corpus.json` nếu corpus có mẫu kèm source/license;
  nếu corpus chưa có dữ liệu thì trace báo `unavailable`, không khẳng định bài sạch.
- Corpus cục bộ có dạng `{"samples":[{"sample_id":"…","text":"…","source":"URL","license":"CC BY 4.0"}]}`; chỉ thêm mẫu được phép dùng, file được ignore để tránh đẩy nội dung mẫu lên Git.
- Đối chiếu khi một tiêu chí lệch >=1.0; lệch >=1.5 có điểm tạm cần người xem.
- Feedback tối đa hai câu, kiểm quote trước khi lưu lỗi qua adapter persistence.
- Hai tool get_writing_rubric, save_writing_errors; tài liệu quy trình skill riêng.
- Lưu runs đã khử quote và lỗi không trùng theo attempt_id + error_code + quote hash.

## Chính sách và tích hợp

- Offset là Unicode code points, đầu bao gồm/cuối không bao gồm. Frontend JS cần
  dùng Array.from(text) khi tô sáng thay vì String.slice trên code units.
- Giữ điểm trung bình tiêu chí dạng thô (có thể .25/.75). Điểm Task 1/Task 2 hiển thị
  làm tròn half-up 0.5 đúng một lần, là chính sách sản phẩm chưa hiệu chỉnh.
- overall_band là ước lượng của task được nộp, không phải điểm toàn Writing.
- Schema outbound hiện là DTO prototype, chưa khớp hoàn toàn database của nhóm.
  Adapter cần ánh xạ ASSESSMENT, GRADING, GRADING_CRITERION, EVIDENCE_SPAN,
  CRITERION_REF, RECONCILIATION, FINAL_SCORE; Planning tiếp nhận lỗi để tạo memory.
- errors của API chung lưu trong schema `writing` cùng database; không gọi Planning API. Mã lỗi do model tạo phải được
  ánh xạ taxonomy chung trước khi tích hợp. Regrade/retraction chưa xử lý.
- final nghĩa là pipeline hoàn tất, không có nghĩa đã được giáo viên duyệt.
- Evidence tồn tại không chứng minh nhận xét đúng; cần đánh giá có người chấm.

## Kiểm thử

```powershell
python -m unittest -v test_app test_openrouter
```

Unit tests kiểm demo, validator, retry loop, RAG metadata-filter và adapter
OpenRouter bằng mock; không gọi model thật và không phải benchmark độ chính xác band.

RAG lọc metadata (`test_part` + `criterion` + `band`), tạo embedding feature-hash cục bộ và lưu
vector vào PostgreSQL của backend chung; truy xuất/ranking chạy trong máy, không gửi bài người học tới embedding
provider. Đây là embedding lexical nhẹ, không phải model ngữ nghĩa pretrained. Trace ghi
method, version, query hash, điểm tương đồng và selected chunk IDs, không ghi nguyên câu hỏi.
Task 1 chỉ chấm Live sau khi
nhập và rà soát `rubric-task1.json`; status API báo sẵn sàng riêng cho từng task.

## Chưa hoàn thiện

Chưa có pretrained semantic embedding, corpus mẫu hợp lệ để đo phát hiện đạo văn,
sinh đề, giáo viên duyệt, đồng bộ Planning, telemetry chi phí, benchmark đủ nhãn,
hiệu chỉnh điểm, CI trong repo nhóm.
Task 1 phụ thuộc file rubric chính thức do người dùng nhập và rà soát. Quy trình skill chưa được đăng
ký theo framework của nhóm. Đây là bản local cho phát triển, không triển khai public.
Không nhập dữ liệu nhạy cảm khi gửi bài qua provider bên ngoài.

## Thứ tự tiếp tục

1. Chạy demo, kiểm JSON cùng bạn Speaking và Planning.
2. Nhập rubric, cấu hình provider nhóm, chạy 3–5 bài thật.
3. Hoàn thiện ánh xạ taxonomy và luồng đồng bộ nghiệp vụ với Planning khi có đặc tả.
4. Đánh giá trên dev/test có điểm người chấm, sau đó mới báo MAE/QWK.

## Chấm Writing cho UC-09

Backend thi thử gọi `POST /api/assess` với `mode="live"` cho từng task. Task 1 cần
`task="task1"` và `visual` gồm `text` mô tả đầy đủ dữ liệu đã xuất bản, cùng `image_url`
nếu có ảnh. URL ảnh dùng HTTPS hoặc dữ liệu inline PNG, JPEG, WebP. Các model A, B và
moderator dùng cho Task 1 phải hỗ trợ ảnh đầu vào và JSON đầu ra. Task 2 dùng luồng hiện có.

Nhập thêm `rubric-task1.json` bằng `python import_rubric.py OFFICIAL_PDF --task 1 --pages PAGE_LIST --license "<điều khoản đã được nhóm rà soát>"`.
Thay `PAGE_LIST` bằng các số trang chứa bảng Task Achievement của PDF. Task 2 tiếp tục
dùng `rubric.json`. Đặt hai file rubric cạnh `app.py`, cấu hình model trong `.env`
cùng thư mục và khởi động lại backend chung. UC-09 mặc định gọi Writing trên
`http://127.0.0.1:8000`; `WRITING_BACKEND_URL` chỉ cần điền khi chạy riêng.

## Cấu hình, dữ liệu và giới hạn khi gộp

Frontend cũng mặc định dùng `BACKEND_URL` cho Writing. Xóa giá trị cũ
`WRITING_BACKEND_URL=http://127.0.0.1:8765` khỏi `frontend/.env.local` và khởi động
lại Next.js nếu muốn dùng server chung. `WRITING_MODE=live|demo` phía Next.js giữ
nguyên cách server chọn chế độ chấm; không tự chuyển sang demo khi model lỗi.

Wheel chứa package `prototypes.writing` và `index.html`. Rubric chính thức,
`prototypes/writing/.env` và file SQLite cũ không được đóng gói; môi trường cài mới
phải cung cấp các file/config cần thiết để chấm live. Shared API giữ kiểm tra
Origin cho POST và giới hạn body JSON của prototype. Không thay schema/điểm,
không tạo đồng bộ errors sang hồ sơ Planning, và không xác nhận chất lượng band
chỉ từ việc các test kỹ thuật chạy thành công.

## PostgreSQL và dữ liệu Writing cũ

API chung truyền cùng `DATABASE_URL` đang dùng cho các kỹ năng khác vào Writing.
Migration `010_writing_postgres.sql` tạo `writing.runs`, `writing.errors` và
`writing.rubric_vectors`; migration startup dùng runner backend hiện có, không
DDL trong request và không tự fallback sang SQLite. Logic đếm từ, rubric Task 1/2,
model, validator, moderation, redaction và cách dedup lỗi không đổi.

Rubric JSON chính thức vẫn là nguồn nội dung được nhập và rà soát; vector tạo từ
rubric nằm trong PostgreSQL. Không đưa rubric/key vào seed hay wheel. File SQLite
cũ chỉ là nguồn import; CLI `import-local --writing-db PATH --writing-vectors PATH`
nhập runs/errors/vector vào database chung, chạy lại không nhân bản và từ chối
bản ghi trùng khóa khác nội dung. File gốc được giữ nguyên. Xem
[hướng dẫn chuyển dữ liệu](../../docs/database-migrations.md).

Các fixture/test offline vẫn có thể chọn store local rõ ràng. Cấu hình đó không
làm API chung lưu file khi PostgreSQL chưa sẵn sàng. Chuyển storage không tạo
đồng bộ errors với Planning và không thay chất lượng/ý nghĩa band.
