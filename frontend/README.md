# Frontend

Ứng dụng giao diện của IELTS Learning Agent, dùng Next.js (App Router), TypeScript và Tailwind CSS, triển khai trên Vercel. Backend UC-04 có thể dùng qua Swagger theo [hướng dẫn chạy](../docs/uc04.md).

## Chạy

```bash
cd frontend
npm install
cp .env.example .env.local   # địa chỉ backend, token (nếu có)
npm run dev     # http://localhost:3000
npm test        # test đơn vị (Vitest)
npm run build   # kiểm tra build
npm run lint
```

StudyFlow (UC-05/UC-06) uses the PostgreSQL database selected by `DATABASE_URL`. For the imported Docker database, set `DATABASE_URL=postgresql://ielts:ielts_dev_password@127.0.0.1:55432/ielts_uc05_uc06` in the PowerShell window that runs the API, then apply the idempotent schema with `python -m app.db.init_db`. Create the preloaded evaluation login once with `python scripts/seed_study_eval_account.py`; it attaches to the imported learner with the richest history and prints a generated password once. New `/register` accounts instead create a fresh learner with an empty history and a default goal. The Study Planner makes a balanced four-skill starter plan with short diagnostic activities, then personalizes after real attempts are recorded. Start the PostgreSQL-backed API with `python -m app.study_api --port 8766`; set `STUDY_BACKEND_URL=http://127.0.0.1:8766` in `frontend/.env.local` and start Next.js. API health is available at `/api/study/health`.

Quy tắc giao diện của nhóm: [docs/ui-rules.md](../docs/ui-rules.md).

## Nối backend

Muốn tạo bài và xem chi tiết bài thật, chạy backend chung Reading/Listening, Speaking, Writing và kế hoạch học theo [docs/uc04.md](../docs/uc04.md) (PostgreSQL bằng Docker, provider và API key, uvicorn ở `127.0.0.1:8000`). Cấu hình trong `.env.local`:

| Biến | Ý nghĩa |
|---|---|
| `BACKEND_URL` | Địa chỉ backend, mặc định `http://127.0.0.1:8000`. |
| `API_TOKEN` | Trùng với `API_TOKEN` của backend; để trống nếu backend không bật. Chỉ gửi tới backend UC-04. |
| `SPEAKING_BACKEND_URL` | Để trống để dùng chung `BACKEND_URL`; chỉ điền khi chạy Speaking riêng. |
| `WRITING_BACKEND_URL` | Để trống để dùng chung `BACKEND_URL`; chỉ điền khi chạy Writing riêng. |
| `WRITING_MODE` | `live` (mặc định, chấm thật) hoặc `demo` (điểm mô phỏng, chỉ để dev). Server tự đặt `mode` của mỗi lần chấm, trình duyệt không chọn được. |

Chỉ cần chạy `python -m uvicorn ielts_agent.api.main:app --host 127.0.0.1 --port 8000` từ root cho Reading/Listening, Speaking, Writing và kế hoạch học/ôn tập UC-05/UC-06. Nếu `.env.local` cũ có `SPEAKING_BACKEND_URL=http://127.0.0.1:8010`, xóa giá trị đó để dùng server chung. Tương tự, xóa `WRITING_BACKEND_URL=http://127.0.0.1:8765` nếu còn trong `.env.local`, rồi khởi động lại Next.js.

Giao diện kế hoạch học/ôn thẻ hiện nằm tại `http://127.0.0.1:8000/learning`, do backend chung phục vụ trực tiếp; giao diện thi thử Speaking nằm tại `http://127.0.0.1:8000/exam`. Giao diện Writing nằm tại `http://127.0.0.1:8000/writing`. Không cần server Writing hay UC-05/UC-06 riêng. Next.js vẫn chạy tại cổng 3000; sau khi đổi `.env.local`, khởi động lại `npm run dev`. Phần kế hoạch học giữ `demo-learner` và bài làm mẫu, nhưng trạng thái backend được lưu PostgreSQL cùng các module khác; chưa lấy kết quả Reading/Listening hoặc Speaking thật. Các kho `localStorage` của giao diện giữ nguyên chức năng ghi nhớ token/lựa chọn phía trình duyệt.

