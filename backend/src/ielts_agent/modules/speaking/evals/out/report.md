# Eval chấm Speaking

Sinh lúc 2026-11-22T10:37:15+00:00. Dữ liệu: sessions.json (18 phiên synth, chế độ text, PR không chấm).

> `design_band` là tham số dùng để sinh phiên, **không phải điểm chuẩn**. Spearman theo design_band chỉ kiểm tra
> giám khảo xếp thứ tự hợp lý. Sai số so với điểm chuẩn chỉ có ở cột gold, khi giáo viên đã chấm.

**Chưa có gold:** chưa có `synth/out/gold/gold-benchmark-round1.csv` (chốt bằng `evals/gold.py finalize`), nên chưa có MAE/QWK so với giáo viên.

| Label | Lượt | Model | Đủ 2 bản hợp lệ | Chuyển GV (A/B lệch ≥1) | Chấm lại | Spearman design | Độ dao động overall | p50 / p95 (s) | Token/phiên |
|---|---|---|---|---|---|---|---|---|---|
| base | 15 | A:qwen/qwen3.8-27b, B:openai/gpt-oss-120b | 0.867 | 0.8 | 0.533 | – | – | 79.61 / 238.73 | 17656 |

## Độ lệch giữa giám khảo A và B

| Label | Tiêu chí | |A−B| trung bình | Tỉ lệ lệch ≥1 | QWK(A,B) |
|---|---|---|---|---|
| base | FC | 0.5 | 0.462 | 0.762 |
| base | LR | 0.462 | 0.385 | 0.774 |
| base | GRA | 0.769 | 0.769 | 0.688 |

## Thứ tự theo từng giám khảo (so với tham số thiết kế, không phải điểm chuẩn)

| Label | Giám khảo | n | Spearman design | Trung bình (FC,LR,GRA) − design_band |
|---|---|---|---|---|
| base | A | 13 | 0.894 | 0.705 |
| base | B | 15 | 0.92 | 0.311 |
| base | A+B | 13 | 0.921 | 0.494 |
