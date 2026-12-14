"""Check the interpreter selected by the launcher before starting Basalt."""
import hashlib
import importlib
import os
import socket
import struct
import subprocess
import sys


PACK_NAME = "Qwen4-35B-A3B-NVFP4.basalt"
PACK_BYTES = 34384266513
PACK_SHA256 = "09bc931b1a7b8e2544fcc2b9d8c567f72e778fd4b4cbad0d7c21f7a74e3d07c0"


def verify_model(model):
    """Read the whole pack once on request, not on every server start."""
    try:
        with open(model, "rb") as stream:
            if os.fstat(stream.fileno()).st_size != PACK_BYTES:
                sys.exit(f"Unexpected model size: expected {PACK_BYTES} bytes for {PACK_NAME}.")
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
    except OSError as exc:
        sys.exit(f"Cannot read model {model} ({exc}).")
    if digest != PACK_SHA256:
        sys.exit(f"Model SHA-256 mismatch: got {digest}, expected {PACK_SHA256}.")
    print(f"Verified {model}: SHA-256 {digest}")


def check_launch(model, port):
    """Reject incomplete v2 downloads and busy loopback ports before loading weights."""
    try:
        with open(model, "rb") as stream:
            header = stream.read(24)
            size = os.fstat(stream.fileno()).st_size
    except OSError as exc:
        sys.exit(f"Cannot read model {model} ({exc}).")
    if len(header) < 24 or not header.startswith(b"BASALTMF"):
        sys.exit(f"Invalid model header in {model}. Download the .basalt file, not an HTML page or Git LFS pointer.")
    _, version, _, expected = struct.unpack("<8sIIQ", header)
    if version != 2:
        sys.exit(f"Unsupported model version {version}: this engine reads version 2.")
    if size < max(65536, expected):
        sys.exit(f"Incomplete model {model} ({size} of {expected} bytes). Resume or repeat the download.")
    if os.path.basename(model) == PACK_NAME and (size != PACK_BYTES or expected != PACK_BYTES):
        sys.exit(f"Unexpected model size for {PACK_NAME}. Expected {PACK_BYTES} bytes. Check the pinned revision.")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            if os.name != "nt":
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(("127.0.0.1", port))
    except OSError as exc:
        sys.exit(f"Cannot bind 127.0.0.1:{port} ({exc}). Choose another port with -Port or --port.")


def main():
    if sys.version_info < (3, 12):
        sys.exit("Basalt needs Python 3.12 or newer. Found {} at {}. "
                 "Select a supported Python and recreate the virtual environment."
                 .format(sys.version.split()[0], sys.executable))
    if sys.argv[1:2] == ["--verify-model"]:
        if len(sys.argv) != 3:
            sys.exit("Usage: check-runtime.py --verify-model PATH")
        verify_model(sys.argv[2])
        return
    if "--version-only" in sys.argv:
        if "--existing-venv" in sys.argv:
            # Reusing an environment needs working pip, even when ensurepip is unavailable.
            result = subprocess.run([sys.executable, "-m", "pip", "--version"], capture_output=True)
            if result.returncode:
                sys.exit(f"pip is unavailable in {sys.prefix}. Move this environment aside and rebuild.")
        else:
            try:
                import venv
                import ensurepip
                ensurepip.version()
            except (ImportError, OSError) as exc:
                version = f"{sys.version_info.major}.{sys.version_info.minor}"
                sys.exit(f"{sys.executable} needs venv and ensurepip to create the server environment ({exc}). "
                         f"On Debian or Ubuntu, install python{version}-venv and retry.")
        print("Python {} ({})".format(sys.version.split()[0], sys.executable))
        return
    if "--model" in sys.argv:
        check_launch(sys.argv[sys.argv.index("--model") + 1], int(sys.argv[sys.argv.index("--port") + 1]))
    errors = []
    for module in ("jinja2", "regex", "numpy"):
        try:
            importlib.import_module(module)
        except (ImportError, OSError) as exc:
            errors.append("{} ({})".format(module, exc))
    if errors:
        sys.exit("Python dependencies unavailable in {}\n  {}\n"
                 "Run the Buckwell build again to install the server requirements."
                 .format(sys.executable, "\n  ".join(errors)))


if __name__ == "__main__":
    main()
