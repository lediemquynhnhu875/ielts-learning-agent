# Kịch bản demo Phase 2

Video khoảng 12–14 phút, quay trên giao diện Next.js http://127.0.0.1:3000. Đổi vai trò bằng nút
**Xem với vai trò** ở cuối thanh bên (Người học | Giáo viên); không cần sửa code. Cách chạy các
service, dữ liệu và kết quả kiểm thử: [phase2-demo.md](phase2-demo.md).

Mã UC theo đề tài: UC-02 chấm Writing, UC-03 Speaking mock test, UC-04 sinh bài Reading/Listening,
UC-07 hội đồng hai giám khảo, UC-09 tạm dừng và tiếp tục, UC-10 giáo viên duyệt điểm.

## 1. Chức năng theo vai trò

Cột **Nguồn**: *AI live* là gọi model thật lúc quay; *PostgreSQL* là đọc hoặc ghi cơ sở dữ liệu thật;
*Mẫu* là dữ liệu giả lập trong `frontend/src/mock-data`, trên màn có ghi “mẫu giả lập”.

### Người học (Nguyễn Minh Anh, hồ sơ L-0027)

| Màn | Đường dẫn | Làm được gì | Nguồn |
|---|---|---|---|
| Trang chủ | `/` | Mục tiêu, ngày thi, giờ/tuần; band 4 kỹ năng; 3 điểm yếu lớn nhất gộp từ lỗi, mỗi điểm mở được bài gốc | PostgreSQL |
| | | Việc hôm nay, thẻ ôn | Mẫu |
| Kho đề | `/exercises` | Danh sách Reading/Listening đã kiểm chứng, tìm và lọc theo kỹ năng | PostgreSQL |
| | | Form **Tạo bài**: sinh Reading/Listening mới qua UC-04 | AI live (vài phút) |
| | | Đề Writing, Speaking | Mẫu (đề) |
| Reading | `/exercises/23c3f0ef-d8a5-408f-a371-730bc0c19bbb` | Làm 10 câu, tự lưu nháp, reload vẫn còn, nộp, xem đúng/sai, đáp án và bằng chứng tô trong bài | PostgreSQL |
| Listening | `/exercises/bdbc5bd4-7102-4895-bcee-76d06e233e33` | Nghe WAV Azure TTS (đã kiểm chứng bằng STT 8/8 câu), làm và nộp | PostgreSQL + audio |
| Speaking | `/exercises/sp-002` | Part 1–3, ghi âm hoặc luyện gõ chữ; tạm dừng, reload, tiếp tục; chấm A/B, bấm dẫn chứng để tô transcript | AI live |
| Writing | `/writing/wr-001` | Viết Task 2 có hẹn giờ và đếm từ; chấm A/B, moderator khi lệch, dẫn chứng và gợi ý sửa | AI live |
| Thi thử | `/mock` | Đủ 4 kỹ năng: Reading/Listening chế độ thi (audio nghe một lần), Writing hẹn giờ, Speaking chỉ ghi âm | Như trên |
| Thống kê | `/stats` | Hồ sơ, band từng kỹ năng, bài đã ghi, band theo tiêu chí bài Writing gần nhất, toàn bộ điểm yếu theo 3 tầng | PostgreSQL |
| | | Tỉ lệ đúng Reading/Listening, kế hoạch tuần | Mẫu |
| Bài làm | `/history/{id}` | Bài viết hoặc transcript, lỗi tô sáng, band kịch bản và band model theo tiêu chí, nguồn sinh | PostgreSQL |
| Kiểm tra đầu vào | `/placement` | Kết quả lần trước theo hồ sơ; các phần dẫn sang màn làm bài | PostgreSQL; **luồng UC-01 chưa có (Phase 3)** |
| Cài đặt | `/settings` | Đổi mục tiêu, ngày thi, giờ/tuần, ngày nghỉ, **lưu vào hồ sơ**; trang chủ đổi theo | PostgreSQL |

### Giáo viên (Trần Thu Hà)

