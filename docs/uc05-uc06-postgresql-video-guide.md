# PostgreSQL + video demo UC-05/UC-06 (nguá»“n `ielts_synth/data`)

> Required source: `ielts_synth/data`; do not use `data_uc06/make_seed_v2.py` for this demo. The corpus has 200 learner profiles and 87 answer rows. Of these, 69 Writing rows have a `learner_id` and text; 18 Speaking rows contain answer fragments but no learner ID, so the importer cannot safely attach them to a learner. `grid_full.json` has 93 task/config rows and `gen_jobs.json` has 168 generation jobs. All 1,125 error annotations from the linked Writing rows are imported; 1,059 snippets occur verbatim and can be used as memory evidence, while 66 non-verbatim/empty snippets are retained only as source annotations. Attempt timestamps are set to import time because the corpus has no per-attempt timestamps.
> Mapping limitation: source `rest_days` is a number, while `learner_goal.rest_days` stores named weekdays. The importer does not invent weekdays and leaves this array empty; this corpus import cannot validate specific rest-day scheduling.

## 1. Khá»Ÿi Ä‘á»™ng PostgreSQL

Cháº¡y PowerShell táº¡i thÆ° má»¥c gá»‘c `nhom-05`:

```powershell
$env:POSTGRES_PASSWORD = 'ielts_dev_password'
$env:POSTGRES_PORT = '55432'
$env:DATABASE_URL = 'postgresql://ielts:ielts_dev_password@localhost:55432/ielts_uc05_uc06'
docker compose up -d --wait
docker compose ps
docker compose exec -T db psql -U ielts -d postgres -c 'CREATE DATABASE ielts_uc05_uc06 OWNER ielts;'
```

Náº¿u database Ä‘Ă£ tá»“n táº¡i, bá» qua lá»‡nh `CREATE DATABASE`. Náº¿u Docker volume Ä‘Æ°á»£c táº¡o vá»›i máº­t kháº©u khĂ¡c, dĂ¹ng máº­t kháº©u cÅ© cá»§a volume. Táº¡o schema vĂ  náº¡p dá»¯ liá»‡u:

```powershell
.\.venv\Scripts\python.exe -m app.db.init_db
.\.venv\Scripts\python.exe scripts\import_ielts_synth_pg.py --dry-run
.\.venv\Scripts\python.exe scripts\import_ielts_synth_pg.py
```

Importer dĂ¹ng ID xĂ¡c Ä‘á»‹nh nĂªn cĂ³ thá»ƒ cháº¡y láº¡i mĂ  khĂ´ng nhĂ¢n Ä‘Ă´i learner, attempt hoáº·c evidence. Import vĂ o database demo rá»—ng. Kiá»ƒm tra sá»‘ dĂ²ng:

```powershell
docker compose exec -T db psql -U ielts -d ielts_uc05_uc06 -c "SELECT count(*) AS learners FROM learner; SELECT count(*) AS attempts FROM attempt; SELECT count(*) AS source_errors FROM error_observation;"
```

## 2. UC-05: evidence, gá»™p lá»—i, sá»­a/xoĂ¡ memory

Chá»n learner `L-0035`, cĂ³ nhiá»u Writing attempt. CLI nháº­n external learner ID vĂ  `cell_id` nguá»“n. Liá»‡t kĂª attempt:

```powershell
.\.venv\Scripts\python.exe scripts\uc05_memory_demo.py attempts L-0035
```

Ba lá»—i cĂ¹ng taxonomy cĂ³ sáºµn trong corpus:

| `cell_id` | MĂ£ lá»—i nguá»“n | Quote nguyĂªn vÄƒn |
|---|---|---|
| `W-F-0001` | `WRI.GRA.TENSE` | `teenagers spend` |
| `W-F-0016` | `WRI.GRA.TENSE` | `group is` |
| `W-F-0031` | `WRI.GRA.TENSE` | `home had` |

Ghi nháº­n láº§n lÆ°á»£t 3 observation. Prefix nguá»“n `WRI` Ä‘Æ°á»£c chuáº©n hoĂ¡ thĂ nh taxonomy app `WRT`:

```powershell
.\.venv\Scripts\python.exe scripts\uc05_memory_demo.py observe L-0035 WRT.GRA.TENSE W-F-0001 "teenagers spend"
.\.venv\Scripts\python.exe scripts\uc05_memory_demo.py observe L-0035 WRT.GRA.TENSE W-F-0016 "group is"
.\.venv\Scripts\python.exe scripts\uc05_memory_demo.py observe L-0035 WRT.GRA.TENSE W-F-0031 "home had"
.\.venv\Scripts\python.exe scripts\uc05_memory_demo.py list L-0035
```

Káº¿t quáº£ cáº§n tháº¥y: má»™t má»¥c `WRT.GRA.TENSE`, count tÄƒng lĂªn 3, evidence gáº¯n vá»›i attempt cĂ³ tháº­t vĂ  quote cĂ³ trong bĂ i. `entry_id` hiá»ƒn thá»‹ tá»« lá»‡nh `list` dĂ¹ng Ä‘á»ƒ sá»­a/xoĂ¡:

```powershell
.\.venv\Scripts\python.exe scripts\uc05_memory_demo.py edit L-0035 <ENTRY_UUID> "Writing: thÆ°á»ng dĂ¹ng sai thĂ¬ trong cĂ¢u mĂ´ táº£ xu hÆ°á»›ng"
.\.venv\Scripts\python.exe scripts\uc05_memory_demo.py delete L-0035 <ENTRY_UUID>
.\.venv\Scripts\python.exe scripts\uc05_memory_demo.py list L-0035
```

