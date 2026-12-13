# Buckwell: Qwen4-35B-A3B on NVIDIA Blackwell

**[Start here · Windows and Linux](START-HERE.md)** · Check prerequisites, build, reuse a model and troubleshoot launch errors.

Buckwell patches [Basalt](https://github.com/jesdga95/basalt) for Blackwell GPUs. It uses the original NVFP4 model file. Default Full 8/8 keeps all eight routed experts but changes the computation: its top token matched stock on 93.35% of 22,228 teacher-forced tokens.

On a **12 GB RTX 5070 Ti Laptop**, Full 8/8 averaged **383.2 tok/s** across five tasks versus **237.7 tok/s** for stock. Two different tests explain the higher peak and the context limit:

- **Short prompts, Balanced:** [601.3 tok/s for Python and 603.0 for JSON](logs/2026-12-12/tiers_v2/clean_k5_mixed.server.log) with 75 and 90 input tokens, respectively. The window was configured for 524,288 tokens, not filled.
- **Near-full window, Full 8/8:** [149.1, 142.3 and 86.1 tok/s](logs/2026-12-12/c105_verify/512k_c105_v512.server.log) with 507,995, 521,722 and 524,154 input tokens. The last turn generated only 15 tokens. This was a separate recall test, not a like-for-like speed comparison.

Built and benchmarked on an **ASUS ROG Zephyrus G16**:
- **GPU:** RTX 5070 Ti Laptop 12 GB (`sm_120`, 46 SMs, 192-bit GDDR7, 105 W SW cap / 125 W Max TGP; Dynamic Boost sits in `P0/P2` `11,203–11,856 MHz` average across all logged runs; manual OC peak `14,301 MHz`)
- **CPU:** Intel Core Ultra 9 285H (6 P-cores + 8 E-cores + 2 LPE-cores, AVX2 + AVX-VNNI-INT8, no AVX-512)
- **RAM:** 32 GB soldered LPDDR5X-7467 (`8 × 4 GB`)
- **OS / Toolchain:** Windows 11 + CUDA 13.4 + MSVC

---

## [Buckwell vs. stock Basalt](benchmarks/README.md)

All five-task pass counts below are **historical**. The original Python grader ran model-written tests. The current benchmark uses non-executing structural checks instead. Its scores are not equivalent.

| Hardware and test | Basalt | Buckwell | Change | Checks |
|---|---:|---:|---:|---|
| RTX 5070 Ti Laptop · five tasks, three launches | 237.7 tok/s | Full 8/8 · 383.2 tok/s | +61.2% | Both passed 15/15 |
| RTX PRO 6000 Blackwell · 100 prompts, three rounds | 485.3 tok/s | Strict · 543.4 tok/s | +12.0% | 270/300 stock, 268/300 Strict |
| Same 6000 test | 485.3 tok/s | Fast · 628.4 tok/s | +29.5% | 270/300 stock, 267/300 Fast |

These are single-request **decode** rates. The laptop comparison used different worker counts, VRAM reserves and memory clocks. The server tests used an earlier Buckwell launcher with the same engine patch on a 96 GB card. The two workloads differ. **Default Full 8/8** remains the starting point. Fast trades accuracy for speed and can miss arithmetic or formatting instructions.

[Measurements and calculations](benchmarks/README.md) · [All five modes at long context](benchmarks/context/README.md) · [Writing with one million input tokens](benchmarks/1M/README.md)

## Performance Tiers (`scripts/start-qwen4.ps1` / `scripts/start-qwen4.sh`)

All 5 tiers run the **exact same untouched `Qwen4-35B-A3B-NVFP4.basalt` weights on disk** (about 34.4 GB) on the RTX 5070 Ti Laptop 12 GB vs unpatched Stock Basalt `v0.7.0` (`7611a96c`) at stock memory clocks. The agreement table below lists the configurations tested against the `22,228`-token stock corpus.

| Tier | How to Run (Windows / Linux) | Measured Speed (vs Stock `v0.7.0`) | Fidelity & `22,228`-Tok Audit | Pros / Tradeoffs | Primary Logs |
|---|---|---|---|---|---|
| **Tier 0 — No-Speculation Control (`-NoSpec`)** | `.\scripts\start-qwen4.ps1 -NoSpec` / `--nospec` | **161.6 tok/s** code (`+48.5%` vs `108.8`) · **160.1 tok/s** prose (`+44.1%` vs `111.1`) | Zero drafts offered (`--spec 0`), all `8/8` experts, strict pass | Measures the combined configuration speedup without speculative decoding; leaves 2×+ spec gain unused | [`nospec_c105.server.log`](logs/2026-12-12/c105_verify/nospec_c105.server.log) · [`nospec_stock`](logs/2026-12-12/final_verify/nospec_stock_final.server.log) |
| **Tier 1 — Closest-to-Stock (`-Strict`)** | `.\scripts\start-qwen4.ps1 -Strict` / `--strict` | **293.8 tok/s** mixed (`+23.6%` vs `237.7`) · Code `374.1` · JSON `375.7` · Prose `176.2` | **`95.53%`** top-1 agreement (`mean \|Δlogp\| = 0.0785`; `96.68%` agent), all `8/8` experts, `dense_quant=0`, `0/104,987` shortlist errors, `5/5` strict pass ×3 | No load-time dense repacking, all `8/8` experts, strict verification; trades ~90 tok/s vs Default for closer numeric match | [`a_dense_quant0_r1`](logs/2026-12-12/ablation_3x/a_dense_quant0_r1.server.log) · [`teacher_summary`](logs/2026-12-12/teacher_audit/teacher_agreement_summary.json) |
| **Tier 2 — Default: Full `8/8` Mode (Daily Driver)** | `.\scripts\start-qwen4.ps1` *(add `-VramReserveMib 512` for multi-turn 512K on 12 GB WDDM)* | **383.2** warm mean / **398.0** cool peak mixed (**`+61–67%`** vs `237.7`) · JSON **504.9** · Python **456.3** · Real prose & 21K memo **211–236** (`223.1` mean) · Agentic **223–319** · Filled 512K **149.1 → 142.3 → 86.1** (`10/10` recall) | All **`8/8`** experts, strict verification, **`0 / 104,987`** shortlist errors, **`93.35%`** top-1 agreement (`mean \|Δlogp\| = 0.1245`; `95.07%` agent), `0` prose loops (`99.86–100%` unique 5-grams), `5/5` strict pass ×3 | Best balance of full `8/8` fidelity and reliability for real prose, coding, tool calls, and 512K context; uses load-time `dense_quant=12` repacking | [`c105_r1`](logs/2026-12-12/c105_verify/c105_default_full8_r1.server.log) · [`peak`](logs/2026-12-12/opt_v2_sweep/b6_tpt12.server.log) · [`astra_c105`](logs/2026-12-12/c105_verify/astra_c105/server.log) · [`512k_v512`](logs/2026-12-12/c105_verify/512k_c105_v512.server.log) |
| **Tier 3 — Balanced (`-Balanced` / `-Turbo`)** | `.\scripts\start-qwen4.ps1 -Balanced` / `--balanced` | **497.6 tok/s** sustained in one run (`+109.3%` vs the `237.7` stock three-run mean); **489.7** equal-task mean · JSON **603.0** · Python **601.3** · Math **508.4** · SVG **483.6** · Gargantua SVG **666.6** (`12.8K` tok) · Real prose & 21K memo **240.0** (`233–249`) · Agentic **365–427** (`2/3` pass) | Mild `5/8` tail-skip (`6/8` edge), **zero VRAM router bias**, **strict verification (`relax_minp=0`)**, **`0 / 104,987`** shortlist errors, **`89.33%`** top-1 agreement (`mean \|Δlogp\| = 0.2348`; **`93.62%` agent**, `96.10%` JSON), `5/5` strict pass, **`0` prose loops (`99.59–100%` unique 5-grams)** | Over `2×` the archived stock sustained rate in this run with strict verification, `2/3` strict agent pass, and zero prose loops; trims up to 3 low-weight (`≤12%`) tail experts on cache misses | [`mixed`](logs/2026-12-12/tiers_v2/clean_k5_mixed.server.log) · [`garg_667`](logs/2026-12-12/tiers_v2/clean_k5_garg.server.log) · [`prose`](logs/2026-12-12/tiers_v2/clean_k5_prose.server.log) · [`agents`](logs/2026-12-12/tiers_v2/clean_k5_agents.server.log) · [`tf_k5`](logs/2026-12-12/tiers_v2/tf_clean_k5.json) |
| **Tier 4 — Opt-In `-Fast` / Showcase Mode** | `.\scripts\start-qwen4.ps1 -Fast` / `--fast` *(alias `-MaxSpeed`)* | **545.9 tok/s** mixed (`+118%` vs Stock `250.3` where flags were supported) · **691.7 tok/s** on Gargantua HTML/SVG showcase | **Lossy:** `2–3/8` tail-skip (`route_topp=860`), VRAM router bias, relaxed verification (`relax_minp=200/140`); **`87.15%`** top-1 agreement (`mean \|Δlogp\| = 0.3159`; `74.37%` prose); `4/5` pass on mixed suite | Highest peak speed for structured markup/HTML/SVG demos; **not for general prose or agents** (causes `fiction` repetition loops and `code_lib` / tool regressions) | [`02_fast_mode`](logs/2026-12-11/02_fast_mode.server.log) · [`05_gargantua_732`](logs/2026-12-11/05_gargantua_732.server.log) · [`tf_summary`](logs/2026-12-12/tiers_v2/tf_tiers_summary.json) |

### Mode Details

1. **Tier 0 — No-Speculation Control (`-NoSpec` / `--nospec`):** Disables DFlash 2 and suffix drafting (`--spec 0 --suffix-draft 0`) while keeping all `8/8` experts and strict verification to compare the two complete configurations without drafting, not to isolate a single kernel.
2. **Tier 1 — Closest-to-Stock (`-Strict` / `--strict`):** Disables load-time dense projection repacking (`dense_quant=0`) while keeping all `8/8` experts, zero VRAM router bias, strict verification, and the `0/104,987` shortlist fallback (`95.533%` top-1 agreement vs Stock over `22,228` tokens).
3. **Tier 2 — Default Full `8/8` mode (no expert skipping, strict verification):**
   - Computes **all `8/8` routed experts** on every layer (`--route-tail-skip` removed; `route_min_keep=8`, `route_hard_min=8`, `route_topp_milli=0`, `route_miss_max_w_milli=0`, `q4_vram_bonus_milli=0`, `q4_vram_tail_bonus_milli=0`).
   - **Strict target verification** (`relax_minp_milli=0`, `relax_minp_lo_milli=0`).
   - **1-bit LM-head shortlist with CUDA-graph-safe full-head fallback** (`w8v_keep=24`, `w8v_delta_tenth=42`, `w8v_fb_and=1`, `w8v_fb_margin_tenth=90`, `w8v_fb_gap_tenth=12`): audited at **`0 / 104,987` mismatches** vs the full exact `int8` output layer (`7.07%` fallback rate).
   - **Teacher-forced agreement vs unpatched Stock Basalt `v0.7.0`:** **`93.351%` top-1 agreement** (`mean |Δlogprob| = 0.12450`) across `22,228` tokens (`prose`, `code`, `JSON`, `3 agent tasks`). Because none of the tested configurations reached `100%` top-1 agreement on the full `22,228`-token set (even disabling `dense_quant`, shortlist, NVFP4 TC, `hc_nvfp4`, and `router_fp8` reaches `97.278%` due to GPU-vs-CPU expert accumulation order), this build is labeled **Full `8/8` mode**, not `-Exact`.
4. **Tier 3 — Balanced (`-Balanced` / `-Turbo` / `--balanced`):**
   - Keeps **strict target verification (`relax_minp_milli=0`)**, **zero VRAM router bias**, and the `0/104,987` shortlist fallback, adding only mild `5/8` tail-skip (`6/8` on edge layers, `route_topp_milli=900`, `route_miss_max_w_milli=120`).
   - Reaches **`489.7 tok/s` equal-task mean (`5/5` strict pass — `601.3` Python, `603.0` JSON, `508.4` Math)**, **`666.6 tok/s` Gargantua SVG (`12,831` tok, `end=stop`, valid `</html>`, stock `11.3 GHz` P2)**, **`240.0 tok/s` across all 5 prose prompts (`99.59%–100.0%` unique 5-grams, 0 loops)**, and **`365–427 tok/s` (`2/3` strict pass)** on multi-step agentic tasks with **`89.333%` top-1 agreement (`93.62%` agent, `96.10%` JSON)**. *(Sweep proof in [`clean_fast_sweep.json`](logs/2026-12-12/tiers_v2/clean_fast_sweep.json): dropping one notch to `4/8` hits **`707.5 tok/s`** on Gargantua SVG with strict verification — see [`clean_k4_garg.server.log`](logs/2026-12-12/tiers_v2/clean_k4_garg.server.log) — but drops strict mixed to `3/5`, confirming `5/8` is the reliability cliff; adding even tight `relax_minp=400/320` broke `code_lib` `4/5`, see [`turbo_validation.json`](logs/2026-12-12/tiers_v2/turbo_validation.json).)*
5. **Tier 4 — Opt-In Speed / Showcase Mode (`-Fast` / `-MaxSpeed` / `--fast`):**
   - Unchanged C102 speed/showcase configuration (`--route-tail-skip 1`, `route_topp_milli=860`, VRAM router bias, `relax_minp_milli=200/140`). The archived run measured `545.9 tok/s` sustained on the five-task suite and `691.7 tok/s` on the structured Gargantua HTML/SVG showcase, **at the cost of lossy routing and relaxed verification** (`87.147%` overall / `74.37%` prose agreement; causes prose repetition loops and `code_lib` / agentic regressions).

---

## 1. 3× Ablation Suite vs Stock Basalt `v0.7.0`

The stock launch used three CPU workers and a 384 MiB VRAM reserve. C105 used eight workers and a 256 MiB reserve. Average memory clocks also varied. These figures compare the complete configurations.

Each configuration ran three independent launches on the same [five prompts](scripts/bench_qwen4_goal.py). The original Python check looked for three class names and ran the generated `run_tests()` function; the SVG check required `</html>`. See the [archived summary](logs/2026-12-12/ablation_3x/ablation_summary.json) and individual logs below.

| Config (3 launches each) | Mixed Mean (`[r1, r2, r3]`) | `code_lib` | `code_svg` | `json_struct` | `math_reason` | `prose_tech` | Strict Pass | Avg Mem Clock / P-States | Raw Logs (3 launches) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| **Stock Basalt `v0.7.0` (`7611a96c`)** | `237.7` (`[238.4, 237.7, 237.0]`) | `292.1` | `234.4` | `294.9` | `228.6` | `142.8` | `5/5` ×3 | `11,203 MHz` (`P0,P2,P4`) | [`r1`](logs/2026-12-12/ablation_3x/stock_r1.server.log) [`r2`](logs/2026-12-12/ablation_3x/stock_r2.server.log) [`r3`](logs/2026-12-12/ablation_3x/stock_r3.server.log) |
| **Default Full `8/8` (C105 — latest)** (`w=8`, `pool_tpt=12`, fast `__ldcs` 0-err fallback + L1 `TokBlk` cache) | **`383.2`** (`[383.3, 382.8, 383.6]`, cool peak **`398.0`**) | **`436.6`** (`456.3` peak) | **`396.4`** (`407.7` peak) | **`485.3`** (`504.9` peak) | **`321.3`** (`350.3` peak) | **`210.3`** (`216.3` peak) | **`5/5` ×3** | `11,763 MHz` (`P0,P2,P4`) | [`r1`](logs/2026-12-12/c105_verify/c105_default_full8_r1.server.log) [`r2`](logs/2026-12-12/c105_verify/c105_default_full8_r2.server.log) [`r3`](logs/2026-12-12/c105_verify/c105_default_full8_r3.server.log) · [`peak`](logs/2026-12-12/opt_v2_sweep/b6_tpt12.server.log) |
| **Default Full `8/8` (C104 baseline)** (`w=6 p-cores`, `k24,d42` + 0-err fallback) | `381.8` (`[385.1, 381.0, 379.4]`) | `432.7` | `394.8` | `488.8` | `322.3` | `207.6` | `5/5` ×3 | `11,856 MHz` (`P0,P2`) | [`r1`](logs/2026-12-12/ablation_3x/default_full8_r1.server.log) [`r2`](logs/2026-12-12/ablation_3x/default_full8_r2.server.log) [`r3`](logs/2026-12-12/ablation_3x/default_full8_r3.server.log) |
| **(a) `dense_quant=0`** | `293.8` (`[294.5, 294.6, 292.4]`) | `374.1` | `273.8` | `375.7` | `287.9` | `176.2` | `5/5` ×3 | `11,662 MHz` (`P0,P2,P4`) | [`r1`](logs/2026-12-12/ablation_3x/a_dense_quant0_r1.server.log) [`r2`](logs/2026-12-12/ablation_3x/a_dense_quant0_r2.server.log) [`r3`](logs/2026-12-12/ablation_3x/a_dense_quant0_r3.server.log) |
| **(b) `w8v_1bit=0`** (2-bit shortlist active) | `367.2` (`[369.1, 365.6, 366.8]`) | `422.9` | `375.0` | `464.1` | `321.7` | `203.0` | `5/5` ×3 | `11,574 MHz` (`P0,P2,P4`) | [`r1`](logs/2026-12-12/ablation_3x/b_w8v_1bit0_r1.server.log) [`r2`](logs/2026-12-12/ablation_3x/b_w8v_1bit0_r2.server.log) [`r3`](logs/2026-12-12/ablation_3x/b_w8v_1bit0_r3.server.log) |
| **(b2) `w8a8_vhead=0`** (full exact `int8` head) | `352.1` (`[351.5, 351.4, 353.3]`) | `407.1` | `359.2` | `431.7` | `294.1` | `194.3` | `5/5` ×3 | `11,645 MHz` (`P0,P2,P4`) | [`r1`](logs/2026-12-12/ablation_3x/b2_w8a8_vhead0_r1.server.log) [`r2`](logs/2026-12-12/ablation_3x/b2_w8a8_vhead0_r2.server.log) [`r3`](logs/2026-12-12/ablation_3x/b2_w8a8_vhead0_r3.server.log) |
| **(c) `w8v_keep=48,w8v_delta_tenth=40`** | **`384.1`** (`[383.5, 384.8, 384.0]`) | `437.1` | `395.4` | `487.1` | `330.5` | `210.3` | `5/5` ×3 | `11,804 MHz` (`P0,P2,P4`) | [`r1`](logs/2026-12-12/ablation_3x/c_w8v_k48_d40_r1.server.log) [`r2`](logs/2026-12-12/ablation_3x/c_w8v_k48_d40_r2.server.log) [`r3`](logs/2026-12-12/ablation_3x/c_w8v_k48_d40_r3.server.log) |
| **(d) `qsa_nvfp4_tc=0,wgemm_nvfp4_rm32=0`** | `364.9` (`[366.9, 365.0, 363.0]`) | `425.0` | `362.0` | `463.5` | `324.3` | `211.9` | `5/5` ×3 | `11,764 MHz` (`P0,P2,P4`) | [`r1`](logs/2026-12-12/ablation_3x/d_tc0_rm32_0_r1.server.log) [`r2`](logs/2026-12-12/ablation_3x/d_tc0_rm32_0_r2.server.log) [`r3`](logs/2026-12-12/ablation_3x/d_tc0_rm32_0_r3.server.log) |
| **(e) All of (a)+(b2)+(d) off** | `270.3` (`[277.3, 266.4, 267.4]`) | `329.7` | `268.2` | `331.1` | `248.0` | `157.4` | `5/5` ×3 | `11,740 MHz` (`P0,P2`) | [`r1`](logs/2026-12-12/ablation_3x/e_all_off_r1.server.log) [`r2`](logs/2026-12-12/ablation_3x/e_all_off_r2.server.log) [`r3`](logs/2026-12-12/ablation_3x/e_all_off_r3.server.log) |

*(Bug caught & fixed during ablation `(a)`: `mid_out_force=1` / `mid_out_db=1` previously forced the fused mid-chain out-projection path on `kNativeI8Row`, corrupting `dense_quant=0` output into token `0` (`!`). Fixed in `record_layer.cpp` and `mid_chain.cu`; `(a)` and `(e)` now pass `5/5` × 3 cleanly.)*

---

## 2. Teacher-Forced Agreement vs Stock Basalt (`22,228` Tokens)

Instead of free-running string equality (where one tie flip cascades), we generated **`22,228` output tokens from Stock Basalt `v0.7.0`** across prose (`6,823`), code (`6,441`), JSON (`5,921`), and all 3 multi-step agent tasks (`3,043`: `audit_rerun`, `windows_config`, `shipping_repair`), then teacher-forced that exact prefix stream through Basalt's decode verifier (`GEN 1 temperature=0 score=N score_top=20 ppl_t=8`) for Stock and every ablation. Script: [`run_teacher_agreement.py`](logs/2026-12-12/run_teacher_agreement.py), summary: [`teacher_agreement_summary.json`](logs/2026-12-12/teacher_audit/teacher_agreement_summary.json), Stock corpus build log: [`00_build_stock_corpus.server.log`](logs/2026-12-12/teacher_audit/00_build_stock_corpus.server.log).

| Config (`22,228` teacher-forced tokens) | Overall Top-1 Agree | Flips / `22,228` | Mean `\|Δlogprob\|` | Prose (`6,823`) | Code (`6,441`) | JSON (`5,921`) | 3 Agent Tasks (`3,043`) | Engine Log |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| **Default Full `8/8` (C105)** (`k24,d42` + fast `__ldcs` 0-err fallback, `pool_tpt=12`) | **`93.351%`** | `1,478` | `0.12450` | `85.94%` | `96.20%` | `97.91%` | `95.07%` | [`c105_tf_default_full8.err`](logs/2026-12-12/c105_verify/c105_tf_default_full8.err) · [`summary`](logs/2026-12-12/c105_verify/teacher_agreement_summary_c105.json) |
| **(a) `dense_quant=0`** | **`95.533%`** | `993` | `0.07850` | `90.49%` | `97.56%` | `98.55%` | `96.68%` | [`tf_a_dense_quant0.err`](logs/2026-12-12/teacher_audit/tf_a_dense_quant0.err) |
| **(b) `w8v_1bit=0`** (2-bit shortlist) | `93.270%` | `1,496` | `0.12520` | `85.72%` | `96.23%` | `97.86%` | `95.00%` | [`tf_b_w8v_1bit0.err`](logs/2026-12-12/teacher_audit/tf_b_w8v_1bit0.err) |
| **(b2) `w8a8_vhead=0`** (full exact `int8` head) | `93.211%` | `1,509` | `0.12422` | `85.80%` | `95.99%` | `97.97%` | `94.68%` | [`tf_b2_w8a8_vhead0.err`](logs/2026-12-12/teacher_audit/tf_b2_w8a8_vhead0.err) |
| **(c) `w8v_keep=48,w8v_delta_tenth=40`** | **`93.351%`** | `1,478` | `0.12479` | `85.94%` | `96.20%` | `97.91%` | `95.07%` | [`tf_c_w8v_k48_d40.err`](logs/2026-12-12/teacher_audit/tf_c_w8v_k48_d40.err) |
| **(d) `qsa_nvfp4_tc=0,wgemm_nvfp4_rm32=0`** | `93.333%` | `1,482` | `0.12320` | `85.92%` | `96.27%` | `97.77%` | `95.10%` | [`tf_d_tc0_rm32_0.err`](logs/2026-12-12/teacher_audit/tf_d_tc0_rm32_0.err) |
| **(e) All of (a)+(b2)+(d) off** | **`95.627%`** | `972` | `0.07907` | `90.84%` | `97.59%` | `98.50%` | `96.62%` | [`tf_e_all_off.err`](logs/2026-12-12/teacher_audit/tf_e_all_off.err) |
| **Tier 3 — Balanced (`-Balanced` / `5/8` tail-skip, strict verify)** | **`89.333%`** | `2,371` | `0.23475` | `79.19%` | `91.83%` | `96.10%` | **`93.62%`** | [`tf_clean_k5.err`](logs/2026-12-12/tiers_v2/tf_clean_k5.err) · [`summary`](logs/2026-12-12/tiers_v2/tf_clean_k5.json) |
| **Tier 3b — Mild `6/8` strict verify (`k6_strict` ablation)** | **`89.599%`** | `2,312` | `0.22599` | `80.02%` | `91.86%` | `96.22%` | `93.39%` | [`tf_tier3_balanced.err`](logs/2026-12-12/tiers_v2/tf_tier3_balanced.err) · [`summary`](logs/2026-12-12/tiers_v2/tf_tiers_summary.json) |
| **Tier 4 — `-Fast` / Showcase (lossy routing + VRAM bias + relaxed verify)** | `87.147%` | `2,857` | `0.31593` | `74.37%` | `90.54%` | `95.73%` | `91.92%` | [`tf_tier4_fast.err`](logs/2026-12-12/tiers_v2/tf_tier4_fast.err) · [`summary`](logs/2026-12-12/tiers_v2/tf_tiers_summary.json) |
| **(f) Diagnostic probe** (`(e)` + `hc_nvfp4=0,router_fp8=0`) | **`97.278%`** | `605` | `0.04500` | `93.64%` | `98.76%` | `99.26%` | `98.46%` | [`tf_f_exact_probe.err`](logs/2026-12-12/teacher_audit/tf_f_exact_probe.err) |

---

## 3. 1-Bit LM-Head Shortlist Exactness Audit (`104,987` Tokens)

We instrumented `w8a8_vhead` (`w8v_audit=1`) to run the **full exact `int8` output layer (`w8a8_head`) side-by-side on the exact same quantized hidden state** across **`104,987` diverse real decode positions** (`T=1, 4, 8, 16`; prose, docs, Python, C++/CUDA, JSON, agent logs). Script: [`run_w8v_100k_audit.py`](logs/2026-12-12/run_w8v_100k_audit.py).

| Shortlist Configuration | Tokens Audited | Mismatches vs Full `int8` Head | Full-Head Fallback Triggers | Max Mismatch `gap12` / `margin_thr` | Raw Audit Log |
|---|---:|---:|---:|---|---|
| Baseline `w8v_1bit=1` (`keep=24, delta=4.2`, no fallback) | `104,987` | `105` (`0.100%`) | `0` (`0.00%`) | `gap12=1.0523` / `margin_thr=8.7767` | [`w8v_100k_baseline_k24_d42.txt`](logs/2026-12-12/w8v_100k_baseline_k24_d42.txt) |
| + Graph-safe fallback (`gap12 < 1.5`) | `104,987` | **`0`** (`0.0000%`) | `40,750` (`38.81%`) | `0.0000` / `0.0000` | [`w8v_100k_fallback_k24_d42_g15.txt`](logs/2026-12-12/w8v_100k_fallback_k24_d42_g15.txt) |
| **Default (C105 fast `__ldcs`):** Conjunction fallback (`gap12 < 1.2` AND `margin_thr < 9.0`) | `104,987` | **`0`** (`0.0000%`) | **`7,422` (`7.07%`)** | `0.0000` / `0.0000` | [`w8v_100k_c105_fastfb_k24_d42_m90_g12.txt`](logs/2026-12-12/c105_verify/w8v_100k_c105_fastfb_k24_d42_m90_g12.txt) |

---

## 4. Zero-Speculation Control (`--spec 0`), Prose, Agent Tasks & 512K Context

| Workload | Buckwell Default C105 (Full `8/8`) | Stock Basalt `v0.7.0` | Verification / Quality | Raw Log |
|---|---:|---:|---|---|
| **Zero-Spec Prose (`--spec 0`, `prose_tech`)** | **`160.1 tok/s`** (**`+44.1%`**) | `111.1 tok/s` | Zero drafts, all `8/8` experts, `end=stop` | [`nospec_c105.server.log`](logs/2026-12-12/c105_verify/nospec_c105.server.log) / [`nospec_stock_final.server.log`](logs/2026-12-12/final_verify/nospec_stock_final.server.log) |
| **Zero-Spec Code (`--spec 0`, `code_lib` 803-tok)** | **`161.6 tok/s`** (**`+48.5%`**) | `108.8 tok/s` | Zero drafts, all `8/8` experts, strict pass | [`nospec_c105.server.log`](logs/2026-12-12/c105_verify/nospec_c105.server.log) / [`nospec_stock_final.server.log`](logs/2026-12-12/final_verify/nospec_stock_final.server.log) |
| **Original Fiction / Editorial / Explanation / 21K Memo** | **`211.3–236.4 tok/s`** (mean `223.1`) | — | **0 loops**, `99.86–100.0%` unique 5-grams, clean `end=stop` on all 4 (`21,269`-tok memo `221.9 tok/s`) | [`astra_c105/server.log`](logs/2026-12-12/c105_verify/astra_c105/server.log) ([`fiction`](logs/2026-12-12/c105_verify/astra_c105/fiction.json), [`editorial`](logs/2026-12-12/c105_verify/astra_c105/editorial.json), [`explanation`](logs/2026-12-12/c105_verify/astra_c105/explanation.json), [`long_memo`](logs/2026-12-12/c105_verify/astra_c105/long_memo.json)) |
| **Multi-Step Agentic Tool Tasks (3 tasks)** | **`223.4–319.2 tok/s`** | — | **3/3 multi-turn tool chains executed cleanly**, `0` malformed tool calls (`1/3` strict regex pass; full JSONs committed) | [`audit_rerun`](logs/2026-12-12/c105_verify/astra_c105/audit_rerun.json), [`windows_config`](logs/2026-12-12/c105_verify/astra_c105/windows_config.json), [`shipping_repair`](logs/2026-12-12/c105_verify/astra_c105/shipping_repair.json) |
| **512K Filled Context — Turn 1 (`507,995` input)** | **`149.1 tok/s`** (`3,752 t/s` prefill) | — | **`6/6` exact receipt recall**, `end=stop`, `pcie=0.0%` (`-VramReserveMib 512` for WDDM headroom) | [`512k_c105_v512.server.log`](logs/2026-12-12/c105_verify/512k_c105_v512.server.log) |
| **512K Filled Context — Turn 2 (`521,722` / `509K` cached)** | **`142.3 tok/s`** | — | **`3/3` exact receipt recall**, `end=stop`, `pcie=0.0%` | [`512k_v512_summary.json`](logs/2026-12-12/c105_verify/512k_v512_summary.json) |
| **512K Filled Context — Turn 3 (`524,154` / `523K` cached)** | **`86.1 tok/s`** | — | **`1/1` exact receipt recall** (**`10/10` total**, `audit_long` SHA-256 verified, `pcie=0.0%`) | [`512k_v512_summary.json`](logs/2026-12-12/c105_verify/512k_v512_summary.json) |

---

## 5. Opt-In `-Fast` / `-MaxSpeed` Mode (Lossy Routing + Relaxed Verification)

Preserved unchanged behind `-Fast` / `-MaxSpeed`:

| Workload (`-Fast` / `-MaxSpeed`) | Sustained Speed | Notes | Raw Log |
|---|---:|---|---|
| **5-Category Mixed Suite (`-Fast`)** | **`545.9 tok/s`** (`4/5` pass) | Uses `--route-tail-skip 1`, `route_topp_milli=860`, VRAM router bonus, `relax_minp_milli=200/140` (`code_lib` failed syntax check) | [`02_fast_mode.server.log`](logs/2026-12-11/02_fast_mode.server.log) |
| **Stock Basalt `v0.7.0` (`-Fast` flags where supported)** | `250.3 tok/s` (`4/5` pass) | Same CLI flags where upstream supports them | [`03_stock_basalt.server.log`](logs/2026-12-11/03_stock_basalt.server.log) |
| **Gargantua HTML/SVG Showcase (`-Fast` rerun)** | **`691.7 tok/s`** (`12,858` tokens) | Structured markup best-case (`acc=91%`, `dl=8.5`, `hit=97.5%`, `pcie=0.0%`); not representative of open-ended prose | [`05_gargantua_732.server.log`](logs/2026-12-11/05_gargantua_732.server.log) |

---

## Known Limitations

- **BF16 Reference KLD / Top-1:** `UNKNOWN` locally — no BF16 `ref.safetensors` reference file is stored on this laptop.
- **Agreement vs Stock:** Default Full `8/8` mode has `93.351%` top-1 agreement (`mean |Δlogprob| = 0.12450`) vs Stock Basalt `v0.7.0` over `22,228` teacher-forced tokens. The largest contributor is load-time dense projection repacking (`dense_quant=12`, `+2.18%` flips for `+88 tok/s`), followed by `hc_nvfp4=1` / `router_fp8=1` (`+1.65%` flips) and GPU-vs-CPU expert accumulation order (`~2.7%` flips).
- **On-disk weights:** `Qwen4-35B-A3B-NVFP4.basalt` (about 34.4 GB) is never modified.

---

## Reproducing on Any RTX 50-Series Blackwell (`sm_120`) GPU (Windows & Linux)

All custom Blackwell `sm_120` CUDA kernels query `sm_count()` dynamically at runtime and compile natively for `sm_120`/`sm_120a` (x86-64 RTX 50-series) and `sm_121` (GB10/Arm64). The unified patch [`patches/basalt-blackwell-c102.patch`](patches/basalt-blackwell-c102.patch) against upstream [`jesdga95/basalt`](https://github.com/jesdga95/basalt) commit `7611a96c` (**143 files changed, +17,017 / -1,219 lines**) is LF-normalized and verified with `git apply --check --index` with **0 errors** under both `core.autocrlf=false` and `core.autocrlf=true`.

### 1. Quick start (Windows and Linux)

Extract the release ZIP into a fresh folder, or clone this repository using its Code menu. Open a terminal in the folder containing `buckwell.cmd`. Both ZIPs include the benchmark evidence; neither includes model weights or prebuilt binaries.

Requires an **NVIDIA Blackwell (`sm_120` / RTX 50-series) GPU**, **CUDA Toolkit 13.0+**, **CMake 3.24+**, **Python 3.12+**, and **Visual Studio 2022 C++ Build Tools** (Windows) or GCC 13+ and Bash 5+ (Linux).

**Windows (uses [`buckwell.cmd`](buckwell.cmd) so you never hit PowerShell `ExecutionPolicy` errors):**
```powershell
.\buckwell.cmd doctor                  # 1. Verify GPU (sm_120), CUDA 13+, VS 2022, Python
.\buckwell.cmd build                   # 2. Clones Basalt 7611a96c, applies patch, builds basalt.exe + src\.venv
```

**Linux:**
```bash
./scripts/build-buckwell.sh --doctor   # Check prerequisites without building
./scripts/build-buckwell.sh            # Clones Basalt 7611a96c, applies patch, builds basalt + src/.venv
```

**Download the stock untouched model pack (`34.4 GB`)** from [`jesdga/Qwen4-35B-A3B-Basalt`](https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt):
```bash
hf download jesdga/Qwen4-35B-A3B-Basalt Qwen4-35B-A3B-NVFP4.basalt --local-dir models
```
*(Or download `Qwen4-35B-A3B-NVFP4.basalt` in your browser and place it under `models/`, or pass `-Model <path>` / `--model <path>`.)*

### 2. Launch (Auto-Detects Any RTX 50-Series GPU & RAM)

The launchers query `nvidia-smi`, CPU counts (logical processors on Linux), and system RAM to pick the right profile for your Blackwell card automatically (override anytime with `-GpuProfile auto|8gb|12gb|16gb|24gb|32gb` or preview flags with `-DryRun` / `--dry-run`):

| Auto-Detected Profile | Target RTX 50-Series / Blackwell Cards | Default Context | VRAM Reserve | Expert Adaptation (`--adapt`) | DFlash 2 Splits | CPU Workers |
|---|---|---:|---:|---|---:|---:|
| **`8gb`** | RTX 5060 / 5060 Laptop (8 GB) | `65,536` | `384 MiB` | `2 / 256` | `16` | `clamp(cores/2, 4..12)` |
| **`12gb`** | RTX 5070 / 5070 Ti Laptop (12 GB) | `524,288` | `256 MiB` (`512` tip for multi-turn 512K) | `2 / 256` | `16` | `clamp(cores/2, 4..12)` |
| **`16gb`** | RTX 5060 Ti 16 GB / 5070 Ti Desktop / 5080 (16 GB) | `524,288` | `384 MiB` | `2 / 256` | `24` | `clamp(cores/2, 4..10)` |
| **`24gb` / `32gb`** | RTX 5090 Laptop (24 GB) / RTX 5090 Desktop (32 GB) / RTX PRO Blackwell | `524,288` | `512 MiB` | **`0 / 0`** (adaptation off) | `32` | `2` |

The `32gb` preset also covers larger cards, including 96 GB. Its name does not impose a VRAM limit. Expert placement depends on free memory, the model and the context. Check the engine log on each machine. A dry run verifies launcher settings only.

```powershell
# Windows — auto-detects your Blackwell GPU & RAM:
.\buckwell.cmd start                   # Tier 2 (Default): Full 8/8 mode, strict verify
.\buckwell.cmd start -Balanced         # Tier 3 (alias -Turbo): Mild 5/8, zero VRAM bias, strict verify
.\buckwell.cmd start -Strict           # Tier 1: Closest-to-stock (dense_quant=0, 95.53% agreement)
.\buckwell.cmd start -Fast             # Tier 4 (alias -MaxSpeed): Opt-in lossy showcase mode
.\buckwell.cmd start -NoSpec           # Tier 0: No-speculation control (--spec 0)
.\buckwell.cmd start -DryRun           # Inspect auto-detected GPU profile & exact command
```

```bash
# Linux — same auto-detection & 5 tiers:
./scripts/start-qwen4.sh               # Tier 2 (Default): Full 8/8 mode
./scripts/start-qwen4.sh --balanced    # Tier 3: Mild 5/8, zero VRAM bias, strict verify
./scripts/start-qwen4.sh --strict      # Tier 1: Closest-to-stock (dense_quant=0)
./scripts/start-qwen4.sh --fast        # Tier 4: Opt-in lossy showcase mode
./scripts/start-qwen4.sh --nospec      # Tier 0: Pure kernel control (--spec 0)
```

### 3. Connect & Benchmark Your Own Card

Once running, Buckwell serves:
- **Built-in Web UI:** `http://127.0.0.1:8080`
- **OpenAI-compatible API** (Open WebUI, Cursor, Cline, Continue, Python `openai` SDK): `http://127.0.0.1:8080/v1` (model ID: `qwen4-35b-a3b`, any dummy API key)
- **Anthropic-compatible API** (Claude Code): `ANTHROPIC_BASE_URL=http://127.0.0.1:8080`

Quick smoke test (`curl`):
```bash
curl http://127.0.0.1:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"qwen4-35b-a3b","messages":[{"role":"user","content":"Hello!"}],"max_tokens":128}'
```

The live benchmark prints total generated tokens divided by total engine decode time as **Sustained**. **Task Mean** weights each prompt equally. The JSON report retains `mixed_mean` for the task mean and adds `sustained_tps`. The report labels its checks `validation: "static-v1"` and uses `checks_passed` instead of `strict_pass`. The Python check parses the answer for three top-level classes and an assert-bearing `run_tests()` definition. It never runs the answer. This checks structure, not behavior or correctness. The other four checks are also heuristics.

Run the **five-task benchmark with static checks and GPU clock logging** on your own card (in a second terminal while Buckwell is running):
```powershell
.\buckwell.cmd bench                   # Windows (or Linux: python3 scripts/bench-live.py)
```

Feedback and reproductions are welcome: open an issue or find me on X ([@fawnunwrap](https://x.com/fawnunwrap)).

## Credits

- Built on top of [**Basalt**](https://github.com/jesdga95/basalt) by [`jesdga95`](https://github.com/jesdga95).
- Model: stock **Qwen4-35B-A3B (NVFP4)** with **DFlash 2** speculative drafter.

## License

MIT, see [`LICENSE`](LICENSE). The patch is a derivative of Basalt, which is MIT licensed, and Basalt's copyright notice is included.