| Màn | Đường dẫn | Làm được gì | Nguồn |
|---|---|---|---|
| Trang chủ | `/` | Số ca chờ duyệt, 5 ca đầu hàng đợi, trạng thái kho | PostgreSQL + Mẫu |
| Kho đề | `/exercises` | Xem bài kèm đáp án, bằng chứng, kết quả validator và trace sinh bài | PostgreSQL |
| Duyệt điểm | `/reviews` | 26 bài Writing có band model lệch quá 1.0 band so với kịch bản | PostgreSQL |
| | `/reviews/{id}` | So hai nguồn điểm theo tiêu chí, bấm dẫn chứng để tô bài; Duyệt, Sửa điểm hoặc Từ chối | Đọc thật; **quyết định chưa ghi DB** |
| Học viên | `/learners` | 200 học viên, lọc có bài làm hoặc chờ duyệt, tìm theo mã | PostgreSQL |
| | `/learners/{id}` | Hồ sơ, band, bài làm và điểm yếu của từng người | PostgreSQL |
| Bài làm | `/answers` | 87 bài (69 Writing, 18 Speaking), lọc kỹ năng và trạng thái | PostgreSQL |
| Câu bị báo sai | `/reports` | Giữ hoặc loại câu người học báo sai | Mẫu |
| Thống kê | `/stats` | Tỉ lệ lệch band theo tiêu chí, học viên theo band, pipeline sinh (đạt lần đầu, lượt chạy, token, lý do validator loại) | PostgreSQL |
| Cài đặt | `/settings` | Ngưỡng chuyển ca theo mã nguồn, model và trạng thái Speaking/Writing đang chạy | Backend 8010, 8765 |

### Bằng chứng kỹ thuật (ngoài giao diện)

| Nội dung | Cách mở |
|---|---|
| RAG có trích nguồn | `POST :8010/api/speaking/rubric/search` với `{"query":"fluency coherence hesitation repetition","criterion":"FC","top_k":2}` |
| LangGraph và người duyệt | `GET :8010/api/exam/sessions/{session_id}/workflow`: thread, events `grade → teacher_review → publish`, checkpoints |
| Nén context | Trường `context_compression` trong kết quả chấm Speaking; `pytest backend/tests/speaking/test_context.py -v` |
| Interrupt, khởi động lại, resume | `pytest backend/tests/speaking/test_workflow.py -v` (grader trong test là stub) |
| API bài, lượt làm, trace | http://127.0.0.1:8000/docs (Authorize bằng token local; không quay hộp token) |
| CI và test | `.github/workflows/ci.yml`; backend 906 passed, frontend 296 passed |

## 2. Chuẩn bị trước khi quay (10 phút)

1. Chạy đủ 5 service (PostgreSQL, 8000, 8010, 8765, 3000) theo [phase2-demo.md](phase2-demo.md), rồi
   `python scripts/check_phase2.py` phải ra `Preflight: PASS`.
2. Thử micro thật một lần ở `/exercises/sp-002` và chấm thử một bài Writing để chắc key còn hạn mức.
3. Chuẩn bị sẵn một bài Writing Task 2 phù hợp đề `wr-001` (khoảng 250–330 từ) để dán khi quay.
4. Mở sẵn các tab: `:3000`, `:8000/docs`, terminal ở `nhom-05` (đã xóa lịch sử có token).
5. Đặt vai trò về **Người học**. Trong Speaking, bấm *Bắt đầu phiên mới* nếu còn phiên cũ.
6. Chấm AI mất 30 giây đến 2 phút: quay liền rồi cắt đoạn chờ khi dựng.

## 3. Kịch bản quay

### Mở đầu · 0:00–0:40

**Màn:** trang chủ, vai Người học.
**Nói:** “Nhóm 05 trình bày IELTS Learning Agent cho hai loại người dùng: người học và giáo viên.
Phase 2 gồm RAG có trích nguồn, lưu trạng thái và chạy tiếp, nén context, workflow LangGraph có bước
giáo viên duyệt, và ba use case chạy thật: sinh bài Reading/Listening (UC-04), chấm Writing bằng hai
giám khảo (UC-02) và Speaking mock test (UC-03). Mục nào còn dữ liệu mẫu, màn hình có ghi rõ.”

### Phần A · Người học · 0:40–8:00

**A1. Hồ sơ và điểm yếu · 0:40–1:40**
- Trang chủ: chỉ mục tiêu 8.0, ngày thi, 8 giờ/tuần, band 4 kỹ năng, dòng *Nguồn: PostgreSQL*.
- Bấm một điểm yếu → *Xem bài #4* → bài viết có lỗi tô sáng, bảng band theo tiêu chí, phần **Nguồn sinh**.
- **Nói:** “Lỗi của mỗi bài được ghi vào hồ sơ theo ba tầng kỹ năng, tiêu chí, lỗi cụ thể; mỗi điểm yếu
  truy được về bài gốc. Đây là người học giả lập, band là ước lượng, không phải điểm chuẩn.”

