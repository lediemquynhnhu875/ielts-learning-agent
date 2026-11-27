# Đánh giá UC-05/UC-06 và cách chạy demo/eval

Ngày rà soát: 20/11/2026. Phạm vi: `app/agents/uc05_study_planner`, `app/agents/uc06_srs`, PostgreSQL repositories, demo local `app.demo_uc05_uc06` và các test liên quan.

## Kết luận nhanh

- **UC-05: đáp ứng phần lớn logic cốt lõi; chưa đủ để kết luận hoàn tất.** Có schema memory, bằng chứng bài làm, gộp theo learner + weakness key, ngưỡng giải quyết sau 2 buổi sạch, kiểm tra giờ/ngày thi/top-3 70%, và workflow chờ người học duyệt. Thiếu job tự chạy retention; demo ban đầu chỉ đọc/xoá, không sửa; demo seed sẵn 10 điểm yếu nên không thể trình diễn người học mới. Đã bổ sung API/tool sửa/xoá memory cho demo và sửa mục memory qua tool.
- **UC-06:** core SRS tools and SM-2 are implemented, but the required source `ielts_synth/data` has no labeled vocabulary-answer pairs. The 85% grader criterion is not demonstrated; do not use `data_uc06` as this demo/eval source.
- **Các yêu cầu quan trọng được unit test theo từng phần, nhưng chưa có một eval end-to-end bao trọn 10 case.** Test chọn lọc chạy được; một số test cũ đang lỗi import/helper hoặc fixture không còn khớp validator hiện tại (chi tiết ở cuối).

## Đối chiếu UC-05

| Yêu cầu / tiêu chí | Mã đáp ứng | Đánh giá |
|---|---|---|
| Trường weakness, skill, first/last seen, count, status | [`models.py`](../app/agents/uc05_study_planner/models.py) `MemoryEntry` | Đạt. `evidence` lưu thành các dòng riêng trong repository/bảng `memory_evidence`, không nhúng trong model memory. |
| Evidence phải là bài làm thật và thuộc người học | [`repositories.py`](../app/db/repositories.py) `PostgresWeaknessMemoryStore.record_observation`; [`memory.py`](../app/agents/uc05_study_planner/memory.py) `record_observation` | Đạt ở PostgreSQL: kiểm tra attempt thuộc learner và quote có trong bài làm, rồi ghi memory + evidence trong transaction. Test double chỉ kiểm tra bài làm nếu được truyền `known_attempts`; demo local không phải nguồn xác minh production. |
| Gộp lỗi lặp, tăng count, không trùng | `memory.py` `upsert`; `repositories.py` `_UPSERT_SQL` | Đạt: khoá `(learner_id, weakness_key)`, tăng count, cập nhật `last_seen`; có test 3 lần. |
| Workflow đề xuất rồi người học xác nhận | [`workflow.py`](../app/agents/uc05_study_planner/workflow.py) `merge_memory → propose → await_decision → apply`; [`tools.py`](../app/agents/uc05_study_planner/tools.py) `accept_plan`/`reject_plan` | Đạt: proposal chưa active trước khi duyệt; từ chối cần lý do và plan active cũ giữ nguyên. |
| Xem/sửa/xoá memory | `StudyPlannerTools.memory_read/memory_edit/memory_delete`; PostgreSQL và in-memory `edit_entry`/`delete_entry`; demo `POST /api/memory/edit`, `/api/memory/delete` | Đạt ở tool/API sau thay đổi. Giao diện demo chưa có màn CRUD trực quan; gọi API theo ví dụ bên dưới. |
| Xoá rồi không tạo lại | `deleted_memory_key` ở PostgreSQL; tombstone `_deleted` ở `WeaknessMemoryStore` và file demo | Đạt cho ghi memory mới: cùng key bị từ chối. Kế hoạch đã active trước lúc xoá có thể còn giữ item cũ đến lần lập/duyệt kế hoạch sau; cần xác nhận đây có được xem là “xuất hiện lại” theo rubric của nhóm hay không. Dashboard demo đã bỏ target không còn memory khỏi phần diễn giải. |
| Retention sau 12 tháng không hoạt động | `purge_inactive(retention_days=365)`; [`purge_expired_memory.py`](../app/db/purge_expired_memory.py) | Có lệnh chạy thật và dry-run; **chưa được đăng ký vào Task Scheduler/cron**. Cần tạo lịch ngoài ứng dụng để purge tự động. |
| Giờ/tuần, không sau ngày thi | [`validators.py`](../app/agents/uc05_study_planner/validators.py) `check_plan_constraints`; [`capacity.py`](../app/agents/uc05_study_planner/capacity.py) | Đạt bằng validator code sau khi LLM sinh kế hoạch. Cần đảm bảo mọi đường áp dụng plan đều qua workflow/tool này. |
| ≥70% hoạt động nhắm top-3 active có count cao nhất | `top_weaknesses`, `priority_activity_ratio`, `check_plan_constraints`; `StudyPlannerTools.plan_metrics` | Đạt và tự động chặn plan không đủ tỷ lệ. Khi không có hoạt động/điểm yếu, ratio trả 100% theo quy ước validator. |
| 2 buổi sạch thì resolved | `record_clear_session` trong hai memory store | Đạt; test kiểm tra lần 1 còn active, lần 2 thành resolved. |
| Từ chối giữ plan cũ và ghi lý do | workflow `apply`, repository `reject_plan` | Đạt; có test workflow nhưng hiện test module này không thu thập được do thiếu `tests/fakes_uc05.py`. |

