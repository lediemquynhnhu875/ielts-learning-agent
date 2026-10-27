# Frontend

Thư mục này dành cho ứng dụng giao diện của IELTS Learning Agent. Hiện chưa chọn framework và chưa triển khai giao diện; backend UC-04 có thể dùng qua Swagger theo [hướng dẫn chạy](../docs/uc04.md).

Khi bắt đầu xây dựng giao diện, tổ chức theo trách nhiệm:

- Pages hoặc routes: màn hình và điều hướng của ứng dụng.
- Features: luồng nghiệp vụ như chọn chủ đề, làm bài Reading/Listening và xem kết quả.
- Shared UI: thành phần giao diện tái sử dụng giữa các feature.
- API clients: gọi backend, ánh xạ DTO và xử lý lỗi HTTP.

Chọn tên thư mục cụ thể theo framework sau khi thống nhất stack; chưa tạo các thư mục `src` rỗng hoặc thêm package frontend lúc này. Backend trả câu hỏi theo nhóm `question_groups`; frontend dùng `number` để hiển thị số câu và giữ nguyên các hướng dẫn/lựa chọn chung của group.

API key OpenAI/DeepSeek chỉ ở backend. Endpoint đáp án và trace hiện phục vụ việc quản trị/đánh giá; khi xây dựng luồng người học, cần thiết kế phân quyền và thời điểm hiển thị đáp án trong phạm vi tính năng đó.
