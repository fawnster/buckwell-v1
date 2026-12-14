# Buckwell on RTX PRO 6000 Blackwell

13 December 2026 · earlier Buckwell launcher · Linux on the 96 GB Server Edition

[Back to the Basalt comparisons](../README.md) · [Recorded turns](turns.csv) · [Matched 508K replies](../window.csv) · [Window analysis](selector.md)

These tests combine retrieval of synthetic receipt codes and short writing. The [separate prose comparison](../1M/README.md) uses two different prompts and includes a stock control. The figures below cover Buckwell alone.

## Context capacity and recall

All five presets handled both windows. With 1M configured, each mode generated the same reply to the 508,025-token document as it did at 512K, but decoded 25–64% more slowly.

A fresh million-token document took about 5½ minutes to start answering. Reusing that history for another 46K tokens took about 12 seconds. Reserve space for the reply.

In the first series the 512K chats returned 47/50 exact pairs. The 1M chats returned 74/75 before the rejected final request. Those totals cover different prompts and different numbers of codes. The separate fresh upload checks the same final limit with a smaller answer cap. None of the measured requests exposed a requested value in a previous answer.

### Same input with a different maximum context

All five modes ran the same two requests after restarting at each window size. Rates use output tokens per second. The final column compares the same 508,025-token request at the two limits.

| Mode | 4K at 512K | 4K at 1M | 508K at 512K | 508K at 1M | Change |
|---|---:|---:|---:|---:|---:|
| NoSpec | 278.5 | 192.9 | 245.3 | 172.4 | -29.7% |
| Strict | 370.7 | 369.6 | 337.2 | 252.5 | -25.1% |
| Full 8/8 | 398.6 | 398.2 | 364.1 | 167.2 | -54.1% |
| Balanced | 402.8 | 396.0 | 362.8 | 270.3 | -25.5% |
| Fast | 421.2 | 391.4 | 374.6 | 134.1 | -64.2% |

On short prompts, the median drop across presets was 1.7%, with a 31% drop for NoSpec. On the 508K document it was 30%. Each mode returned the same text at both limits. The test order was fixed, so these single runs cannot establish cause.

### 512K conversation

All five modes returned all nine codes through 521,753 tokens. At 524,185 tokens, Strict and Fast answered correctly. Full 8/8, Balanced and NoSpec copied KITE’s value for BIRCH.

| Mode | Long recall | At 508,025 (tok/s) | At 521,753 (tok/s) | Final code | First text at 508K (s) | First text at 522K (s) |
|---|---:|---:|---:|---:|---:|---:|
| NoSpec | 9/10 | 245.3 | 242.2 | Miss | 162.83 | 3.97 |
| Strict | 10/10 | 337.2 | 305.4 | Pass | 162.19 | 3.90 |
| Full 8/8 | 9/10 | 364.1 | 333.7 | Miss | 163.04 | 3.94 |
| Balanced | 9/10 | 362.8 | 332.1 | Miss | 162.97 | 3.96 |
| Fast | 10/10 | 374.6 | 364.9 | Pass | 162.97 | 3.98 |

The 508K turn had no cached input. Reusing over 508,000 tokens cut the next turn’s wait to about four seconds. All five servers later rejected oversized input and answered a fresh chat correctly.

### 1M conversation built from the 508K prompt

All five modes found every requested code through 1,000,046 tokens. At 1,046,062, Fast returned MAGPIE’s value for MAPLE. The other four got all three follow-up codes right.

| Mode | Long recall | At 1,000,046 (tok/s) | At 1,046,062 (tok/s) | First text at 1M (s) | First text at 1.046M (s) |
|---|---:|---:|---:|---:|---:|
| NoSpec | 15/15 | 128.1 | 125.0 | 167.59 | 11.63 |
| Strict | 15/15 | 192.8 | 187.2 | 167.00 | 11.59 |
| Full 8/8 | 15/15 | 164.4 | 158.0 | 168.45 | 11.77 |
| Balanced | 15/15 | 188.6 | 129.3 | 167.39 | 11.75 |
| Fast | 14/15 | 215.7 | 209.1 | 168.07 | 11.64 |

The million-token turn reused over 508,000 tokens. It needed to read about 492,000 new tokens. A fresh million-token upload took longer, as shown on the next page.

