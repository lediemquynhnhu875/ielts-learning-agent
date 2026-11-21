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
`/docs` của server chung liệt kê các API. Logic demo/live, SQLite và cấu hình model
của prototype được giữ nguyên. Writing chỉ nạp khi sử dụng, không thay biến môi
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
python import_rubric.py "C:\duong-dan\ielts-writing-band-descriptors.pdf"
```

Importer giữ nguyên các bảng Task 2 đầy đủ, không tự dựng descriptor theo band.
Mỗi tiêu chí nhận cùng bảng đầy đủ và yêu cầu dùng đúng cột. Cần kiểm tra rubric.json
thủ công vì PDF có thể trích xuất sai thứ tự cột. Không công bố raw PDF/rubric lên
repo khi chưa kiểm tra điều kiện sử dụng. Không có rubric thật thì live từ chối chấm.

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

- Giao diện nhập đề/bài, đếm từ, xem điểm tiêu chí và evidence, tải JSON/trace.
- Hai giám khảo độc lập; tối đa 1 lượt đầu + 2 lần sửa đầu ra không hợp lệ.
- Local metadata-filtered RAG: trước khi chấm, lấy rubric chunks đúng Task và đủ bốn criterion; ghi chunk IDs/version vào trace; thiếu rubric phù hợp thì dừng, không fallback sang Task khác.
- Bài mẫu gợi ý Task 2 theo yêu cầu: endpoint riêng truy xuất cùng rubric qua RAG, sinh câu trả lời mới theo band mục tiêu, kiểm 250–320 từ và alignment TR/CC/LR/GRA với chunk IDs; tối đa 3 lần sinh/sửa.
- Bài mẫu và trace được lưu trong runs, không ghi vào bảng errors/hồ sơ người học; UI ghi rõ đây là ví dụ AI tham khảo, không phải đáp án chính thức.
- Kiểm đủ tiêu chí, band, quote, vị trí và mã rubric đúng tiêu chí.
- Đối chiếu khi một tiêu chí lệch >=1.0; lệch >=1.5 có điểm tạm cần người xem.
- Feedback tối đa hai câu, kiểm quote trước khi lưu lỗi vào SQLite local.
- Hai tool get_writing_rubric, save_writing_errors; tài liệu quy trình skill riêng.
- Lưu runs và lỗi không trùng theo attempt_id + error_code + quote.

## Chính sách và tích hợp

- Offset là Unicode code points, đầu bao gồm/cuối không bao gồm. Frontend JS cần
  dùng Array.from(text) khi tô sáng thay vì String.slice trên code units.
- Giữ điểm trung bình tiêu chí dạng thô (có thể .25/.75). Điểm Task 2 hiển thị
  làm tròn half-up 0.5 đúng một lần, là chính sách sản phẩm chưa hiệu chỉnh.
- overall_band ở đây chỉ là ước lượng bài Task 2, không phải điểm toàn Writing.
- Schema outbound hiện là DTO prototype, chưa khớp hoàn toàn database của nhóm.
  Adapter cần ánh xạ ASSESSMENT, GRADING, GRADING_CRITERION, EVIDENCE_SPAN,
  CRITERION_REF, RECONCILIATION, FINAL_SCORE; Planning tiếp nhận lỗi để tạo memory.
- errors hiện lưu local; không gọi Planning API. Mã lỗi do model tạo phải được
  ánh xạ taxonomy chung trước khi tích hợp. Regrade/retraction chưa xử lý.
- final nghĩa là pipeline hoàn tất, không có nghĩa đã được giáo viên duyệt.
- Evidence tồn tại không chứng minh nhận xét đúng; cần đánh giá có người chấm.

## Kiểm thử

```powershell
python -m unittest -v test_app test_openrouter
```

Unit tests kiểm demo, validator, retry loop, RAG metadata-filter và adapter
OpenRouter bằng mock; không gọi model thật và không phải benchmark độ chính xác band.

RAG cho chấm bài và sinh bài mẫu hiện dùng lọc metadata cục bộ (`task_type` + `criterion`) trên rubric.json;
chưa dùng embeddings/vector database. Task 1 cần `rubric-task1.json`; nếu thiếu
rubric đúng task, hệ thống dừng với `retrieval_failed` thay vì dùng nhầm descriptor. Trace ghi method, version, query
hash và selected chunk IDs, không ghi nguyên câu hỏi vào event retrieval.

## Chưa hoàn thiện

Task 1 đã có backend cho UC-09 nhưng cần rubric và dữ liệu hình phù hợp; màn Next.js
Task 1 hiện vẫn dùng kết quả mẫu. Chưa có sinh đề, đếm giờ, giáo viên duyệt, đồng bộ Planning, telemetry chi phí,
dataset có nhãn, hiệu chỉnh điểm, CI trong repo nhóm. Quy trình skill chưa được đăng
ký theo framework của nhóm. Đây là bản local cho phát triển, không triển khai public.
Không nhập dữ liệu nhạy cảm khi gửi bài qua provider bên ngoài.

## Thứ tự tiếp tục

1. Chạy demo, kiểm JSON cùng bạn Speaking và Planning.
2. Nhập rubric, cấu hình provider nhóm, chạy 3–5 bài thật.
3. Ánh xạ schema/taxonomy và thay persistence bằng repository/API chung.
4. Đánh giá trên dev/test có điểm người chấm, sau đó mới báo MAE/QWK.

## Chấm Writing cho UC-09

Backend thi thử gọi `POST /api/assess` với `mode="live"` cho từng task. Task 1 cần
`task="task1"` và `visual` gồm `text` mô tả đầy đủ dữ liệu đã xuất bản, cùng `image_url`
nếu có ảnh. URL ảnh dùng HTTPS hoặc dữ liệu inline PNG, JPEG, WebP. Các model A, B và
moderator dùng cho Task 1 phải hỗ trợ ảnh đầu vào và JSON đầu ra. Task 2 dùng luồng hiện có.

Nhập thêm `rubric-task1.json` bằng `python import_rubric.py OFFICIAL_PDF --task 1 --pages PAGE_LIST`.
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
`prototypes/writing/.env` và SQLite local không được đóng gói; môi trường cài mới
phải cung cấp các file/config cần thiết để chấm live. Shared API giữ kiểm tra
Origin cho POST và giới hạn body JSON của prototype. Không thay schema/điểm,
không tạo đồng bộ errors sang hồ sơ Planning, và không xác nhận chất lượng band
chỉ từ việc các test kỹ thuật chạy thành công.
