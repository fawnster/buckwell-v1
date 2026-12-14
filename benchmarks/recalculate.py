"""Recompute scores and rates from the adjacent CSV files. Python 3.10+, no dependencies."""
from collections import defaultdict
import csv
from pathlib import Path
from statistics import mean


def read(name):
    with Path(__file__).with_name(name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def check(ok, message):
    if not ok:
        raise ValueError(message)


def rate(rows, clock="decode_ms"):
    return 1000 * sum(int(r["output_tokens"]) for r in rows) / sum(float(r[clock]) for r in rows)


pc = read("laptop.csv")
rtx = read("paired.csv")
check(len(pc) == 30 and len(rtx) == 900, "Row count differs")
tasks = {"code_lib", "code_svg", "json_struct", "math_reason", "prose_tech"}
for mode in ("Basalt", "Full 8/8"):
    speeds = []
    for attempt in ("1", "2", "3"):
        group = [r for r in pc if r["mode"] == mode and r["attempt"] == attempt]
        check({r["task"] for r in group} == tasks and len(group) == 5, "Incomplete laptop round")
        seconds = sum(int(r["output_tokens"]) / float(r["logged_tok_s"]) for r in group)
        speeds.append(round(sum(int(r["output_tokens"]) for r in group) / seconds, 1))
    passed = sum(int(r["pass"]) for r in pc if r["mode"] == mode)
    print(f"5070 Ti Laptop {mode:8} {speeds} mean {mean(speeds):.1f} tok/s, {passed}/15")


modes = ("Basalt", "Strict", "Fast")
groups = defaultdict(list)
for row in rtx:
    groups[row["question"], row["attempt"]].append(row)
check(len(groups) == 300 and len({q for q, a in groups}) == 100, "Wrong number of attempts")
for (question, attempt), group in groups.items():
    check(attempt in ("1", "2", "3"), "Unexpected attempt")
    check(len(group) == 3 and {r["mode"] for r in group} == set(modes), "Missing or duplicate mode")
    for key in ("seed", "temperature", "prompt_sha256", "category", "writing_sample"):
        check(len({r[key] for r in group}) == 1, f"Pairing mismatch for {question} in {key}")


def compare(area, rows):
    baseline = rate([r for r in rows if r["mode"] == "Basalt"])
    for mode in modes:
        run = [r for r in rows if r["mode"] == mode]
        score = sum(int(r["pass"]) for r in run if r["finish"] == "stop")
        count = sum(int(r["output_tokens"]) for r in run)
        sec = sum(float(r["decode_ms"]) for r in run) / 1000
        decode = rate(run)
        speedup = 100 * (decode / baseline - 1)
        print(f"{area:14} {mode:7} {score:3}/{len(run):3} {decode:6.1f} tok/s ({speedup:+.1f}%)"
              f"  {rate(run, 'wall_ms'):6.1f} end-to-end  {count:6} tokens in {sec:.2f}s decode")


print("RTX PRO 6000 Blackwell: passes require a normal stop; rates include all attempts")
compare("All", rtx)
compare("Greedy", [r for r in rtx if r["attempt"] == "1"])
compare("Writing", [r for r in rtx if r["writing_sample"] == "1"])
for category in ("Math", "Logic", "Coding", "Instructions"):
    compare(category, [r for r in rtx if r["category"] == category])
for q in sorted({r["question"] for r in rtx if r["writing_sample"] == "1"}):
    compare(q, [r for r in rtx if r["question"] == q])

identical = [r for group in groups.values()
             if len({(x["response_sha256"], x["output_tokens"]) for x in group}) == 1
             and all(x["finish"] == "stop" for x in group) for r in group]
compare("Same output", identical)
print("Identical-output questions", len({r["question"] for r in identical}))
for mode in modes:
    rows = [r for r in rtx if r["mode"] == mode]
    capped = sum(r["finish"] == "length" for r in rows)
    score = sum(int(r["pass"]) for r in rows if r["finish"] == "stop")
    original = sum(int(r["pass"]) for r in rows)
    print(mode, "capped", capped, "original grader", original, "passes requiring stop", score)

windows = read("window.csv")
check(len(windows) == 10, "Incomplete context comparison")
for mode in ("nospec", "strict", "full8", "balanced", "fast"):
    pair = sorted((r for r in windows if r["mode"] == mode), key=lambda r: int(r["configured_tokens"]))
    check([int(r["configured_tokens"]) for r in pair] == [524288, 1048576], "Missing window")
    check(all((r["input_tokens"], r["cached_tokens"], r["finish"]) == ("508025", "0", "stop")
              for r in pair), "Different input depth, cache or completion")
    check(len({(r["text_sha256"], r["output_tokens"]) for r in pair}) == 1, "Different replies")
    print(mode, "508K tok/s at 512K and 1M", [round(rate([r]), 2) for r in pair])

# The five-task CUDA retest had no corresponding stock run.
short = read("cuda134.csv")
check(len(short) == 30, "Incomplete five-task retest")
for mode, attempt in (("nospec", "1"), ("strict", "1"), ("full8", "1"),
                      ("full8", "2"), ("balanced", "1"), ("fast", "1")):
    group = [r for r in short if (r["mode"], r["run"]) == (mode, attempt)]
    check(len(group) == 5 and {r["task"] for r in group} == tasks, "Missing diagnostic task")
    tokens = sum(int(r["output_tokens"]) for r in group)
    seconds = sum(int(r["output_tokens"]) / float(r["decode_tok_s"]) for r in group)
    passed = sum(int(r["passed"]) for r in group)
    print(f"CUDA 13.4 {mode} run {attempt}: {tokens / seconds:.1f} tok/s, {passed}/5")

# Link each matched-window record to its full conversation and verify the cold test.
with (Path(__file__).parent / "context" / "turns.csv").open(encoding="utf-8", newline="") as f:
    turns = list(csv.DictReader(f))
index = {(r["series"], r["mode"], r["ctx"], r["step"]): r for r in turns}
check(len(index) == len(turns) == 60, "Duplicate or missing context turns")
for row in turns:
    check(int(row["prompt"]) == int(row["cached"]) + int(row["fresh"]), "Token count mismatch")
    check(int(row["prompt"]) + int(row["output"]) <= int(row["ctx"]), "Context exceeded")
    check(0 <= int(row["hit"]) <= int(row["outof"]), "Invalid recall count")
for row in windows:
    ref = index["window-comparison", row["mode"], row["configured_tokens"], "first"]
    check(ref["sha"] == row["text_sha256"] and ref["output"] == row["output_tokens"]
          and ref["decode_ms"] == row["decode_ms"], "Matched-window data mismatch")
for mode in ("nospec", "strict", "full8", "balanced", "fast"):
    cold = index["fresh-million", mode, "1048576", "million"]
    check(cold["fresh"] == "1000000" and cold["cached"] == "0", "Expected uncached prompt")
    speed = 1000 * int(cold["output"]) / float(cold["decode_ms"])
    print(f"Fresh million {mode}: {speed:.1f} tok/s, {cold['hit']}/{cold['outof']} codes")
