import json, os, re, subprocess, sys, threading, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT / "scripts"))
import bench_qwen4_goal as B

LOG_DIR = ROOT / "audit-output" / "2026-12-11"
LOG_DIR.mkdir(parents=True, exist_ok=True)

C102_BIN = (ROOT / "src/bin/basalt.exe")
C102_CWD = (ROOT / "src")
STOCK_BIN = (ROOT / "engine/basalt-v0.7.0-windows-x64/bin/basalt.exe")
STOCK_CWD = (ROOT / "engine/basalt-v0.7.0-windows-x64")

# Exact start-qwen4.ps1 -MaxSpeed --exp flags
EXP_FAST = ",".join([
    "hc_pf_next=1,head_pf=24,head_pf_vproxy=1,qsa_kv_after_q=1,gu_rows2=1,dense_quant=12,hc_nvfp4=1,df2_nvfp4=1",
    "df2_conv_fp8=1,df2_conv_nvfp4=0,df2_attn_wide=1,df2_head_vproxy=0,spec_row_slope_milli=50",
    "sh_tc=1,ple_dev=1,ple_side_ar=1,router_rb4=1,w8v_1bit=1,w8v_tmax=1,w8v_fast_argmax=1",
    "df2_vocab_cap=16384,df2_head_q4=1,df2_head_q4_db=1,df2_sel_vram=1,router_lf=0,relax_curve=0",
    "gdn_nvfp4=0,qsa_nvfp4=1,sh_nvfp4=1,sh_gate_fuse=1,router_fp8=1,router_fp8_sk4=1",
    "dm_tile_f16=5,dm_down_mode=7,dm_combine_skip=1,df2_overlap=1,hc_down_lf=1,dm_solo_stage=1",
    "dm_zero_skip=1,dm_zero_skip_perlayer=1,skip_batch_graphs_solo=1,cache_slots_cap=5020",
    "relax_noloop=1,relax_noloop_n=4,hc_1wave=0,hc_fused_1launch=1,hc_up_tma=1,hc_pf_wdown2=1,hc_pf_wup=2",
    "df2_attn_fused=3,df2_attn_ntl4_w8=1,df2_attn_ntl4_splits=16,df2_attn_fused_splits=5,df2_attn_splits=11",
    "df2_attn_ntl4=1,df2_attn_merge_2d=1,df2_mapped_out=1,wgemm_nvfp4_st3=1,mid_out_db=1,mid_out_force=1",
    "mid_rec_z=2,mid_rec_flags=1,mid_pad_smem=1,mid_db_red=1,mid_early_st=1,df2_conv_fuse=2",
    "dm_ring_fork=1,router_dm_fuse=1,router_dm_sk=2,qsa_merge_fuse=1,pool_umwait=2,host_umwait=1,pool_spin_us=0",
    "sfx_hybrid_joint_milli=100,sfx_hybrid_match=4,sfx_skip_match=8,sfx_skip_min_k=6,sfx_skip_rate_milli=800",
    "route_min_keep=3,route_edge_keep=4,route_edge_layers=5,route_win_mass_milli=250",
    "route_miss_max_w_milli=180,route_edge_miss_max_w_milli=0,q4_ubtree=0,q4_vram_bonus_milli=160",
    "q4_edge_vram_bonus_milli=0,q4_vram_tail_bonus_milli=300,q4_edge_vram_tail_bonus_milli=0",
    "relax_minp_milli=200,relax_minp_lo_milli=140,relax_ent_gap_tenth=18,relax_max_win=5",
    "route_topp_milli=860,route_hard_min=2,route_edge_hard_min=4,route_edge_topp_milli=0",
    "head_i8_host=0",
    "w8v_keep=16,w8v_delta_tenth=32,qsa_nvfp4_tc=1,wgemm_nvfp4_rm32=2560,wgemm_rks_full=1",
])

def patch_exp(base, ov):
    kv = dict(x.split("=", 1) for x in base.split(",") if "=" in x)
    kv.update(ov)
    return ",".join(f"{k}={v}" for k, v in kv.items())

