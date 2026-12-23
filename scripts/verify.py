"""Recompute archived measurements offline with Python 3.11+."""
import json
import os
from pathlib import Path
import re
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def run(script, *args):
    return subprocess.check_output([sys.executable, "-X", "utf8", f"scripts/{script}", *args])


def check_inputs():
    for length, ids in read("fixtures/prompts.json").items():
        file = Path(f"fixtures/ids-{length}.txt")
        assert len(ids) == int(length) and ids == list(map(int, file.read_text().split())), file
    tickets = read("fixtures/tickets-test.json")
    prompts = Path("fixtures/tickets.txt").read_text(encoding="utf-8").splitlines()
    assert len(tickets) == 100 and prompts == [item["prompt"] for item in tickets]
    for name in ("prompts", "long-retrieval-inputs", "holdout-inputs"):
        assert read(f"fixtures/{name}.json") == read(f"logs/results/{name}.json"), name
    for doc in [Path("README.md"), Path("ROADMAP.md"), *Path("docs").glob("*.md")]:
        for url in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
            if not url.startswith(("https://", "http://", "#")):
                target = (doc.parent / url.split("#")[0]).resolve()
                assert target.is_relative_to(ROOT) and target.exists(), (doc, url)
    print("OK  frozen prompts, 100 tickets and local documentation links")


def check_reports():
    data = "logs/results"
    checks = {
        "logs/results/confirmation": ("confirm-report.py", data),
        "reports/holdout": ("holdout-report.py",),
        "reports/long-abba": ("long-report.py", data, "long-1796093277"),
        "reports/long-soak": ("long-soak-report.py", data, "soak-1796094487"),
        "reports/long-retrieval": ("long-retrieval-report.py", data, "retrieval-1796095587"),
        "reports/long-format-original": ("report-long-format.py", data, "--original"),
        "reports/long-format-new": ("report-long-format.py", data),
    }
    for target, cmd in checks.items():
        assert json.loads(run(*cmd)) == read(target + ".json"), target
        print("OK ", target)
    # The original summary predates the long-context runs.
    summary = json.loads(run("report.py", data))
    for group, expected in read("logs/results/summary.json").items():
        assert summary[group] == expected, group
    paired = read("reports/paired-metrics.json")
    for key in ("no-checkpoints", "tuned-dual"):
        measured = [r for f in Path(data).glob(f"confirm-*-{key}.jsonl")
                    for r in rows(f) if not r["warm"]]
        assert len(measured) == 10
        for row in measured:
            usage = row["usage"]
            assert (usage["prompt_tokens"], usage["completion_tokens"]) == (512, 128)
            assert usage["prompt_tokens_details"]["cached_tokens"] == 0
        assert median(r["wall_ms"] for r in measured) == paired[key]["wall_ms"]
        assert median(127000 / r["timings"]["decode_ms"] for r in measured) == paired[key]["decode_tok_s"]
        print(f"OK  {key}: {paired[key]['decode_tok_s']:.3f} tok/s, {paired[key]['wall_ms']/1000:.3f} s")


def check_sessions():
    turns = rows(Path("reports/kv-single-20261214-100757.jsonl"))
    for enabled, expected in ((False, 4.415), (True, 3.643)):
        group = [r for r in turns if r["cache"] == enabled and r["turn"]]
        assert len(group) == 6 and all(r["answer"] == r["expected"] for r in group)
        assert round(sum(r["wall_ms"] for r in group) / 2000, 3) == expected
    with TemporaryDirectory() as scratch:
        for name in ("resident-20261214-104921", "archive-20261214-105459"):
            source = Path("reports") / name
            dest = Path(scratch) / name
            shutil.copytree(source, dest, ignore=shutil.ignore_patterns("*.png", "*.csv", "summary.json"))
            run("resident_report.py", dest)
            assert read(dest / "summary.json") == read(source / "summary.json"), name
    print("OK  multi-turn KV reuse, resident inference and archive lookup")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without -O to enable data checks")
    os.chdir(ROOT)
    check_inputs()
    check_reports()
    check_sessions()
