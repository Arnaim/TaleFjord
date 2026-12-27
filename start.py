"""Start TaleFjord with an isolated local environment (Python 3.11+)."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
ENV = BACKEND / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQUIREMENTS = BACKEND / "requirements.txt"
STAMP = ENV / ".requirements-sha256"


def main():
    if sys.version_info < (3, 11):
        print("TaleFjord needs Python 3.11 or newer; Python 3.12 is CI-tested.", file=sys.stderr)
        return 1
    if not PYTHON.is_file():
        print("Creating TaleFjord's virtual environment...", flush=True)
        venv.EnvBuilder(with_pip=True).create(ENV)
    fingerprint = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
    if not STAMP.exists() or STAMP.read_text().strip() != fingerprint:
        print("Installing dependencies (internet required on first setup)...", flush=True)
        subprocess.run(
            [str(PYTHON), "-m", "pip", "install", "-r", str(REQUIREMENTS)],
            check=True, cwd=BACKEND,
        )
        STAMP.write_text(fingerprint)
    print("Opening TaleFjord at http://127.0.0.1:8000/app/.", flush=True)
    print("Keep this window open; press Ctrl+C to stop.", flush=True)
    return subprocess.call([str(PYTHON), "launch.py"], cwd=BACKEND)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"Unable to start TaleFjord: {error}", file=sys.stderr)
        sys.exit(1)
