import subprocess
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


def agent_version() -> str:
    try:
        out = subprocess.run(["git", "describe", "--tags", "--always", "--dirty"], capture_output=True, text=True,
                             cwd=Path(__file__).resolve().parent, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        return version("reqaudit")
    except PackageNotFoundError:
        return "unknown"
