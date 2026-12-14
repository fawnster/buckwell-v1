# Start Buckwell

Buckwell runs Qwen4-35B-A3B locally on an NVIDIA Blackwell GPU. The default profile uses all eight routed experts. Start with the default and wait for the server to report that the weights have loaded.

> [!NOTE]
> Extract v1.1.0 into a fresh folder and rebuild. A previous Buckwell build may have an older patch. On the 16 GB profile, Fast and NoSpec now reserve 768 MiB by default; other modes reserve 384 MiB. A manual override wins. The added headroom can reduce the number of resident experts. It is not a guarantee against memory pressure.

## 1. Check your setup

Open a terminal in the folder containing `buckwell.cmd`. If you downloaded a ZIP, extract it into a new folder first. Keep any working installation separate.

| Requirement | Windows | Linux x86-64 |
|---|---|---|
| GPU | RTX 50-series with an NVIDIA driver supporting CUDA 13 | Same |
| Build tools | Visual Studio 2022 C++ Build Tools, CUDA Toolkit 13+, CMake 3.24+, Git | Bash 5+, GCC and G++ 13+, CUDA Toolkit 13+, CMake 3.24+, Git |
| Python | Python 3.12 or newer on PATH or available through `py -3` | Python 3.12 or newer with venv support |
| Storage | About 34.4 GB for the NVFP4 file plus space for source, toolchain and build | Same |

