# Buckwell and the long-context slowdown

13 December 2026 · RTX PRO 6000 Blackwell Server Edition · Qwen4-35B-A3B NVFP4 · earlier Buckwell launcher · Basalt 7611a96c

[Measured turns](README.md) · [Same input at both window sizes](../window.csv) · [Prose comparison](../1M/README.md)

## Interpretation

**Test the attention selector first.** The 1,048,576-token setting makes a specific cooperative selection kernel too large for this card, even with only 508,025 live tokens. The alternative kernel does more repeated work per block. This is a concrete implementation difference. A GPU trace is still needed to measure its share of the slowdown.

For work that fits within 524,288 tokens including the generated reply, use that setting in the meantime. Retain the 1,048,576-token setting when the actual input requires it. A short-window result cannot count toward the 1M goal.

## Three separate observations

| Measurement | Finding | Interpretation |
|---|---|---|
| Same 508,025-token input, different window | Fast generated the identical 337-token answer in 899.5 versus 2,513.3 ms. NoSpec went from 245.3 to 172.4 tok/s. | The problem extends beyond speculative decoding. Results were one run per mode, 512K first. |
| 1,000,000 fresh tokens, writing only | Fast generated 1,265 tokens in 5.9791 seconds across two prompts, or 211.57 tok/s. Stock generated 1,117 in 7.5892, or 147.18 tok/s. | Distinct output lengths and two prompts limit generalization. Fast included five of six required facts, stock six. All four missed the length range. |
| Waiting for first text | Fast averaged 327.6 seconds. Both engines processed the full input again for the second question. | The question changed inside one long user turn, before the reusable end-of-turn checkpoint. Preserve the document as an earlier conversation turn and check the API's cached-token count. This is a separate test from generation speed. |

The 508K runs used 14–16 MiB more device memory after the response at the larger setting. These snapshots do not measure peak allocation. A shortage of total VRAM is unlikely to explain the kernel limit. The constraint applies to the local working memory available to one group of GPU threads.

## How the window affects execution

The [verifier](https://github.com/jesdga95/basalt/blob/7611a96c5cda45d202ad3ce5ff9154935c47d96b/src/models/qwen4exp/decode/verify/lifecycle.cpp#L174-L180) computes the maximum score row size from the session's configured capacity. The indexer groups four context cells per score. During decode, the [top-k selector](https://github.com/jesdga95/basalt/blob/7611a96c5cda45d202ad3ce5ff9154935c47d96b/src/models/qwen4exp/kernels/qsa_select.cu#L1316-L1418) attempts a cooperative cluster of eight GPU thread blocks per query for up to 16 queries. Each block reserves a 32-bit key for its share of the maximum row. The amount actually read is based on live tokens.

```text
max_blocks    = floor(configured_tokens / 4) + 2
keys_per_CTA  = ceil(max_blocks / 8)
shared_bytes  = 4,704 + 4 × keys_per_CTA
```

The fixed 4,704 bytes come from compiling the kernel with NVCC 13.4.92 for sm_120. [NVIDIA's Blackwell tuning guide](https://docs.nvidia.com/cuda/blackwell-tuning-guide/index.html) gives a maximum of 99 KiB per thread block for compute capability 12.0. The whole card's 96 GB memory does not change this limit.

| Configured tokens | Requested bytes per thread block | Fits 101,376 B by size alone |
|---:|---:|---|
| 524,288 | 70,244 | Yes |
| 753,664 | 98,916 | Yes |
| 786,432 | 103,012 | No |
| 1,000,000 | 129,708 | No |
| 1,048,576 | 135,780 | No |

Fitting by size is necessary but does not guarantee the cooperative path runs. The engine checks compiled code support and cluster occupancy too. If the cooperative call is unavailable at these capacities, decode calls with no active count use the [wide selector](https://github.com/jesdga95/basalt/blob/7611a96c5cda45d202ad3ce5ff9154935c47d96b/src/models/qwen4exp/kernels/qsa_select.cu#L573-L625). One block processes each query, loading scores again for successive radix passes. The active row itself is larger at a true 1M input, so fixing capacity-dependent dispatch alone may leave a substantial cost.

The compiler check built the stock and patched translation units separately. For each of the cluster and wide kernels, the compiled instruction section had the same SHA-256 in both builds. This conclusion concerns only those two kernels and the recorded build settings. See [compiler results](build.txt).


## What would resolve the uncertainty?

Trace which selector actually runs at both limits on the same live sequence. Repeat in reverse order. If both cases already use the wide selector, dispatch alone cannot explain the gap. Separate prompt processing, attention, draft acceptance and verification timings before attributing the change to any one kernel.

Decoding the same 1,265 prose tokens at 300 tok/s would take 4.217 seconds, a reduction of about 1.762 seconds from the observed 5.979 seconds. That goal is unverified. Even at that rate, first-response time for an uncached million-token document would still be dominated by reading the input.