The browser UI `app/demo_uc05_uc06.py` uses its own local mock store, not this PostgreSQL import. To generate and approve a plan against the imported PostgreSQL learner, look up the UUID and call the real UC-05 CLI:

```powershell
docker compose exec -T db psql -U ielts -d ielts_uc05_uc06 -c "SELECT id, external_ref FROM learner WHERE external_ref = 'L-0035';"
.\.venv\Scripts\python.exe app\agents\uc05_study_planner\run_uc05.py <LEARNER_UUID> --no-prompt
# copy thread_id from output, then accept or reject with a reason
.\.venv\Scripts\python.exe app\agents\uc05_study_planner\run_uc05.py <LEARNER_UUID> --thread <THREAD_ID> --accept
.\.venv\Scripts\python.exe app\agents\uc05_study_planner\run_uc05.py <LEARNER_UUID> --thread <THREAD_ID> --reject "I need shorter sessions this week"
```

The `--no-prompt` output shows the proposed plan and metrics; it only applies after the follow-up accept command. Rejecting records the reason and keeps the prior active plan.

### Two clean sessions and `resolved`

Use a source weakness that appears in one Writing attempt and is absent from two later attempts. Corpus case for `L-0035`: `WRT.GRA.PUNCTUATION` appears in `W-F-0016` with exact quote `the youngest`, and is absent from `W-F-0001` and `W-F-0061`.

```powershell
.\.venv\Scripts\python.exe scripts\uc05_memory_demo.py observe L-0035 WRT.GRA.PUNCTUATION W-F-0016 "the youngest"
.\.venv\Scripts\python.exe scripts\uc05_memory_demo.py clean L-0035 W-F-0001
.\.venv\Scripts\python.exe scripts\uc05_memory_demo.py clean L-0035 W-F-0061
.\.venv\Scripts\python.exe scripts\uc05_memory_demo.py list L-0035
```

The `clean` command checks source `error_observation` keys for that attempt and advances a streak only for weakness keys absent from that attempt. Other error codes may still be present; describe this as two clean sessions for the selected weakness, not error-free essays.
## 3. UC-06: create Writing cards and review 10 due cards

After the UC-05 memory `WRT.GRA.TENSE` exists, generate 10 cards from the Writing weakness (LLM configuration required):

```powershell
.\.venv\Scripts\python.exe run_uc06_add_from_memory.py L-0035 WRT.GRA.TENSE --count 10
.\.venv\Scripts\python.exe -m pip install langgraph-checkpoint-postgres
docker compose exec -T db psql -U ielts -d ielts_uc05_uc06 -c "UPDATE srs_card c SET due_date = CURRENT_DATE FROM learner l WHERE c.learner_id = l.id AND l.external_ref = 'L-0035'; SELECT count(*) FROM srs_card c JOIN learner l ON l.id = c.learner_id WHERE l.external_ref = 'L-0035' AND c.due_date <= CURRENT_DATE;"
.\.venv\Scripts\python.exe run_uc06_review.py L-0035 --limit 10
```

The review command prints `thread_id`; record it and use it to resume after stopping/restarting the process:

```powershell
.\.venv\Scripts\python.exe run_uc06_review.py L-0035 --thread-id <THREAD_ID>
```

These cards are generated from an `ielts_synth/data` weakness but are a controlled fixture, not a pre-existing card set. The corpus has no labeled SRS answers or transient storage-failure case. Curate/review grader labels before reporting 85%; existing fault-injection unit tests cover storage retry.

## 4. Boundary case: exam in 14 days, 3 hours/week

The corpus has goal fields but does not guarantee a learner already has this exact boundary. Update the imported demo goal and generate a real PostgreSQL-backed proposal:

```powershell
docker compose exec -T db psql -U ielts -d ielts_uc05_uc06 -c "UPDATE learner_goal g SET exam_date = CURRENT_DATE + 14, hours_per_week = 3 FROM learner l WHERE g.learner_id = l.id AND l.external_ref = 'L-0035'; SELECT l.id, l.external_ref, g.exam_date, g.hours_per_week FROM learner l JOIN learner_goal g ON g.learner_id = l.id WHERE l.external_ref = 'L-0035';"
.\.venv\Scripts\python.exe app\agents\uc05_study_planner\run_uc05.py <LEARNER_UUID> --no-prompt --note "I have 3 hours each week and my exam is in two weeks; explain the time limit."
```

Copy `id` from the SQL result into `<LEARNER_UUID>`. Inspect the proposal metrics and item dates: total time must stay within 180 minutes per week and no activity may fall after the exam date. This changes the demo database goal; use a fresh database or restore the source goal when you need a clean run.

## 5. Suggested recording order

1. Show `ielts_synth/data` and the importer `--dry-run` summary.
2. Show Docker health, schema creation, and imported row counts.
3. List attempts for `L-0035`; record the three evidence quotes and show one memory key at count 3.
4. Edit/delete the memory and show the tombstone blocks recreation.
5. Run `app\agents\uc05_study_planner\run_uc05.py` to propose a plan, then accept or reject it with a reason.
6. Create 10 due cards from the Writing memory and run `run_uc06_review.py --limit 10`.
7. Set the 14-day/180-minute boundary and show the planner validation.

The 10 due-card fixture and exact 14-day goal are controlled demo state, not source rows already present in `ielts_synth/data`. State this in the video narration.

