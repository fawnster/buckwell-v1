# Desktop regression checks

Run `python3 scripts/test-startup.py -v` for offline tests. The suite skips missing shells and native Windows checks on other operating systems. Run `bash tests/run-cuda.sh` on Linux after building Buckwell. Pass an absolute path to a custom patched Basalt checkout if needed. This compiles the following checks in a temporary directory:

- **Scratch:** Link the built production libraries with a CUDA allocator wrapper. Refuse the two-slot slab once, require no partial registration, retry in the same process, then confirm a second matrix reuses the slab. Removing one registered weight must leave the other intact. The first allocation error is expected.
- **Routing:** Both the FP8 split router and the logits router, with and without pruning. The fixture checks final IDs, tier counts, retained mass and drop counters at layers 0, 4, 5, 20, 34, 35 and 39. Includes fully resident, absent and shared experts. The raw case checks that bare tail skip 3 retains exactly three on an all-miss row.
- **Attention:** Normal dispatch and direct calls to experimental W4/W8. Poison output with NaNs, test both halves of each 128-channel head, then compare seeded nonuniform inputs to a double-precision causal reference, including wrapped positions. Absolute tolerance 0.004 for BF16. This is not a general endorsement of fused dispatch.
- **Int8 GEMM:** Simulate an unsupported shared-memory request and run the production compact path with 9, 33, 65, 129 and 257 tokens. Check store, add and BF16 store against exact CPU integer products with row scales. This tests the fallback, not every cause of CUDA failure.

For release validation, also run the actual model. Confirm a loaded health response, complete uncapped requests, token accounting and a clean engine log. An automatic restart is a failure even if the next request works. Recheck Fast with 384 MiB and the revised 768 MiB reserve on the original 5080 class before treating that crash as resolved.
