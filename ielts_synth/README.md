# ielts_synth - sinh dap an Writing/Speaking + learner/persona + match

## Chay pilot (9 Writing + 4 Speaking)
```bash
pip install -r requirements.txt
python build_grid.py --stage pilot                 # learner + persona + luoi (khong LLM)
python generate.py  --stage pilot --show-prompt    # xem prompt, uoc luong token (khong goi API)
python generate.py  --stage pilot --mock           # chay thu luong bang du lieu gia
# dien model that vao spec.yaml (llm.models), dat API key:
export OPENROUTER_API_KEY=...                      # Windows: set OPENROUTER_API_KEY=...
python generate.py  --stage pilot                  # sinh that; chay lai se bo qua job da ok
python match.py     --stage pilot                  # match learner <-> dap an, dung attempt/turn/manifest
python export_review.py --stage pilot              # form kiem tra loi (an band/persona)
```
Sau khi pilot dat: `--stage full` (45 Writing + 18 Speaking).
Xoa data/raw/ + data/answers_*.jsonl khi doi prompt/ke hoach (hoac them --force).

## Xoay vong API key
Dat nhieu key trong cung bien moi truong, cach nhau bang dau phay (khong co dau cach cung duoc):
```bash
export OPENROUTER_API_KEY="key1,key2,key3"       # Windows: set OPENROUTER_API_KEY=key1,key2,key3
```
- Moi request dung key ke tiep (round-robin) de dan deu tai.
- HTTP 429/419 (hoac 200 kem body loi rate limit): key do cooldown (`Retry-After` neu co, khong thi `llm.key_cooldown_s`), doi sang key khac ngay.
- 5xx / timeout / loi mang: doi key + backoff nhe. 401/403/402: loai key do khoi pool.
- Tat ca key dang cooldown thi tu cho key som het han nhat; tat ca key bi loai thi dung va bao loi.
- Chinh trong spec.yaml: `llm.key_cooldown_s`, `llm.rate_limit_statuses`. Log chi in 4 ky tu cuoi cua key.

## File
| File | Vai tro |
|---|---|
| spec.yaml | Toan bo tham so (seed, quan the, profile band, luoi, ngưỡng, LLM, cache) |
| taxonomy.json | Danh muc ma loi dung schema Taxonomy cua nhom (79 ma, 4 ky nang) |
| error_hints.json | Huong dan tiem loi bang tieng Anh cho LLM (kind: span/flag + vi du); tach rieng de taxonomy giu schema |
| prompts/*.txt | Prompt Writing/Speaking (system co dinh + user bien thien); doi prompt -> tang prompt_versions |
| build_grid.py | Learner (200), persona, luoi, ke hoach loi - xac dinh theo seed |
| generate.py | Goi LLM, validator, retry/fallback, checkpoint |
| match.py | Hungarian match + timeline + turn Speaking (duration_s, t_start_s, stt_confidence) |
| export_review.py | CSV/MD kiem tra loi cho nguoi (Pilot A) |

## Token / cache
- `llm.taxonomy_mode: inline_subset` (mac dinh): system ~400 token; user chi mang mo ta cua cac ma co trong ke hoach. Re nhat, chay moi provider.
- `cached_prefix`: system ~1.2-1.4k token CO DINH (toan bo ma loi + bang profile); user ~240-490 token. Dung khi provider co prefix caching
  (OpenAI/DeepSeek/Groq tu dong khi prefix vuot nguong; Anthropic/Gemini qua OpenRouter dat `cache_control: true`).
  Xem cot `cached=` khi chay de biet cache co an khong. Dung 1 che do cho ca pilot de so sanh duoc.

## Luu y
- Mat do loi/100 tu lay tu muc 3.2 guideline (gia thuyet): band 4.0 ~ 40-56 loi/bai Task 2. Neu LLM khong dat adherence thi ha khoang nay, khong ep prompt.
- intended_band KHONG phai diem chuan. `gold_label` de null cho giao vien cham.
- Part 3 lay tu part3_bank (kho du phong cua question_bank).
- Cac ma khong sinh duoc trong transcript (LONG_PAUSE, PACE, PHRASING_BREAK, LOW_STT_CONFIDENCE) khong nam trong ke hoach; stt_confidence do code lay mau.
- SPE.GRA.PREPOSITION khong co trong taxonomy (md Speaking khong liet ke) nen persona co diem yeu giới từ chi anh huong Writing.
