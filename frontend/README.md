# Frontend

Ứng dụng giao diện của IELTS Learning Agent, dùng Next.js (App Router), TypeScript và Tailwind CSS, triển khai trên Vercel. Backend UC-04 có thể dùng qua Swagger theo [hướng dẫn chạy](../docs/uc04.md).

## Chạy

```bash
cd frontend
npm install
npm run dev     # http://localhost:3000
npm run build   # kiểm tra build
npm run lint
```

## Cấu trúc

```
src/
  app/            routes và layout (App Router)
  components/     thành phần giao diện dùng chung (khung trang, thanh bên, icon)
  features/       luồng nghiệp vụ: exercise-bank (danh sách Kho đề), exercise-detail (chi tiết bài)
  lib/            tiện ích dùng chung (định dạng ngày giờ)
  mock-data/      dữ liệu giả lập, chưa lấy từ backend
```

## Màn hình

| Route | Nội dung |
|---|---|
| `/exercises` | Kho đề. Quản trị: card có trạng thái, thẻ Câu bị báo sai và Trạng thái kho. Người học: chỉ bài `verified`, form Tạo bài mới (Reading/Listening) và card bài đang tạo. |
| `/exercises/[id]` | Chi tiết bài cho quản trị: Reading/Listening (bài đọc, câu hỏi, đáp án, bằng chứng, 5 chặng kiểm chứng UC-04, độ giống), Writing (đề, thời gian, số từ, tiêu chí chấm), Speaking (Part 1–3). Người học vào đây chỉ thấy trang tạm "Làm bài". |

Các mục khác ở thanh bên hiện là trang tạm. Ngày giờ hiển thị theo dạng `HH:mm dd/MM/yyyy`, múi giờ Việt Nam.

Khi thêm tính năng, tổ chức theo trách nhiệm:

- Routes trong `src/app`: màn hình và điều hướng.
- Features: luồng nghiệp vụ như Kho đề, làm bài Reading/Listening, xem kết quả.
- Shared UI trong `src/components`: thành phần tái sử dụng giữa các feature.
- API clients: gọi backend, ánh xạ DTO và xử lý lỗi HTTP.

Backend trả câu hỏi theo nhóm `question_groups`; frontend dùng `number` để hiển thị số câu và giữ nguyên các hướng dẫn/lựa chọn chung của group.

## Hệ thiết kế

Token nằm trong `src/app/globals.css` (khối `@theme`) và dùng được như class Tailwind, ví dụ `bg-navy`, `text-muted`, `bg-skill-writing`.

- Màu nền và nhấn: `cream`, `sand`, `orange`, `navy`, `navy-deep`, `muted`.
- Màu kỹ năng: `skill-reading`, `skill-listening`, `skill-writing`, `skill-speaking`.
- Trạng thái: `status-verified`, `status-spare`, `status-rejected` (kèm `-text` cho chữ). Trạng thái luôn hiển thị bằng màu, hình và chữ, không dùng màu đơn thuần.
- Kính: `glass` (khối nội dung), `glass-card` (card danh sách), `glass-navy` (thanh bên).
- Chữ: Be Vietnam Pro (tự host qua `@fontsource/be-vietnam-pro`), số dạng tabular.
- Trên nền cam dùng chữ navy, không dùng chữ trắng.

## Dữ liệu giả lập

`src/mock-data` chứa dữ liệu dùng tạm khi backend chưa có endpoint tương ứng (liệt kê kho, đổi trạng thái, báo sai, đăng nhập). Mỗi file ghi rõ là giả lập và phần nào lấy từ tài liệu/repo; khi có API thì thay bằng API client.

| File | Nội dung |
|---|---|
| `session.ts` | Người dùng đang đăng nhập. Đổi `mockSession` thành `mockLearner` hoặc `null` để xem giao diện người học hoặc khi chưa đăng nhập. |
| `reading-listening.ts` | Bài Reading/Listening theo hình dạng `GET /api/exercises/{id}` và trace UC-04; bài đang tạo của người học. |
| `writing.ts` | Đề Writing; thời gian, số từ, tiêu chí theo UC-02. Đề Task 2 lấy từ đề tài. |
| `speaking.ts` | Bộ đề Speaking lấy từ `docs/speaking/examples/database-export-text.json`. |
| `reports.ts` | Câu bị báo sai (bảng `QUESTION_REPORT`). |
| `exercises.ts` | Gộp 4 kỹ năng thành danh sách card; đếm theo trạng thái. |

Các thao tác chưa có backend chỉ chạy tại chỗ: "Đổi trạng thái" đổi chip trên trang, "Tạo bài" thêm một card đang tạo; tải lại trang là về như cũ.

## Bảo mật

API key OpenAI/DeepSeek chỉ ở backend. Endpoint đáp án và trace hiện phục vụ việc quản trị/đánh giá; khi xây dựng luồng người học, cần thiết kế phân quyền và thời điểm hiển thị đáp án trong phạm vi tính năng đó.
