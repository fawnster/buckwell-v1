#!/usr/bin/env python3
"""Benchmark any running Buckwell server on the 5-category suite + static checks + GPU clock telemetry.

Usage:
  python scripts/bench-live.py
  python scripts/bench-live.py --port 8080 --out my_gpu_result.json
"""
import argparse, json, math, os, subprocess, sys, threading, time, urllib.request
from pathlib import Path
from urllib.parse import urlsplit
from ipaddress import ip_address

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_qwen4_goal import BENCH_HTTP, PROMPTS, VALIDATION, check_task


def telemetry_id(index):
    """Use the same visible GPU index as the local Buckwell launchers."""
    if index < 0:
        raise ValueError("GPU index must be nonnegative.")
    visible = os.environ.get("CUDA_VISIBLE_DEVICES")
    if visible is None:
        return str(index)
    ids = [token.strip() for token in visible.split(",")]
    if index >= len(ids) or any(not token or token == "-1" for token in ids[:index + 1]):
        raise ValueError("GPU index is unavailable under CUDA_VISIBLE_DEVICES.")
    return ids[index]


def sample_gpu(stop_ev, samples, gpu_id=0):
    while not stop_ev.is_set():
        try:
            out = subprocess.check_output(
                ["nvidia-smi", f"--id={gpu_id}", "--query-gpu=name,memory.total,pstate,clocks.mem,clocks.sm,temperature.gpu,power.draw",
                 "--format=csv,noheader,nounits"],
                stderr=subprocess.DEVNULL, text=True, timeout=2,
            ).strip().splitlines()
            if out:
                parts = [p.strip() for p in out[0].split(",")]
                if len(parts) >= 7:
                    samples.append({
                        "name": parts[0],
                        "vram_mib": int(float(parts[1])),
                        "pstate": parts[2],
                        "mem_mhz": float(parts[3]),
                        "sm_mhz": float(parts[4]),
                        "temp_c": float(parts[5]),
                        "power_w": float(parts[6]) if parts[6] not in ("N/A", "[N/A]", "") else 0.0,
                    })
        except Exception:
            pass
        stop_ev.wait(0.5)