**A2. Cài đặt đồng bộ hồ sơ · 1:40–2:10**
- `/settings`: đổi band mục tiêu 8.0 → 7.5, Lưu → về Trang chủ thấy 7.5. Đổi lại 8.0.
- **Nói:** “Cài đặt ghi thẳng vào hồ sơ trong PostgreSQL, mọi màn dùng chung một nguồn.”

**A3. Reading: lưu trạng thái và chấm bằng code (UC-04) · 2:10–3:40**
- Kho đề → *Borrowing More Than Books* → trả lời 3–4 câu → **reload** → đáp án vẫn còn → nộp.
- Kết quả: lọc câu sai, bấm *Xem bằng chứng* để tô và cuộn tới đoạn trong bài đọc.
- **Nói:** “Bài do agent sinh, một model khác tự giải để kiểm chứng đáp án, luật bằng code kiểm tra
  bằng chứng có thật trong bài. Câu có đáp án cố định chấm bằng code, không dùng LLM.”

**A4. Listening · 3:40–4:30**
- Thi thử → Listening → phát audio (chế độ thi chỉ nghe một lần) → làm vài câu → nộp.
- **Nói:** “Kịch bản nghe chuyển thành audio nhiều giọng bằng Azure TTS, rồi nhận dạng ngược bằng
  STT để kiểm tra từng đáp án thật sự được nói trong audio: 8/8 câu đạt.”

**A5. Speaking: tạm dừng, chạy tiếp, chấm hai giám khảo (UC-03, UC-09) · 4:30–6:30**
- Thi thử → tab Speaking → *Thi ghi âm* (chỉ có ghi âm) → Bắt đầu → trả lời 2 câu Part 1.
- Bấm **Tạm dừng** → **reload** → phiên mở lại đúng câu đang làm → tiếp tục tới Part 2 (cue card,
  1 phút chuẩn bị) và Part 3 (câu hỏi nối từ câu trả lời trước).
- Kết thúc → chấm → điểm A và B theo FC/LR/GRA, bấm một dẫn chứng để tô transcript;
  Pronunciation chỉ góp ý, không quy band.
- **Nói:** “Trạng thái lưu sau mỗi câu, LangGraph lưu checkpoint SQLite. Hai giám khảo chấm độc lập,
  mỗi tiêu chí trích band descriptor chính thức và câu nguyên văn của người học.”

**A6. Writing: hội đồng và moderator (UC-02, UC-07) · 6:30–8:00**
- Kho đề → Writing Task 2 (`wr-001`) → dán bài đã chuẩn bị → Nộp.
- Kết quả: band A, B; tiêu chí lệch từ 1.0 band có quyết định của moderator; dẫn chứng tô trong bài;
  gợi ý sửa câu yếu.
- **Nói:** “Khi hai giám khảo lệch từ một band ở một tiêu chí, moderator xem cả hai bản và dẫn chứng để
  quyết định. Điểm chỉ là ước lượng phục vụ luyện tập.”

### Phần B · Giáo viên · 8:00–11:30

Bấm **Giáo viên** ở thanh bên. **Nói:** “Cùng hệ thống, vai trò giáo viên thấy toàn bộ lớp.”

**B1. Tổng quan dữ liệu · 8:00–9:00**
- Thống kê: 200 học viên, 87 bài làm, 26 ca chờ duyệt; tỉ lệ lệch theo tiêu chí; pipeline sinh
  (62% đạt ngay lần đầu, 86/168 lượt hợp lệ, lý do validator loại).
- **Nói:** “Tỉ lệ lệch dùng để hiệu chỉnh prompt giám khảo, không báo cáo như độ chính xác chấm, vì
  chưa có điểm chuẩn của giáo viên.”

**B2. Học viên và bài làm · 9:00–9:50**
- Học viên → lọc *Có bài chờ duyệt* → mở L-0035 → hồ sơ và 5 bài.
- Bài làm → lọc Speaking → mở một bài → transcript theo Part và lỗi đã ghi.

