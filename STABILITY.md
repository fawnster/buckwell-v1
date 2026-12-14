# Desktop stability changes in v1.1.0

[Setup](START-HERE.md) · [Regression checks](tests/README.md) · [Original desktop results](benchmarks/desktop/README.md)

This release changes the engine, launchers and benchmark checks. The archived benchmarks and seven GPU replays predate the final routing and loader changes. Those changes have passed host-side checks but still need a GPU run.

| Area | Change | Limit |
|:--|:--|:--|
| Expert routing | Apply one drop decision to original top-eight weights in both device routers. Protect residents and experts needed by another row. Count final drops. | Balanced targets at least 5 experts, 6 on edge layers. Fast targets 3 and 4. Neither is lossless. |
| Memory | Reserve both NVFP4 unpack buffers together at load, not on the first prefill. Propagate allocation failure to the caller. | The 16 GB Fast and NoSpec defaults now reserve 768 MiB. The original 5080 case needs another run on that card. |
| NoSpec | Retry eligible shared-memory opt-in failures with a smaller two-stage int8 tile. Recompute the launch layout without split-K scratch. | Unrelated CUDA faults remain errors. The earlier log did not identify the exact CUDA status. |
| Attention | Cover all 128 channels in the experimental four- and eight-warp kernels. Disable their fused selector in both launchers. | Direct diagnostic calls do not establish safety for all masks, dtypes or concurrency patterns. |
| Benchmark | Reject incomplete streams and inconsistent completion counts. Keep capped replies out of the pass count. | The static checks still grade form, not correctness. |

## Engine patch versions

All three builds start from Basalt `7611a96c5cda45d202ad3ce5ff9154935c47d96b`. The [patch in this release](patches/basalt-blackwell-c102.patch) is newer than either measured build. Rebuild in a fresh folder. Do not use the earlier numbers as measurements of this ZIP.

| Build | Patch SHA-256 | Evidence |
|:--|:--|:--|
| Current source | `95ee3932faf48c230ba6ce1d61e7aef08d1120dbcd7756cca90f2982c844b620` | Host tests only for the final routing and loader changes |
| Original draft | `25b9443343e8ce13770ab9ca66e469211c5dfc69a6be8345b7bc7b4ebd5dfc0f` | Desktop and RTX PRO 6000 benchmarks |
| Intermediate stability build | `8a6d53d95ce85acb287c7dfa349038baf0fb2572da5731cdbc8466c89d99c4df` | Seven RTX 5070 Ti replays and CUDA checks below |

## Windows and desktop coverage

Earlier builds were tested and rerun natively on Windows. The latest launcher path checks ran under PowerShell on macOS. The [laptop benchmarks](benchmarks/README.md#rtx-5070-ti-laptop--five-task-benchmark) ran under Windows 11. The desktop GPUs were Linux rentals. With limited cloud credits, follow-up replays focused on the RTX 5070 Ti.

## Review follow-up

The latest patch releases loader-owned weight memory and rolls back registrations on failed placement. A bare tail-skip setting no longer inherits experimental routing floors. The earlier Linux results below predate these changes. Discard a failed load plan and weight table rather than reusing them.

The benchmark now reads NoSpec logs without draft telemetry, rejects explicit stream errors and over-limit counts, and does not pass a stop at the token cap. The live benchmark requires explicit remote opt-in, omits server URLs from diagnostics and refuses redirects.

## Earlier GPU validation

Linux, CUDA 13.4.92, one desktop RTX 5070 Ti (16 GB). These results cover the earlier engine built from pinned Basalt plus patch SHA-256 `8a6d53d95ce85acb287c7dfa349038baf0fb2572da5731cdbc8466c89d99c4df`. Independent of the original timing suite:

- Both device routing paths: zero test failures, minimum violations or drop-counter mismatches across Full 8/8, Balanced and Fast fixtures.
- Attention: all 21 cases passed (normal dispatch and two direct kernels, seven inputs each). The seeded tests include a wrapped ring. The two experimental paths stay disabled by default.
- Int8: 15 simulated opt-in failures, 378,624 values checked, zero mismatches with the CPU reference. This proves the tested fallback behavior, not the status returned by the original failed request.
- Allocation: an injected refusal returned a load failure without publishing a partial registration. Retrying in the same process succeeded. A second weight reused the two slots.

### Model replays

The 75-token Python request and 7,487-token calibration were matched by prompt hash. Each launch used a fresh server, a 524,288-token context setting and six CPU workers. “Default” below refers to the GPU reserve, not the worker selection. Full 8/8 ran all five tasks, NoSpec ran two calibration probes and each other mode ran the single Python task. The check count excludes warm-up, chat and tool probes. A pass requires an uncapped answer. No speedup is inferred.

| Launch | Reserve (MiB) | Matched input tokens | Checks | Request errors | Crash or restart |
|:--|--:|--:|--:|--:|:--|
| fast-384 | 384 | 75 | 1/1 | 0 | No |
| nospec-384 | 384 | 7,487 | 2/2 | 0 | No |
| fast-default | 768 | 75 | 1/1 | 0 | No |
| nospec-default | 768 | 7,487 | 2/2 | 0 | No |
| full8-default | 384 | 75 | 5/5 | 0 | No |
| balanced-default | 384 | 75 | 1/1 | 0 | No |
| strict-default | 384 | 75 | 1/1 | 0 | No |

The 5070 Ti replays used the original NoSpec host. The revised Fast preset has not been retested on the RTX 5080. The PCIe link limitation was unchanged.
