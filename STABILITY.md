# Desktop stability candidate

[Setup](START-HERE.md) · [Regression checks](tests/README.md) · [Original desktop results](benchmarks/desktop/README.md)

This branch changes the engine and launchers. It is not the original v1.1.0 ZIP. Do not transfer archived speed or quality results to this revision.

| Area | Change | Limit |
|:--|:--|:--|
| Expert routing | Apply one drop decision to original top-eight weights in both device routers. Protect residents and experts needed by another row. Count final drops. | Balanced targets at least 5 experts, 6 on edge layers. Fast targets 3 and 4. Neither is lossless. |
| Memory | Reserve both NVFP4 unpack buffers together at load, not on the first prefill. Propagate allocation failure to the caller. | The 16 GB Fast and NoSpec defaults now reserve 768 MiB. The original 5080 case needs another run on that card. |
| NoSpec | Retry eligible shared-memory opt-in failures with a smaller two-stage int8 tile. Recompute the launch layout without split-K scratch. | Unrelated CUDA faults remain errors. The earlier log did not identify the exact CUDA status. |
| Attention | Cover all 128 channels in the experimental four- and eight-warp kernels. Disable their fused selector in both launchers. | Direct diagnostic calls do not establish safety for all masks, dtypes or concurrency patterns. |
| Benchmark | Reject incomplete streams and inconsistent completion counts. Keep capped replies out of the pass count. | The static checks still grade form, not correctness. |

## Windows and desktop coverage

The [laptop results](benchmarks/README.md#rtx-5070-ti-laptop--five-task-benchmark) came from native Windows 11 inference on a ROG Zephyrus G16. The Windows-only checks skipped on macOS apply to this revision, not the earlier measurements. The desktop GPUs were Linux rentals. There was no local 5080 available after the rental, and limited credits went toward 5070 Ti replays.

## Review follow-up

The subsequent patch releases loader-owned weight memory and rolls back registrations on failed placement. A bare tail-skip setting no longer inherits experimental routing floors. These changes and the added GPU fixtures still require a CUDA rebuild and retest. Discard a failed load plan and weight table rather than reusing them.

The benchmark now reads NoSpec logs without draft telemetry, rejects explicit stream errors and over-limit counts, and does not pass a stop at the token cap. The live benchmark requires explicit remote opt-in, omits server URLs from diagnostics and refuses redirects. Offline tests: 22 passed on macOS, two native Windows cases skipped.

## Earlier GPU validation

Linux, CUDA 13.4.92, one desktop RTX 5070 Ti (16 GB). These results cover the earlier engine built from pinned Basalt plus patch SHA-256 `8a6d53d95ce85acb287c7dfa349038baf0fb2572da5731cdbc8466c89d99c4df`. Independent of the original timing suite:

- Both device routing paths: zero test failures, minimum violations or drop-counter mismatches across Full 8/8, Balanced and Fast fixtures.
- Attention: all 21 cases passed (normal dispatch and two direct kernels, seven inputs each). The seeded tests include a wrapped ring. The two experimental paths stay disabled by default.
- Int8: 15 simulated opt-in failures, 378,624 values checked, zero mismatches with the CPU reference. This proves the tested fallback behavior, not the status returned by the original failed request.
- Allocation: an injected refusal returned a load failure without publishing a partial registration. Retrying in the same process succeeded. A second weight reused the two slots.
- Launcher tests: 18 passed on macOS, including 25 Bash and 25 PowerShell 7.7.1 previews. Two native Windows tests skipped. These are not Windows inference tests.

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

The 5070 Ti was the original NoSpec host, but **not** the original 5080 Fast host. These replays do not validate the final patch on Windows or the 5080, or establish general output quality. The PCIe link limitation was not changed.
