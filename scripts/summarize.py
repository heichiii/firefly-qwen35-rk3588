"""Summarize measured rows from the 128/64 harness."""
import statistics
import sys
from pathlib import Path

rows = []
for line in Path(sys.argv[1]).read_text(encoding="utf-8-sig").splitlines():
    if not line.startswith("row "):
        continue
    row = list(map(float, line.split()[1:]))
    if row[0] >= 3:
        rows.append(row)

if [r[0] for r in rows] != list(range(3, 13)):
    raise ValueError("Expected ten measured requests after three warmups")

metrics = {}
for _, rc, n_in, pre_ms, n_out, gen_ms, ttft, span, total, events, memory in rows:
    if rc or (n_in, n_out, events) != (128, 63, 64):
        raise ValueError(f"Unexpected counts: {n_in=} {n_out=} {events=} {rc=}")
    for name, value in {
        "prefill_tok_s": n_in * 1000 / pre_ms,
        "decode_tok_s": (events - 1) * 1000 / span,
        "ttft_ms": ttft,
        "total_ms": total,
        "sdk_memory_MB": memory,
    }.items():
        metrics.setdefault(name, []).append(value)

print("metric median min max")
for name, values in metrics.items():
    print(name, *(f"{x:.3f}" for x in (statistics.median(values), min(values), max(values))))
