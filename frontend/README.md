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
  mock-data/      dữ liệu giả lập, chưa lấy từ backend
```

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

`src/mock-data` chứa dữ liệu dùng tạm khi backend chưa có endpoint tương ứng. Mỗi file ghi rõ là giả lập; khi có API thì thay bằng API client. Hiện có `session.ts` (người dùng đang đăng nhập, số câu bị báo sai); đổi `mockSession` thành `mockLearner` hoặc `null` để xem thanh bên theo vai trò người học hoặc khi chưa đăng nhập.

## Bảo mật

API key OpenAI/DeepSeek chỉ ở backend. Endpoint đáp án và trace hiện phục vụ việc quản trị/đánh giá; khi xây dựng luồng người học, cần thiết kế phân quyền và thời điểm hiển thị đáp án trong phạm vi tính năng đó.