### Matched writing task near the limit

Both runs asked for three previously unrequested codes and a moving checklist. The archive and preceding turns differed. The rates describe those outputs.

| Mode | 521,753 tokens (tok/s) | 1,046,062 tokens (tok/s) | Change |
|---|---:|---:|---:|
| NoSpec | 242.2 | 125.0 | -48.4% |
| Strict | 305.4 | 187.2 | -38.7% |
| Full 8/8 | 333.7 | 158.0 | -52.7% |
| Balanced | 332.1 | 129.3 | -61.1% |
| Fast | 364.9 | 209.1 | -42.7% |

### Starting from a fresh million-token document

All five modes got 10/10 starting from a fresh million-token document. Fast got MAPLE right this time. The two follow-ups reached 1,046,062 and 1,048,494 input tokens.

| Mode | Long recall | Input tokens | First text (s) | Fresh input tok/s | Output tok/s | Near full tok/s | Final recall |
|---|---:|---:|---:|---:|---:|---:|---:|
| NoSpec | 10/10 | 1,000,000 | 330.98 | 3,023 | 75.4 | 78.3 | 1/1 |
| Strict | 10/10 | 1,000,000 | 329.71 | 3,039 | 183.3 | 180.1 | 1/1 |
| Full 8/8 | 10/10 | 1,000,000 | 330.30 | 3,032 | 172.6 | 166.0 | 1/1 |
| Balanced | 10/10 | 1,000,000 | 331.71 | 3,020 | 141.0 | 137.7 | 1/1 |
| Fast | 10/10 | 1,000,000 | 331.16 | 3,025 | 181.5 | 204.8 | 1/1 |

At 1,048,494 tokens, 82 slots remained. The server reserves eight. Every mode rejected 80 output tokens, then accepted 64 and retrieved the right code.

Fresh uploads took 329.7–331.7 seconds to first visible text. Extending an existing million-token chat by about 46,000 tokens took 11.6–12.0 seconds. On that near-full writing task Fast led in both jobs. NoSpec varied from 125.0 tokens/s in the extended conversation to 78.3 after the fresh upload. Timing differences between the two jobs combine changes in prompt history, reply text and device conditions.

The server rejected oversized requests with HTTP 400 and reported the output allowance. After the limit test each server correctly answered 37 + 36 in a fresh chat without a restart.

The sizing pass underestimated chat usage by 25 tokens at 508K and 46 around 1M in this archive. The chat path encodes message parts separately and treats literal control tags as text. These offsets vary with the input.

### Observed GPU memory

Across presets, post-reply memory use on the near-full writing turn ranged from 23,359 to 24,233 MiB at 512K and from 26,575 to 27,449 MiB at 1M in the first series. These are NVIDIA device snapshots. They do not measure host RAM or peak usage during prefill.

### Wrong answers and request limits

- Main run, Full 8/8, 512K at 524,185 tokens missed BIRCH. Other code(s) in the reply came from KITE.
- Main run, Balanced, 512K at 524,185 tokens missed BIRCH. Other code(s) in the reply came from KITE.
- Main run, NoSpec, 512K at 524,185 tokens missed BIRCH. Other code(s) in the reply came from KITE.
- Main run, Fast, 1M at 1,046,062 tokens missed MAPLE. Other code(s) in the reply came from MAGPIE.

The chat API reserves eight tokens. The last 512K prompt left 103 positions before generation. At 1,048,494 tokens the server left 82 positions, allowing 74 output tokens. Requesting 80 failed. The second series confirmed that 64 worked on the same final prompt within each fresh-upload conversation. The initial job used the same material with an additional earlier turn. Its final request was a size rejection, and it has no scored answer.

### How the long-context checks work

All five presets use Buckwell's Linux launcher and the 32 GB profile, the largest built-in profile, on a 96 GB RTX PRO 6000 Blackwell Server Edition. The main comparison used the same executable and weights for both windows within each preset. Only the requested maximum context differs. The 1M setting uses the launcher's existing command-line override. Each preset used the same model file and the default performance settings for that preset.