Chấm Writing live cần cấu hình rubric/model/key ở backend theo [README Writing](../prototypes/writing/README.md). `WRITING_MODE` của frontend giữ chính sách hiện có: mặc định `live`, chỉ giá trị `demo` mới bật mô phỏng. Bản HTML `/writing` có lựa chọn demo/live riêng như prototype.

Các biến này chỉ đọc phía server (không có tiền tố `NEXT_PUBLIC_`), nên token không xuất hiện trên trình duyệt.

Backend không bật CORS, nên trình duyệt gọi qua route trung gian `/api/backend/...` (`src/app/api/backend/[...path]/route.ts`). Route này chỉ chuyển tiếp các endpoint trong bảng cho phép theo tiền tố (`src/lib/backend/proxy-rules.ts`), kiểm tra id là UUID, chờ tối đa 300 giây (5 phút), trả 502 khi không kết nối được backend và 504 khi quá giờ. Thông điệp lỗi của backend được giữ nguyên. Trang chi tiết (server component) gọi thẳng backend bằng cùng danh sách cho phép (`src/lib/backend/server-fetch.ts`).

| Tiền tố | Backend | Endpoint cho phép |
|---|---|---|
| `exercises`, `attempts`, `traces` | UC-04 (`BACKEND_URL`) | `POST exercises`, `GET exercises/{id}`, `GET exercises/{id}/answers`, `GET traces/{id}`; lượt làm Reading/Listening ([docs/reading-listening-practice.md](../docs/reading-listening-practice.md)): `POST exercises/{id}/attempts`, `GET attempts/{id}`, `PATCH attempts/{id}/answers`, `POST attempts/{id}/submit`; Listening ([lượt người nói](../docs/listening-speaker-turns.md), [audio](../docs/listening-azure-speech.md)): `GET exercises/{id}/listening-turns`, `GET exercises/{id}/audio` (WAV), `GET exercises/{id}/audio/timings` |
| `speaking` | Server chung (`BACKEND_URL`, ghi đè bằng `SPEAKING_BACKEND_URL` nếu có) | `GET cue-cards`, `GET capabilities`, `POST sessions`, `GET sessions/{id}`, `POST sessions/{id}/actions`, `text`, `voice` (multipart, tối đa 24 MB), `assessment`, `GET sessions/{id}/audio/{answerId}` (nhị phân), `GET sessions/{id}/export` |
| `writing` | Server chung (`BACKEND_URL`, ghi đè bằng `WRITING_BACKEND_URL` nếu có) | `GET status`, `POST assess` |

Cố ý không mở: các `POST` tạo và kiểm chứng audio Listening (API biên soạn, dùng secret của server), `teacher-review` của Speaking (backend chưa kiểm quyền, mở khi có đăng nhập) và các endpoint tài liệu không có màn nhận (tra rubric, transcribe, samples, weakness-profile, attempt-audio, database-schema).

