# Tóm tắt thư mục `app`

## Hiện trạng

Thư mục `app` hiện không có mã nguồn Python (`.py`). Những gì còn lại là các
file bytecode trong `__pycache__`, vốn là sản phẩm biên dịch tạm thời và không
được Git theo dõi. Vì vậy, nội dung dưới đây mô tả cấu trúc module nhận diện
được từ tên file bytecode và thông tin trong README dự án; không thể xác nhận
chi tiết cách triển khai hiện tại của từng hàm hay lớp.

## Các nhóm module nhận diện được

- **`app.core`**: có bytecode của `config`, `llm`, `cache` và `observability`.
  README mô tả đây là hạ tầng dùng chung, gồm cấu hình, gọi mô hình ngôn ngữ,
  cache TTL/LRU trong bộ nhớ và trace với Langfuse.
- **`app.agents.uc05_study_planner`**: có các module `agent`, `memory`,
  `models` và `prompts`, tương ứng với phần Study Planner.
- **`app.agents.uc06_srs`**: có các module `agent`, `models`, `tools`, `store`,
  `sm2` và `skills`, thuộc phần ôn tập lặp lại ngắt quãng (SRS).
- **`app.db`**: có bytecode của `init_db` và `repositories`, cho thấy từng có
  phần khởi tạo cơ sở dữ liệu và truy cập dữ liệu.
- **`app.demo`**: còn bytecode cho module demo dùng để chạy thử.

## Lưu ý

Đây là dấu vết của một package Python trước đó, không phải mã nguồn hoạt động
có thể đọc hoặc chỉnh sửa trong trạng thái hiện tại. Muốn xác nhận hành vi,
phụ thuộc và luồng xử lý chính xác, cần khôi phục các file `.py` tương ứng từ
lịch sử Git hoặc từ nguồn mã khác. Không nên dùng các file `__pycache__` thay
cho mã nguồn trong phát triển hay phát hành.
