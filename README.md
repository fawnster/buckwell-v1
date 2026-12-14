# Buckwell

**Qwen4-35B-A3B NVFP4 on NVIDIA Blackwell** · Windows and Linux · CUDA `sm_120`

[Five tiers](#five-tiers) · [Launch commands](#launch-commands) · [Test coverage](#test-coverage) · [Laptop results](#laptop-results) · [By task](#laptop-speed-by-task) · [Desktop results](#desktop-results) · [RTX PRO 6000](#rtx-pro-6000-results) · [Long context](benchmarks/context/README.md) · [Setup](START-HERE.md)

Buckwell patches [Basalt](https://github.com/jesdga95/basalt) to run the model locally. **Start with Tier 2.** It keeps all eight experts the model selects for each token. Move to Tier 1 to compare outputs, or Tier 0 to find out what drafting costs on your machine.

## Five tiers

| Preset | What changes | When to use it |
|:--|:--|:--|
| **Tier 0 · NoSpec** | All 8 experts, drafting off (`--spec 0`) | Measure generation without a draft model. Expect lower throughput. |
| **Tier 1 · Strict** | All 8, strict verification, no dense weight repacking | Closest match to stock in the token audit. Slower than Tier 2. |
| **Tier 2 · Full 8/8** | **Default.** All 8, strict verification, dense weights repacked at load | Everyday chat, code and tools. The file on disk stays intact, but outputs can change. |
| **Tier 3 · Balanced** | May skip experts outside VRAM. No routing bias, strict verification | Test higher throughput on repeatable tasks where you can check the answer. |
| **[Tier 4 · Fast](#why-fast-behaves-differently-across-gpus)** | Favors experts in VRAM and relaxes draft verification | Lossy experiment for structured output. Avoid for prose and unattended agents. |

> [!WARNING]
> **Tiers 3 and 4 are experimental.** In the original draft, both could keep just one of eight experts in a controlled test. Fast also crashed on all three RTX 5080 short runs. [Failure logs and controls](benchmarks/desktop/README.md#failures-and-exclusions)

**v1.1.0 · Experimental source release.** This build includes [routing, memory and benchmark fixes](STABILITY.md). The latest CUDA changes still need GPU validation, including a Fast retest on the RTX 5080. The benchmarks below measure [earlier builds](STABILITY.md#engine-patch-versions). [Run the regression checks](tests/README.md).

## Launch commands

After [building and downloading the model](START-HERE.md), run **one** command from the repository root. Omit the tier switch for Tier 2.

| Tier | Windows · PowerShell | Linux · Bash 5+ |
|:--|:--|:--|
| 0 · NoSpec | `.\buckwell.cmd start -NoSpec` | `bash scripts/start-qwen4.sh --nospec` |
| 1 · Strict | `.\buckwell.cmd start -Strict` | `bash scripts/start-qwen4.sh --strict` |
| **2 · Full 8/8** | `.\buckwell.cmd start` | `bash scripts/start-qwen4.sh` |
| 3 · Balanced | `.\buckwell.cmd start -Balanced` | `bash scripts/start-qwen4.sh --balanced` |
| 4 · Fast | `.\buckwell.cmd start -Fast` | `bash scripts/start-qwen4.sh --fast` |

**Aliases:** `-Turbo` / `--turbo` selects Balanced. `-MaxSpeed` / `--maxspeed` selects Fast. For scripts, use `-Tier full8` or `--tier full8` with any of `nospec`, `strict`, `full8`, `balanced`, `fast`. Use the name, not the number. Append `-DryRun` or `--dry-run` to inspect the settings without loading weights.

## Test coverage

**Windows 11:** Earlier builds were tested and rerun natively on a 12 GB RTX 5070 Ti Laptop GPU. The latest launcher changes passed PowerShell tests on macOS, not a new Windows hardware run.

**Linux:** The desktop RTX 5070 Ti, 5080 and 5090 were rented cloud GPUs. With limited cloud credits, I prioritized follow-up runs on the 5070 Ti. I don’t own a 5080, so I couldn’t retest the revised Fast preset on that card before the rental ended. [What passed and what failed on the 5080](benchmarks/desktop/README.md#failures-and-exclusions)

## Laptop results

**RTX 5070 Ti Laptop · 12 GB · Windows 11 · archived builds**

| Tier | Decode tok/s | Stock tok/s | Original checks | Stock top-1 match |
|:--|--:|--:|--:|--:|
| [0 · NoSpec](logs/2026-12-12/c105_verify/nospec_c105.server.log) | 161.6 code / 160.1 prose | [108.8 / 111.1](logs/2026-12-12/final_verify/nospec_stock_final.server.log) | Not scored | Not measured |
| [1 · Strict](logs/2026-12-12/ablation_3x/a_dense_quant0_r1.json) | 293.8 | 237.7 | 15/15 | [95.53%](logs/2026-12-12/teacher_audit/teacher_agreement_summary.json) |
| **[2 · Full 8/8](logs/2026-12-12/c105_verify/c105_3x_summary.json)** | **383.2** | **237.7** | **15/15** | [93.35%](logs/2026-12-12/c105_verify/teacher_agreement_summary_c105.json) |
| [3 · Balanced](logs/2026-12-12/tiers_v2/clean_k5_mixed.server.log) | 497.6 | 237.7 | [5/5](logs/2026-12-12/tiers_v2/clean_fast_sweep.json) | [89.33%](logs/2026-12-12/tiers_v2/tf_clean_k5.json) |
| [4 · Fast](logs/2026-12-11/02_fast_mode.json) | 545.9 | [250.3](logs/2026-12-11/03_stock_basalt.json) | 4/5 | [87.15%](logs/2026-12-12/tiers_v2/tf_tiers_summary.json) |

**What you gain and give up:** Full 8/8 decoded **61.2% faster** than stock in the three-launch laptop comparison. Strict matched more stock tokens. Fast hit the Python output cap, and its stock-token match fell to **74.37% on prose**.

- **Speed:** Tier 0 used two individual prompts. Its stock outputs both hit 600 tokens. Tiers 1 and 2 average three five-task runs; Tiers 3 and 4 each show one run. Fast has a separate stock baseline. Worker counts, reserves, clocks and output lengths varied. [Laptop protocol](benchmarks/README.md#rtx-5070-ti-laptop--five-task-benchmark)
- **Fidelity:** At 22,228 fixed positions, how often did the most likely next token match stock? That measures agreement, not answer accuracy. Archived task checks differ from the current non-executing checks.

### Laptop speed by task

Balanced sustained **497.6 tok/s** across five tasks. Here’s how the individual tasks compared, in decode tok/s.

| Configuration | Python | SVG | JSON | Math | Prose |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Stock Basalt | 292.1 | 234.4 | 294.9 | 228.6 | 142.8 |
| 1 · Strict | 374.1 | 273.8 | 375.7 | 287.9 | 176.2 |
| 2 · Full 8/8 | 436.6 | 396.4 | 485.3 | 321.3 | 210.3 |
| 3 · Balanced | 601.3 | 483.6 | 603.0 | 508.4 | 252.2 |
| Stock for Fast | 324.2† | 248.3 | 314.4 | 266.8 | 133.8 |
| 4 · Fast | 650.2† | 526.2 | 683.1 | 538.0 | 272.3 |

<sub>† Both Python answers in the Fast comparison failed the check. Only Fast hit the 1,600-token cap.</sub>

<details>
<summary>How the five tasks were measured</summary>

| Configuration | Runs per task |
|:---|---:|
| Stock Basalt, Strict and Full 8/8 | 3 each, averaged |
| Balanced, Fast and [Fast’s stock baseline](logs/2026-12-11/03_stock_basalt.json) | 1 each |

NoSpec ran only Python and prose. Each run’s overall rate is total output tokens divided by total decode time. [Source data and method](benchmarks/README.md#laptop-task-sources)

</details>

### Black hole demo · SVG + JavaScript

The fastest logged run on this longer demo was **707.5 tok/s**. The earlier 732.1 tok/s claim is unverified: the original log was not saved. A rerun with the original settings reached 691.7 tok/s.

| Laptop run | Output tokens | Decode tok/s |
|:---|---:|---:|
| [Balanced](logs/2026-12-12/tiers_v2/clean_k5_garg.server.log) | 12,831 | 666.6 |
| [Original settings, rerun](logs/2026-12-11/05_gargantua_732.server.log) | 12,858 | 691.7 |
| [Experimental K4](logs/2026-12-12/tiers_v2/clean_k4_garg.server.log) | 12,831 | **707.5** |

K4 was faster here, but it passed [3 of 5 checks](logs/2026-12-12/tiers_v2/clean_fast_sweep.json) on the separate mixed benchmark. Balanced passed all five.

## Desktop results

**Original v1.1.0 draft · Linux · CUDA 13.4.92**

Sustained decode tok/s across three launches of five short prompts. Each cell includes uncapped static checks passed out of 15. These measurements predate the stability changes.

| Configuration | RTX 5070 Ti · 16 GB | RTX 5080 · 16 GB | RTX 5090 · 32 GB |
|:--|--:|--:|--:|
| Stock Basalt | 236.3 · 15/15 | 478.3 · 15/15 | 810.4 · 15/15 |
| 0 · NoSpec | 212.1 · 15/15 | 267.7 · 15/15 | 378.8 · 15/15 |
| 1 · Strict | 361.4 · 12/15 | 582.3 · 15/15 | 900.5 · 15/15 |
| **2 · Full 8/8** | **413.4 · 15/15** | **636.8 · 15/15** | **963.2 · 15/15** |
| 3 · Balanced | 606.5 · 15/15 | 728.0 · 12/15 | 966.0 · 15/15 |
| 4 · Fast | 710.4 · 12/15 | 3/3 aborted | 1,073.5 · 12/15 |

**Tier 2 vs stock:** total request time fell by **34.6%**, **26.1%** and **13.3%**, respectively. The 5070 Ti ran at PCIe Gen1 ×16 under load, so its unusually large gain may not transfer. Stock used a speculation width of 8 versus 16 for Full 8/8. Compare within a GPU, not across hosts.

**What changed with long prompts?** Full 8/8 retrieved the synthetic key on 27/27 attempts. At 519,690 input tokens, it took **13.2% longer** than stock to start answering on the 5080 and **26.6% longer** on the 5090. Faster decoding does not always mean a faster first answer.

<details>
<summary><strong>Desktop speed by task: RTX 5070 Ti, 5080 and 5090</strong></summary>

Each cell pools output tokens and decode time for one task across three launches. A † marks a task where all three replies hit the output cap. The original RTX 5080 Fast runs aborted before generation, so only the separate 768 MiB control has a rate. [Per-request data](benchmarks/desktop/requests.csv)

**RTX 5070 Ti · decode tok/s**

| Configuration | Python | SVG | JSON | Math | Prose |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Stock Basalt | 237.6 | 232.8 | 327.0 | 169.4 | 157.6 |
| 0 · NoSpec | 207.0 | 214.2 | 225.0 | 182.1 | 202.8 |
| 1 · Strict | 353.8 | 403.4† | 497.4 | 217.1 | 200.8 |
| 2 · Full 8/8 | 432.4 | 431.4 | 567.1 | 249.4 | 242.4 |
| 3 · Balanced | 715.9 | 617.0 | 740.2 | 551.1 | 309.4 |
| 4 · Fast | 790.0 | 679.4† | 878.6 | 726.6 | 373.1 |

**RTX 5080 · decode tok/s**

| Configuration | Python | SVG | JSON | Math | Prose |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Stock Basalt | 566.4 | 454.5 | 650.0 | 463.9 | 250.8 |
| 0 · NoSpec | 264.0 | 268.1 | 274.5 | 260.8 | 259.6 |
| 1 · Strict | 717.7 | 621.7 | 721.8 | 467.0 | 288.6 |
| 2 · Full 8/8 | 810.4 | 641.6 | 778.9 | 560.8 | 327.2 |
| 3 · Balanced | 837.0 | 728.7† | 950.6 | 733.7 | 368.3 |
| Fast · 768 MiB control | 899.6 | 945.5† | 984.2 | 822.7 | 424.9 |

**RTX 5090 · decode tok/s**

| Configuration | Python | SVG | JSON | Math | Prose |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Stock Basalt | 1,056.1 | 802.2 | 999.6 | 845.3 | 450.2 |
| 0 · NoSpec | 378.7 | 378.1 | 379.9 | 378.5 | 378.6 |
| 1 · Strict | 1,202.8 | 892.2 | 1,064.4 | 978.1 | 474.8 |
| 2 · Full 8/8 | 1,254.8 | 953.9 | 1,159.0 | 1,179.2 | 499.9 |
| 3 · Balanced | 1,255.7 | 957.2 | 1,159.8 | 1,183.5 | 503.0 |
| 4 · Fast | 1,347.9 | 1,080.8† | 1,262.0 | 1,181.0 | 588.2 |

</details>

### Why Fast behaves differently across GPUs

Fast favors experts already in GPU memory. When **all experts are in VRAM**, [Basalt disables expert tail skipping](https://github.com/jesdga95/basalt/blob/7611a96c5cda45d202ad3ce5ff9154935c47d96b/src/models/qwen4exp/decode/verify/expert_resources.cpp#L87-L99). Fast still relaxes draft verification, so it can accept tokens that Full 8/8 would reject. **Start with Tier 2 · Full 8/8** for everyday use.

In the [desktop Fast runs](benchmarks/desktop/requests.csv), the 5070 Ti had room for 7,663 of 10,240 experts in VRAM. The 5090 held all 10,240. Both cards passed 12/15 checks. On each card, the SVG reply hit the 2,600-token limit in all three rounds. These results alone cannot tell us how much expert placement affected answer quality.

On the 5080, Fast failed **before generation** on all three launches because it could not allocate temporary memory for the first prompt. In a [separate test with the reserve raised from 384 to 768 MiB](benchmarks/desktop/README.md#failures-and-exclusions), all three launches completed on the original engine. Fast passed 12/15 checks at a pooled 864.3 tok/s.

## RTX PRO 6000 results

**NoSpec · RTX PRO 6000 Blackwell · 96 GB · decode tok/s**

| Configuration | Python | English prose |
|:--|--:|--:|
| **Buckwell NoSpec** | **325.1** | **326.3** |
| Stock Basalt 0.7.2 (external) | 280.2 | 233.6 |

*Separate tests: Buckwell ran once per task on a rented Server Edition. Basalt used three-run medians on the 300 W Max-Q. Prompts and timing methods differed.*

**Buckwell test setup · Server Edition · Linux · CUDA 13.4.92**

> We used Buckwell’s **32 GB preset** on the **96 GB RTX PRO 6000**. The preset doesn’t cap VRAM usage at 32 GB. We haven’t tuned Buckwell specifically for this card, so we don’t yet know its performance ceiling.

These runs used an earlier Buckwell launcher and the original draft engine patch. The desktop results above use three launches per GPU and different scoring rules. Compare rates and scores only within each test below.

### Five short tasks

The [five-task diagnostic](benchmarks/cuda134.csv) shows the first run per tier. All experts fit in VRAM during the Fast run, so tail skipping was off. The external figures above are not a stock run of this five-task suite.

**Decode tok/s by task**

| Tier | Python | SVG | JSON | Math | Prose | Overall | Checks |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 · NoSpec | 325.1 | 326.3† | 328.6 | 327.1 | 326.3 | **326.8** | 4/5 |
| 1 · Strict | 1,061.2 | 794.9 | 944.9 | 862.9 | 396.4 | **780.8** | 5/5 |
| 2 · Full 8/8 | 1,092.4 | 855.2† | 1,046.0 | 957.8 | 433.8 | **857.3** | 4/5 |
| 3 · Balanced | 1,100.7 | 857.3† | 1,044.7 | 960.4 | 434.5 | **859.1** | 4/5 |
| 4 · Fast | 1,161.1 | 955.2 | 1,069.3 | 1,093.8 | 482.9 | **925.9** | 5/5 |

† Every miss was an SVG reply that reached 2,600 tokens. Full 8/8 repeated at 848.2 tok/s with the same miss.

### 100 prompts against stock Basalt

This [separate comparison](benchmarks/README.md#rtx-pro-6000-blackwell-server-edition--100-prompts) ran the same 100 prompts three times per configuration across arithmetic, logic, Python and instruction following. Rates pool generated tokens and decode time across all 300 attempts per configuration. A pass requires both a successful check and a normal stop. Replies cut off at the token limit count as failures.

| Configuration | Decode tok/s | vs. stock | Uncapped passes |
|:--|--:|--:|--:|
| Stock Basalt | 485.3 | — | 267/300 |
| Strict | 543.4 | +12.0% | 264/300 |
| Fast | 628.4 | +29.5% | 263/300 |

<details>
<summary><strong>100-prompt speed by workload</strong></summary>

Decode tok/s across all three attempts per prompt. These are different tasks from the five-prompt diagnostic above. [Recorded timings](benchmarks/paired.csv)

| Decode tok/s by workload | Basalt | Strict | Fast |
|---|---:|---:|---:|
| GSM8K arithmetic | 682.5 | 740.5 | 891.8 |
| BIG-Bench Hard logic | 652.8 | 727.0 | 848.2 |
| HumanEval Python | 1,019.0 | 1,135.1 | 1,271.3 |
| IFEval instruction checks | 365.8 | 418.8 | 477.6 |

</details>

[Server test methods and limitations](benchmarks/README.md) · [Desktop protocol and failure logs](benchmarks/desktop/README.md)

## First-time setup

Check the [requirements and model download](START-HERE.md) first. Allow **34.4 GB** for the model alone. This repository contains source changes and launchers, not a prebuilt engine or weights.

| Step | Windows · PowerShell | Linux · Bash 5+ |
|:--|:--|:--|
| Check tools | `.\buckwell.cmd doctor` | `bash scripts/build-buckwell.sh --doctor` |
| Build | `.\buckwell.cmd build` | `bash scripts/build-buckwell.sh` |
| Preview | `.\buckwell.cmd start -DryRun` | `bash scripts/start-qwen4.sh --dry-run` |
| Start | `.\buckwell.cmd start` | `bash scripts/start-qwen4.sh` |

Wait for **weights loaded** before opening [localhost:8080](http://127.0.0.1:8080/). The OpenAI-compatible API is at `http://127.0.0.1:8080/v1`. Leave the server on loopback.

## Check your own machine

With the model loaded, run `.\buckwell.cmd bench` or `python3 scripts/bench-live.py` in another terminal. Add `--out results.json` to save the report. **Sustained** divides output tokens by total decode seconds; **Task Mean** gives each prompt equal weight. The `static-v1` checks examine structure without running generated Python. They do not prove that a program works or that an answer is correct.

## Credits

Built on [Basalt](https://github.com/jesdga95/basalt) by Jesús Gulfo. Uses the [Qwen4-35B-A3B NVFP4 pack](https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt/tree/fde27ca96fb02865c677d689a453ae23e826ddfb). The patch and launchers are distributed under the [MIT license](LICENSE). Model weights are separate.
