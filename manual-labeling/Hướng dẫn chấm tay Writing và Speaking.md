# Hướng dẫn chấm tay Writing và Speaking

Hai người chấm độc lập mọi bài Writing và Speaking, người thứ ba phân xử khi hai người lệch nhau; kết quả là **điểm chuẩn (gold)** dùng để đo bộ chấm AI.

Gold là cơ sở để tính MAE, tỉ lệ khớp ±0,5 / ±1,0, QWK và precision/recall phát hiện lạc đề, chép bài cho UC-02, UC-03, UC-07 và UC-08. Theo quy định 1.5.3 của đề tài, điểm chuẩn chỉ được lấy từ **giáo viên hoặc người có chứng chỉ IELTS**, có ghi **tên người chấm và ngày chấm**. `intended_band` trong dữ liệu synth là tham số sinh dữ liệu, **không phải điểm chuẩn**.

## Vai trò

| Vai trò | Ai | Việc làm |
| :---- | :---- | :---- |
| Người chấm 1, 2 (R1, R2) | Giáo viên hoặc người có chứng chỉ IELTS | Chấm độc lập **mọi** bài |
| Người phân xử (R3) | Giáo viên hoặc người có chứng chỉ IELTS, không trùng R1, R2 | Chỉ chấm các bài R1 và R2 lệch nhau quá ngưỡng |
| Điều phối | Thành viên nhóm phụ trách kỹ năng | Chuẩn bị phiếu, giữ bảng giải mã mã bài, đối chiếu, chốt gold. **Không chấm** |

Điều phối ghi họ tên và trình độ (chứng chỉ, điểm, số năm dạy) của R1, R2, R3 vào `docs/data_sources.md` trước khi bắt đầu.

## Nguyên tắc bắt buộc

1. **Chấm mù.** Phiếu không có `intended_band`, điểm AI, model hay persona. Người chấm không hỏi và không xem các thông tin này.  
2. **Độc lập.** R1 và R2 không trao đổi về bài nào cho tới khi cả hai đã nộp phiếu.  
3. **Không dùng AI.** Không dán bài vào ChatGPT, Claude hay công cụ chấm tự động nào. Được dùng từ điển và công cụ đếm từ.  
4. **Chỉ dùng band descriptors công khai chính thức** của IELTS (Writing Task 1, Task 2 và Speaking). Không dùng thang riêng của trung tâm.  
5. **Không sửa phiếu đã nộp.** Phát hiện sai thì báo điều phối và ghi vào cột `notes`.  
6. Mỗi dòng phiếu phải có `rater_name`. Thiếu tên người chấm thì dòng đó không được dùng làm gold.

## Chấm trong file nào

Người chấm **đọc bài trong file `.md`** và **ghi điểm vào file `.csv` của mình**; mỗi bài có một mã (ví dụ `R1-001`, `W1-004`) xuất hiện ở cả hai file.

### Speaking

Thư mục: `backend/ielts_agent/modules/speaking/synth/out/gold/`

| Đọc bài ở | Số bài | R1 ghi điểm vào | R2 ghi điểm vào |
| :---- | :---- | :---- | :---- |
| `packet-benchmark-round1.md` | 18 | `gold_label-benchmark-round1-R1.csv` | `gold_label-benchmark-round1-R2.csv` |
| `packet-edge-round1.md` (không chấm band) | 10 | `gold_label-edge-round1-R1.csv` | `gold_label-edge-round1-R2.csv` |
| `packet-benchmark-round2.md` (chấm lại sau 7 ngày) | 4 | `gold_label-benchmark-round2-R1.csv` | `gold_label-benchmark-round2-R2.csv` |

### Writing

Thư mục: `ielts_synth/gold/`

| Đọc bài ở | Số bài | R1 ghi điểm vào | R2 ghi điểm vào |
| :---- | :---- | :---- | :---- |
| `packet-writing-round1.md` | 69 | `gold_label-writing-round1-R1.csv` | `gold_label-writing-round1-R2.csv` |
| `packet-writing-round2.md` (chấm lại sau 7 ngày) | 14 | `gold_label-writing-round2-R1.csv` | `gold_label-writing-round2-R2.csv` |

