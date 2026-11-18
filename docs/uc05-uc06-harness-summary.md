# Tóm tắt harness UC05 và UC06

Tài liệu này mô tả harness demo local cho hai use case: **UC05 Study Planner** và **UC06 Spaced Repetition System (SRS)**. Harness dùng graph LangGraph và LLM cấu hình trong `.env`; dữ liệu demo được lưu local, không cần PostgreSQL.

## Cách chạy

Chạy tại thư mục gốc dự án:

```powershell
.\.venv\Scripts\python.exe -m app.demo_uc05_uc06
```

Sau đó mở `http://127.0.0.1:8765`. State demo được lưu trong `.demo_uc05_uc06/` và không được commit. Giao diện là chatbot: gõ `lập kế hoạch`, `duyệt`, `từ chối: <lý do>`, `ôn từ`, `thống kê`, `bộ nhớ` hoặc `thêm thẻ: từ | nghĩa | ví dụ` để gọi các luồng thật.

## Thành phần dùng chung

- `FileMemorySaver` lưu checkpoint LangGraph vào file local, cho phép khôi phục phiên sau khi runtime hoặc process khởi động lại.
- `thread_id` là khóa để resume một phiên đang dừng tại `interrupt()`.
- Repository demo lưu plan, weakness và SRS card cục bộ; khi reset sẽ tạo lại một baseline plan và hai thẻ SRS.
- `LLMClient` dùng model trong `.env` và cơ chế đổi key OpenRouter sẵn có; các test tự động inject LLM giả lập.

## UC05 — Study Planner harness

### Luồng xử lý

`merge_memory → propose → await_decision (interrupt) → apply → END`

1. Observation đã được upstream xác minh bằng attempt và excerpt được gộp vào memory; claim chat không có evidence không được ghi.
2. Harness tải mục tiêu học, kết quả đầu vào, weakness memory và kế hoạch hiện hành.
3. Agent tạo kế hoạch mới, kiểm tra các ràng buộc và lưu ở trạng thái `proposed`.
4. Graph tạm dừng để chờ người học duyệt hoặc từ chối.
5. Nếu duyệt, proposal chuyển thành `active` và kế hoạch active cũ chuyển thành `superseded`.
6. Nếu từ chối, proposal chuyển thành `rejected`, lưu `reject_reason`; kế hoạch active cũ giữ nguyên.

### Các điểm được kiểm thử

- Duyệt hoặc từ chối proposal sau khi giả lập restart nhưng vẫn dùng cùng `thread_id`.
- Khôi phục khi mất `thread_id` bằng cách xử lý proposal theo `plan_id`.
- Bền vững của trạng thái proposal, phiên chờ duyệt và lịch sử phiên bản kế hoạch.
- Nén context qua `fit_context`: từ 10 weakness nguồn, tối đa 8 mục được đưa vào prompt; top-5 theo ưu tiên luôn được giữ.
- Ràng buộc code: không vượt giờ/tuần, không xếp sau ngày thi, và ít nhất 70% hoạt động nhắm top-3 weakness active.
- Sau hai phiên liên tiếp không lặp lại một weakness trong cùng kỹ năng, mục đó chuyển `resolved`.

## UC06 — Spaced Repetition System harness

### Luồng xử lý

`start_session → ask_card → await_answer (interrupt) → grade_answer → … → show_schedule → END`

1. Harness lấy các flashcard đến hạn ôn trong ngày.
2. Agent đặt một câu hỏi cho từng thẻ rồi dừng để chờ câu trả lời.
3. Khi resume, câu trả lời được chấm trên thang 0–5; có thể nhập `skip` để đánh dấu chưa nhớ.
4. Kết quả được ghi nhận bằng thuật toán SM-2, cập nhật `due_date`, `interval_days`, `repetitions` và ease factor của thẻ.
5. Hết thẻ, agent hiển thị lịch ôn sắp tới và kết thúc phiên.

### Tool và skill hỗ trợ

- `srs_add_card`: thêm thẻ thủ công; từ và nghĩa là bắt buộc, ví dụ phải chứa từ đích hoặc biến thể hợp lệ.
- `srs_get_due(learner_id, date)`: lấy các thẻ đến hạn.
- `srs_review(learner_id, card_id, grade)`: ghi kết quả ôn và cập nhật SM-2.
- `srs_stats`: trả tổng thẻ, thẻ đến hạn, thẻ mới/đã thuộc và ease trung bình.
- Skill `vocab-coach`: tạo thẻ từ weakness context, khử trùng lặp và điều phối buổi ôn.

### Các điểm được kiểm thử

- Resume từng thẻ sau restart bằng cùng `thread_id`.
- Tiến độ được tiếp tục chính xác, ví dụ từ `1/2` sang `2/2`, thay vì tạo lại phiên hoặc chấm lại thẻ trước đó.
- Review chỉ được ghi sau khi có câu trả lời resume, tránh ghi lặp khi node `interrupt()` được chạy lại.
- State checkpoint giữ dữ liệu cần thiết để tiếp tục; giao diện chỉ hiển thị digest tối thiểu, không cần đưa toàn bộ lịch sử vào prompt tạo câu hỏi.

## Kịch bản demo nhanh

| Case | Thao tác | Kết quả mong đợi |
|---|---|---|
| UC05 duyệt sau restart | Tạo đề xuất → Giả lập restart → Duyệt kế hoạch | Proposal thành `active`; baseline plan thành `superseded`. |
| UC05 từ chối sau restart | Tạo đề xuất → restart → Từ chối và nhập lý do | Proposal thành `rejected` và lưu lý do; active plan giữ nguyên. |
| UC06 resume từng thẻ | Bắt đầu ôn → restart → trả lời → lặp lại | Tiến độ và trạng thái SM-2 được cập nhật liên tục đến khi hoàn thành phiên. |
| Restart process thật | Ghi `thread_id` → dừng server → chạy lại → tiếp tục trong cùng tab | File checkpoint vẫn cho phép LangGraph resume đúng node đang chờ. |

## Giới hạn của harness

- Đây là môi trường demo local, không phải cấu hình production.
- `FileMemorySaver` dùng pickle để minh họa persistence; không dùng pickle cho dữ liệu không tin cậy.
- Production nên dùng checkpoint PostgreSQL hoặc SQLite phù hợp thay cho file demo và thay repository demo bằng dịch vụ thật.