EXP_NOSKIP = patch_exp(EXP_FAST, {
    "relax_minp_milli": "0",
    "relax_minp_lo_milli": "0",
})

EXP_GARG732 = patch_exp(EXP_FAST, {
    "sfx_skip_match": "5",
    "sfx_skip_min_k": "5",
    "sfx_skip_rate_milli": "550",
    "sfx_hybrid_match": "3",
    "sfx_hybrid_joint_milli": "80",
})

BASE_ARGS_FAST = [
    "--max-context", "524288", "--kv", "nvfp4", "--vram-reserve-mib", "384",
    "--ram-reserve-mib", "2048", "--checkpoint-pool-mib", "256", "--drafter", "dflash2",
    "--ple-row-cache", "2097152", "--adapt-every", "8", "--adapt-swaps", "128",
    "--adapt-decay", "0.70", "--pool-workers", "3", "--prefill", "auto:8192",
    "--prefill-cpu-share", "0", "--route-tail-skip", "1", "--suffix-draft", "15",
    "--spec", "16",
]

BASE_ARGS_NOSKIP = [
    "--max-context", "524288", "--kv", "nvfp4", "--vram-reserve-mib", "384",
    "--ram-reserve-mib", "2048", "--checkpoint-pool-mib", "256", "--drafter", "dflash2",
    "--ple-row-cache", "2097152", "--adapt-every", "8", "--adapt-swaps", "128",
    "--adapt-decay", "0.70", "--pool-workers", "3", "--prefill", "auto:8192",
    "--prefill-cpu-share", "0", "--suffix-draft", "15", "--spec", "16",
]

def start_srv(bin_path, cwd_path, extra_args, log_path):
    B.require_free_port()
    env = os.environ.copy()
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    env["PYTHONUTF8"] = "1"
    cuda_bins = [
        r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.4\bin\x64",
        r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.4\bin",
        r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3\bin\x64",
        r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.0\bin\x64",
    ]
    cuda_bins = [p for p in cuda_bins if os.path.isdir(p)]
    env["PATH"] = ";".join([str(B.VENV_PY.parent)] + cuda_bins + [env.get("PATH", "")])
    cmd = [
        str(bin_path), "serve",
        "--model", str(B.PACK),
        "--python", str(B.VENV_PY),
        "--alias", "qwen4-35b-a3b",
        "--host", "127.0.0.1",
        "--port", "8080",
        "--gpu", "0",
        "--max-running", "1",
    ] + extra_args
    lf = open(log_path, "w", encoding="utf-8", errors="ignore")
    lf.write(f"# CMD: {' '.join(cmd)}\n# CWD: {cwd_path}\n")
    lf.flush()
    proc = subprocess.Popen(cmd, cwd=str(cwd_path), env=env, stdout=lf, stderr=subprocess.STDOUT, creationflags=0x00000080)
    if not B.wait_server(timeout=180) or proc.poll() is not None:
        proc.kill()
        lf.close()
        raise RuntimeError(f"Server failed to start for {log_path}")
    return proc, lf

