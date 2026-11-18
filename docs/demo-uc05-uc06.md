# Demo UC05 + UC06: checkpoint, resume, context nén và human approval

Chạy tại thư mục gốc dự án. Cấu hình `LLM_MODEL` và `OPENROUTER_API_KEY` hoặc `OPENROUTER_API_KEYS` trong `.env`; demo dùng LLM thật và không cần PostgreSQL:

```powershell
.\.venv\Scripts\python.exe -m app.demo_uc05_uc06
```

Mở `http://127.0.0.1:8765`. Dữ liệu demo nằm trong `.demo_uc05_uc06/` và không được commit.

UC05/UC06 dùng chung `LLMClient`, bao gồm cơ chế chuyển key OpenRouter khi gặp lỗi có thể retry. Các cuộc gọi dùng API thật có thể phát sinh chi phí. UC06 có câu hỏi/chấm dự phòng khi gọi model lỗi; xem log server để nhận biết lỗi đó.

## Giao diện demo

Giao diện chính có các màn kế hoạch tuần, duyệt proposal, ôn SRS và thư viện thẻ. Điểm yếu được gộp vào dashboard kế hoạch ở chế độ chỉ xem. Bật **Chế độ dev** để xem thông tin phiên và giả lập restart. Lịch sử ôn mới được lưu trong `reviews.json`; dữ liệu cũ không có lịch sử sẽ không được dựng lại.

Trong **Ôn thẻ**, chọn flashcard để lật và tự đánh giá hoặc trắc nghiệm để chọn nghĩa; cả hai cập nhật lịch SRS. **Luyện đặt câu** là màn riêng: model góp ý câu viết, không ghi review hay thay đổi lịch ôn. Biểu đồ đường và các biểu đồ trên dashboard dựa trên dữ liệu thẻ và review demo đã lưu.

Trong **Thêm thẻ → Từ bài đã làm**, chọn bài mẫu và mức A1–C2 để model gợi ý từ/cụm từ có trong bài. Có thể kéo chọn một đoạn rồi yêu cầu gợi ý riêng; người học chọn lưu từng thẻ. Mức CEFR là ước lượng của model, không phải kết quả tra Cambridge. Liên kết tra Cambridge chỉ mở từ điển cho người học tự đối chiếu. Hai bài trong demo là dữ liệu mẫu viết sẵn, chưa nối lịch sử UC02/03 thật.

Tạo thẻ theo chủ đề lưu thẻ hợp lệ ngay. Chính sách retention có hàm dọn nhưng demo chưa cấu hình job tự chạy. Tiến trình bên cạnh là sự kiện điều phối của demo, không phải trace đầy đủ từng node/tool.

Trong **Kế hoạch tuần**, phần Memory · State · Context hiển thị điểm yếu đã lưu, trạng thái duyệt và kết quả `fit_context` thực tế. Trong chế độ dev, nút **Đọc checkpoint hiện tại** đọc node kế tiếp của graph theo phiên đang chờ. Nút **Giả lập restart** dựng lại runtime từ file local và tiếp tục dùng `thread_id` của phiên đang chờ.

## Kịch bản trình diễn

| Case | Thao tác | Kết quả cần thấy |
|---|---|---|
| UC05 approve sau restart | Tạo đề xuất → **Giả lập restart** → **Duyệt kế hoạch** | Cùng `thread_id` được resume; plan mới chuyển `active`, baseline chuyển `superseded`. |
| UC05 reject sau restart | Tạo đề xuất → restart → **Từ chối** và nhập lý do | Plan đề xuất thành `rejected`, có `reject_reason`; plan active cũ không đổi. |
| UC06 resume từng thẻ | Bắt đầu ôn → restart → gửi đáp án → lặp lại | Progress tăng 1/2 → 2/2; SM-2 cập nhật `due_date`, `interval_days`, `repetitions`; session kết thúc sau thẻ cuối. |
| Restart process thật | Ghi `thread_id` đang hiện trên UI → `Ctrl+C` → chạy lại lệnh → tiếp tục trong cùng tab | Checkpoint file vẫn được LangGraph đọc và node `interrupt()` được resume. |
| Nén context UC05 | Xem **Memory · State · Context** trên dashboard kế hoạch | 10 weakness nguồn; tối đa 8 được giữ cho prompt; top-5 luôn được giữ, phần còn lại bị loại khỏi prompt. |

## Điều demo này đang kiểm thử

- UC05 chạy graph `merge_memory → propose → interrupt → apply`; observation đã được upstream xác minh (attempt + trích dẫn) được gộp vào memory trước khi tạo proposal. Đề xuất chỉ được áp dụng sau hành động người duyệt.
- UC06 chạy graph `ask_card → interrupt → grade_answer`; ghi nhận review chỉ xảy ra sau resume bằng câu trả lời.
- `thread_id` là khóa checkpoint. Cả checkpoint, plan và SRS cards đều được persist local để mô phỏng process mới thật sự.
- `FileMemorySaver` chỉ là adapter demo của `InMemorySaver`, ghi byte checkpoint LangGraph vào một file local sau mỗi checkpoint/write. Production vẫn nên dùng Postgres (hoặc `langgraph-checkpoint-sqlite` nếu chọn SQLite), không dùng pickle cho dữ liệu không tin cậy.
- UC05 dùng `fit_context` có sẵn trong code chính. UC06 không cần đưa toàn bộ lịch sử vào prompt tạo câu hỏi; chatbot chỉ hiển thị digest resume tối thiểu, còn checkpoint giữ state cần thiết để tiếp tục chính xác.

Endpoint reset của demo xóa state demo local và tạo lại baseline plan cùng hai thẻ SRS.