**B3. Duyệt điểm (UC-10) · 9:50–11:00**
- Duyệt điểm → mở một ca → so band kịch bản và band model theo tiêu chí, bấm dẫn chứng.
- Chọn *Sửa điểm* → nhập band tiêu chí lệch → Gửi quyết định → hộp xác nhận.
- **Nói rõ:** “Hàng đợi đọc từ cơ sở dữ liệu thật. Quyết định trên màn này chưa ghi vào DB vì chưa có
  đăng nhập để backend kiểm quyền; bước duyệt thật của Speaking đi qua workflow LangGraph, xem phần C.”

**B4. Cấu hình · 11:00–11:30**
- Cài đặt: ngưỡng chuyển ca của Writing, Speaking và dữ liệu sinh; model và trạng thái đang chạy.

### Phần C · Bằng chứng kỹ thuật · 11:30–13:30

1. **RAG có nguồn:** gọi `rubric/search` → chỉ `chunk_id`, `source_url`, `page`, `version`, điểm retrieval.
2. **LangGraph có người duyệt:** mở `GET :8010/api/exam/sessions/{session_id}/workflow` của một phiên đã
   chấm → `grade → teacher_review → publish`, thread và checkpoint.
3. **Interrupt và resume sau khi khởi động lại:** `pytest backend/tests/speaking/test_workflow.py -v`;
   **nén context:** `pytest backend/tests/speaking/test_context.py -v`. Nói rõ grader trong test là stub.
4. **API và trace:** `:8000/docs` → `GET /api/traces/{id}` của bài Reading.
5. **CI:** mở `.github/workflows/ci.yml` hoặc lượt chạy CI gần nhất.

**Kết · 13:30–14:00.** “Phase 3 bổ sung kiểm tra đầu vào thích ứng (UC-01), eval đầy đủ, MCP server
ngân hàng đề, ghi quyết định duyệt có phân quyền và kế hoạch học từ hồ sơ.”

## 4. Đối chiếu tiêu chí

| Tiêu chí | Bước |
|---|---|
| Phase 1 · agent loop ≥2 tool, skill, log từng bước | A5 (grader agent 2 tool, skill `speaking-assessment`), C4 (trace) |
| Phase 1 · CI, ≥10 eval case | C5; 20 case đánh giá RAG trong `docs/speaking/examples/rag-evaluation.json` |
| Phase 2 · RAG có trích nguồn | A5, C1 |
| Phase 2 · lưu state, dừng và chạy tiếp | A3 (reload giữ nháp), A5 (tạm dừng, reload, tiếp tục), C3 |
| Phase 2 · nén context | C3; trường `context_compression` ở A5 |
| Phase 2 · LangGraph có bước người duyệt | C2, C3; B3 minh họa màn duyệt |
| Phase 2 · ≥3 use case | UC-04 (A3, A4), UC-03 (A5), UC-02 (A6); thêm UC-07 (A6), UC-09 (A5) |

## 5. Nói đúng, tránh nói quá

- Không nói quyết định ở màn Duyệt điểm đã cập nhật điểm thật.
- Không gọi band của dữ liệu sinh là điểm chuẩn hay độ chính xác; đó là band kịch bản và band model.
- Speaking gõ chữ là luyện tập, điểm “tạm tính”; thi thử chỉ ghi âm.
- Pronunciation chỉ góp ý từ Azure, chưa quy band IELTS.
- Nén context: phiên ngắn có thể `applied=false`; chỉ tuyên bố đã nén khi trường này là `true`
  hoặc dùng test.
- Kiểm tra đầu vào, kế hoạch tuần, thẻ ôn, câu bị báo sai chưa phải luồng thật.

## 6. Sự cố khi quay

| Hiện tượng | Xử lý |
|---|---|
| Khung “Chưa đọc được dữ liệu từ PostgreSQL” | Làm theo lệnh hiện trong khung (thường là chạy lại backend 8000) |
| Speaking báo chưa có micro | Cấp quyền micro trên thanh địa chỉ; hoặc quay phần chấm bằng *Luyện gõ chữ* ở Kho đề và nói rõ điểm tạm tính |
| Chấm AI quá lâu hoặc lỗi hạn mức | Dừng quay, chờ rồi thử lại; Speaking có thể chấm lại trong cùng phiên |
| Vai trò hiển thị sai | Bấm lại nút ở *Xem với vai trò*; vai trò lưu trong cookie `demo-role` |
