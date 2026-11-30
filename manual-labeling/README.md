# Manual Labeling (Speaking & Writing)

Toàn bộ phiếu chấm tay, đề bài, file phân xử R3 và kết quả đồng thuận của cả **Speaking** và **Writing** được gom về một chỗ tại đây.

## Cấu trúc

```text
manual-labeling/
├── Hướng dẫn chấm tay Writing và Speaking.md
├── speaking/
│   ├── packet-benchmark-round1.md            # Đề/transcript lượt 1 (18 bài)
│   ├── packet-benchmark-round2.md            # Đề/transcript lượt 2 (4 bài)
│   ├── packet-edge-round1.md                 # Đề edge-case (10 bài)
│   ├── gold_label-benchmark-round1-R1.csv    # Phiếu sạch R1 (Nhi)
│   ├── gold_label-benchmark-round1-R2.csv    # Phiếu sạch R2 (Như)
│   ├── gold_label-benchmark-round2-R1.csv
│   ├── gold_label-benchmark-round2-R2.csv
│   ├── gold_label-edge-round1-R1.csv
│   ├── gold_label-edge-round1-R2.csv
│   ├── adjudication-benchmark-round1.csv     # Gửi R3 điền (42 tiêu chí / 14 bài)
│   ├── agreement-benchmark-round1.json       # Số liệu đồng thuận R1–R2
│   └── raw/                                  # Bản gốc .xlsx và CSV tải về (nhi, nhu)
└── writing/
    ├── packet-writing-round1.md              # Đề/bài viết lượt 1 (69 bài)
    ├── packet-writing-round2.md              # Đề/bài viết lượt 2 (14 bài)
    ├── gold_label-writing-round1-R1.csv      # Phiếu sạch R1 (Nhi)
    ├── gold_label-writing-round1-R2.csv      # Phiếu sạch R2 (Như)
    ├── gold_label-writing-round2-R1.csv
    ├── gold_label-writing-round2-R2.csv
    ├── adjudication-writing-round1.csv       # Gửi R3 điền (155 tiêu chí / 29 bài)
    ├── agreement-writing-round1.json         # Số liệu đồng thuận R1–R2
    └── raw/                                  # Bản gốc .xlsx và CSV tải về (nhi, nhu)
```

## Lệnh chạy trực tiếp trên thư mục này

Chạy từ `nhom-05/`:

```bash
# Đối chiếu R1–R2 & sinh file phân xử R3
PYTHONPATH=backend:. ../.venv/bin/python -m ielts_agent.modules.speaking.evals.gold adjudicate \
  --dir manual-labeling/speaking --set benchmark --round 1

PYTHONPATH=backend:. ../.venv/bin/python -m ielts_agent.modules.speaking.evals.gold adjudicate \
  --dir manual-labeling/writing --set writing --round 1 \
  --criteria TR CC LR GRA --flags off_topic memorised_or_copied

# Chốt gold sau khi R3 điền xong adjudication-*.csv
PYTHONPATH=backend:. ../.venv/bin/python -m ielts_agent.modules.speaking.evals.gold finalize \
  --dir manual-labeling/speaking --set benchmark --round 1

PYTHONPATH=backend:. ../.venv/bin/python -m ielts_agent.modules.speaking.evals.gold finalize \
  --dir manual-labeling/writing --set writing --round 1 \
  --criteria TR CC LR GRA --flags off_topic memorised_or_copied
```

> Lưu ý: khi chốt xong `gold-benchmark-round1.csv` cho Speaking, copy sang `backend/ielts_agent/modules/speaking/synth/out/gold/` nếu cần chạy `grading_eval.py report`.
