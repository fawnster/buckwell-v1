import argparse, json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src/tools"))
from serve.engine.modelfile import ModelFile, tokenizer_files
from serve.server import tokenizer_of

BIN = ROOT / "src" / "bin" / "basalt.exe"
PACK = ROOT / "models" / "Qwen4-35B-A3B-NVFP4.basalt"
LOG_DIR = ROOT / "logs" / "2026-12-12"
OUTPUT_DIR = ROOT / "audit-output" / "2026-12-12"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
CHUNKS_FILE = OUTPUT_DIR / "w8v_100k_chunks.json"

def build_chunks():
    if CHUNKS_FILE.exists():
        return json.loads(CHUNKS_FILE.read_text(encoding="utf-8"))
    print("Loading Qwen4 tokenizer from .basalt...", flush=True)
    mf = ModelFile(str(PACK))
    tk = tokenizer_of(tokenizer_files(mf))
    texts = []
    # 1. Real prose & agent transcripts
    for p in sorted((LOG_DIR / "astra_l8_check").glob("*.json")):
        texts.append(p.read_text(encoding="utf-8", errors="ignore"))
    # 2. Real Markdown docs
    for p in sorted((ROOT / "src" / "docs").rglob("*.md")):
        texts.append(p.read_text(encoding="utf-8", errors="ignore"))
    # 3. Real Python scripts
    for p in sorted((ROOT / "src" / "serve").rglob("*.py")):
        texts.append(p.read_text(encoding="utf-8", errors="ignore"))
    # 4. Real C++/CUDA code
    for p in sorted((ROOT / "src" / "src" / "models" / "qwen4exp").rglob("*.cpp")):
        texts.append(p.read_text(encoding="utf-8", errors="ignore"))
    for p in sorted((ROOT / "src" / "src" / "models" / "qwen4exp").rglob("*.cu")):
        texts.append(p.read_text(encoding="utf-8", errors="ignore"))
    # 5. Real JSON benchmark outputs
    for p in sorted((ROOT / "logs" / "2026-12-11").glob("*.json")):
        texts.append(p.read_text(encoding="utf-8", errors="ignore"))

    all_ids = []
    for t in texts:
        if len(all_ids) >= 115000:
            break
        all_ids.extend(tk.encode(t[:24000]))
    print(f"Tokenized {len(all_ids):,} diverse real tokens", flush=True)
    assert len(all_ids) >= 106000, f"Only got {len(all_ids)} tokens"

    # Build chunks covering T=16, T=8, T=4, T=1 totaling >105,000 scored positions
    chunks = []
    pos = 0
    specs = [(23, 4098, 16), (2, 4098, 8), (1, 2050, 4), (1, 514, 1)]
    for count, length, ppl_t in specs:
        for _ in range(count):
            chunks.append({"ppl_t": ppl_t, "ids": all_ids[pos:pos + length]})
            pos += length
    total_scored = sum(len(c["ids"]) - 2 for c in chunks)
    print(f"Built {len(chunks)} chunks totaling {total_scored:,} scored decode positions", flush=True)
    CHUNKS_FILE.write_text(json.dumps(chunks), encoding="utf-8")
    return chunks