def run_5prompt(tag, bin_path, cwd_path, extra_args):
    print(f"\n================ {tag} ================", flush=True)
    log_path = LOG_DIR / f"{tag}.server.log"
    ref_texts = {}
    if B.REF_FILE.exists():
        ref_data = json.loads(B.REF_FILE.read_text(encoding="utf-8"))
        for r in ref_data.get("rows", []):
            if isinstance(r.get("text"), str) and "name" in r:
                ref_texts[r["name"]] = r["text"]
    proc, lf = start_srv(bin_path, cwd_path, extra_args, log_path)
    samples = []
    stop_ev = threading.Event()
    sampler = None
    try:
        w = B.run_stream("Write a short Python function quicksort(arr) and test it.", max_tokens=160)
        print(f"  [warmup] tg={w['tg']} client_tps={w['tps']:.1f} ttft={w['ttft']:.2f}s", flush=True)
        sampler = B.start_gpu_sampler(samples, stop_ev)
        rows = []
        for name, prompt, mt in B.PROMPTS:
            r = B.run_stream(prompt, max_tokens=mt, logprobs=False, temp=0.0)
            sc = B.check_task(name, r["text"])  # static-v1, not the archived executable grader
            ex_eq = (ref_texts.get(name) == r["text"]) if name in ref_texts else None
            rows.append({
                "name": name, "tg": r["tg"], "gen": r["gen"], "client_tps": r["tps"],
                "ttft": r["ttft"], "pass": int(sc), "exact": ex_eq, "text": r["text"],
            })
        stop_ev.set()
        if sampler: sampler.join(timeout=2)
    finally:
        stop_ev.set()
        proc.terminate()
        try: proc.wait(timeout=5)
        except Exception: proc.kill()
        lf.close()

    s1 = B.parse_s1_lines(log_path)
    s1_tasks = s1[1:] if len(s1) == len(rows) + 1 else s1[-len(rows):]
    tot_tok = 0
    tot_srv_s = 0.0
    for i, row in enumerate(rows):
        srv = s1_tasks[i] if i < len(s1_tasks) else None
        if srv and srv["tps"] > 0:
            row["tg"] = srv["tg"]
            row["tps"] = srv["tps"]
            row["acc"] = srv["acc"]
            row["dl"] = srv["dl"]
            row["hit"] = srv["hit"]
            row["pcie"] = srv["pcie"]
            tot_tok += srv["tg"]
            tot_srv_s += srv["tg"] / srv["tps"]
        else:
            row["tps"] = row["client_tps"]
            row["acc"] = row["dl"] = row["hit"] = row["pcie"] = 0.0
            tot_tok += row["tg"]
            tot_srv_s += row["gen"]
        print(f"  [{row['name']:11s}] tg={row['tg']:4d}  tps={row['tps']:6.1f}  acc={row['acc']:4.1f}%  dl={row['dl']:4.2f}  hit={row['hit']:5.1f}%  pass={row['pass']} eq={int(row['exact']) if row['exact'] is not None else 'n/a'}", flush=True)
    sustained = tot_tok / max(1e-6, tot_srv_s)
    passed = sum(r["pass"] for r in rows)
    compared = sum(r["exact"] is not None for r in rows)
    eq_cnt = sum(r["exact"] is True for r in rows) if compared else None
    comparison = f"{eq_cnt}/{compared}" if compared else "n/a"
    active = [s for s in samples if s["util"] >= 80] or samples
    pstates = sorted(set(s["pstate"] for s in active)) if active else []
    avg_mem = sum(s["mem"] for s in active) / len(active) if active else 0
    print(f"  >>> SUMMARY [{tag}]: sustained={sustained:.1f} tok/s | {B.VALIDATION} checks={passed}/{len(rows)} | eq={comparison} | GPU {','.join(pstates)} mem={avg_mem:.0f}MHz", flush=True)
    out = {"validation": B.VALIDATION, "tag": tag, "sustained_tps": sustained, "pass": passed, "eq": eq_cnt, "compared": compared, "gpu_pstates": pstates, "gpu_mem_avg": avg_mem, "rows": rows}
    (LOG_DIR / f"{tag}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out

def stream_capture(prompt, max_tokens=14500):
    payload = {
        "model": "qwen4-35b-a3b",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "stream": True,
        "stream_options": {"include_usage": True},
        "chat_template_kwargs": {"enable_thinking": False},
        "reasoning_effort": "none",
    }
    req = urllib.request.Request(B.URL, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    first = None
    events = []
    usage = {}
    with urllib.request.urlopen(req, timeout=300) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"): continue
            data = line[5:].strip()
            if data == "[DONE]": break
            obj = json.loads(data)
            if obj.get("usage"): usage = obj["usage"]
            ch = obj.get("choices") or []
            if not ch: continue
            c = (ch[0].get("delta") or {}).get("content") or ""
            if c:
                now = time.perf_counter()
                if first is None: first = now
                events.append((now - t0, c))
    t1 = time.perf_counter()
    ttft = (first - t0) if first else (t1 - t0)
    gen = max(1e-6, (t1 - first) if first else 1e-6)
    tg = int(usage.get("completion_tokens", len(events)))
    text = "".join(c for _, c in events)
    ev = [(t - ttft, c) for t, c in events]
    c50 = sum(1 for t, _ in ev if t <= 0.50)
    min_60 = 9999.0
    max_60 = 0.0
    for fi in range(int(gen * 60) + 1):
        rt = fi / 60.0
        tps = (c50 / 0.50) if rt < 0.50 else (sum(1 for t, _ in ev if t <= rt) / rt)
        if tps < min_60: min_60 = tps
        if tps > max_60: max_60 = tps
    return {"ttft": ttft, "gen": gen, "tg": tg, "tps": tg / gen, "min_60": min_60, "max_60": max_60, "end_html": "</html>" in text.lower()}

def run_gargantua_732():
    print("\n================ 05_gargantua_732 ================", flush=True)
    cap = json.loads((ROOT / "gargantua_700_final_capture.json").read_text(encoding="utf-8"))
    prompt = cap["prompt"]
    log_path = LOG_DIR / "05_gargantua_732.server.log"
    proc, lf = start_srv(C102_BIN, C102_CWD, BASE_ARGS_FAST + ["--exp", EXP_GARG732], log_path)
    try:
        w_prompt = (
            "Output ONLY an inline SVG with 24 explicit lines of "
            "<ellipse class='ar' cx='960' cy='540' fill='none' stroke='url(#archGrad)' stroke-width='7' stroke-linecap='round' rx='...' ry='...' opacity='...'/> "
            "and 24 explicit lines of "
            "<path class='fd' fill='none' stroke='url(#doppler)' stroke-width='6.5' stroke-linecap='round' stroke-dasharray='260 65 130 50' d='M ... A ... 0 0 0 ...' opacity='...'/>."
        )
        w1 = B.run_stream(w_prompt, max_tokens=2200)
        w2 = B.run_stream(w_prompt, max_tokens=1200)
        print(f"  [warmup] w1={w1['tps']:.1f} w2={w2['tps']:.1f}", flush=True)
        time.sleep(9.0)
        samples = []
        stop_ev = threading.Event()
        th = B.start_gpu_sampler(samples, stop_ev)
        res = stream_capture(prompt, max_tokens=14500)
        stop_ev.set(); th.join(timeout=2)
        active = [s for s in samples if s["util"] >= 60] or samples
        avg_mem = sum(s["mem"] for s in active) / max(1, len(active))
        pstates = sorted(set(s["pstate"] for s in active))
        print(f"  tg={res['tg']} gen={res['gen']:.2f}s tps={res['tps']:.1f} min_60={res['min_60']:.2f} max_60={res['max_60']:.1f} ttft={res['ttft']:.2f}s end_html={res['end_html']} | GPU {pstates} mem={avg_mem:.0f}MHz", flush=True)
        res["gpu_pstates"] = pstates
        res["gpu_mem_avg"] = avg_mem
        (LOG_DIR / "05_gargantua_732.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except Exception: proc.kill()
        lf.close()
    for ln in log_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "s1 done" in ln:
            print("  LOG:", ln, flush=True)

if __name__ == "__main__":
    # 1) NO-SKIP MODE
    run_5prompt("01_no_skip_mode", C102_BIN, C102_CWD, BASE_ARGS_NOSKIP + ["--exp", EXP_NOSKIP])
    time.sleep(5.0)
    # 2) FAST MODE (unmodified -MaxSpeed)
    run_5prompt("02_fast_mode", C102_BIN, C102_CWD, BASE_ARGS_FAST + ["--exp", EXP_FAST])
    time.sleep(5.0)
    # 3) STOCK BASALT (unpatched upstream v0.7.0 with same flags as Run 2)
    run_5prompt("03_stock_basalt", STOCK_BIN, STOCK_CWD, BASE_ARGS_FAST + ["--exp", EXP_FAST])
    time.sleep(5.0)
    # 5) 732 GARGANTUA RERUN
    run_gargantua_732()
    print("\nALL AUDIT RUNS COMPLETE!", flush=True)
