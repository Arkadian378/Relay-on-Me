"""Download or verify the two public seed 7 checkpoints. Requires only Python 3.12."""
import argparse
import http.client
import json
import os
from pathlib import Path
import tempfile
import urllib.request

from relay_on_me.learning.artifacts import PROTOCOL, checkpoint
from relay_on_me.learning.evaluate import digest

RELEASE = "https://github.com/Arkadian378/Relay-on-Me/releases/download/demo-v1"
ARMS = ("state3", "vision4")
MAX_BYTES = 32 * 1024 * 1024


def asset(arm, source):
    return f"{arm}-seed7-update-{source['update']:06d}.pt"


def ensure(arm, *, check=False):
    """Install verified bytes once. Never replace a local checkpoint."""
    if arm not in ARMS:
        raise ValueError(f"Unknown model: {arm}")
    source = json.loads(PROTOCOL.read_bytes())["sources"][arm]["7"]
    path = checkpoint(arm, 7, source)
    expected = source["sha256"]
    if path.exists():
        if digest(path) != expected:
            raise ValueError(f"SHA-256 mismatch at {path}. Move the existing file aside before retrying.")
        return path
    if check:
        raise FileNotFoundError(f"Missing {path}. Run python -m relay_on_me.models --arm {arm}")

    path.parent.mkdir(parents=True, exist_ok=True)
    url = f"{RELEASE}/{asset(arm, source)}"
    print(f"Downloading {arm} from GitHub Releases", flush=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        staging = Path(temp)/path.name
        with urllib.request.urlopen(url, timeout=60) as response, staging.open("xb") as out:
            while chunk := response.read(256 * 1024):
                if out.tell() + len(chunk) > MAX_BYTES:
                    raise ValueError(f"Oversized response for {arm}")
                out.write(chunk)
        if digest(staging) != expected:
            raise ValueError(f"Downloaded {arm} failed SHA-256 verification")
        # A concurrent trainer or downloader may have created this path.
        try:
            os.link(staging, path)
        except FileExistsError:
            if digest(path) != expected:
                raise
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=(*ARMS, "both"), default="both")
    parser.add_argument("--check", action="store_true", help="Verify existing files offline")
    args = parser.parse_args()
    for arm in ARMS if args.arm == "both" else (args.arm,):
        try:
            print("Verified", ensure(arm, check=args.check))
        except (ValueError, OSError, http.client.HTTPException) as exc:
            raise SystemExit(f"{arm}: {exc}") from None


if __name__ == "__main__":
    main()