def run_audit(tag, w8v_keep, w8v_delta_tenth, fb_margin_tenth, fb_gap_tenth, fb_and=0):
    chunks = build_chunks()
    out_txt = OUTPUT_DIR / f"w8v_100k_{tag}.txt"
    out_err = OUTPUT_DIR / f"w8v_100k_{tag}.err"
    tmp_ppl = OUTPUT_DIR / f"_tmp_ppl_{tag}.tsv"
    if tmp_ppl.exists():
        tmp_ppl.unlink()

    exp = ",".join([
        "hc_pf_next=1,head_pf=24,head_pf_vproxy=1,qsa_kv_after_q=1,gu_rows2=1,dense_quant=12,hc_nvfp4=1,df2_nvfp4=1",
        "df2_conv_fp8=1,df2_conv_nvfp4=0,df2_attn_wide=1,df2_head_vproxy=0,spec_row_slope_milli=50",
        "sh_tc=1,ple_dev=1,ple_side_ar=1,router_rb4=1,w8v_1bit=1,w8v_tmax=1,w8v_fast_argmax=1",
        "df2_vocab_cap=16384,df2_head_q4=1,df2_head_q4_db=1,df2_sel_vram=1,router_lf=0,relax_curve=0",
        "gdn_nvfp4=0,qsa_nvfp4=1,sh_nvfp4=1,sh_gate_fuse=1,router_fp8=1,router_fp8_sk4=1",
        "dm_tile_f16=5,dm_down_mode=7,dm_combine_skip=1,df2_overlap=2,hc_down_lf=1,dm_solo_stage=0",
        "dm_zero_skip=1,dm_zero_skip_perlayer=1,skip_batch_graphs_solo=1,cache_slots_cap=0",
        "hc_1wave=0,hc_fused_1launch=1,hc_up_tma=1,hc_pf_wdown2=1,hc_pf_wup=2",
        "df2_attn_fused=3,df2_attn_ntl4_w8=1,df2_attn_ntl4_splits=16,df2_attn_fused_splits=5,df2_attn_splits=11",
        "df2_attn_ntl4=1,df2_attn_merge_2d=1,df2_mapped_out=1,wgemm_nvfp4_st3=1,mid_out_db=1,mid_out_force=1",
        "mid_rec_z=2,mid_rec_flags=1,mid_pad_smem=1,mid_db_red=1,mid_early_st=1,df2_conv_fuse=2",
        "dm_ring_fork=1,router_dm_fuse=1,router_dm_sk=2,qsa_merge_fuse=1,pool_umwait=2,host_umwait=1,pool_spin_us=0",
        "route_min_keep=8,route_edge_keep=8,route_edge_layers=5,route_win_mass_milli=0",
        "route_miss_max_w_milli=0,route_edge_miss_max_w_milli=0,route_topp_milli=0,route_hard_min=8,route_edge_hard_min=8,route_edge_topp_milli=0",
        "q4_ubtree=0,q4_vram_bonus_milli=0,q4_edge_vram_bonus_milli=0,q4_vram_tail_bonus_milli=0,q4_edge_vram_tail_bonus_milli=0",
        "relax_minp_milli=0,relax_minp_lo_milli=0,head_i8_host=0",
        "qsa_nvfp4_tc=1,wgemm_nvfp4_rm32=2560,wgemm_rks_full=1",
        f"w8v_keep={w8v_keep},w8v_delta_tenth={w8v_delta_tenth}",
        f"w8v_fb_margin_tenth={fb_margin_tenth},w8v_fb_gap_tenth={fb_gap_tenth},w8v_fb_and={fb_and},w8v_audit=1",
    ])

    cmd = [
        str(BIN), "--serve",
        "--model", str(PACK),
        "--gpu", "0",
        "--max-running", "1",
        "--max-context", "8192",
        "--kv", "nvfp4",
        "--vram-reserve-mib", "384",
        "--ram-reserve-mib", "2048",
        "--checkpoint-pool-mib", "256",
        "--ple-row-cache", "2097152",
        "--adapt-every", "2",
        "--adapt-swaps", "256",
        "--adapt-decay", "0.70",
        "--pool-workers", "6",
        "--pool-affinity", "p-cores",
        "--prefill", "auto:8192",
        "--prefill-cpu-share", "0",
        "--spec", "16",
        "--ppl-out", str(tmp_ppl),
        "--exp", exp,
    ]
    env = os.environ.copy()
    cuda_bin = r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.4\bin\x64"
    env["PATH"] = f"{cuda_bin};{env.get('PATH','')}"
    env["BASALT_W8V_AUDIT_FILE"] = str(out_txt)

    print(f"=== Running 100K+ w8v_1bit audit [{tag}] (keep={w8v_keep}, delta={w8v_delta_tenth/10:.1f}, fb_m={fb_margin_tenth/10:.1f}, fb_g={fb_gap_tenth/10:.1f}) ===", flush=True)
    t0 = time.perf_counter()
    with open(out_err, "w", encoding="utf-8") as ef:
        proc = subprocess.Popen(cmd, cwd=str(ROOT / "src"), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=ef, text=True, bufsize=1)
        try:
            for line in proc.stdout:
                if line.startswith("READY"):
                    print(f"Engine READY in {time.perf_counter()-t0:.1f}s", flush=True)
                    break
            else:
                raise RuntimeError(f"Engine did not print READY; see {out_err}")

            done_toks = 0
            for idx, ch in enumerate(chunks):
                ids_str = ",".join(str(x) for x in ch["ids"])
                req = f"GEN 1 temperature=0 score=1 score_top=1 ppl_t={ch['ppl_t']} {ids_str}\n"
                proc.stdin.write(req)
                proc.stdin.flush()
                for line in proc.stdout:
                    line = line.rstrip("\n")
                    if line.startswith("DONE"):
                        break
                    if line.startswith("ERR"):
                        raise RuntimeError(f"Chunk {idx} error: {line}")
                done_toks += len(ch["ids"]) - 2
                if (idx + 1) % 5 == 0 or idx == len(chunks) - 1:
                    print(f"  chunk {idx+1}/{len(chunks)} (ppl_t={ch['ppl_t']}): {done_toks:,} tokens audited ({time.perf_counter()-t0:.1f}s)", flush=True)

            proc.stdin.write("QUIT\n")
            proc.stdin.flush()
            proc.wait(timeout=60)
        finally:
            if proc.poll() is None:
                proc.kill()

    if tmp_ppl.exists():
        tmp_ppl.unlink()

    if out_txt.exists():
        print(f"\n=== AUDIT RESULT [{tag}] ({time.perf_counter()-t0:.1f}s) ===", flush=True)
        print(out_txt.read_text(encoding="utf-8"), flush=True)
    else:
        print(f"WARNING: {out_txt} not written! Tail of stderr:", flush=True)
        print("\n".join(out_err.read_text(encoding="utf-8", errors="ignore").splitlines()[-25:]), flush=True)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--keep", type=int, default=24)
    ap.add_argument("--delta", type=int, default=42)
    ap.add_argument("--fb-margin", type=int, default=0)
    ap.add_argument("--fb-gap", type=int, default=0)
    ap.add_argument("--fb-and", type=int, default=0)
    a = ap.parse_args()
    run_audit(a.tag, a.keep, a.delta, a.fb_margin, a.fb_gap, a.fb_and)