## Đối chiếu UC-06

| Yêu cầu / tiêu chí | Mã đáp ứng | Đánh giá |
|---|---|---|
| Tool `srs_add_card/get_due/review/stats` | [`tools.py`](../app/agents/uc06_srs/tools.py) `srs_*`; [`skills.py`](../app/agents/uc06_srs/skills.py) | Đạt; `vocab-coach` có tại [`SKILL.md`](../app/agents/uc06_srs/SKILL.md). |
| SM-2 chạy trong tool | [`sm2.py`](../app/agents/uc06_srs/sm2.py) `apply_review`; tool gọi repository `record_review` | Đạt về thiết kế. Có reference-vector/unit tests; hai PostgreSQL test bị skip nếu không cấu hình DB. |
| Thẻ trùng, câu ví dụ có từ đích/biến thể | [`store.py`](../app/agents/uc06_srs/store.py), [`normalize.py`](../app/agents/uc06_srs/normalize.py), [`validators.py`](../app/agents/uc06_srs/validators.py), `tools.py` | Đạt theo unit tests. Store chống cùng từ đã normalize (rộng hơn “cùng từ và nghĩa”); lỗi trả `duplicate_card`. |
| UC-06 grader >=85% | `quiz.py` `heuristic_grade`; `uc06_grader_eval.py` | Unit tests cover specific cases; `ielts_synth/data` has no labeled answer pairs, so acceptance accuracy has not been measured. |
| Lưu bền vững qua restart | [`repositories.py`](../app/db/repositories.py) `PostgresSRSCardStore`; demo `DemoCardStore` và checkpoint saver trong [`demo_uc05_uc06.py`](../app/demo_uc05_uc06.py) | Đạt về implementation. Có test khôi phục runtime/card review; PostgreSQL cần chạy DB mới kiểm tra adapter thật. |
| Retry lỗi lưu tạm thời | `SRSTools._retry`, `STORE_RETRIES=3` | Đạt; test lỗi transient và lỗi hết retry. |

## Chạy demo tương tác

Chạy tại thư mục gốc repo trong PowerShell:

```powershell
.\.venv\Scripts\python.exe -m app.demo_uc05_uc06
```

Mở `http://127.0.0.1:8765`. Demo dùng LLM cấu hình qua `.env`; API model có thể phát sinh chi phí. State nằm trong `.demo_uc05_uc06/`. Nhấn **Reset dữ liệu demo** để khởi tạo lại. Demo mặc định có 10 weakness và 2 thẻ SRS mẫu; đây là fixture, không phải lịch sử người học thật.

Các bước chính trong UI:

1. UC-05: **Tạo đề xuất** → **Giả lập restart** → duyệt. Kế hoạch mới chỉ active sau khi duyệt.
2. Tạo proposal khác → restart → **Từ chối**, nhập lý do. Kiểm tra dashboard/API: plan active trước đó vẫn active và proposal có `reject_reason`.
3. UC-06: **Bắt đầu ôn** → trả lời từng thẻ. Dùng **Giả lập restart** giữa các lượt để kiểm tra checkpoint và lịch SM-2.
4. Bộ nhớ demo có endpoint sửa/xoá (xem API dưới); reload dashboard sau thao tác để kiểm tra persistence.

Ví dụ sửa/xoá memory bằng PowerShell (lấy một `id` từ `GET /api/dashboard`, mảng `memory`):

