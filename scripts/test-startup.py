"""Offline launcher tests. Run with Python 3.12+ from a Buckwell checkout."""
from pathlib import Path
import csv
import hashlib
import io
import json
import os
import runpy
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parent
POWERSHELL = shutil.which("powershell.exe") if os.name == "nt" else shutil.which("pwsh")
PROFILES = ("8gb", "12gb", "16gb", "24gb", "32gb")
TIERS = ("nospec", "strict", "full8", "balanced", "fast")


def check_commands(test, text):
    commands = [line for line in text.splitlines() if line.startswith("Command :")]
    test.assertEqual(len(commands), len(PROFILES) * len(TIERS))
    for index, line in enumerate(commands):
        tier = TIERS[index // len(PROFILES)]
        profile = PROFILES[index % len(PROFILES)]
        with test.subTest(tier=tier, profile=profile):
            context = 65536 if profile == "8gb" else 524288
            test.assertIn(f" --max-context {context} ", line)
            test.assertIn(" --spec 0 " if tier == "nospec" else " --spec 16 ", line)
            rank = {"balanced": 5, "fast": 3}.get(tier)
            if rank:
                test.assertIn(f" --route-tail-skip {rank} ", line)
            else:
                test.assertNotIn(" --route-tail-skip ", line)
            if profile == "16gb":
                reserve = 768 if tier in ("fast", "nospec") else 384
                test.assertIn(f" --vram-reserve-mib {reserve} ", line)
            flags = dict(item.split("=") for item in line.split(" --exp ")[1].strip().split(","))
            test.assertEqual(flags["df2_attn_fused"], "0")
            test.assertEqual(flags["df2_attn_ntl4_w8"], "0")
            test.assertEqual(flags["route_hard_min"], flags["route_min_keep"])
            test.assertEqual(flags["route_edge_hard_min"], flags["route_edge_keep"])
            test.assertEqual(flags["dense_quant"], "0" if tier == "strict" else "12")
            test.assertEqual(flags["relax_minp_milli"], "200" if tier == "fast" else "0")
            test.assertEqual(flags["route_min_keep"], {"balanced": "5", "fast": "3"}.get(tier, "8"))


class StartupTests(unittest.TestCase):
    @unittest.skipUnless(POWERSHELL, "needs PowerShell")
    def test_no_implicit_windows_engine(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            repo = base / "New release"
            scripts = repo / "scripts"
            scripts.mkdir(parents=True)
            for name in ("start-qwen4.ps1", "windows-paths.ps1"):
                shutil.copyfile(SCRIPTS / name, scripts / name)
            old = base / "src"
            for src in (old, base / "engine/basalt-v0.7.0-windows-x64", repo / "engine/basalt-v0.7.0-windows-x64"):
                for item in ("bin/basalt.exe", ".venv/Scripts/python.exe"):
                    path = src / item
                    path.parent.mkdir(parents=True)
                    path.touch()
            def launch(*args):
                return subprocess.run([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                       str(scripts / "start-qwen4.ps1"), "-GpuProfile", "16gb", *args],
                                      cwd=repo, text=True, capture_output=True)
            preview = launch("-DryRun")
            self.assertEqual(preview.returncode, 0, preview.stderr)
            self.assertIn(f"{repo / 'src/bin/basalt.exe'} serve ", preview.stdout)
            self.assertNotIn("basalt-v0.7.0-windows-x64", preview.stdout)
            missing = launch()
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("Basalt executable not found", missing.stderr + missing.stdout)
            explicit = launch("-DryRun", "-SrcDir", str(old))
            self.assertEqual(explicit.returncode, 0, explicit.stderr)
            self.assertIn(f"{old / 'bin/basalt.exe'} serve ", explicit.stdout)
            self.assertIn(f" --python {old / '.venv/Scripts/python.exe'} ", explicit.stdout)

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "needs Bash")
    def test_linux_doctor_requires_both_compilers(self):
        with tempfile.TemporaryDirectory() as directory:
            tools = Path(directory)
            for name, body in {"nvcc": "echo 'release 13.4'", "cmake": "echo 'cmake version 3.24.0'",
                               "git": "exit 0", "nvidia-smi": "exit 0", "compiler": "grep -q '__GNUC__ < 13'"}.items():
                tool = tools / name
                tool.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
                tool.chmod(0o755)
            good = str(tools / "compiler")
            for missing in (None, "CC", "CXX"):
                env = dict(os.environ, PATH=directory + os.pathsep + os.environ["PATH"], CC=good, CXX=good)
                if missing:
                    env[missing] = str(tools / "absent")
                run = subprocess.run(["bash", SCRIPTS / "build-buckwell.sh", "--doctor", "--skip-venv"],
                                     env=env, capture_output=True, text=True)
                self.assertEqual(run.returncode, int(bool(missing)), run.stderr)
                if missing:
                    self.assertIn(f"({missing}=", run.stderr)

    def test_stale_patch_rejected_before_build(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory).resolve()
            (repo / "patches").mkdir()
            (repo / "patches/basalt-blackwell-c102.patch").write_bytes(b"stale")
            scripts = repo / "scripts"
            scripts.mkdir()
            for name in ("windows-paths.ps1", "build-buckwell.ps1", "build-buckwell.sh"):
                shutil.copyfile(SCRIPTS / name, scripts / name)
            commands = []
            if POWERSHELL:
                commands.append([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                 str(scripts / "build-buckwell.ps1"), "-Doctor", "-SkipVenv"])
            if os.name == "posix" and shutil.which("bash"):
                commands.append(["bash", scripts / "build-buckwell.sh", "--doctor", "--skip-venv"])
            if not commands:
                self.skipTest("needs PowerShell or Bash")
            for command in commands:
                run = subprocess.run(command, cwd=repo, capture_output=True, text=True)
                self.assertNotEqual(run.returncode, 0)
                self.assertIn("Buckwell patch", run.stderr + run.stdout)
                self.assertIn("SHA-256", run.stderr + run.stdout)

    def test_model_integrity(self):
        runtime = runpy.run_path(str(SCRIPTS / "check-runtime.py"))
        verify = runtime["verify_model"]
        with tempfile.TemporaryDirectory() as directory:
            pack = Path(directory) / runtime["PACK_NAME"]
            pack.write_bytes(struct.pack("<8sIIQ", b"BASALTMF", 2, 20, 65536).ljust(65536, b"\0"))
            with self.assertRaisesRegex(SystemExit, "Unexpected model size"):
                runtime["check_launch"](pack, 0)
            with self.assertRaisesRegex(SystemExit, "Unexpected model size"):
                verify(pack)
            digest = hashlib.sha256(pack.read_bytes()).hexdigest()
            with patch.dict(verify.__globals__, PACK_BYTES=65536, PACK_SHA256=digest), patch("sys.stdout", io.StringIO()):
                verify(pack)
                with pack.open("r+b") as f:
                    f.seek(-1, 2)
                    f.write(b"x")
                with self.assertRaisesRegex(SystemExit, "SHA-256 mismatch"):
                    verify(pack)

    def test_release_pins_and_patch_provenance(self):
        root = SCRIPTS.parent
        patch_hash = hashlib.sha256((root / "patches/basalt-blackwell-c102.patch").read_bytes()).hexdigest()
        read = lambda path: (root / path).read_text(encoding="utf-8")
        self.assertIn(f"| Current source | `{patch_hash}`", read("STABILITY.md"))
        for file in ("scripts/build-buckwell.sh", "scripts/build-buckwell.ps1"):
            self.assertIn(patch_hash, read(file))
        for doc in ("benchmarks/1M/METHOD.md", "benchmarks/context/README.md", "benchmarks/desktop/README.md"):
            text = read(doc)
            self.assertNotIn("same engine patch", text.lower())
            self.assertIn("25b9443343e8ce13770ab9ca66e469211c5dfc69a6be8345b7bc7b4ebd5dfc0f", text)
        rev = "fde27ca96fb02865c677d689a453ae23e826ddfb"
        for file in ("START-HERE.md", "scripts/start-qwen4.ps1", "scripts/start-qwen4.sh",
                     "scripts/build-buckwell.sh", "scripts/build-buckwell.ps1"):
            commands = [line for line in read(file).splitlines() if "hf download " in line]
            self.assertTrue(commands and all(f"--revision {rev} " in cmd for cmd in commands), file)
        runtime = runpy.run_path(str(SCRIPTS / "check-runtime.py"))
        self.assertIn(runtime["PACK_SHA256"], read("START-HERE.md"))
        self.assertIn(f'{runtime["PACK_BYTES"]:,}', read("START-HERE.md"))

    def test_published_paired_scores(self):
        root = SCRIPTS.parent
        with (root / "benchmarks/paired.csv").open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 900)
        docs = [(root / file).read_text(encoding="utf-8").splitlines() for file in ("README.md", "benchmarks/README.md")]
        for mode in ("Basalt", "Strict", "Fast"):
            attempts = [r for r in rows if r["mode"] == mode]
            self.assertEqual(len(attempts), 300)
            passes = [r for r in attempts if r["pass"] == "1" and r["finish"] == "stop"]
            greedy = sum(r["attempt"] == "1" for r in passes)
            for index, doc in enumerate(docs):
                matches = [line for line in doc if line.startswith("|") and mode in line and "/300" in line]
                self.assertEqual(len(matches), 1, mode)
                self.assertIn(f" {len(passes)}/300 |", matches[0])
                if index:
                    self.assertIn(f" {greedy}/100 |", matches[0])

    def test_pack_and_port_preflight(self):
        check = runpy.run_path(str(SCRIPTS / "check-runtime.py"))["check_launch"]
        with tempfile.TemporaryDirectory() as directory, socket.socket() as listener:
            pack = Path(directory) / "partial model.basalt"
            pack.write_bytes(b"<html>download</html>")
            with self.assertRaisesRegex(SystemExit, "Invalid model header"):
                check(pack, 0)
            pack.write_bytes(struct.pack("<8sIIQ", b"BASALTMF", 2, 20, 65536))
            with self.assertRaisesRegex(SystemExit, "Incomplete model"):
                check(pack, 0)
            with pack.open("ab") as f:
                f.truncate(65536)
            check(pack, 0)
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            with self.assertRaisesRegex(SystemExit, "Cannot bind"):
                check(pack, listener.getsockname()[1])

    @unittest.skipUnless(os.name == "nt", "needs Windows cmd")
    def test_cmd_exposes_failures(self):
        for args in (["start", "-DryRun", "-Port", "0"], ["start", "-DryRun", "-Gpu", "-1"],
                     ["start", "-DryRun", "-Fast", "-Tier", "strict"],
                     ["bench", "--invalid-option"], ["doctor", "-InvalidOption"],
                     ["build", "-InvalidOption"]):
            with self.subTest(args=args):
                result = subprocess.run([str(SCRIPTS.parent / "buckwell.cmd"), *args], cwd=SCRIPTS.parent, capture_output=True)
                self.assertNotEqual(result.returncode, 0)

    @unittest.skipUnless(os.name == "nt" or shutil.which("bash"), "needs Windows cmd or Bash")
    def test_auto_profile_and_gpu_mapping(self):
        # This models nvidia-smi output, never hardware or inference.
        win = os.name == "nt"
        with tempfile.TemporaryDirectory() as directory:
            stub = Path(directory) / ("nvidia-smi.cmd" if win else "nvidia-smi")
            if win:
                # cmd splits --id=3 at the equals sign.
                stub.write_text('@echo off\nif not "%1=%2"=="--id=3" exit /b 1\necho Test GPU, %VRAM%, 12.0\nexit /b 0\n')
                command = [str(SCRIPTS.parent / "buckwell.cmd"), "start", "-DryRun", "-Gpu", "1"]
            else:
                stub.write_text('#!/bin/sh\n[ "$1" = "--id=3" ] || exit 1\necho "Test GPU, $VRAM, 12.0"\n')
                stub.chmod(0o755)
                command = ["bash", str(SCRIPTS / "start-qwen4.sh"), "--dry-run", "--gpu", "1"]
            env = dict(os.environ, PATH=directory + os.pathsep + os.environ["PATH"], CUDA_VISIBLE_DEVICES="2,3")
            for memory, profile in ((8192, "8gb"), (12227, "12gb"), (16384, "16gb"), (24576, "24gb"),
                                    (32768, "32gb"), (49152, "32gb"), (97887, "32gb")):
                with self.subTest(memory=memory):
                    env["VRAM"] = str(memory)
                    run = subprocess.run(command, cwd=SCRIPTS.parent, env=env, capture_output=True, text=True)
                    self.assertEqual(run.returncode, 0, run.stderr)
                    self.assertIn(f"Test GPU ({memory} MiB, sm_120)", run.stdout)
                    self.assertIn("Profile: " + profile, run.stdout)
                    self.assertIn(" --gpu 1 ", run.stdout)
            env["CUDA_VISIBLE_DEVICES"] = "-1"
            run = subprocess.run(command, cwd=SCRIPTS.parent, env=env, capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("CUDA_VISIBLE_DEVICES", run.stderr)

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "needs Bash")
    def test_linux(self):
        script = str(SCRIPTS / "start-qwen4.sh")
        output = []
        for tier in TIERS:
            for profile in PROFILES:
                run = subprocess.run(["bash", script, "--dry-run", "--tier", tier, "--gpu-profile", profile],
                                     text=True, capture_output=True, check=True)
                output.append(run.stdout)
        check_commands(self, "".join(output))
        for tier in ("fast", "nospec"):
            override = subprocess.run(["bash", script, "--dry-run", "--tier", tier, "--gpu-profile", "16gb",
                                       "--vram-reserve-mib", "384"], text=True, capture_output=True, check=True)
            self.assertIn(" --vram-reserve-mib 384 ", override.stdout)
        for args in (["--port", "65536"], ["--model"], ["--src"], ["--pool-workers", "bad"],
                     ["--gpu", "-1"], ["--kv", "bad"], ["--strict", "--fast"], ["--tier", "full8", "--strict"]):
            run = subprocess.run(["bash", script, "--dry-run", *args], capture_output=True)
            self.assertEqual(run.returncode, 2)

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "needs Bash")
    def test_custom_linux_source(self):
        with tempfile.TemporaryDirectory() as directory:
            src = Path(directory).resolve() / "José build"
            python = src / ".venv/bin/python"
            python.parent.mkdir(parents=True)
            python.symlink_to(sys.executable)
            stale = src / "build/basalt"
            stale.parent.mkdir()
            stale.touch(mode=0o755)
            result = subprocess.run(["bash", SCRIPTS / "start-qwen4.sh", "--dry-run", "--src", src.name],
                                    cwd=src.parent, capture_output=True, text=True, check=True)
            self.assertIn(f"Command : {src}/bin/basalt serve ", result.stdout)
            self.assertIn(f" --python {python} ", result.stdout)

    @unittest.skipUnless(POWERSHELL, "needs PowerShell")
    def test_powershell(self):
        command = """$ErrorActionPreference = 'Stop'
        foreach ($tier in 'nospec','strict','full8','balanced','fast') {
            foreach ($profile in '8gb','12gb','16gb','24gb','32gb') {
                ./start-qwen4.ps1 -DryRun -Tier $tier -GpuProfile $profile
            }
        }"""
        result = subprocess.run([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                                cwd=SCRIPTS, capture_output=True, text=True, check=True)
        check_commands(self, result.stdout)

    @unittest.skipUnless(os.name == "nt" and POWERSHELL, "needs native Windows PowerShell")
    def test_windows_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            repo = base / "Buckwell"
            src = base / "José build"
            python = src / ".venv/Scripts/python.exe"
            python.parent.mkdir(parents=True)
            python.touch()
            pack = Path("models/Qwen4-35B-A3B-NVFP4.basalt")
            (base / pack.parent).mkdir()
            (base / pack).touch()
            (repo / pack.parent).mkdir(parents=True)
            cuda = base / "NVIDIA GPU Computing Toolkit/CUDA"
            for version in ("v13.1", "v13.2", "v13.10", "v12.9"):
                (cuda / version / "bin/x64").mkdir(parents=True)
            # Compare Unicode paths in PowerShell before console encoding is applied.
            command = r"""
            $ErrorActionPreference = 'Stop'
            . ./windows-paths.ps1
            $env:ProgramFiles = $env:TEST_BASE
            $env:CUDA_PATH = $null
            $versions = Get-BuckwellCudaDirectories | ForEach-Object { Split-Path $_ -Leaf }
            if (($versions -join ',') -ne 'v13.10,v13.2,v13.1') { throw "Toolkit search: $versions" }
            $env:CUDA_PATH = Join-Path $env:ProgramFiles 'NVIDIA GPU Computing Toolkit\CUDA\v13.1'
            $versions = Get-BuckwellCudaDirectories | ForEach-Object { Split-Path $_ -Leaf }
            if (($versions -join ',') -ne 'v13.1,v13.10,v13.2') { throw "CUDA_PATH priority: $versions" }
            $repo = Join-Path $env:TEST_BASE 'Buckwell'
            $name = 'models\Qwen4-35B-A3B-NVFP4.basalt'
            if ((Get-BuckwellModelPath $repo) -ne (Join-Path $env:TEST_BASE $name)) { throw 'Parent pack' }
            $local = Join-Path $repo $name
            New-Item -Path $local -ItemType File | Out-Null
            if ((Get-BuckwellModelPath $repo) -ne $local) { throw 'Local pack' }
            if ((Get-BuckwellModelPath $repo $env:TEST_PACK) -ne $env:TEST_PACK) { throw 'Explicit pack' }
            $output = ./start-qwen4.ps1 -DryRun -SrcDir $env:TEST_SRC -Model $env:TEST_PACK 6>&1 | Out-String -Width 16384
            $bin = Join-Path $env:TEST_SRC 'bin\basalt.exe'
            $python = Join-Path $env:TEST_SRC '.venv\Scripts\python.exe'
            if (-not $output.Contains("$bin serve --model $env:TEST_PACK --python $python ")) { throw $output }
            foreach ($version in 'v13.1','v13.2') {
                $dlls = Join-Path $env:ProgramFiles "NVIDIA GPU Computing Toolkit\CUDA\$version\bin\x64"
                if (($env:PATH -split ';') -notcontains $dlls) { throw "Missing runtime folder $dlls" }
            }
            """
            env = dict(os.environ, TEST_BASE=str(base), TEST_SRC=str(src), TEST_PACK=str(base / pack))
            subprocess.run([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                           cwd=SCRIPTS, env=env, check=True)

    def test_old_interpreter_message(self):
        check = runpy.run_path(str(SCRIPTS / "check-runtime.py"))["main"]
        with patch.object(sys, "version_info", (3, 11)), self.assertRaisesRegex(SystemExit, "3.12"):
            check()

    def test_missing_ensurepip(self):
        check = runpy.run_path(str(SCRIPTS / "check-runtime.py"))["main"]
        version = f"{sys.version_info.major}.{sys.version_info.minor}"
        with patch.object(sys, "argv", ["check-runtime.py", "--version-only"]), \
                patch.dict(sys.modules, {"ensurepip": None}), \
                self.assertRaisesRegex(SystemExit, f"python{version}-venv"):
            check()

    def test_existing_venv_without_pip(self):
        check = runpy.run_path(str(SCRIPTS / "check-runtime.py"))["main"]
        with patch.object(sys, "argv", ["check-runtime.py", "--version-only", "--existing-venv"]), \
                patch("subprocess.run", return_value=subprocess.CompletedProcess([], 1)), \
                self.assertRaisesRegex(SystemExit, "pip is unavailable"):
            check()

    def test_benchmark_requires_requested_model(self):
        require_model = runpy.run_path(str(SCRIPTS / "bench-live.py"))["require_model"]
        url = "http://localhost:8080"
        for payload, message in (({}, "model list"), ({"data": []}, "No models"),
                                 ({"data": [{"id": "other"}]}, "--model")):
            with self.subTest(payload=payload), \
                    patch("urllib.request.OpenerDirector.open", return_value=io.BytesIO(json.dumps(payload).encode())), \
                    self.assertRaisesRegex(ValueError, message):
                require_model(url, "wanted")
        response = io.BytesIO(b'{"data":[{"id":"other"},{"id":"wanted"}]}')
        with patch("urllib.request.OpenerDirector.open", return_value=response):
            require_model(url, "wanted")

    def test_generated_python_is_data(self):
        check = runpy.run_path(str(SCRIPTS / "bench-live.py"))["check_task"]
        valid = ("class RingBuffer: pass\nclass LRUCache: pass\nclass MinHeap: pass\n"
                 "def run_tests():\n    assert True\n")
        with tempfile.TemporaryDirectory() as d:
            marker = Path(d) / "unexpected"
            write = f"from pathlib import Path; Path({str(marker)!r}).touch()\n"
            # If either the module body or its test is run, the marker will exist.
            for body in (write + valid, valid + "    " + write, "```python\n" + valid + "```", valid):
                with self.subTest(body=body):
                    self.assertEqual(check("code_lib", body), 1.0)
                    self.assertFalse(marker.exists())
        for bad in (None, 23, "", "x" * 65537, "def invalid:", "```python\n" + valid,
                    valid.replace("MinHeap", "Other"), valid.replace("assert True", "pass"),
                    valid.replace("run_tests()", "run_tests(arg)"),
                    valid.replace("assert True", "def nested(): assert True")):
            with self.subTest(kind=type(bad)):
                self.assertEqual(check("code_lib", bad), 0.0)
        self.assertEqual(check("unknown", ""), 0.0)

    def test_occupied_port_does_not_stop_existing_servers(self):
        start = runpy.run_path(str(SCRIPTS / "bench_qwen4_goal.py"))["start_server"]
        with patch("socket.socket") as sock, patch("subprocess.run") as run, patch("subprocess.Popen") as popen:
            sock.return_value.__enter__.return_value.bind.side_effect = OSError("busy")
            with self.assertRaisesRegex(RuntimeError, "Port 8080 unavailable"):
                start([], "unused")
            run.assert_not_called()
            popen.assert_not_called()

    def test_audit_counts_only_available_references(self):
        helper = SCRIPTS.parent / "logs" / "2026-12-11" / "run_audit_suite.py"
        with tempfile.TemporaryDirectory() as d, patch.object(sys, "path", sys.path.copy()):
            root = Path(d)
            # Load the helper without creating its normal capture directory.
            with patch.object(Path, "mkdir"):
                audit = runpy.run_path(str(helper))
            run = audit["run_5prompt"]
            bench = audit["B"]
            ref = root / "ref.json"
            sample = {"tg": 10, "tps": 50.0, "gen": 0.2, "ttft": 0.1, "text": "sample", "finish": "stop"}
            with patch.dict(run.__globals__, {"LOG_DIR": root, "start_srv": lambda *_: (unittest.mock.Mock(), io.StringIO())}), \
                    patch.object(bench, "REF_FILE", ref), patch.object(bench, "start_gpu_sampler", return_value=None), \
                    patch.object(bench, "run_stream", return_value=sample), patch.object(bench, "parse_s1_lines", return_value=[]):
                for rows, matches, compared in (([], None, 0), ([{"name": "code_lib", "text": "sample"},
                                                                 {"name": "code_svg", "text": "different"}], 1, 2)):
                    if rows:
                        ref.write_text(json.dumps({"rows": rows}), encoding="utf-8")
                    with patch.object(sys, "stdout", new_callable=io.StringIO) as console:
                        run("test", None, None, [])
                    result = json.loads((root / "test.json").read_text(encoding="utf-8"))
                    self.assertIsNone(result["sustained_tps"])
                    self.assertTrue(all(row["tps"] is None for row in result["rows"]))
                    self.assertEqual((result["eq"], result["compared"]), (matches, compared))
                    self.assertEqual([r["exact"] for r in result["rows"]],
                                     ([True, False] if rows else []) + [None] * (5 - compared))
                    self.assertIn("eq=1/2" if rows else "eq=n/a", console.getvalue())

    def test_static_report(self):
        bench = runpy.run_path(str(SCRIPTS / "bench-live.py"))
        answer = {"toks": 10, "decode_ms": 200, "tps": 50.0, "wall_s": 0.3,
                  "finish": "stop", "text": "not a passing answer"}
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "report.json"
            main = bench["main"]
            with patch.dict(main.__globals__, {"require_model": lambda *_: None,
                                               "chat_req": lambda *_: answer,
                                               "sample_gpu": lambda *_: None}), \
                    patch.object(sys, "argv", ["bench-live.py", "--out", str(out)]), \
                    patch.object(sys, "stdout", new_callable=io.StringIO) as console:
                main()
            report = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(report["validation"], "static-v1")
            self.assertEqual(report["checks_passed"], "0/5")
            self.assertEqual(report["sustained_tps"], 50.0)
            self.assertNotIn("strict_pass", report)
            self.assertIn("not executed", console.getvalue())

    def test_no_wall_time_as_decode_speed(self):
        request = runpy.run_path(str(SCRIPTS / "bench-live.py"))["chat_req"]
        data = {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
                "usage": {"completion_tokens": 10}}
        for ms in (None, -1, 0, float("nan"), 200):
            data["timings"] = {"predicted_ms": ms}
            with patch("urllib.request.OpenerDirector.open", return_value=io.BytesIO(json.dumps(data).encode())):
                row = request("http://localhost", "test", "test", 10)
                self.assertEqual(row["tps"], 50.0 if ms == 200 else None)
        data["timings"]["predicted_n"] = 11
        with patch("urllib.request.OpenerDirector.open", return_value=io.BytesIO(json.dumps(data).encode())), self.assertRaises(ValueError):
            request("http://localhost", "test", "test", 10)

    def test_stream_must_finish(self):
        request = runpy.run_path(str(SCRIPTS / "bench_qwen4_goal.py"))["run_stream"]
        data = b'data: {"choices":[{"delta":{"content":"ok"},"finish_reason":"length"}],"usage":{"completion_tokens":1}}\n'
        with patch("urllib.request.OpenerDirector.open", return_value=io.BytesIO(data)), self.assertRaises(ValueError):
            request("test")
        with patch("urllib.request.OpenerDirector.open", return_value=io.BytesIO(data + b'data: [DONE]\n')):
            self.assertEqual(request("test")["finish"], "length")

    def test_capped_tasks_cannot_pass(self):
        main = runpy.run_path(str(SCRIPTS / "bench-live.py"))["main"]
        answer = {"toks": 5, "decode_ms": None, "tps": None, "wall_s": 1, "finish": "length", "text": "ok"}
        with patch.dict(main.__globals__, {"require_model": lambda *_: None, "chat_req": lambda *_: answer,
                                          "sample_gpu": lambda *_: None, "check_task": lambda *_: True}), \
                patch.object(sys, "argv", ["bench-live.py"]), patch.object(sys, "stdout", new_callable=io.StringIO) as out:
            main()
        self.assertIn("0/5 static checks", out.getvalue())
        self.assertIn("unavailable", out.getvalue())

    def test_benchmark_destinations(self):
        mod = runpy.run_path(str(SCRIPTS / "bench-live.py"))
        resolve = mod["benchmark_url"]
        self.assertEqual(resolve("http://localhost:8080/"), "http://127.0.0.1:8080")
        self.assertEqual(resolve("http://[::1]:8080"), "http://[::1]:8080")
        with self.assertRaisesRegex(ValueError, "allow-remote"):
            resolve("https://example.invalid")
        self.assertEqual(resolve("https://example.invalid", True), "https://example.invalid")
        for url in ("http://x@localhost", "https://example.invalid/private", "http://localhost?x=1",
                    "file:///test", "http://localhost:99999", "http://localhost#test"):
            with self.assertRaises(ValueError) as error:
                resolve(url, True)
            self.assertNotIn(url, str(error.exception))
        handler = next(h for h in mod["BENCH_HTTP"].handlers if hasattr(h, "redirect_request"))
        with self.assertRaisesRegex(ValueError, "redirects"):
            handler.redirect_request(None, None, 302, "", {}, "https://example.invalid")

    def test_server_log_shapes(self):
        mod = runpy.run_path(str(SCRIPTS / "bench_qwen4_goal.py"))
        parse = mod["parse_s1_lines"]
        logs = SCRIPTS.parent / "logs"
        rows = [r for f in logs.rglob("*nospec*.server.log") for r in parse(f)]
        self.assertGreaterEqual(len(rows), 15)
        for r in rows:
            self.assertTrue(r["tg"] > 0 and r["tps"] > 0)
            self.assertIsNone(r["acc"])
            self.assertEqual(mod["metric"](r["dl"]), "n/a")
        first = parse(logs / "2026-12-11/02_fast_mode.server.log")[0]
        self.assertEqual([first[k] for k in ("tg", "tps", "acc", "dl", "hit", "pcie")],
                         [160, 324.6, 75.0, 3.7, 83.2, 0.0])

    def test_error_frames_and_token_overflow(self):
        live = runpy.run_path(str(SCRIPTS / "bench-live.py"))["chat_req"]
        stream = runpy.run_path(str(SCRIPTS / "bench_qwen4_goal.py"))["run_stream"]
        data = {"choices": [{"finish_reason": "stop", "delta": {"content": "ok"}, "message": {"content": "ok"}}],
                "usage": {"completion_tokens": 11}}
        with patch("urllib.request.OpenerDirector.open", return_value=io.BytesIO(json.dumps(data).encode())), self.assertRaises(ValueError):
            live("http://localhost", "m", "p", 10)
        for count, error in [(11, b""), (9, b'event: error\n'), (9, b'data: {"error":{},"choices":[]}\n')]:
            data["usage"]["completion_tokens"] = count
            wire = b"data: " + json.dumps(data).encode() + b"\n" + error + b"data: [DONE]\n"
            with patch("urllib.request.OpenerDirector.open", return_value=io.BytesIO(wire)), self.assertRaises(ValueError):
                stream("p", 10)

    def test_stop_at_cap_fails_both_graders(self):
        main = runpy.run_path(str(SCRIPTS / "bench-live.py"))["main"]
        config = runpy.run_path(str(SCRIPTS / "bench_qwen4_goal.py"))["run_config"]
        prompts = [(str(i), "test", 10) for i in range(5)]
        for n in (9, 10):
            row = dict(tg=n, toks=n, finish="stop", text="ok", gen=1, ttft=1, decode_ms=1000, tps=n, wall_s=1)
            mocks = dict(PROMPTS=prompts, check_task=lambda *_: True, sample_gpu=lambda *_: None,
                         require_model=lambda *_: None, chat_req=lambda *_: row)
            with patch.dict(main.__globals__, mocks), patch.object(sys, "argv", ["bench-live.py"]), \
                    patch.object(sys, "stdout", new_callable=io.StringIO) as console:
                main()
                self.assertIn(f"{5 if n < 10 else 0}/5 static checks", console.getvalue())
            with tempfile.TemporaryDirectory() as d:
                log = Path(d) / "qwen4_bench_test.log"
                log.write_text(f"s1 done tg={n} {n}t/s hit=90%\n" * 6, encoding="utf-8")
                from unittest.mock import Mock
                mocks.update(ROOT=Path(d), REF_FILE=Path(d) / "none", start_server=lambda *_: (Mock(), Mock()),
                             run_stream=lambda *a, **kw: row, start_gpu_sampler=lambda *_: None)
                with patch.dict(config.__globals__, mocks), patch.object(sys, "stdout", new_callable=io.StringIO) as console:
                    result = config("test", [])
                    self.assertEqual(result["task_pct"], 100 if n < 10 else 0)
                    self.assertIn("acc=n/a", console.getvalue())

    def test_benchmark_summary(self):
        sustained = runpy.run_path(str(SCRIPTS / "bench-live.py"))["sustained_tps"]
        rows = {"a": {"toks": 100, "decode_ms": 1000}, "b": {"toks": 600, "decode_ms": 3000}}
        self.assertEqual(sustained(rows), 175.0)
        rows["b"]["decode_ms"] = None
        self.assertIsNone(sustained(rows))

    def test_visible_gpu_telemetry(self):
        resolve = runpy.run_path(str(SCRIPTS / "bench-live.py"))["telemetry_id"]
        with patch.dict(os.environ, CUDA_VISIBLE_DEVICES="2, GPU-abc123,-1,5"):
            self.assertEqual(resolve(0), "2")
            self.assertEqual(resolve(1), "GPU-abc123")
            for index in (-1, 2, 3, 4):
                with self.assertRaises(ValueError):
                    resolve(index)


if __name__ == "__main__":
    unittest.main()