| Phần | Nguồn dữ liệu |
|---|---|
| Form "Tạo bài" của người học | API thật: `POST /api/exercises`. Tạo xong thì lấy lại danh sách từ backend, bài mới nằm đầu. |
| Chi tiết bài có id UUID | API thật: bài, đáp án, trace (5 chặng kiểm chứng, độ giống, model). Người học chỉ gọi bài, không gọi đáp án và trace. |
| Danh sách bài Reading/Listening ở Kho đề (người học) và Thi thử | API thật: `GET /api/exercises` ([docs/uc04.md](../docs/uc04.md)), chỉ bài đã kiểm chứng, mới nhất trước. Lọc theo kỹ năng (`skill`) và ô tìm (`q`, tìm trong tiêu đề và chủ đề), mỗi lần 20 bài (`limit`, `offset`), nút "Xem thêm" theo `total`. Thẻ hiện số câu (`question_count`) và các dạng câu (`question_types`). Có trạng thái đang tải, rỗng và lỗi kèm Thử lại. |
| Kho đề quản trị, bài Writing/Speaking, Câu bị báo sai, đăng nhập | Mock: backend chưa có endpoint (danh sách của backend chỉ có bài đã kiểm chứng, không đủ cho Kho đề quản trị). |
| Màn viết Writing Task 1/Task 2 (`/writing/[id]`) | API thật: `GET writing/status`, `POST writing/assess` (prototype Writing). Client gửi task type; Task 1 gửi thêm mô tả bảng số liệu. Live chỉ mở khi rubric đúng task đã được nhập. Đề hiện lấy từ mock. |
| Làm bài Reading/Listening (Luyện `/exercises/[id]`, Thi `/mock/[id]`) | API thật, chỉ với bài UUID đã `verified`: tạo lượt, tự lưu đáp án (gom sau 1 giây ngưng thao tác, tối đa 40 câu mỗi request), nộp và chấm. Bài mẫu (`rl-…`) chưa làm được. |
| Lượt làm Reading/Listening | Lưu trong trình duyệt (`localStorage`, khoá `rl-attempts:{luyện/thi}:{id}`, 5 lượt gần nhất mỗi bài): mã lượt, token (backend chỉ trả một lần), số lần nghe, đã nghe hết, đã nộp, số câu đúng (cho hàng chọn lượt). Gắn với trình duyệt, không gắn tài khoản, vì chưa có đăng nhập. Mất token thì không mở lại được lượt đó. |
| Xem lại kết quả Writing, Làm lại | Lưu trong trình duyệt (`localStorage`, 5 lượt gần nhất mỗi đề), vì chưa có đăng nhập và backend Writing chưa có API lấy lại kết quả. Thẻ Writing đã chấm ở Kho đề của người học có nút "Xem kết quả" và "Làm lại". |

Thông điệp lỗi tiếng Việt của backend hiện nguyên văn, kể cả lỗi của provider LLM (`src/lib/api/errors.ts`); lỗi chỉ có câu tiếng Anh kỹ thuật (ví dụ 404, 401 của UC-04) được đổi sang câu tiếng Việt. Lỗi sinh bài kèm mã tra cứu (8 ký tự đầu `trace_id`).

### Trước khi deploy

- Route trung gian đang mở cho mọi người: cần đăng nhập và giới hạn số lần gọi `POST /api/exercises`, vì mỗi lần sinh bài tốn lượt gọi API key.
- `/answers` và `/traces` chỉ dành cho quản trị: cần kiểm tra vai trò ở route trung gian khi có đăng nhập.
- Vercel: `maxDuration = 300` của route (5 phút) cần gói Vercel cho phép thời gian chạy dài như vậy; nếu không, giảm cả hai con số trong `route.ts` và `server-fetch.ts`; đặt `BACKEND_URL` và `API_TOKEN` trong Environment Variables của dự án.

## Cấu trúc

```
src/
  app/            routes và layout (App Router); api/backend là route trung gian tới backend
  components/     thành phần giao diện dùng chung (khung trang, thanh bên, icon, khối kính và nhãn điểm dùng chung, trang báo theo vai trò)
  features/       luồng nghiệp vụ: exercise-bank (Kho đề, Thi thử), exercise-detail (chi tiết bài cho quản trị),
                  reading-listening (làm bài, lượt làm, tự lưu nháp, trình phát audio), writing (màn viết)
  lib/            api (client, lỗi, kiểu DTO), backend (chuyển tiếp phía server), định dạng ngày giờ
  mock-data/      dữ liệu giả lập cho phần backend chưa có endpoint
```

## Màn hình