```powershell
$memory = (Invoke-RestMethod http://127.0.0.1:8765/api/dashboard).memory[0]
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/api/memory/edit `
  -ContentType 'application/json' `
  -Body (@{ id = $memory.id; weakness = 'Mô tả điểm yếu đã được người học chỉnh sửa' } | ConvertTo-Json)
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/api/memory/delete `
  -ContentType 'application/json' -Body (@{ id = $memory.id } | ConvertTo-Json)
```

API memory edit/delete chỉ sửa/xoá mô tả/entry của learner demo. Kiểm tra tombstone và các thao tác có xác thực attempt thật bằng test/store PostgreSQL; demo fixture không giả lập UC-02/03 đầy đủ.

## Functional tests

Tests can run without an API key:

```powershell
.\.venv\Scripts\python.exe -m pytest `
  tests/test_uc05_memory_priority.py `
  tests/test_uc06_srs.py `
  tests/test_uc06_cards.py `
  tests/test_uc06_agent_resume.py `
  tests/test_demo_uc05_uc06.py -q
```

These tests verify code logic with unit fixtures; they do not measure labeled grader accuracy. PostgreSQL imports and source-backed video cases must use `ielts_synth/data`; see the [PostgreSQL/video guide](uc05-uc06-postgresql-video-guide.md). Do not report 85% accuracy until the team has curated and reviewed labels from this corpus.

## Eval cases and source data status

For PostgreSQL and source-backed evals, use only `ielts_synth/data`; follow [the run guide](uc05-uc06-postgresql-video-guide.md).

### UC-05

1. **New learner:** choose a profile from `ielts_synth/data/learners.json`, keep memory empty, and generate a proposal.
2. **Same error across three sessions:** use learner `L-0035`, source cells `W-F-0001`, `W-F-0016`, and `W-F-0031`, all annotated `WRI.GRA.TENSE`; enter the verified quotes and confirm one memory entry reaches count 3.
3. **Resolved after two clean sessions:** create `WRT.GRA.PUNCTUATION` from `L-0035` / `W-F-0016` quote `the youngest`; then use `W-F-0001` and `W-F-0061`, where that key is absent, and confirm resolved after the second clean session.
4. **Learner deletes memory:** delete the created entry, then try observing the same key again and show that its tombstone blocks recreation.
5. **14 days and 3 hours/week:** the corpus does not guarantee this exact boundary case. Set the demo DB goal to `CURRENT_DATE + 14` and 3 hours/week, then show the planner validation at 180 minutes and the exam-date boundary.

### UC-06

1. **Add from Writing:** create cards using the active memory generated from `ielts_synth` Writing evidence.
2. **Ten cards due:** the corpus has no SRS cards; create 10 through the SRS tool and set them due today as a controlled DB fixture.
3. **Small spelling typo:** unit tests cover examples; `ielts_synth/data` has no labeled SRS answer set, so do not claim the 85% benchmark.
4. **Duplicate card:** run the duplicate-card unit test or attempt a repeated add through the SRS tool.
5. **Temporary store error:** run retry/storage-error tests; this failure is injected by the test double, not present in source data.

Unit tests use purpose-built in-memory fixtures for code behavior. Any data imported for PostgreSQL/video demonstrations comes from `ielts_synth/data`. `data_uc06` is not the source for these eval cases.

## Lỗi hiện hữu trong test suite cần biết

- `tests/test_uc05_workflow.py` không thu thập được do import `fakes_uc05` nhưng file helper đó không có trong repo.
- Chạy `tests/test_uc05_study_planner.py` cùng các test chọn lọc có **8 test cũ fail**: mock JSON thiếu `skill` cho item có weakness target và chỉ tạo tuần 1 trong khi validator hiện yêu cầu phủ mọi tuần trong horizon. Validator đang thực hiện các ràng buộc mới; fixture test cần cập nhật.
- Các lần chạy ở đây không dùng `.env` để gọi LLM thật; vì vậy chưa kiểm định chất lượng văn bản/rationale do model sinh.

## Việc còn lại trước khi tuyên bố đạt trọn bộ

1. Đăng ký `python -m app.db.purge_expired_memory` chạy hàng ngày; trước đó xem `--dry-run` vì lệnh thật sẽ xoá memory quá hạn.
2. Run the 14-day/3-hour goal fixture in the PostgreSQL video guide and inspect planner validation.
3. Create and review labeled answer pairs from `ielts_synth/data` before measuring the >=85% grader threshold.
4. Create 10 due cards as a controlled SRS fixture, then inspect review persistence after restart.
5. Cập nhật test UC-05 planner/workflow đang không khớp code hiện tại.