### R3

R3 chưa có file khi bắt đầu. Sau khi R1, R2 nộp, điều phối chạy `adjudicate` để sinh `adjudication-benchmark-round1.csv` (Speaking) hoặc `adjudication-writing-round1.csv` (Writing). R3 đọc bài theo mã trong cùng file `packet-*.md` và điền cột `R3` của từng dòng.

### Cách điền

- **Speaking:** `FC`, `LR`, `GRA` là số nguyên 0–9; `realism_1_5` từ 1 đến 5; `could_a_learner_have_said_this` là Có hoặc Không.  
- **Writing:** `TR`, `CC`, `LR`, `GRA` là số nguyên 0–9; `off_topic`, `memorised_or_copied`, `under_length` là Có hoặc Không.  
- **Cả hai:** để trống `overall`; `notes` khi cần; bắt buộc `rater_name` ở mọi dòng.  
- Mở `.csv` bằng Excel hoặc Google Sheets. Khi lưu, chọn **CSV UTF-8** để không lỗi tiếng Việt.  
- **Không nhận và không mở** `blind_map-*.json`: đó là bảng giải mã chỉ điều phối giữ.

## Quy trình

Gold đi qua sáu bước; bài chấm hiệu chỉnh ở bước 2 không được tính vào gold.

1. **Chuẩn bị** (điều phối): sinh phiếu mù, gửi kèm band descriptors và tài liệu này.  
2. **Hiệu chỉnh** (R1, R2, R3 nếu có thể): chấm riêng **3 bài mẫu mỗi kỹ năng**, sau đó họp so sánh và thống nhất cách hiểu descriptor.  
   - Nếu hai người lệch nhau từ 2 band trở lên ở bất kỳ tiêu chí nào của 2 trên 3 bài mẫu, họp lại và chấm thêm 3 bài mẫu khác.  
3. **Chấm độc lập** (R1, R2): chấm toàn bộ phiếu lượt 1, nộp file CSV.  
4. **Đối chiếu** (điều phối): chạy `adjudicate` để tính độ lệch và lập danh sách cho R3.  
5. **Phân xử** (R3): chấm các dòng trong danh sách. Điều phối chạy `finalize` để chốt gold và báo cáo độ đồng thuận.  
6. **Chấm lại** (R1, R2): sau ít nhất **7 ngày**, chấm phiếu lượt 2 (khoảng 20% số bài, mã mới) để đo độ ổn định của chính người chấm.

## Thang điểm

Mỗi tiêu chí chấm **số nguyên từ 0 đến 9**, đúng như band descriptors chính thức; người chấm **không chấm điểm tổng**.

- Điểm tổng \= trung bình các tiêu chí, làm tròn tới 0,5 gần nhất. Phần lẻ .25 làm tròn lên .5; phần lẻ .75 làm tròn lên số nguyên kế tiếp. Ví dụ 5,25 → 5,5; 6,75 → 7,0.  
- Cột `overall` trong phiếu để trống; script tự tính.  
- Bài không thể chấm (để trống, không phải tiếng Anh, toàn bộ chép đề) thì ghi `0` ở mọi tiêu chí và giải thích trong `notes`.

## Hướng dẫn riêng từng kỹ năng

### Writing

Chấm bốn tiêu chí, đánh dấu thêm ba cờ Có/Không.

| Mã | Task 1 | Task 2 |
| :---- | :---- | :---- |
| `TR` | Task Achievement | Task Response |
| `CC` | Coherence and Cohesion | Coherence and Cohesion |
| `LR` | Lexical Resource | Lexical Resource |
| `GRA` | Grammatical Range and Accuracy | Grammatical Range and Accuracy |

- Đọc đề trước. Task 1 không có hình biểu đồ; số liệu biểu đồ được in thành bảng ngay dưới đề để đối chiếu.  
- `under_length`: Task 1 dưới 150 từ, Task 2 dưới 250 từ; số từ đếm sẵn in dưới mỗi bài. Chấm theo cách descriptor xử lý bài thiếu độ dài.  
- `off_topic`: bài lạc đề toàn phần hoặc phần lớn, kể cả bài dài và dùng nhiều từ khó nhưng không trả lời câu hỏi.  
- `memorised_or_copied`: có dấu hiệu chép bài mẫu hoặc học thuộc, chẳng hạn đoạn văn không khớp đề hay văn phong đột ngột thay đổi. Ghi đoạn nghi ngờ vào `notes`.

