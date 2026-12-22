import os
import subprocess

NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def run(cmd, timeout=60) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout, creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip() or f"{os.path.basename(cmd[0])} failed ({r.returncode})")
    return r.stdout
