import argparse, json, os, statistics, subprocess, sys, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "logs/2026-12-11"))
import bench_qwen4_goal as B
import run_audit_suite as R

OUT_DIR = ROOT / "audit-output" / "2026-12-12" / "ablation_3x"
OUT_DIR.mkdir(parents=True, exist_ok=True)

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

def make_args(bin_is_stock: bool, ov: dict, workers: int, reserve: int, affinity: str):
    args = list(R.BASE_ARGS_NOSKIP)
    args[args.index("--pool-workers") + 1] = str(workers)
    args[args.index("--adapt-every") + 1] = "2"
    args[args.index("--adapt-swaps") + 1] = "256"
    args[args.index("--vram-reserve-mib") + 1] = str(reserve)
    if affinity:
        args += ["--pool-affinity", affinity]
    if not bin_is_stock:
        full_ov = dict(FULL8_BASE_OV)
        full_ov.update(ov)
        args += ["--exp", R.patch_exp(R.EXP_FAST, full_ov)]
    else:
        # Stock Basalt v0.7.0: clean 8/8 args (no custom C102 exp flags)
        args += ["--exp", "pool_spin_us=0"]
    return args

def run_one(tag: str, bin_p: Path, cwd_p: Path, args: list[str]):
    srv_log = OUT_DIR / f"{tag}.server.log"
    out_json = OUT_DIR / f"{tag}.json"
    print(f"\n--- [{tag}] ---", flush=True)
    proc, lf = R.start_srv(bin_p, cwd_p, args, srv_log)
    samples = []
    stop_ev = threading.Event()
    sampler = None
    rows = []
    try:
        w = B.run_stream("Write a short Python function quicksort(arr) and test it.", max_tokens=160, temp=0.0)
        print(f"  [warmup] tg={w['tg']} tps={w['tps']:.1f} ttft={w['ttft']:.2f}s", flush=True)
        sampler = B.start_gpu_sampler(samples, stop_ev)
        for name, prompt, mt in B.PROMPTS:
            r = B.run_stream(prompt, max_tokens=mt, temp=0.0)
            sc = r["finish"] == "stop" and r["tg"] < mt and B.check_task(name, r["text"])  # static-v1, not the archived executable grader
            rows.append({
                "name": name, "tg": r["tg"], "client_tps": r["tps"],
                "ttft": r["ttft"], "pass": int(sc), "text": r["text"],
            })
        stop_ev.set()
        if sampler:
            sampler.join(timeout=2)
    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except Exception: proc.kill()
        lf.close()

    s1 = B.parse_s1_lines(srv_log)
    # Match last len(B.PROMPTS) s1 lines
    s1_bench = s1[-len(rows):] if len(s1) >= len(rows) else []
    tot_tg = 0
    tot_s = 0.0
    for i, row in enumerate(rows):
        if i < len(s1_bench):
            row["tps"] = s1_bench[i]["tps"]
            row["acc"] = s1_bench[i]["acc"]
            row["dl"] = s1_bench[i]["dl"]
            row["hit"] = s1_bench[i]["hit"]
            row["pcie"] = s1_bench[i]["pcie"]
            row["tg_srv"] = s1_bench[i]["tg"]
        else:
            row["tps"] = row["client_tps"]
            row["tg_srv"] = row["tg"]
        tot_tg += row["tg_srv"]
        tot_s += row["tg_srv"] / max(row["tps"], 1e-6)
        print(f"  [{row['name']:11s}] tg={row['tg_srv']:4d} tps={row['tps']:6.1f} acc={B.metric(row.get('acc'), 1, '%')} dl={B.metric(row.get('dl'), 2)} hit={B.metric(row.get('hit'), 1, '%')} pass={row['pass']}", flush=True)

    sustained = tot_tg / max(tot_s, 1e-6)
    pstates = sorted(set(s["pstate"] for s in samples))
    mems = [s["mem"] for s in samples]
    grs = [s["gr"] for s in samples]
    pwrs = [s["pwr"] for s in samples]
    temps = [s["temp"] for s in samples]
    gpu = {
        "pstates": pstates,
        "mem_avg": round(statistics.mean(mems), 1) if mems else 0.0,
        "mem_min": round(min(mems), 1) if mems else 0.0,
        "mem_max": round(max(mems), 1) if mems else 0.0,
        "gr_avg": round(statistics.mean(grs), 1) if grs else 0.0,
        "pwr_avg": round(statistics.mean(pwrs), 1) if pwrs else 0.0,
        "temp_avg": round(statistics.mean(temps), 1) if temps else 0.0,
        "n_samples": len(samples),
    }
    pass_cnt = sum(r["pass"] for r in rows)
    res = {
        "validation": B.VALIDATION, "tag": tag, "sustained_tps": round(sustained, 2), "pass": pass_cnt,
        "gpu": gpu, "rows": rows, "args": args,
    }
    out_json.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"  >>> [{tag}] sustained={sustained:.1f} tok/s | {B.VALIDATION} checks={pass_cnt}/5 | P={','.join(pstates)} mem={gpu['mem_avg']:.0f}MHz ({gpu['mem_min']:.0f}-{gpu['mem_max']:.0f}) pwr={gpu['pwr_avg']:.1f}W", flush=True)
    return res

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--launches", type=int, default=3)
    ap.add_argument("--extra-exp", default="", help="k=v,k=v applied to all non-stock configs (e.g. w8v_fb_margin_tenth=25)")
    ap.add_argument("--only", default="", help="comma-separated subset of config keys")
    ap.add_argument("--stock-workers", type=int, default=3, help="Stock Basalt pool-workers to match P0/P2 memory clock without P4 drop")
    a = ap.parse_args()

    extra = {}
    if a.extra_exp.strip():
        for item in a.extra_exp.split(","):
            if "=" in item:
                k, v = item.split("=", 1)
                extra[k.strip()] = v.strip()

    configs = [
        ("stock", True, {}, a.stock_workers, 384, "p-cores"),
        ("default_full8", False, {}, 6, 256, "p-cores"),
        ("a_dense_quant0", False, {"dense_quant": "0"}, 6, 256, "p-cores"),
        ("b_w8v_1bit0", False, {"w8v_1bit": "0", "w8v_fb_and": "0", "w8v_fb_margin_tenth": "0", "w8v_fb_gap_tenth": "0"}, 6, 256, "p-cores"),
        ("b2_w8a8_vhead0", False, {"w8v_1bit": "0", "w8a8_vhead": "0", "w8v_fb_and": "0", "w8v_fb_margin_tenth": "0", "w8v_fb_gap_tenth": "0"}, 6, 256, "p-cores"),
        ("c_w8v_k48_d40", False, {"w8v_keep": "48", "w8v_delta_tenth": "40"}, 6, 256, "p-cores"),
        ("d_tc0_rm32_0", False, {"qsa_nvfp4_tc": "0", "wgemm_nvfp4_rm32": "0"}, 6, 256, "p-cores"),
        ("e_all_off", False, {"dense_quant": "0", "w8v_1bit": "0", "w8a8_vhead": "0", "w8v_fb_and": "0", "w8v_fb_margin_tenth": "0", "w8v_fb_gap_tenth": "0", "qsa_nvfp4_tc": "0", "wgemm_nvfp4_rm32": "0"}, 6, 256, "p-cores"),
    ]
    if a.only.strip():
        want = set(x.strip() for x in a.only.split(","))
        configs = [c for c in configs if c[0] in want]

    summary_path = OUT_DIR / "ablation_summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
    for key, is_stock, ov, w, res_mib, aff in configs:
        eff_ov = dict(extra)
        eff_ov.update(ov)
        if key == "b_w8v_1bit0" or key == "b2_w8a8_vhead0" or key == "e_all_off":
            # Don't override explicit ablation flags with extra_exp
            eff_ov.update(ov)
        runs = []
        for run_idx in range(1, a.launches + 1):
            tag = f"{key}_r{run_idx}"
            args = make_args(is_stock, eff_ov, w, res_mib, aff)
            bin_p = R.STOCK_BIN if is_stock else R.C102_BIN
            cwd_p = R.STOCK_CWD if is_stock else R.C102_CWD
            r = run_one(tag, bin_p, cwd_p, args)
            runs.append(r)
            time.sleep(2.5)
        cats = {}
        for name, _, _ in B.PROMPTS:
            vals = [next(x["tps"] for x in rr["rows"] if x["name"] == name) for rr in runs]
            cats[name] = {"mean": round(statistics.mean(vals), 1), "median": round(statistics.median(vals), 1), "runs": [round(v, 1) for v in vals]}
        s_vals = [rr["sustained_tps"] for rr in runs]
        m_vals = [rr["gpu"]["mem_avg"] for rr in runs]
        summary[key] = {
            "validation": B.VALIDATION,
            "sustained_mean": round(statistics.mean(s_vals), 1),
            "sustained_median": round(statistics.median(s_vals), 1),
            "sustained_runs": s_vals,
            "passes": [rr["pass"] for rr in runs],
            "mem_avg_mhz": round(statistics.mean(m_vals), 1),
            "pstates": sorted(set(p for rr in runs for p in rr["gpu"]["pstates"])),
            "categories": cats,
        }
        (OUT_DIR / "ablation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n================ ABLATION 3x SUMMARY ================", flush=True)
    for k, v in summary.items():
        c = v["categories"]
        print(f"{k:16s} | mix={v['sustained_mean']:5.1f} {v['sustained_runs']} | "
              f"lib={c['code_lib']['mean']:5.1f} svg={c['code_svg']['mean']:5.1f} "
              f"json={c['json_struct']['mean']:5.1f} math={c['math_reason']['mean']:5.1f} "
              f"prose={c['prose_tech']['mean']:5.1f} | {B.VALIDATION} checks={v['passes']} | P={','.join(v['pstates'])} mem={v['mem_avg_mhz']:.0f}MHz", flush=True)

if __name__ == "__main__":
    main()