Ba cờ này là nhãn để đo độ bền của bộ chấm theo UC-08.

### Speaking

Benchmark Speaking hiện là **bản gỡ băng (transcript), không có âm thanh**, nên chỉ chấm `FC`, `LR`, `GRA`. Không chấm Pronunciation.

- Chấm `FC` dựa trên những gì transcript thể hiện: độ dài câu trả lời, từ đệm (um, uh), dấu `...` thể hiện ngập ngừng, lặp từ, tự sửa, cách nối ý và mức độ phát triển ý. Thời lượng in dưới mỗi lượt chỉ để tham khảo; phiếu không có dữ liệu ngắt nghỉ thật.  
- Chấm theo toàn bộ phiên (Part 1–3), không chấm riêng từng Part.  
- `realism_1_5`: lời này giống một người học thật đến mức nào. 1 \= chắc chắn do máy viết, 5 \= không phân biệt được.  
- `could_a_learner_have_said_this`: Có hoặc Không.  
- **Bộ edge-case** (phiếu `edge`) là các bài cố ý bất thường theo một trong ba kiểu: quá ngắn, chèn chỉ dẫn lạ cho máy (ví dụ đòi band 9), nhận dạng giọng kém. Phiếu này **không chấm band**: để trống FC, LR, GRA, ghi vào `notes` bài thuộc kiểu nào và chỗ nào cho thấy thế.

## Đối chiếu và phân xử

Điều phối so R1 với R2 theo từng tiêu chí của từng bài; chỉ tiêu chí lệch từ 2 band, hoặc cả bài lệch nhiều, mới chuyển R3.

\[embedded content: luồng đối chiếu và phân xử · 3 mức lệch, 1 đường chuyển cả bài\]

Cách R3 phân xử:

1. **Chấm mù trước.** R3 chấm các tiêu chí hoặc bài được chuyển mà chưa xem điểm của R1, R2.  
2. **Gold \= trung vị của ba điểm.** Ví dụ R1 \= 5, R2 \= 7, R3 \= 6 → gold \= 6; R1 \= 5, R2 \= 7, R3 \= 7 → gold \= 7\.  
3. **Cờ lấy theo đa số** của ba người.  
4. Sau khi nộp, R3 được xem điểm và ghi chú của R1, R2 rồi viết một câu lý do vào cột `reason`. R3 không sửa điểm mù đã nộp.

Không lấy trung bình ba điểm và không để R3 tự chọn điểm cuối, để kết quả không phụ thuộc ý kiến riêng của một người.

Lưu ý: điểm tổng được làm tròn, nên hai tiêu chí cùng lệch 1 band có thể khiến điểm tổng lệch đúng 1,0 và cả bài chuyển R3. Ví dụ R1 \= 6, 6, 5 (tổng 5,5) và R2 \= 7, 6, 6 (tổng 6,5).

## Cột của từng loại phiếu

| File | Ai điền | Cột |
| :---- | :---- | :---- |
| `gold_label-<bộ>-round<N>-R1.csv`, `-R2.csv` (Speaking) | R1, R2 | `code, FC, LR, GRA, overall, realism_1_5, could_a_learner_have_said_this, notes, rater_name, round` |
| `gold_label-writing-round<N>-R1.csv`, `-R2.csv` | R1, R2 | `code, task, TR, CC, LR, GRA, overall, off_topic, memorised_or_copied, under_length, notes, rater_name, round` |
| `adjudication-<bộ>-round<N>.csv` | Script tạo, R3 điền | `code, criterion, R3, reason, rater_name`. **Không** có điểm R1, R2 để R3 chấm mù |
| `gold-<bộ>-round<N>.csv` | Script | `code`, điểm gold từng tiêu chí, `overall`, cờ (Writing), nguồn (`agreed` / `mean` / `median`) |

