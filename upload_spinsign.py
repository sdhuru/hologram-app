#!/usr/bin/env python3
"""Upload all spinsign BIN files to the fan. Run while connected to fan WiFi."""

import sys
import os
import glob

# ── Set this to the second fan's IP address ──────────────────────────────────
DEVICE_IP = "192.168.4.1"   # <-- change if different
# ─────────────────────────────────────────────────────────────────────────────

BIN_DIR = os.path.join(os.path.dirname(__file__), "bins", "spinsign")

sys.path.insert(0, os.path.dirname(__file__))
from device_upload import upload_bin

bins = sorted(glob.glob(os.path.join(BIN_DIR, "*.bin")))
if not bins:
    print(f"No BIN files found in {BIN_DIR}")
    print("Run batch_encode.py first.")
    sys.exit(1)

print(f"Uploading {len(bins)} files to {DEVICE_IP}\n")

ok, failed = [], []
for i, path in enumerate(bins, 1):
    name = os.path.basename(path)
    print(f"[{i}/{len(bins)}] {name} ...", end="", flush=True)
    try:
        upload_bin(path, name, DEVICE_IP)
        print("  ✓")
        ok.append(name)
    except Exception as e:
        print(f"  ✗  {e}")
        failed.append((name, str(e)))

print(f"\n{'='*60}")
print(f"Uploaded: {len(ok)}/{len(bins)}  |  Failed: {len(failed)}")
if failed:
    print("\nFailed:")
    for name, err in failed:
        print(f"  {name}: {err}")