| Route | Nội dung |
|---|---|
| `/exercises` | Kho đề. Quản trị: card có trạng thái, thẻ Câu bị báo sai và Trạng thái kho. Người học: bài Reading/Listening đã kiểm chứng từ `GET /api/exercises` (phân trang "Xem thêm"), bài Writing/Speaking mẫu, form Tạo bài mới (Reading/Listening). |
| `/exercises/[id]` | Chi tiết bài cho quản trị: Reading/Listening (bài đọc, câu hỏi, đáp án, bằng chứng, 5 chặng kiểm chứng UC-04, độ giống), Writing (đề, thời gian, số từ, tiêu chí chấm), Speaking (Part 1–3). Người học: bài Reading/Listening UUID vào màn làm bài chế độ Luyện; bài mẫu hiện "Bài mẫu, chưa làm được"; Writing chuyển sang `/writing/[id]`; Speaking mở phòng làm bài Next.js: bắt đầu ghi âm hoặc luyện chữ, lưu/tiếp tục, chấm và xem kết quả A/B cùng dẫn chứng. Không chuyển tab sang trang standalone. |
| `/mock` | Thi thử, chỉ người học (mục "Thi thử" ở thanh bên): danh sách bài Reading/Listening từ `GET /api/exercises`, cùng nguồn với Kho đề. Giáo viên và người chưa đăng nhập thấy "Trang này dành cho người học". |
| `/mock/[id]` | Màn làm bài chế độ Thi, chỉ người học. Cùng màn với chế độ Luyện, khác ở Listening: audio phát một lần, không tua, hết bài thì khoá, tải lại lúc đang nghe dở thì tính là đã nghe; lúc làm bài không có script. Luyện cho tua, nghe lại, đếm số lần và có nút "Xem script". Bài chưa có audio thì cả hai chế độ có nút "Xem script" kèm băng báo. |
| `/writing/[id]` | Màn viết Writing Task 1/Task 2: đồng hồ, đếm từ, tự lưu nháp, gửi loại task và dữ liệu biểu đồ Task 1, đang chấm, kết quả có dẫn chứng tô sáng và trích dẫn descriptor, chấm lỗi. Rubric thiếu/sai task thì chặn Live. Thẻ Writing của người học mở thẳng trang này. |

Màn làm bài Reading/Listening: mở màn là vào làm (mở lại lượt chưa nộp đã lưu, không có thì tạo lượt mới). Hộp thoại xác nhận trước khi nộp, báo số câu chưa trả lời. Màn kết quả (mở lại bằng `?view=result`; `?redo=1` tạo lượt mới): hàng tóm tắt (các lượt đã nộp, đọc lại bằng `GET attempts/{id}`; số câu đúng; band nếu backend trả), từng câu Đúng/Sai/Bỏ trống kèm câu trả lời, đáp án và giải thích của backend, lọc theo trạng thái, "Xem bằng chứng" tô chỗ tương ứng trong bài đọc/script. Listening có trình phát nghe lại, script thu gọn mặc định và hiện theo lượt người nói (lấy từ `GET exercises/{id}/listening-turns`; mốc ký tự của backend tính theo code point nên được quy đổi trước khi cắt chuỗi; lượt không khớp script thì chia theo đoạn). Hai cột có nút kéo đổi bề rộng từ 1150px (tỉ lệ lưu ở `localStorage`, khoá `rl-split`). Thẻ bài đã nộp ở Kho đề và Thi thử có "Xem kết quả" và "Làm lại". Hiện chưa có: đồng hồ đếm ngược; Audio Listening: màn làm bài tự gọi `GET exercises/{id}/audio/timings` rồi phát `GET exercises/{id}/audio` qua route trung gian, vì `GET attempts/{id}` chưa trả audio. Chỉ bài có audio đã qua kiểm chứng mới có; gặp `409 audio_not_verified`, `404` hoặc lỗi mạng thì màn làm bài dùng trạng thái chưa có audio (băng báo và nút "Xem script"), không báo lỗi. "Nghe lại đoạn này" ở màn kết quả phát đoạn của các lượt nói chứa bằng chứng, chọn theo khoảng ký tự `source_start_char`–`source_end_char` của timings.