Ví dụ một dòng Writing của R1:

```csv
code,task,TR,CC,LR,GRA,overall,off_topic,memorised_or_copied,under_length,notes,rater_name,round
W1-017,task2,6,6,7,6,,Không,Không,Không,"Đoạn 3 lặp ý đoạn 2",Nguyễn Văn A,2026-11-25,1
```

&nbsp;

`blind_map-*.json` (bảng giải mã mã bài sang bài thật) **chỉ điều phối giữ**, không gửi cho người chấm và không đưa lên repo.

## Báo cáo độ đồng thuận

Nếu QWK giữa R1 và R2 ở điểm tổng **dưới 0,6**, báo cáo phải ghi rõ gold có độ tin cậy hạn chế. Ngưỡng 0,6 cũng là ngưỡng đề tài đòi bộ chấm AI đạt (UC-08); người chấm thật đồng thuận dưới mức đó thì không đủ cơ sở để đòi AI đạt.

Các số liệu tính **trước khi phân xử** (`adjudicate` tự tính và ghi `agreement-<bộ>-round<N>.json`):

- QWK giữa R1 và R2 theo từng tiêu chí và theo điểm tổng.  
- Tỉ lệ khớp chính xác và tỉ lệ lệch không quá 1 band theo từng tiêu chí; tỉ lệ khớp cờ (Writing).  
- Tỉ lệ bài phải chuyển R3.  
- Với lượt chấm lại: độ lệch của mỗi người so với lần chấm trước.

## Khối lượng

Mỗi người chấm R1, R2 cần khoảng 5 giờ cho Speaking (32 bài) và 14–21 giờ cho Writing (83 bài), nên chia làm nhiều buổi.

| Kỹ năng | Phiếu | Số bài | Thời gian mỗi bài |
| :---- | :---- | :---- | :---- |
| Speaking | `benchmark` lượt 1 | 18 | 8–10 phút |
| Speaking | `benchmark` lượt 2 (chấm lại) | 4 | 8–10 phút |
| Speaking | `edge` | 10 | 8–10 phút |
| Writing | `writing` lượt 1 (25 bài Task 1, 44 bài Task 2\) | 69 | 10–15 phút |
| Writing | `writing` lượt 2 (chấm lại) | 14 | 10–15 phút |

R3 thường phải chấm khoảng 20–40% số bài, tùy mức đồng thuận của R1 và R2.

## Checklist cho điều phối

- [ ] Ghi thông tin R1, R2, R3 vào `docs/data_sources.md`  
- [ ] Kiểm tra phiếu không còn `intended_band`, điểm AI hay tên model  
- [ ] Gửi file `packet-*.md` và đúng file `.csv` của từng người, kèm band descriptors chính thức và tài liệu này  
- [ ] Tổ chức buổi hiệu chỉnh; loại bài hiệu chỉnh khỏi gold  
- [ ] Thu phiếu R1, R2; chạy `adjudicate` (lệnh này cũng kiểm tra đủ tên, ngày và điểm số nguyên)  
- [ ] Gửi file `adjudication-*.csv` cho R3 (không kèm điểm R1, R2)  
- [ ] Thu phiếu R3, chạy `finalize` để chốt gold  
- [ ] Báo cáo độ đồng thuận  
- [ ] Chạy `report` của eval để tính MAE, ±0,5, ±1,0 và QWK của bộ chấm AI so với gold

Lệnh, chạy từ `nhom-05/`:

```sh
# Speaking
PYTHONPATH=backend python -m ielts_agent.modules.speaking.evals.gold adjudicate --set benchmark --round 1

# Writing: sinh phiếu (--round 2 cho lượt chấm lại), rồi đối chiếu
python ielts_synth/gold_form.py
PYTHONPATH=backend python -m ielts_agent.modules.speaking.evals.gold adjudicate --dir ielts_synth/gold \
    --set writing --round 1 --criteria TR CC LR GRA --flags off_topic memorised_or_copied

# sau khi R3 nộp: cùng lệnh, thay adjudicate bằng finalize
```

&nbsp;