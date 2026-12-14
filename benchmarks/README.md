# Buckwell and upstream Basalt on Blackwell

These tests measure single-request generation with the same Qwen4-35B-A3B NVFP4 pack. The two machines ran different workloads. Compare modes within a table. See the separate [desktop RTX 5070 Ti, 5080 and 5090 report](desktop/README.md).

The Linux measurements below used an earlier Buckwell launcher with the original v1.1.0 draft engine patch on 13 December 2026. The [current patch](../STABILITY.md#engine-patch-versions) and launcher still need a hardware retest on the 6000. Only the laptop rows describe Windows. Compare speeds and quality together.

- [Five-mode context checks and measured window slowdown](context/README.md)
- [One million uncached tokens, Fast vs. stock](1M/README.md)
- [Offline calculations](#audit-the-figures)

> These are archived results. Balanced and Fast used earlier routing logic that could retain fewer experts than intended. Do not use their results to predict revised presets.

## RTX 5070 Ti Laptop · five-task benchmark

The laptop ran Windows 11 with 12 GB VRAM and 32 GB RAM. Each launch ran the fixed Python, SVG, JSON, train arithmetic and technical prose tasks once. Sustained output speed divides generated tokens by decode seconds across all five tasks. Each row shows three server launches and the mean of the three reported run rates.

| Configuration | Run 1 | Run 2 | Run 3 | Mean tok/s | Checks |
|---|---:|---:|---:|---:|---:|
| Upstream Basalt v0.7.0 | 238.4 | 237.7 | 237.0 | 237.7 | 15/15 |
| Buckwell C105 Full 8/8 | 383.3 | 382.8 | 383.6 | 383.2 | 15/15 |

Full 8/8 measured **61.2% higher sustained throughput** in this archived comparison. Basalt used three CPU workers and 384 MiB of VRAM reserve. Full 8/8 used eight workers and 256 MiB. Memory clocks also differed. This comparison covers complete configurations. The repeated tasks give five distinct examples. A pass means the original validator accepted the output. It ran generated Python tests; new `static-v1` checks do not. Do not compare the two grades directly.

The rates come from the stock and C105 logs under `logs/2026-12-12`, whose relative paths appear in [laptop.csv](laptop.csv). This table covers the archived runs only. The archived server logs replace local cache paths with placeholders. The historical Windows audit scripts are research helpers, not part of startup. They write new captures to `audit-output/`. Replaying them requires the original stock build and external fixtures (including the optional showcase capture and trusted `agent_tasks` and `repair_task` Python modules under `BUCKWELL_EVIDENCE_DIR`). Use the offline calculations below to verify the published figures without those files. A newer build needs a new matched stock test.

### Laptop task sources

The [task table](../README.md#laptop-speed-by-task) uses the final server decode rate for each prompt, excluding warm-up. For three-launch rows, average the three rates for the same task. For an overall run, divide total output tokens by total decode seconds. Do not average the five task rates to obtain the overall number.

- **Stock and Full 8/8:** [all 30 requests](laptop.csv), including the paths to the original reports.
- **Strict:** [run 1](../logs/2026-12-12/ablation_3x/a_dense_quant0_r1.json), [run 2](../logs/2026-12-12/ablation_3x/a_dense_quant0_r2.json), [run 3](../logs/2026-12-12/ablation_3x/a_dense_quant0_r3.json). Use each task's `tps` field.
- **Balanced:** [five short prompts](../logs/2026-12-12/tiers_v2/clean_k5_mixed.server.log) in Python, SVG, JSON, math and prose order. The [summary](../logs/2026-12-12/tiers_v2/clean_fast_sweep.json) lists the same rates under `clean_k5.mixed_per`.
- **Fast:** [Fast](../logs/2026-12-11/02_fast_mode.json) and its [own stock baseline](../logs/2026-12-11/03_stock_basalt.json). Both Python responses failed the original check. Only Fast hit the 1,600-token cap.
- **Long SVG + JavaScript demo:** [rerun settings](../logs/2026-12-11/run_audit_suite.py) and [timing record](../logs/2026-12-11/05_gargantua_732.json). The filename names the original target, not the rerun speed. The final log line reports 12,858 tokens at 691.7 tok/s.

### Balanced on the same laptop

The [Balanced log](../logs/2026-12-12/tiers_v2/clean_k5_mixed.server.log) contains one warm-up and five scored requests. Excluding the warm-up, the logged token counts were 1,223, 2,252, 1,954, 743 and 517. Divide their sum by the sum of each count divided by its logged decode rate: **497.6 tok/s sustained**. Comparing this single run with the three-launch stock sustained mean of 237.7 gives **+109.3%**. Giving each of the five rates equal weight instead gives **489.7 tok/s**. These are different averages of the same requests, not two runs. Hardware settings and generated lengths can differ across configurations.

## RTX PRO 6000 Blackwell Server Edition · 100 prompts

One 96 GB GPU ran the earlier Buckwell build and unpatched Basalt 7611a96c on Linux with CUDA 13.4.92 and driver 620.73.04. Stock used the common launch options without the Buckwell patch, experimental flags or tail skipping. Thinking was off. The first attempt used greedy decoding. Two repeats used temperature 0.4 with the same request seeds by question across all three configurations. Each run started a fresh server with warm-up excluded.

A pass requires the recorded check to pass and the response to stop normally. A capped reply counts as a failed attempt but still contributes to throughput.

| Configuration | First attempt | All attempts | Output tok/s | vs stock |
|---|---:|---:|---:|---:|
| Basalt | 86/100 | 267/300 | 485.3 | — |
| Buckwell Strict | 90/100 | 264/300 | 543.4 | +12.0% |
| Buckwell Fast | 88/100 | 263/300 | 628.4 | +29.5% |

| Uncapped passes | Basalt | Strict | Fast |
|---|---:|---:|---:|
| GSM8K arithmetic | 51/60 | 54/60 | 54/60 |
| BIG-Bench Hard logic | 55/60 | 55/60 | 56/60 |
| HumanEval Python | 85/90 | 86/90 | 83/90 |
| IFEval instruction checks | 76/90 | 69/90 | 70/90 |

Decode rates divide total generated tokens by total engine decode seconds. Including request time gives **438.7** tok/s on stock, **487.7** on Strict and **544.8** on Fast. The same questions ran in the same shuffled order within each round, with the order of configurations rotated across rounds.

| Decode tok/s by workload | Basalt | Strict | Fast |
|---|---:|---:|---:|
| GSM8K arithmetic | 682.5 | 740.5 | 891.8 |
| BIG-Bench Hard logic | 652.8 | 727.0 | 848.2 |
| HumanEval Python | 1,019.0 | 1,135.1 | 1,271.3 |
| IFEval instruction checks | 365.8 | 418.8 | 477.6 |

The sample contains 100 distinct questions. Repeated attempts on each question are correlated. The primary checks used published keys, the original coding tests and strict IFEval checks. The original grader credited 270/300 for Basalt, 268/300 for Strict and 267/300 for Fast. Of the 3, 6 and 4 capped replies respectively, it credited 3, 4 and 4. All were instruction-following tasks. The tables above exclude those passes. The raw `pass` and `finish` columns are unchanged. The results do not establish equivalent reasoning quality.

### Math errors

Both Buckwell modes missed the same two of 20 questions on each attempt. Basalt also missed both. On M05, all three counted USD 600 in tickets and omitted USD 400 in supplies from the expected USD 1,000. On M13, all three read a count as a cumulative total and returned 160,000. The reference treats that count as an increase and expects 162,000. The scores above retain the original key. On M14, Basalt also included the host in the pizza order, giving 11 instead of the reference 10. This sample does not cover the laptop benchmark’s train question.

### Did speed change when the output was identical?

Across 37 of 300 matched attempts, all three systems stopped normally and produced identical text and token counts. This subset covers 14 Python tasks and 4,969 tokens per configuration. Fast decoded those tokens 29.8% faster than Basalt, and Strict 10.7% faster. Including request time, rates were 706.6, 735.6 and 767.0 tok/s for Basalt, Strict and Fast. This retrospective check selects predictable code completions and cannot predict prose speed.

### Short-context writing sample

This exploratory breakdown was selected after the 100-question run. It includes two emails, a startup pitch, a classroom explanation and a blog post. For each task the figures pool all three attempts, including misses, and use generated tokens per second. No reply in this subset reached its token cap.

| Writing prompt | Basalt | Strict | Fast |
|---|---:|---:|---:|
| I07 · Email about a good life | 299.0 | 335.7 | 388.8 |
| I19 · Startup pitch for students | 295.9 | 335.2 | 381.3 |
| I22 · Personal email | 314.6 | 340.7 | 392.3 |
| I24 · Why seasons change | 350.8 | 392.0 | 480.3 |
| I26 · Sleep advice blog | 354.7 | 375.4 | 434.4 |
| **All 15 replies** | **320.4** | **351.7** | **408.9** |
| Constraints passed | 14/15 | 15/15 | 15/15 |

Fast produced 7,972 tokens in 19.50 decode seconds, Strict 10,237 in 29.11 seconds and Basalt 8,646 in 26.99 seconds. The speed differences reflect both runtime behavior and the replies each mode produced. Constraint checks cover measurable prompt requirements. They cannot evaluate the accuracy of every statement or the quality of the prose.

### One million input tokens, fresh on every request

A separate [writing comparison at one million tokens](1M/README.md) measured **147.2 tok/s for stock and 211.6 for Fast (+43.7%)** across a feature and a letter. Both engines processed a full 1,000,000 uncached tokens on every request. On average, stock took 325.4 seconds to start answering and Fast took 327.6. All four replies missed the word-count range. Fast also omitted the project name in one of the two replies. The short math checks in the same job gave both engines 9/9 numerically. There was one run per engine and no Full 8/8 comparison at this depth.

### Why test the context setting separately?

In a separate Buckwell run on the same GPU model with the 32 GB preset, Fast read the same 508,025-token input at two configured limits. Both requests had zero cached input tokens and yielded the same 337-token reply. At 524,288 configured tokens, Fast took 0.900 seconds to decode it. At 1,048,576, decode took 2.513 seconds. Time to first text moved from 163.0 to 165.1 seconds. NoSpec also slowed from 245.3 to 172.4 tok/s. The tests ran in fixed order, once per configuration. A repeat in reverse order with clock, cache and execution traces would help distinguish a window effect from run-to-run variation.

[Window measurements](window.csv) include every mode and both context limits. The GPU memory column is a device reading taken after the reply. These tests are separate from the upstream comparison.

## Linux startup and CUDA version

On the 96 GB RTX PRO 6000 Blackwell Server Edition, two builds with CUDA 13.0.88 loaded all five modes. Only Strict passed the initial two-turn check both times. The check asked for 29 + 13 and then asked for double that answer over a stream. An additional ordinary question about the capital of France exposed the same issue on the second build.

On the CUDA 13.4.92 retest, all five modes passed both chat checks. Use that toolkit for reproductions. The test does not isolate the root cause or establish compatibility with every CUDA 13 release.

| Buckwell mode | Five-task decode tok/s | Passed |
|---|---:|---:|
| NoSpec | 326.8 | 4/5 |
| Strict | 780.8 | 5/5 |
| Default Full 8/8 | 857.3 | 4/5 |
| Balanced | 859.1 | 4/5 |
| Fast | 925.9 | 5/5 |

This diagnostic ran the 32 GB profile on the 96 GB card. Strict used the equivalent Full 8/8 command with `dense_quant=0`. Each miss above was an SVG cut off at 2,600 output tokens. Default repeated at 848.2 tok/s with the same miss. [Task-level results](cuda134.csv) include that repeat. These short runs had no matched stock control. Use the 100-prompt table for comparisons with stock on this card.

## Audit the figures

Keep this page beside [paired.csv](paired.csv), [laptop.csv](laptop.csv), [window.csv](window.csv) and [recalculate.py](recalculate.py). From the repository root run `python benchmarks/recalculate.py` with Python 3.10 or newer. The script uses only the standard library and sends no requests. It checks sample alignment and reproduces the pooled rates and scores from the recorded counts. Laptop per-task rates use the precision of the archived server logs.

Model pack SHA-256 `09bc931b1a7b8e2544fcc2b9d8c567f72e778fd4b4cbad0d7c21f7a74e3d07c0`. Basalt upstream revision [7611a96c](https://github.com/jesdga95/basalt/tree/7611a96c5cda45d202ad3ce5ff9154935c47d96b). [Model revision](https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt/tree/fde27ca96fb02865c677d689a453ae23e826ddfb).