| `/` | Trang chủ theo vai trò. Người học: mục tiêu và số ngày tới kỳ thi, band ước lượng 4 kỹ năng, việc hôm nay, 3 điểm yếu lớn nhất, ôn thẻ, kiểm tra đầu vào. Giáo viên: số ca chờ duyệt, câu bị báo sai, trạng thái kho. Chưa đăng nhập: giới thiệu và nút Đăng ký/Đăng nhập. |
| `/stats` | Người học (UC07): biểu đồ band từng kỹ năng so với mục tiêu (mỗi điểm mở bài làm, có danh sách thay cho biểu đồ), tiêu chí Writing/Speaking kèm điểm A/B, tỉ lệ đúng theo dạng câu, điểm yếu 3 tầng, kế hoạch tuần (UC06). Giáo viên: tỉ lệ hai giám khảo lệch theo tiêu chí, tỉ lệ câu qua kiểm chứng lần đầu. |
| `/settings` | Người học: band mục tiêu, ngày thi (cảnh báo mục tiêu khó đạt, UC06 3a), thời lượng mỗi ngày, ngày nghỉ, mặc định lưu audio Speaking, xóa dữ liệu trong trình duyệt. |
| `/login`, `/register` | Form có kiểm tra dữ liệu; chưa nối backend (chưa có tài khoản). Đăng ký hỏi band mục tiêu và ngày thi, có thể bỏ qua. |
| `/placement` | Kiểm tra đầu vào (UC01): cấu trúc, thời gian từng phần, kết quả lần trước; mỗi phần mở màn làm bài sẵn có của kỹ năng đó. |
| `/exercises/[id]` (Speaking, người học) | Màn bắt đầu và phiên Speaking ngay trong UI Next.js: ghi âm/chọn file hoặc Luyện gõ chữ, Part 1–3, ghi chú Part 2, tạm dừng/tiếp tục, mở lại phiên và xem kết quả A/B cùng evidence. |
| `/reviews`, `/reviews/[id]` | Giáo viên (UC03, ui-rules #6): hàng đợi duyệt điểm và màn duyệt (bài làm tô dẫn chứng, hai bản chấm ẩn model, Duyệt / Sửa điểm / Từ chối có hộp thoại xác nhận). |
| `/reports` | Giáo viên: câu bị báo sai, Giữ câu / Loại câu, có Hoàn tác. |

Các màn trên chạy bằng dữ liệu giả lập (`learner.ts`, `reviews.ts`); thao tác của người dùng (đánh dấu việc đã làm, cài đặt) lưu tạm trong `localStorage`, quyết định duyệt điểm và báo sai chỉ giữ trong trang. Ngày giờ hiển thị theo dạng `HH:mm dd/MM/yyyy`, múi giờ Việt Nam.

Khi thêm tính năng, tổ chức theo trách nhiệm:

- Routes trong `src/app`: màn hình và điều hướng.
- Features: luồng nghiệp vụ như Kho đề, làm bài Reading/Listening, xem kết quả.
- Shared UI trong `src/components`: thành phần tái sử dụng giữa các feature.
- API clients trong `src/lib/api`: gọi backend, kiểu DTO và xử lý lỗi HTTP; ánh xạ DTO sang dữ liệu giao diện làm ở feature.

Backend trả câu hỏi theo nhóm `question_groups`; frontend dùng `number` để hiển thị số câu và giữ nguyên các hướng dẫn/lựa chọn chung của group.

## Hệ thiết kế

Token nằm trong `src/app/globals.css` (khối `@theme`) và dùng được như class Tailwind, ví dụ `bg-navy`, `text-muted`, `bg-skill-writing`.

- Màu nền và nhấn: `cream`, `sand`, `orange`, `navy`, `navy-deep`, `muted`.
- Màu kỹ năng: `skill-reading`, `skill-listening`, `skill-writing`, `skill-speaking`.
- Trạng thái: `status-verified`, `status-spare`, `status-rejected`, `status-correct` (kèm `-text` cho chữ). Trạng thái luôn hiển thị bằng màu, hình và chữ, không dùng màu đơn thuần.
- Kính: `glass` (khối nội dung), `glass-card` (card danh sách), `glass-navy` (thanh bên).
- Chữ: Be Vietnam Pro (tự host qua `@fontsource/be-vietnam-pro`), số dạng tabular.
- Trên nền cam dùng chữ navy, không dùng chữ trắng.

## Dữ liệu giả lập

`src/mock-data` chứa dữ liệu dùng tạm khi backend chưa có endpoint tương ứng (Kho đề quản trị, bài Writing/Speaking, đổi trạng thái, báo sai, đăng nhập). Mỗi file ghi rõ là giả lập và phần nào lấy từ tài liệu/repo; khi có API thì thay bằng API client.

| File | Nội dung |
|---|---|
| `session.ts` | Hai người dùng mẫu (`mockLearner`, `mockTeacher`) và nhãn vai trò. Vai trò đang xem lấy từ cookie `demo-role` qua `getSession()` (`src/lib/session`); đổi bằng nút "Xem với vai trò" ở thanh bên. Cookie giá trị `guest` cho giao diện khi chưa đăng nhập. |
| `reading-listening.ts` | Bài Reading/Listening mẫu theo hình dạng `GET /api/exercises/{id}` và trace UC-04 (id `rl-…`, không phải UUID). |
| `writing.ts` | Đề Writing; thời gian, số từ, tiêu chí theo UC-02. Đề Task 2 `wr-001` lấy từ đề tài, `wr-003`…`wr-005` viết tạm; đề Task 1, số liệu biểu đồ và kết quả mẫu Task 1 viết tạm cho giao diện. |
| `speaking.ts` | Bộ đề Speaking: `sp-001` lấy từ `docs/speaking/examples/database-export-text.json`; `sp-002`…`sp-006` viết tạm, mỗi bộ ứng với một cue card của agent Speaking (`cueCardId`). |
| `reports.ts` | Câu bị báo sai (bảng `QUESTION_REPORT`). |
| `exercises.ts` | Gộp 4 kỹ năng thành danh sách card; đếm theo trạng thái. |
| `learner.ts` | Hồ sơ, band ước lượng theo thời gian, điểm tiêu chí, tỉ lệ đúng theo dạng câu, điểm yếu 3 tầng, kế hoạch tuần, thẻ ôn SM-2, kiểm tra đầu vào (UC01, UC06, UC07). |
| `reviews.ts` | Ca chờ giáo viên duyệt điểm (UC03) và số liệu thống kê chấm/kiểm chứng. |

## Bảo mật

API key OpenAI/DeepSeek chỉ ở backend; `API_TOKEN` chỉ ở server của Next.js. Endpoint đáp án và trace hiện phục vụ việc quản trị/đánh giá; khi xây dựng luồng người học, cần thiết kế phân quyền và thời điểm hiển thị đáp án trong phạm vi tính năng đó.

## Speaking trong UI nhóm

Từ Kho đề chọn Speaking đã phát hành (ví dụ `/exercises/sp-002`). Toàn bộ phiên nằm trong AppShell Next.js; agent trên backend chung cổng 8000 nhận API qua `/api/backend/speaking/...`. Luyện chữ dùng `kind=practice`; thi thử chỉ ghi âm. Part 2 có thời gian chuẩn bị và ghi chú local. Phiên được lưu theo thẻ đề trong localStorage và mở lại bằng API sau reload. Transcript chỉ hiện khi phiên đã kết thúc. Kết quả hiển thị band A/B và dẫn chứng có thể bấm để tô sáng theo Unicode code points. Người học không có nút force regrade.

Ghi âm dùng MediaRecorder, giải phóng track micro và object URL khi rời màn; cho nghe thử trước khi gửi, hoặc chọn audio tối đa 24 MB. Góp ý phát âm Azure cần đồng ý riêng. Màn `/reviews` vẫn mock; proxy chưa mở API duyệt giáo viên.
