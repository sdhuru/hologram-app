#!/usr/bin/env python3
"""Batch encode all images/videos in a folder to BIN files for the hologram fan."""

import sys
import os
import glob
import time

SOURCE_DIR = os.path.expanduser("~/Documents/Theodore and Shawn/30-spinsign")
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "bins", "spinsign")

IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.gif'}
VIDEO_EXTS = {'.mp4', '.mov', '.avi', '.mkv'}

sys.path.insert(0, os.path.dirname(__file__))
from encoder import encode_still, encode_gif, encode_video

os.makedirs(OUTPUT_DIR, exist_ok=True)

files = sorted(glob.glob(os.path.join(SOURCE_DIR, "*")))
files = [f for f in files if os.path.splitext(f)[1].lower() in IMAGE_EXTS | VIDEO_EXTS]

print(f"Found {len(files)} files to encode → {OUTPUT_DIR}\n")

ok, failed = [], []
for i, src in enumerate(files, 1):
    name = os.path.splitext(os.path.basename(src))[0].lower()
    ext  = os.path.splitext(src)[1].lower()
    out  = os.path.join(OUTPUT_DIR, name + ".bin")

    if os.path.exists(out):
        print(f"[{i}/{len(files)}] SKIP  {os.path.basename(src)}  (already encoded)")
        ok.append(out)
        continue

    print(f"[{i}/{len(files)}] Encoding  {os.path.basename(src)} ...", end="", flush=True)
    t0 = time.time()
    try:
        if ext in IMAGE_EXTS:
            encode_still(src, out)
        else:
            encode_video(src, out)
        elapsed = time.time() - t0
        print(f"  done ({elapsed:.1f}s)  →  {os.path.basename(out)}")
        ok.append(out)
    except Exception as e:
        print(f"  ERROR: {e}")
        failed.append((src, str(e)))

print(f"\n{'='*60}")
print(f"Encoded: {len(ok)}/{len(files)}  |  Failed: {len(failed)}")
if failed:
    print("\nFailed files:")
    for src, err in failed:
        print(f"  {os.path.basename(src)}: {err}")
print(f"\nBIN files are in:\n  {OUTPUT_DIR}")