- A fresh server handles each preset and window size. Health, loaded limit and arithmetic warm-up come first. Greedy, non-thinking chat uses one stream at a time. Startup, warm-up and prompt construction time are excluded from request speed.
- A new 4,096-token request asks for six receipt codes and a guide to reviewing weekly expenses. A separate chat targets 508,000 tokens under both settings with the same task and six different receipts. This makes it possible to check whether a higher configured limit alone changes performance.
- The larger window continues the 508,000-token chat to a target of 1,000,000 input tokens with six unseen codes and a grocery budgeting guide. This is incremental prefill with real conversation history. Its time to first text cannot be read as the delay for uploading a million tokens from scratch.
- Both chats then target 2,560 tokens below the configured limit, asking for three new codes and a moving checklist. The final prompt aims to leave 128 tokens for a single code. This very short answer gives a noisy rate, so compare sustained output on the preceding turn.
- When the last check succeeds, a separate over-limit request adds 160 padding tokens to the last prompt. A fresh arithmetic check asks for 37 + 36 on that same server. The server should reject an oversized prompt clearly and remain available.
- The archive consists of public documentation and source from upstream Basalt at the pinned revision. Each code is a distinct 12-character hexadecimal value. For every turn, the runner verifies that each target occurs once in the user text, and records any previous appearance in assistant output. The same archive and codes are used across presets. A hit requires the right label, equals sign and exact value, with whitespace allowed around the separator.
- Prompt size includes rendered chat history. The sizing pass uses the tokenized template. The tables use the chat server’s usage counts, which can be slightly higher. The chat path treats literal control tags in documents as data and encodes message segments separately. The guide responses have a 640-token output cap. The last single-code reply initially requests 80 tokens. The separate fresh-upload series retries the exact input with 64 if the server declines 80.
- Time to first text measures local wall time from the chat API call to the first visible answer text, including serialization, tokenization and prefill. Generated tokens per second use completion tokens divided by engine decode time. Fresh input tokens per second use uncached tokens divided by engine prefill time. GPU memory readings are snapshots. The actual peaks may be higher.

In the first series each mode had one long chat and one short comparison request per window. The first series ran all 512K trials before all 1M trials, with the same order of presets. The amount of warm-up and device conditions can affect timings. A second RTX PRO 6000 job used the same software versions, model and preset settings. It began a new conversation directly at one million tokens, without the earlier 508K turn. The first prompt in that extra run targeted 999,954 tokens in the sizing pass to compensate for the observed 46-token difference. It then repeated the final two retrieval steps. The two jobs can differ in device timing, and the two histories differ. Their results are shown separately. It checks whether the server can actually use the requested window, how much history it reuses, and whether labeled facts remain accessible. It does not measure full-document comprehension or repeat the 100-question accuracy study at each length.

### Reproduction details

- [Original Buckwell draft, not the current build](../../STABILITY.md#engine-patch-versions). Patch SHA-256 `25b9443343e8ce13770ab9ca66e469211c5dfc69a6be8345b7bc7b4ebd5dfc0f`, upstream [Basalt 7611a96c](https://github.com/jesdga95/basalt/tree/7611a96c5cda45d202ad3ce5ff9154935c47d96b)
- [Qwen4-35B-A3B NVFP4](https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt/tree/fde27ca96fb02865c677d689a453ae23e826ddfb) SHA-256 `09bc931b1a7b8e2544fcc2b9d8c567f72e778fd4b4cbad0d7c21f7a74e3d07c0`
- Linux x86-64, Ubuntu 24.04, NVIDIA driver 620.73.04, CUDA 13.4.92, GCC 13.3, Python 3.12.3. The presets and compiler version matter for reproducibility.

### Reading the data

[turns.csv](turns.csv) contains the 60 completed retrieval and writing turns. Each row gives the series, preset, configured capacity (`ctx`), turn, prompt length, cached and fresh tokens, generated length, output cap, finish reason, correct and requested code counts, seconds to first text and completion, prefill and decode milliseconds, post-reply GPU memory in MiB and the SHA-256 of the reply. The file excludes warm-ups, invalid requests and recovery probes. Compute output tok/s as `1000 × output / decode_ms`.

Run `python benchmarks/recalculate.py` from the repository root to check the matching pairs and the fresh-million results. The tables round the recorded rates to one decimal place. Recomputing from milliseconds can change the last digit by 0.1 tok/s. Each run used one card. The 32 GB preset on this server cannot predict desktop 5090 performance.
