import argparse, json, os, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "logs/2026-12-11"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src/tools"))
# Optional external audit fixtures for agent_tasks and repair_task.
if os.environ.get("BUCKWELL_EVIDENCE_DIR"):
    sys.path.append(os.environ["BUCKWELL_EVIDENCE_DIR"])

import bench_qwen4_goal as B
import run_audit_suite as R
from serve.engine.modelfile import ModelFile, tokenizer_files
from serve.server import tokenizer_of
import agent_tasks as AT
import repair_task as RT

AUDIT_DIR = ROOT / "audit-output" / "2026-12-12" / "teacher_audit"
AUDIT_DIR.mkdir(parents=True, exist_ok=True)
CORPUS_FILE = AUDIT_DIR / "stock_corpus.json"
PACK = ROOT / "models" / "Qwen4-35B-A3B-NVFP4.basalt"

FULL8_BASE_OV = {
    "relax_minp_milli": "0", "relax_minp_lo_milli": "0",
    "route_min_keep": "8", "route_edge_keep": "8", "route_hard_min": "8", "route_edge_hard_min": "8",
    "route_topp_milli": "0", "route_edge_topp_milli": "0",
    "route_miss_max_w_milli": "0", "route_edge_miss_max_w_milli": "0",
    "route_win_mass_milli": "0",
    "q4_vram_bonus_milli": "0", "q4_edge_vram_bonus_milli": "0",
    "q4_vram_tail_bonus_milli": "0", "q4_edge_vram_tail_bonus_milli": "0",
    "w8v_keep": "24", "w8v_delta_tenth": "42",
    "w8v_fb_and": "1", "w8v_fb_margin_tenth": "90", "w8v_fb_gap_tenth": "12",
    "qsa_nvfp4_tc": "1", "wgemm_nvfp4_rm32": "2560", "wgemm_rks_full": "1",
    "cache_slots_cap": "0", "pool_spin_us": "0",
    "sfx_skip_match": "5", "sfx_skip_min_k": "5", "sfx_skip_rate_milli": "550",
    "sfx_hybrid_match": "3", "sfx_hybrid_joint_milli": "80",
    "dm_solo_stage": "0", "df2_overlap": "2",
    "spec_row_slope_milli": "0", "df2_vocab_cap": "16384",
}

