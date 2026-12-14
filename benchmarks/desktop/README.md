# Desktop Blackwell · original v1.1.0 draft

[Back to Buckwell](../../README.md) · [Short requests](requests.csv) · [Matched retrieval](long-requests.csv) · [Failures](failed-requests.csv) · [Recalculate](recalculate.py)

**13 December 2026 · Linux · CUDA 13.4.92 · one request at a time**

The original Full 8/8 preset decoded faster than stock on all three hosts and cleared 45/45 uncapped static checks. Those are three repeats of five prompts on three hosts, not 45 independent problems. The original Balanced and Fast routing could drop more experts than intended. Do not use these timings to predict a corrected build.

## Hardware access

The three desktop cards were short-term cloud rentals running Linux. Limited cloud credits meant the follow-up replays ran on the RTX 5070 Ti, not the 5080. The 5080 runs with a larger memory reserve used the original engine. They tested that setting, not the revised code. The [Windows laptop benchmarks](../README.md#rtx-5070-ti-laptop--five-task-benchmark) used separate hardware.

## Five short prompts

Engine decode tokens per second, followed by uncapped checks passed. We pool tokens and decode seconds across three launches. Each launch runs Python, HTML/SVG, JSON, arithmetic and prose after warm-up. A capped reply contributes tokens and time but cannot pass. The static checks do not run generated code or assess general quality.

| Configuration | 5070 Ti | 5080 | 5090 |
|:--|--:|--:|--:|
| Stock Basalt | 236.3 · 15/15 | 478.3 · 15/15 | 810.4 · 15/15 |
| **Full 8/8** | **413.4 · 15/15** | **636.8 · 15/15** | **963.2 · 15/15** |
| Strict | 361.4 · 12/15 | 582.3 · 15/15 | 900.5 · 15/15 |
| Balanced | 606.5 · 15/15 | 728.0 · 12/15 | 966.0 · 15/15 |
| Fast | 710.4 · 12/15 | 3/3 aborted | 1,073.5 · 12/15 |
| NoSpec | 212.1 · 15/15 | 267.7 · 15/15 | 378.8 · 15/15 |

All 18 misses among the 360 completed short, control and reserve attempts were SVG outputs that reached 2,600 tokens. The three failed Fast launches are **additional** and have no throughput score. Output lengths differed. Total time saved compares the sum of request wall times, including prefill and loopback transport but excluding startup.

**Equal-width control.** The nominal `--spec 16` became 8 on stock and 16 on speculative Buckwell. NoSpec disabled drafting. With `--spec 8 --mtp-max-t 8` on both arms, Strict beat stock by 56.9%, 16.9% and 11.4%, respectively. This controls width, not kernels, memory placement or all other settings. It is not an equal-width Full 8/8 result.

## Long inputs

A synthetic key near the middle of deterministic filler was retrieved at 126,864, 257,811 and 519,690 actual input tokens. Each size had one matched prompt hash and zero reported cached tokens. **Full 8/8 passed 27/27**. This checks retrieval, not reasoning, document comprehension or writing quality.

At 519,690 tokens, median time to first text went from 53.624 to 60.709 seconds on the 5080 and from 26.771 to 33.894 seconds on the 5090. On the 5070 Ti it decreased, but the link was unusually slow. The last 5070 Ti runs overlapped a separate CPU compilation, not another GPU inference run. Treat these as host-specific observations.

## Failures and exclusions

- **5080 Fast:** At the original 384 MiB reserve, three launches aborted on the same 75-token Python prompt. Each failed to allocate prefill scratch after a successful load. With only the reserve raised to 768 MiB, all three diagnostic runs completed (864.3 tok/s, 12/15 uncapped checks). The first turn of the separate chat check hit its output cap in all three. The control does not prove the cause of all transient memory pressure.
- **5070 Ti NoSpec:** The third long run failed the 7,487-token calibration request at an int8 GEMM shared-memory opt-in. The server restarted and used different prompt lengths. Exclude that whole launch, including its three later successful retrievals. The matched file has 159 requests from 53 clean launches, including only two 5070 Ti NoSpec launches. A completion marker alone does not establish a clean run.
- **Routing:** In a controlled one-hit, seven-miss fixture on each GPU, both production router paths could retain just one of eight experts in Balanced and Fast. That demonstrates a reachable bug, not its frequency in ordinary chat. Fully resident experts can bypass the device-planned tail entirely.
- **Attention:** Normal dispatch passed the original fixture. Forcing the experimental four- and eight-warp kernels left channels 64 through 127 unwritten. Do not infer that normal generation used those kernels.
- **Host:** The desktop 5070 Ti reported Gen1 ×16 in 21/21 samples under load, versus Gen4 ×16 on the 5080 and Gen5 ×16 on the 5090. Different CPUs and power limits further confound comparisons across machines.

## Reproduce the calculations

Run `python3 benchmarks/desktop/recalculate.py` from the repository root. No GPU or model is needed. The files contain counts, timings and hashes, not conversations. The `short`, `control` and `reserve` groups are separate. Relative gains use unrounded pooled rates.

| Input | Value |
|:--|:--|
| [Original draft patch](../../STABILITY.md#engine-patch-versions) SHA-256 | `25b9443343e8ce13770ab9ca66e469211c5dfc69a6be8345b7bc7b4ebd5dfc0f` |
| Upstream Basalt | `7611a96c5cda45d202ad3ce5ff9154935c47d96b` |
| NVFP4 model revision | `fde27ca96fb02865c677d689a453ae23e826ddfb` |
| Model SHA-256 | `09bc931b1a7b8e2544fcc2b9d8c567f72e778fd4b4cbad0d7c21f7a74e3d07c0` |
| Common settings | NVFP4 KV, 524,288 configured tokens, 4,096 MiB host reserve, temperature zero |
| 16 GB hosts | Six workers, 384 MiB GPU reserve except the separate control |
| 32 GB host | Two workers, 512 MiB GPU reserve |

The two 16 GB profiles used adaptation; the 32 GB profile did not. Each launch used a fresh server and isolated cache directory. The loaded model, actual context and effective speculation width were checked before scoring.