For Linux on the RTX PRO 6000 Blackwell, prefer CUDA Toolkit 13.4. The [earlier 96 GB tests](benchmarks/README.md#linux-startup-and-cuda-version) found that builds with CUDA 13.0.88 could load the model and still produce incorrect answers. After the model loads, check an answer and a streamed follow-up.

The reference machine had 12 GB of VRAM and 32 GB of system RAM. On smaller cards, free RAM matters because the engine can keep experts in host memory. Other profiles are starting points.

| Step | Windows PowerShell | Linux Bash |
|---|---|---|
| Check tools | `.\buckwell.cmd doctor` | `./scripts/build-buckwell.sh --doctor` |
| Build | `.\buckwell.cmd build` | `./scripts/build-buckwell.sh` |
| Preview settings | `.\buckwell.cmd start -DryRun` | `./scripts/start-qwen4.sh --dry-run` |
| Start | `.\buckwell.cmd start` | `./scripts/start-qwen4.sh` |

Linux checks both compilers. To select versioned tools, set `export CC=gcc-13 CXX=g++-13` before doctor and build, using a fresh build directory. Windows uses only this folder’s `src\bin\basalt.exe` unless you specify `-SrcDir`.

Both default builds verify the [release patch SHA-256](STABILITY.md#engine-patch-versions) before compiling. Linux needs `sha256sum` or `shasum`. If the hash differs, extract the release into a clean folder instead of copying files over an earlier version.

A missing binary or model is expected on the first check. Resolve any missing build tools before building. The build fetches the pinned Basalt source and creates a Python environment in `src/.venv`. Keep the terminal open while CUDA compiles.

**Multiple GPUs** — Choose the card with `-Gpu 1` on Windows or `--gpu 1` on Linux to select the second visible device. If `CUDA_VISIBLE_DEVICES=2,3`, index 1 selects physical GPU 3. On Windows, pass the same index to `doctor` and `start`. The Windows doctor returns a failure code for an unverified or incompatible GPU. The build can still run without a local GPU.

**Laptops and WSL** — Check the GPU and host RAM printed by the preview. WSL can see less RAM than Windows. A 12 GB profile on a 16 GB host may page heavily. A preview checks settings only. Confirm that the weights load and the first answer completes.

**Using a custom source folder?** Add `-SrcDir "D:\Buckwell builds\src"` on Windows or `--src "/data/Buckwell builds/src"` on Linux to each doctor, build and start command. Use the same folder each time so the launcher finds the matching executable and Python environment. Rebuilding keeps the CMake generator already selected for that folder, even if you install Ninja later.

## 2. Select the model

**Already have the file?** Reuse it in place. Pass `-Model "D:\Models\Qwen4-35B-A3B-NVFP4.basalt"` on Windows or `--model "/data/models/Qwen4-35B-A3B-NVFP4.basalt"` on Linux after the start command. Relative paths are resolved from the directory you run the command in. On Windows, doctor and start both accept `-Model`. If you omit it, they check `models` in the Buckwell folder first, then `models` one level up.

**First download?** Save [Qwen4-35B-A3B-NVFP4.basalt](https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt/tree/fde27ca96fb02865c677d689a453ae23e826ddfb) in the `models` directory next to `scripts`. With the Hugging Face CLI installed, run this in the Buckwell folder.

```sh
hf download jesdga/Qwen4-35B-A3B-Basalt Qwen4-35B-A3B-NVFP4.basalt --revision fde27ca96fb02865c677d689a453ae23e826ddfb --local-dir models
```

**Verify the download before first use.** Run `python scripts/check-runtime.py --verify-model models/Qwen4-35B-A3B-NVFP4.basalt` (use `python3` on Linux or `py -3` on Windows). This reads all 34,384,266,513 bytes and checks SHA-256 `09bc931b1a7b8e2544fcc2b9d8c567f72e778fd4b4cbad0d7c21f7a74e3d07c0`. If verification fails, do not launch. Check the revision and download the file again. Normal startup checks the header and size, not the full hash.

## 3. Confirm the first launch

Run the preview and check the GPU name, profile, context and port. Then run the start command. The server can print `ready` and list a model while the engine is still loading. Wait for the line starting with `[server] weights  loaded`, open [the local UI](http://127.0.0.1:8080/) and send a short prompt. The OpenAI-compatible endpoint is `http://127.0.0.1:8080/v1`. End the session with Ctrl+C.

## If startup stops

| Message or symptom | Next step |
|---|---|
| Python is too old | Check which Python the doctor selected. Install 3.12+ and move an old `src/.venv` aside before rebuilding. |
| Missing `ensurepip` or `pip` | On Debian or Ubuntu, install the versioned package named by the doctor, such as `python3.13-venv` for Python 3.13. If an existing `.venv` lacks `pip`, move that environment aside and rebuild. |
| Cannot verify GPU | Run `nvidia-smi` and verify the GPU index. If the driver works and the query is unavailable, specify the real size with `-GpuProfile 12gb` or `--gpu-profile 12gb`. A dry run may use a clearly labeled example. |
| Existing source differs | Keep your working copy. Build in a fresh Buckwell folder or move the old `src` directory aside. The builder will leave conflicting sources alone. |
| Model pack not found | Check the file name and quote any path containing spaces. Use the model option above to reuse an existing copy. |
| Invalid model header or incomplete model | Check that the file is the actual model, then resume or repeat the download. Startup checks the header and declared length. Verify SHA-256 separately to catch other corruption. |
| Address already in use | Choose another port with `-Port 8081` or `--port 8081`. Use that port in your client too. |
| Little free VRAM or a stall | Close other GPU-heavy applications. For long multi-turn runs on a 12 GB Windows GPU, the logged 512K test used `-VramReserveMib 512`. This is an optional override. |

## Benchmark a running server

In a second terminal, run `.\buckwell.cmd bench` on Windows or `python3 scripts/bench-live.py` on Linux. Generated Python is parsed, never run. The `static-v1` checks measure structure, not correctness. Use `--out results.json` for a report with `checks_passed` rather than the old `strict_pass` score.

A reply that reaches its token cap cannot pass. Missing engine timings appear as unavailable rather than a wall-time substitute. A failed request stops the report; use a new output filename for each run.

The benchmark defaults to loopback. A nonlocal server requires both `--url` and `--allow-remote` and receives the benchmark prompts. Use only a trusted origin without credentials, paths or query parameters. Redirects and environment proxies are disabled for benchmark requests.

The live benchmark checks `/v1/models` before sending prompts. If your server uses a different alias than `qwen4-35b-a3b`, supply its exact ID with `.\buckwell.cmd bench --model YOUR_ID` or `python3 scripts/bench-live.py --model YOUR_ID`.

Run `python scripts/test-startup.py` (Linux `python3`) to check launcher settings without loading a model. The tests skip shells that are unavailable. See the [README](README.md) for benchmark logs and the five tiers.