def chat_call(messages, max_tokens=2000, tools=None):
    payload = {
        "model": "qwen4-35b-a3b",
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "stream": False,
        "chat_template_kwargs": {"enable_thinking": False},
        "reasoning_effort": "none",
    }
    if tools:
        payload["tools"] = tools
    req = urllib.request.Request(
        "http://127.0.0.1:8080/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        return json.loads(resp.read().decode("utf-8"))

def format_qwen_prompt(messages):
    # Clean Qwen4 chat format matching Basalt's serve/models template (thinking disabled)
    parts = []
    for m in messages:
        role = m["role"]
        content = m.get("content") or ""
        if m.get("tool_calls"):
            tc_strs = []
            for tc in m["tool_calls"]:
                fn = tc["function"]
                tc_strs.append(f'<tool_call>\n{{"name": "{fn["name"]}", "arguments": {fn["arguments"]}}}\n</tool_call>')
            if content:
                content = content + "\n" + "\n".join(tc_strs)
            else:
                content = "\n".join(tc_strs)
        parts.append(f"<|im_start|>{role}\n{content}<|im_end|>\n")
    parts.append("<|im_start|>assistant\n<think>\n\n</think>\n\n")
    return "".join(parts)

def build_stock_corpus():
    if CORPUS_FILE.exists():
        data = json.loads(CORPUS_FILE.read_text(encoding="utf-8"))
        tot = sum(len(x["output_ids"]) for x in data["items"])
        if tot >= 20000:
            print(f"Using existing Stock corpus: {len(data['items'])} items, {tot:,} scored tokens", flush=True)
            return data

    print("Building Stock Basalt v0.7.0 output corpus (>= 20,000 tokens across prose, code, JSON, 3 agent tasks)...", flush=True)
    mf = ModelFile(str(PACK))
    tk = tokenizer_of(tokenizer_files(mf))

    stock_args = list(R.BASE_ARGS_NOSKIP)
    stock_args[stock_args.index("--pool-workers") + 1] = "3"
    stock_args[stock_args.index("--vram-reserve-mib") + 1] = "384"
    stock_args += ["--pool-affinity", "p-cores", "--exp", "pool_spin_us=0"]

    srv_log = AUDIT_DIR / "00_build_stock_corpus.server.log"
    proc, lf = R.start_srv(R.STOCK_BIN, R.STOCK_CWD, stock_args, srv_log)
    items = []
    try:
        # Wait /props
        for _ in range(90):
            try:
                with urllib.request.urlopen("http://127.0.0.1:8080/props", timeout=3) as r:
                    if r.status == 200: break
            except Exception:
                time.sleep(1.0)

        prompts = [
            # PROSE (~7,500 tokens)
            ("prose", "fiction", "Write an original 1,100-word literary short story set in a coastal lighthouse during a power grid outage. Include vivid sensory detail, quiet dialogue between two keepers, and a grounded ending.", 1800),
            ("prose", "editorial", "Write a 950-word newspaper editorial arguing why consumer laptops with unified memory or high-bandwidth local GPUs will reshape personal software privacy over the next five years. Use concrete trade-offs and counterarguments.", 1600),
            ("prose", "explanation", "Write a thorough 1,100-word technical explanation of how Mixture-of-Experts routing, KV cache quantization, and speculative decoding interact on a memory-bandwidth-limited GPU.", 1800),
            ("prose", "prose_tech", B.PROMPTS[4][1], 1000),
            ("prose", "systems_essay", "Write a 1,100-word engineering postmortem about a distributed caching regression caused by lock contention and cache stampede during a traffic spike, detailing detection, root cause, mitigation, and permanent architectural fixes.", 1800),

            # CODE (~7,000 tokens)
            ("code", "code_lib", B.PROMPTS[0][1], 1600),
            ("code", "code_svg", B.PROMPTS[1][1], 2400),
            ("code", "code_scheduler", "Write a complete, clean Python module implementing a priority-based async task scheduler with rate limiting, exponential backoff retries, circuit breaker state machine, and a comprehensive assert-based test suite.", 1800),
            ("code", "code_cuda_cpp", "Write a clean header-only C++20 lock-free SPSC ring buffer and memory arena allocator with alignment support, detailed comments explaining memory ordering (acquire/release), and a self-contained main() unit test suite.", 1800),

            # JSON (~6,000 tokens)
            ("json", "json_struct", B.PROMPTS[2][1], 2200),
            ("json", "json_telemetry", "Output ONLY a valid JSON object containing a 'cluster_name', 'timestamp', and a 'nodes' array of 20 GPU server node records, each with keys: node_id, gpu_model, vram_gb, pstate, mem_clock_mhz, core_clock_mhz, power_w, temp_c, utilization_pct, active_models (array of 2 strings), and health_status.", 2200),
            ("json", "json_api_spec", "Output ONLY a valid JSON object defining a REST API catalog with 15 endpoints under 'endpoints', each having keys: id, method, path, auth_required, rate_limit_rpm, request_fields (array of 3 objects with name, type, required), response_codes (array of ints), and summary.", 2200),
        ]

        for cat, name, prompt, mt in prompts:
            msgs = [{"role": "user", "content": prompt}]
            resp = chat_call(msgs, max_tokens=mt)
            text = (resp["choices"][0]["message"].get("content") or "")
            p_str = format_qwen_prompt(msgs)
            p_ids = tk.encode(p_str)
            o_ids = tk.encode(text)
            items.append({
                "category": cat, "name": name,
                "prompt_ids": p_ids, "output_ids": o_ids,
                "full_ids": p_ids + o_ids, "score_from": len(p_ids) - 1,
            })
            print(f"  [corpus {cat:5s}/{name:15s}] prompt={len(p_ids):4d} output={len(o_ids):4d}", flush=True)

        # 3 AGENT TASKS (Astra's exact 3 multi-step agentic tool tasks + detailed explanation turns)
        all_agent = AT.make_tasks(ROOT) + RT.make_tasks(ROOT)
        for task in all_agent:
            msgs = [{"role": "user", "content": task["prompt"]}]
            for turn in range(6):
                resp = chat_call(msgs, max_tokens=800, tools=task["tools"])
                msg = resp["choices"][0]["message"]
                p_str = format_qwen_prompt(msgs)
                # Render assistant output text (including any tool_calls)
                out_text = msg.get("content") or ""
                if msg.get("tool_calls"):
                    tc_parts = []
                    for tc in msg["tool_calls"]:
                        fn = tc["function"]
                        tc_parts.append(f'<tool_call>\n{{"name": "{fn["name"]}", "arguments": {fn["arguments"]}}}\n</tool_call>')
                    out_text = (out_text + "\n" + "\n".join(tc_parts)).strip()
                p_ids = tk.encode(p_str)
                o_ids = tk.encode(out_text)
                if len(o_ids) >= 2:
                    items.append({
                        "category": "agent", "name": f"{task['name']}_t{turn+1}",
                        "prompt_ids": p_ids, "output_ids": o_ids,
                        "full_ids": p_ids + o_ids, "score_from": len(p_ids) - 1,
                    })
                msgs.append(msg)
                if not msg.get("tool_calls"):
                    break
                for tc in msg["tool_calls"]:
                    fn = tc["function"]
                    try:
                        args_d = json.loads(fn["arguments"]) if isinstance(fn["arguments"], str) else fn["arguments"]
                    except Exception:
                        args_d = {}
                    res_str = task["invoke"](fn["name"], args_d)
                    msgs.append({"role": "tool", "tool_call_id": tc.get("id", "call_1"), "name": fn["name"], "content": str(res_str)})
            # Add one grounded follow-up diagnostic report turn per agent task so agent category has rich token volume
            msgs.append({"role": "user", "content": "Now write a detailed 450-word technical audit note documenting every tool call you made, the exact evidence retrieved from each step, and how to verify the result independently."})
            resp2 = chat_call(msgs, max_tokens=900)
            out2 = resp2["choices"][0]["message"].get("content") or ""
            p_str2 = format_qwen_prompt(msgs)
            p_ids2, o_ids2 = tk.encode(p_str2), tk.encode(out2)
            items.append({
                "category": "agent", "name": f"{task['name']}_audit_note",
                "prompt_ids": p_ids2, "output_ids": o_ids2,
                "full_ids": p_ids2 + o_ids2, "score_from": len(p_ids2) - 1,
            })
            agent_toks = sum(len(x["output_ids"]) for x in items if x["category"] == "agent" and x["name"].startswith(task["name"]))
            print(f"  [corpus agent/{task['name']:15s}] total_output={agent_toks:4d}", flush=True)
    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except Exception: proc.kill()
        lf.close()

    by_cat = {}
    for x in items:
        by_cat[x["category"]] = by_cat.get(x["category"], 0) + len(x["output_ids"])
    tot = sum(by_cat.values())
    print(f"Built Stock corpus: total={tot:,} scored tokens | by_cat={by_cat}", flush=True)
    assert tot >= 20000, f"Need >= 20,000 tokens, got {tot}"
    data = {"total_tokens": tot, "by_category": by_cat, "items": items}
    CORPUS_FILE.write_text(json.dumps(data), encoding="utf-8")
    return data

def score_config(tag, is_stock, ov, corpus_data):
    tsv_path = AUDIT_DIR / f"tf_{tag}.tsv"
    err_path = AUDIT_DIR / f"tf_{tag}.err"
    if tsv_path.exists():
        tsv_path.unlink()

    bin_p = R.STOCK_BIN if is_stock else R.C102_BIN
    cwd_p = R.STOCK_CWD if is_stock else R.C102_CWD

    cmd = [
        str(bin_p), "--serve",
        "--model", str(PACK),
        "--gpu", "0",
        "--max-running", "1",
        "--max-context", "8192",
        "--kv", "nvfp4",
        "--vram-reserve-mib", "384" if is_stock else "256",
        "--ram-reserve-mib", "2048",
        "--checkpoint-pool-mib", "256",
        "--ple-row-cache", "2097152",
        "--adapt-every", "2",
        "--adapt-swaps", "256",
        "--adapt-decay", "0.70",
        "--pool-workers", "3" if is_stock else "6",
        "--pool-affinity", "p-cores",
        "--prefill", "auto:8192",
        "--prefill-cpu-share", "0",
        "--spec", "16",
        "--ppl-out", str(tsv_path),
    ]
    if is_stock:
        cmd += ["--exp", "pool_spin_us=0"]
    else:
        full_ov = dict(FULL8_BASE_OV)
        full_ov.update(ov)
        cmd += ["--exp", R.patch_exp(R.EXP_FAST, full_ov)]

    env = os.environ.copy()
    cuda_bin = r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.4\bin\x64"
    env["PATH"] = f"{cuda_bin};{env.get('PATH','')}"

    print(f"\n=== Teacher-forcing [{tag}] ({corpus_data['total_tokens']:,} tokens) ===", flush=True)
    t0 = time.perf_counter()
    with open(err_path, "w", encoding="utf-8") as ef:
        proc = subprocess.Popen(cmd, cwd=str(cwd_p), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=ef, text=True, bufsize=1)
        try:
            for line in proc.stdout:
                if line.startswith("READY"):
                    break
            else:
                raise RuntimeError(f"[{tag}] Engine failed to print READY; see {err_path}")
            for idx, item in enumerate(corpus_data["items"]):
                ids_str = ",".join(str(x) for x in item["full_ids"])
                req = f"GEN 1 temperature=0 score={item['score_from']} score_top=20 ppl_t=8 {ids_str}\n"
                proc.stdin.write(req)
                proc.stdin.flush()
                for line in proc.stdout:
                    line = line.rstrip("\n")
                    if line.startswith("DONE"):
                        break
                    if line.startswith("ERR"):
                        raise RuntimeError(f"[{tag}] item {item['name']} error: {line}")
            proc.stdin.write("QUIT\n")
            proc.stdin.flush()
            proc.wait(timeout=60)
        finally:
            if proc.poll() is None:
                proc.kill()
    print(f"  [{tag}] finished in {time.perf_counter()-t0:.1f}s -> {tsv_path.name}", flush=True)
    return tsv_path

def parse_tsv(tsv_path: Path):
    rows = []
    with open(tsv_path, "r", encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 5:
                continue
            pos = int(parts[0])
            tgt = int(parts[1])
            lp_tgt = float(parts[2])
            # parts[4] is top1 id:lp
            top1_id_s, _, top1_lp_s = parts[4].partition(":")
            top1_id = int(top1_id_s)
            top1_lp = float(top1_lp_s)
            rows.append((pos, tgt, lp_tgt, top1_id, top1_lp))
    return rows

def compare_vs_stock(stock_rows, cand_rows, corpus_data):
    assert len(stock_rows) == len(cand_rows), f"Row mismatch: stock={len(stock_rows)} vs cand={len(cand_rows)}"
    # Build category index per row (note: each item scores len(output_ids) positions: score_from .. len(full_ids)-2)
    cats = []
    for item in corpus_data["items"]:
        n_scored = len(item["full_ids"]) - 1 - item["score_from"]
        cats.extend([item["category"]] * n_scored)
    assert len(cats) == len(stock_rows), f"Cat map mismatch: {len(cats)} vs {len(stock_rows)}"

    stats = {}
    for c in ["prose", "code", "json", "agent", "overall"]:
        stats[c] = {"n": 0, "agree": 0, "sum_abs_dlp": 0.0, "max_abs_dlp": 0.0}

    for i, ((p0, t0, lp0, top0, _), (p1, t1, lp1, top1, _)) in enumerate(zip(stock_rows, cand_rows)):
        assert p0 == p1 and t0 == t1, f"Alignment mismatch at row {i}: ({p0},{t0}) vs ({p1},{t1})"
        dlp = abs(lp1 - lp0)
        ag = 1 if top1 == top0 else 0
        for bucket in (cats[i], "overall"):
            st = stats[bucket]
            st["n"] += 1
            st["agree"] += ag
            st["sum_abs_dlp"] += dlp
            if dlp > st["max_abs_dlp"]:
                st["max_abs_dlp"] = dlp

    out = {}
    for k, st in stats.items():
        n = max(1, st["n"])
        out[k] = {
            "tokens": st["n"],
            "top1_agree_pct": round(100.0 * st["agree"] / n, 4),
            "top1_flips": st["n"] - st["agree"],
            "mean_abs_dlogp": round(st["sum_abs_dlp"] / n, 6),
            "max_abs_dlogp": round(st["max_abs_dlp"], 4),
        }
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--extra-exp", default="")
    ap.add_argument("--only", default="")
    a = ap.parse_args()

    extra = {}
    if a.extra_exp.strip():
        for item in a.extra_exp.split(","):
            if "=" in item:
                k, v = item.split("=", 1)
                extra[k.strip()] = v.strip()

    corpus_data = build_stock_corpus()

    configs = [
        ("stock", True, {}),
        ("default_full8", False, {}),
        ("a_dense_quant0", False, {"dense_quant": "0"}),
        ("b_w8v_1bit0", False, {"w8v_1bit": "0", "w8v_fb_and": "0", "w8v_fb_margin_tenth": "0", "w8v_fb_gap_tenth": "0"}),
        ("b2_w8a8_vhead0", False, {"w8v_1bit": "0", "w8a8_vhead": "0", "w8v_fb_and": "0", "w8v_fb_margin_tenth": "0", "w8v_fb_gap_tenth": "0"}),
        ("c_w8v_k48_d40", False, {"w8v_keep": "48", "w8v_delta_tenth": "40"}),
        ("d_tc0_rm32_0", False, {"qsa_nvfp4_tc": "0", "wgemm_nvfp4_rm32": "0"}),
        ("e_all_off", False, {"dense_quant": "0", "w8v_1bit": "0", "w8a8_vhead": "0", "w8v_fb_and": "0", "w8v_fb_margin_tenth": "0", "w8v_fb_gap_tenth": "0", "qsa_nvfp4_tc": "0", "wgemm_nvfp4_rm32": "0"}),
    ]
    if a.only.strip():
        want = set(x.strip() for x in a.only.split(","))
        configs = [c for c in configs if c[0] in want or c[0] == "stock"]

    tsvs = {}
    for key, is_stock, ov in configs:
        eff_ov = dict(extra)
        eff_ov.update(ov)
        tsv = AUDIT_DIR / f"tf_{key}.tsv"
        if key == "stock" and tsv.exists() and tsv.stat().st_size > 100000:
            print(f"Reusing existing stock reference TSV: {tsv}", flush=True)
            tsvs[key] = tsv
        else:
            tsvs[key] = score_config(key, is_stock, eff_ov, corpus_data)

    stock_rows = parse_tsv(tsvs["stock"])
    summary_path = AUDIT_DIR / "teacher_agreement_summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}

    print(f"\n================ TEACHER-FORCED AGREEMENT vs STOCK ({len(stock_rows):,} TOKENS) ================", flush=True)
    for key, is_stock, _ in configs:
        if key == "stock":
            continue
        cand_rows = parse_tsv(tsvs[key])
        res = compare_vs_stock(stock_rows, cand_rows, corpus_data)
        summary[key] = res
        o = res["overall"]
        print(f"{key:16s} | overall: agree={o['top1_agree_pct']:7.3f}% (flips={o['top1_flips']:5d}/{o['tokens']}) mean|dlp|={o['mean_abs_dlogp']:.5f} | "
              f"prose={res['prose']['top1_agree_pct']:6.2f}% code={res['code']['top1_agree_pct']:6.2f}% "
              f"json={res['json']['top1_agree_pct']:6.2f}% agent={res['agent']['top1_agree_pct']:6.2f}%", flush=True)

    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
