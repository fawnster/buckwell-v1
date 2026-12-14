# Buckwell

**Local Qwen4-35B-A3B inference on NVIDIA Blackwell** · Windows & Linux · CUDA `sm_120`

[Setup](START-HERE.md) · [Desktop measurements](benchmarks/desktop/README.md) · [Laptop and RTX PRO results](benchmarks/README.md) · [Long context](benchmarks/context/README.md) · [License](LICENSE)

Buckwell patches [Basalt](https://github.com/jesdga95/basalt) and provides launchers for the NVFP4 model. The original model file stays on disk. The engine can change precision, memory placement, routing and speculative decoding, so its answers can differ from stock.

> [!IMPORTANT]
> **Desktop stability candidate.** Start with Full 8/8. It keeps all eight selected experts. Balanced and Fast are experimental. The [desktop tests](benchmarks/desktop/README.md#failures-and-exclusions) found routing and memory failures in the original v1.1.0 draft. The measurements below describe that build, not a speed promise for a revision.

[What changed and what is still unverified](STABILITY.md) · [Run the regression tests](tests/README.md)

## Run locally

Check the [requirements and model download](START-HERE.md) first. Allow **34.4 GB** for the model alone. This repository contains source changes and launchers, not a prebuilt engine or weights.

| Step | Windows · PowerShell | Linux · Bash 5+ |
|:--|:--|:--|
| Check tools | `.\buckwell.cmd doctor` | `bash scripts/build-buckwell.sh --doctor` |
| Build | `.\buckwell.cmd build` | `bash scripts/build-buckwell.sh` |
| Preview | `.\buckwell.cmd start -DryRun` | `bash scripts/start-qwen4.sh --dry-run` |
| Start | `.\buckwell.cmd start` | `bash scripts/start-qwen4.sh` |

Wait for **weights loaded** before opening [localhost:8080](http://127.0.0.1:8080/). The OpenAI-compatible API is at `http://127.0.0.1:8080/v1`. Leave the server on loopback.

## Pick a mode

Use `-Tier` on Windows or `--tier` on Linux, followed by the name below.

| Mode | What changes | When to use it |
|:--|:--|:--|
| **`full8`** | All eight experts, no VRAM routing bias, strict draft verification | Default for everyday use |
| `strict` | Also disables dense repacking | Compare against Full 8/8, not an exact stock reference |
| `nospec` | Disables drafting | Diagnose speculation overhead |
| `balanced` | Can omit nonresident experts | Experiment with routing at the cost of fidelity |
| `fast` | Adds VRAM bias and relaxed verification | Controlled experiments only |

“Strict” describes draft verification. It does not mean identical answers. In an [earlier teacher-forced test](logs/2026-12-12/c105_verify/teacher_agreement_summary_c105.json), Full 8/8 agreed with stock on the most likely next token at **93.35%** of 22,228 positions. That is not a task accuracy score.

## Desktop results · original draft

**Sustained decode tokens/s** on Linux with CUDA 13.4.92. Each cell pools three launches of the same five short prompts. Compare within rows: the three hosts had different CPUs, power limits and PCIe links.

| GPU | Stock Basalt | Full 8/8 | Decode change | Total request time saved |
|:--|--:|--:|--:|--:|
| RTX 5070 Ti · 16 GB¹ | 236.3 | 413.4 | +74.9% | 34.6% |
| RTX 5080 · 16 GB | 478.3 | 636.8 | +33.2% | 26.1% |
| RTX 5090 · 32 GB | 810.4 | 963.2 | +18.8% | 13.3% |

¹ The 5070 Ti negotiated **PCIe Gen1 ×16** under load. The unusually large gain may not transfer to a healthy link. Stock used an effective speculation width of 8; Full 8/8 used 16. These are complete configuration comparisons.

**What changed with long prompts?** Full 8/8 retrieved the synthetic key on 27/27 attempts. At 519,690 input tokens, it took **13.2% longer** than stock to start answering on the 5080 and **26.6% longer** on the 5090. Faster decoding does not always mean a faster first answer.

[See the full protocol, failed launches and per-request data](benchmarks/desktop/README.md) · [Compare the separate 12 GB laptop and 96 GB server tests](benchmarks/README.md)

## Check your own machine

With the model loaded, run `.\buckwell.cmd bench` or `python3 scripts/bench-live.py` in another terminal. Add `--out results.json` to save the report. **Sustained** divides output tokens by total decode seconds; **Task Mean** gives each prompt equal weight. The `static-v1` checks examine structure without running generated Python. They do not prove that a program works or that an answer is correct.

## Credits

Built on [Basalt](https://github.com/jesdga95/basalt) by Jesús Gulfo. Uses the [Qwen4-35B-A3B NVFP4 pack](https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt/tree/main). The patch and launchers are distributed under the [MIT license](LICENSE). Model weights are separate.