def chat_req(url, model, prompt, max_tokens):
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "stream": False,
        "chat_template_kwargs": {"enable_thinking": False},
        "reasoning_effort": "none",
    }
    req = urllib.request.Request(
        f"{url}/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with BENCH_HTTP.open(req, timeout=300) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    wall = time.perf_counter() - t0
    if data.get("error") is not None:
        raise ValueError("Engine reported an error")
    choice = data["choices"][0]
    text = choice["message"].get("content") or ""
    timings = data.get("timings") or {}
    usage = (data.get("usage") or {}).get("completion_tokens")
    count = timings.get("predicted_n")
    toks = count if count is not None else usage
    if type(toks) is not int or not 0 < toks <= max_tokens or (usage is not None and (type(usage) is not int or usage != toks)):
        raise ValueError("Missing or inconsistent completion token count")
    if choice.get("finish_reason") not in ("stop", "length"):
        raise ValueError("Incomplete response or engine error")
    ms = timings.get("predicted_ms")
    if type(ms) not in (int, float) or not math.isfinite(ms) or ms <= 0:
        ms = None
    return {
        "toks": toks,
        "decode_ms": ms,
        "tps": round(1000 * toks / ms, 1) if ms else None,
        "wall_s": round(wall, 2),
        "finish": choice.get("finish_reason", ""),
        "text": text,
    }


def rate(value):
    return "n/a" if value is None else f"{value:.1f}"


def sustained_tps(results):
    """Exclude warm-up and prefill. Do not substitute wall time for missing engine timings."""
    if not results or any(not row["decode_ms"] or row["decode_ms"] <= 0 for row in results.values()):
        return None
    tokens = sum(row["toks"] for row in results.values())
    seconds = sum(row["decode_ms"] for row in results.values()) / 1000.0
    return round(tokens / seconds, 1)


def require_model(base_url, model):
    """Verify the requested alias before sending any benchmark prompts."""
    with BENCH_HTTP.open(f"{base_url}/v1/models", timeout=5) as response:
        payload = json.load(response)
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError("Expected a model list from /v1/models.")
    ids = [item["id"] for item in payload["data"] if isinstance(item, dict)
           and isinstance(item.get("id"), str) and item["id"]]
    if not ids:
        raise ValueError("No models listed. Wait for the weights to load and retry.")
    if model not in ids:
        raise ValueError(f"Model {model!r} is unavailable. Select an exact ID with --model. "
                         f"Available models: {', '.join(ids)}")


def benchmark_url(value, allow_remote=False):
    """Accept only an HTTP(S) origin. Never include the submitted URL in errors."""
    try:
        parts = urlsplit(value)
        host, port = parts.hostname, parts.port
        if (not host or parts.scheme not in ("http", "https") or parts.username is not None
                or parts.path not in ("", "/") or parts.query or parts.fragment or port == 0
                or any(c in value for c in ("@", "\\", "%", "?", "#"))
                or any(ord(c) <= 32 or ord(c) == 127 for c in value)):
            raise ValueError
    except ValueError:
        raise ValueError("Use an HTTP(S) server origin without credentials, path or query") from None
    if host == "localhost":
        host = "127.0.0.1"
    try:
        local = ip_address(host).is_loopback
    except ValueError:
        local = False
    if not local and not allow_remote:
        raise ValueError("Non-loopback benchmark servers require --allow-remote")
    address = f"[{host}]" if ":" in host else host
    return f"{parts.scheme}://{address}" + (f":{port}" if port is not None else "")


def main():
    ap = argparse.ArgumentParser(description="Benchmark a running Buckwell server on the 5-category suite.")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--url", default="")
    ap.add_argument("--allow-remote", action="store_true", help="Send benchmark prompts to an explicit non-loopback server")
    ap.add_argument("--model", default="qwen4-35b-a3b")
    ap.add_argument("--gpu", type=int, default=0, help="Local GPU index within CUDA_VISIBLE_DEVICES")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    try:
        base_url = benchmark_url(args.url or f"http://127.0.0.1:{args.port}", args.allow_remote)
    except ValueError as exc:
        ap.error(str(exc))
    try:
        require_model(base_url, args.model)
    except OSError:
        sys.exit("Cannot reach the benchmark server. Check the URL and port.")
    except ValueError as exc:
        sys.exit("Cannot verify the requested model. Check --model and server readiness.")

    print("Static checks only: generated Python is not executed or tested for correctness.")
    print("Benchmarking the selected model ...", flush=True)
    try:
        wu = chat_req(base_url, args.model, "Explain why the sky changes color at sunset in two short paragraphs.", 144)
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        sys.exit("Warm-up failed. Check that the server has loaded the model.")
    print(f"  warmup      : {wu['toks']:4d} tok  {rate(wu['tps']):>6} tok/s", flush=True)

    stop_ev = threading.Event()
    samples = []
    th = None
    try:
        device = telemetry_id(args.gpu)
    except ValueError as exc:
        print(f"Skipping GPU telemetry. {exc}", file=sys.stderr)
    else:
        th = threading.Thread(target=sample_gpu, args=(stop_ev, samples, device), daemon=True)
        th.start()
    results = {}
    try:
        for name, prompt, max_tok in PROMPTS:
            r = chat_req(base_url, args.model, prompt, max_tok)
            passed = r["finish"] == "stop" and r["toks"] < max_tok and bool(check_task(name, r["text"]))
            results[name] = {
                "decode_ms": r["decode_ms"], "toks": r["toks"], "tps": r["tps"], "wall_s": r["wall_s"],
                "finish": r["finish"], "pass": passed,
            }
            print(f"  {name:11s} : {r['toks']:4d} tok  {rate(r['tps']):>6} tok/s  end={r['finish']:6s}  pass={'PASS' if passed else 'FAIL'}", flush=True)
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        sys.exit(f"Benchmark incomplete at {name}. No aggregate written.")
    finally:
        stop_ev.set()
        if th is not None:
            th.join(timeout=2)

    mixed_mean = (round(sum(v["tps"] for v in results.values()) / len(results), 1)
                  if all(v["tps"] is not None for v in results.values()) else None)
    n_pass = sum(1 for v in results.values() if v["pass"])
    gpu_summary = {}
    if samples:
        gpu_summary = {
            "gpu": samples[0]["name"],
            "vram_mib": samples[0]["vram_mib"],
            "mem_mhz_avg": round(sum(s["mem_mhz"] for s in samples) / len(samples), 0),
            "sm_mhz_avg": round(sum(s["sm_mhz"] for s in samples) / len(samples), 0),
            "pstates": sorted(set(s["pstate"] for s in samples)),
            "temp_c_max": max(s["temp_c"] for s in samples),
            "power_w_avg": round(sum(s["power_w"] for s in samples) / len(samples), 1),
        }

    print("\n================ BUCKWELL 5-CATEGORY BENCHMARK SUMMARY ================")
    if gpu_summary:
        print(f"GPU         : {gpu_summary['gpu']} ({gpu_summary['vram_mib']} MiB)")
        print(f"Clocks      : mem={gpu_summary['mem_mhz_avg']:.0f} MHz avg, SM={gpu_summary['sm_mhz_avg']:.0f} MHz, "
              f"P-states={gpu_summary['pstates']}, max_temp={gpu_summary['temp_c_max']:.0f} C, avg_power={gpu_summary['power_w_avg']:.1f} W")
    sustained = sustained_tps(results)
    if sustained is None:
        print("Sustained   : unavailable (missing engine timings)")
    else:
        print(f"Sustained   : {sustained:.1f} tok/s across all generated tokens")
    print(f"Task Mean   : {rate(mixed_mean)} tok/s  ({n_pass}/5 static checks)")
    print("Per-Task    : " + " | ".join(f"{name}={rate(row['tps'])}" for name, row in results.items()))
    print("=======================================================================")

    if args.out:
        out_obj = {"sustained_tps": sustained, "mixed_mean": mixed_mean, "validation": VALIDATION, "checks_passed": f"{n_pass}/5", "gpu": gpu_summary, "results": results}
        Path(args.out).write_text(json.dumps(out_obj, indent=2), encoding="utf-8")
        print(f"Saved JSON report to {args.out}")


if __name__ == "__main__":
    main()
