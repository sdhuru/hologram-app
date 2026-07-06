"""
Cypress H16 Holographic Fan - BIN Encoder
Device type: 11  (from Device_Models = byte[11] = 0x0b of upload response)
Encoding matches ConvertMat.Set_Device_Config(11) + convert()

Type 11 parameters:
  Exchange_Mode             = 1
  Angles (Decode_Vedio_Width)  = 112
  LEDs   (Decode_Vedio_Height) = 512
  Target_Result_Width          = 252
  Lower_Level_Flag             = False  → 6 bit-planes only
  Frame size                   = 512 × 252 = 129,024 bytes
  Gamma mode                   = 0 ("colorful") — user selects in app
"""
import math, os
import cv2
import numpy as np
from PIL import Image, ImageSequence

# ── Device type 11 constants ──────────────────────────────────────────────────
ANGLES    = 112          # Decode_Vedio_Width
LEDS      = 512          # Decode_Vedio_Height
STRIDE    = 252          # Target_Result_Width  (6 bit-planes × 42 bytes each)
FRAME_SIZE = LEDS * STRIDE   # 129,024

SWIFT_WIDTH_NUM       = ANGLES // 8        # 14
SWITCH_SERIAL_INITIAL = (STRIDE // 6) - 1  # 41   (6 planes for type 11)
TARGET_WIDTH_EIGHTH   = STRIDE // 6        # 42   (bytes per bit-plane per row)
BIT_PLANES            = 6                  # Lower_Level_Flag = False → skip bit0/bit1


def _apply_gamma(data: np.ndarray, mode: int = 0) -> np.ndarray:
    """
    adjustGamma(mode):
      0 = colorful:   ((i*(i+1))*(i+1)) >> 16
      1 = standard:   (i*(i+1)) >> 8
      2 = highlight:  (i>180) ? 255 : ((i+1)*i) >> 7
    """
    table = np.zeros(256, dtype=np.uint8)
    for i in range(256):
        if mode == 0:
            v = ((i * (i + 1)) * (i + 1)) >> 16
        elif mode == 1:
            v = (i * (i + 1)) >> 8
        else:
            v = 255 if i > 180 else ((i + 1) * i) >> 7
        table[i] = min(255, v)
    return table[data]


def _bit_pack(target_bin: np.ndarray) -> np.ndarray:
    """
    Bit-plane packing for device type 11.
    Lower_Level_Flag = False → writes only bit-planes 7..2 (6 planes, NOT 0 or 1).
    Switch_Serial_Initial_Num = 41, Target_Width_Eighth = 42.
    """
    out = np.zeros(FRAME_SIZE, dtype=np.uint8)
    start_line = 0
    i8 = 0

    for i7 in range(LEDS):
        if start_line == 0:
            start_line = FRAME_SIZE
        start_line -= STRIDE

        i10 = 0
        for i9 in range(SWIFT_WIDTH_NUM):
            i11 = start_line - i10

            for i12 in range(3):
                base = i12 * 8 + i8
                s = target_bin[base:base + 8]
                i21 = (SWITCH_SERIAL_INITIAL - i12) + i11

                # Write bit-planes 7 down to 2 (skip 1 and 0 — Lower_Level_Flag=False)
                for plane in range(BIT_PLANES):
                    mask = 1 << (7 - plane)   # plane0→bit7, plane5→bit2
                    packed = 0
                    for k in range(8):
                        if s[k] & mask:
                            packed |= (1 << k)
                    out_pos = i21 + plane * TARGET_WIDTH_EIGHTH
                    if 0 <= out_pos < FRAME_SIZE:
                        out[out_pos] = packed

            i10 += 3
            i8  += 24

    return out


def _apply_exchange_mode_1(data: np.ndarray) -> np.ndarray:
    """
    Exchange_Mode == 1 transform (type 11).
    Iterates LEDS*6 = 3072 outer iterations, 10 inner iterations each,
    processing 4-byte groups. Starts at byte offset 2, skips 2 bytes between
    groups of 40 bytes.
    """
    result = data.copy()
    i25 = 2
    for _ in range(LEDS * 6):
        for _ in range(10):
            if i25 + 3 >= FRAME_SIZE:
                break
            a = int(data[i25])
            b_ = int(data[i25 + 1])
            c = int(data[i25 + 2])
            d = int(data[i25 + 3])

            result[i25]     = ((a & 0x80)       | ((c & 0x80) >> 1) | ((a & 0x40) >> 1) |
                                ((c & 0x40) >> 2) | ((a & 0x20) >> 2) | ((c & 0x20) >> 3) |
                                ((a & 0x10) >> 3) | ((c & 0x10) >> 4)) & 0xFF
            result[i25 + 1] = (((a & 0x01) << 1) | ((a & 0x08) << 4) | ((c & 0x08) << 3) |
                                ((a & 0x04) << 3) | ((c & 0x04) << 2) | ((a & 0x02) << 2) |
                                ((c & 0x02) << 1) |  (c & 0x01)) & 0xFF
            result[i25 + 2] = ((b_ & 0x80)      | ((d & 0x80) >> 1) | ((b_ & 0x40) >> 1) |
                                ((d & 0x40) >> 2) | ((b_ & 0x20) >> 2) | ((d & 0x20) >> 3) |
                                ((b_ & 0x10) >> 3) | ((d & 0x10) >> 4)) & 0xFF
            result[i25 + 3] = (((b_ & 0x08) << 4) | ((d & 0x08) << 3) | ((b_ & 0x04) << 3) |
                                ((d & 0x04) << 2)  | ((b_ & 0x02) << 2) | ((d & 0x02) << 1) |
                                ((b_ & 0x01) << 1) |  (d & 0x01)) & 0xFF
            i25 += 4
        i25 += 2
    return result


def _make_preview(polar_bgr: np.ndarray) -> Image.Image:
    """Convert the 112×512 polar image back to a 512×512 circular preview."""
    big = cv2.resize(polar_bgr, (512, 512), interpolation=cv2.INTER_LINEAR)
    cart = cv2.linearPolar(big, (256.0, 256.0), 256.0,
                           cv2.WARP_POLAR_LINEAR | cv2.WARP_INVERSE_MAP)
    return Image.fromarray(cart)  # already RGB — no conversion needed


def image_to_bin(img: Image.Image, gamma_mode: int = 0) -> tuple:
    """
    Convert a PIL Image to one BIN frame for device type 11.
    Returns (bin_bytes, preview_PIL_image).

    gamma_mode: 0=colorful, 1=standard, 2=highlight
    """
    img = img.convert('RGBA')
    arr = np.array(img, dtype=np.uint8)
    bgr = cv2.cvtColor(arr, cv2.COLOR_RGBA2RGB)   # device expects RGB not BGR

    h, w = bgr.shape[:2]
    cx, cy = w / 2.0, h / 2.0
    max_r = min(cx, cy)

    # linearPolar: Cartesian → polar
    polar = cv2.linearPolar(bgr, (cx, cy), max_r, cv2.WARP_POLAR_LINEAR)
    polar = cv2.resize(polar, (ANGLES, LEDS), interpolation=cv2.INTER_LINEAR)
    # Generate preview BEFORE gamma (so preview shows accurate source colors)
    preview = _make_preview(polar)

    polar = _apply_gamma(polar, gamma_mode)
    target_bin = polar.flatten()
    packed = _bit_pack(target_bin)
    final = _apply_exchange_mode_1(packed)

    return bytes(final), preview


def encode_still(img_path: str, output_path: str, gamma_mode: int = 0):
    img = Image.open(img_path)
    size = min(img.width, img.height)
    img = img.crop(((img.width - size) // 2, (img.height - size) // 2,
                    (img.width + size) // 2, (img.height + size) // 2))
    data, preview = image_to_bin(img, gamma_mode)
    with open(output_path, 'wb') as f:
        f.write(data)
    preview_path = output_path.rsplit('.', 1)[0] + '_preview.png'
    preview.save(preview_path)
    print(f"Encoded still: {output_path} ({len(data):,} bytes, gamma={gamma_mode})")


def encode_gif(gif_path: str, output_path: str, max_frames: int = 96, gamma_mode: int = 0):
    gif = Image.open(gif_path)
    preview_saved = False
    with open(output_path, 'wb') as f:
        count = 0
        for frame in ImageSequence.Iterator(gif):
            if count >= max_frames:
                break
            img = frame.convert('RGBA')
            size = min(img.width, img.height)
            img = img.crop(((img.width - size) // 2, (img.height - size) // 2,
                            (img.width + size) // 2, (img.height + size) // 2))
            data, preview = image_to_bin(img, gamma_mode)
            f.write(data)
            if not preview_saved:
                preview.save(output_path.rsplit('.', 1)[0] + '_preview.png')
                preview_saved = True
            count += 1
    print(f"Encoded GIF: {output_path} ({count} frames)")


def encode_video(video_path: str, output_path: str, fps: int = 12,
                 max_frames: int = 240, gamma_mode: int = 0):
    import subprocess, tempfile
    tmp_dir = tempfile.mkdtemp()
    frame_pattern = os.path.join(tmp_dir, 'frame_%04d.png')
    subprocess.run([
        'ffmpeg', '-i', video_path,
        '-vf', f'fps={fps},scale=512:512:force_original_aspect_ratio=decrease,pad=512:512:(ow-iw)/2:(oh-ih)/2',
        '-frames:v', str(max_frames),
        frame_pattern, '-y', '-loglevel', 'error'
    ], check=True)
    frame_files = sorted(f for f in os.listdir(tmp_dir) if f.endswith('.png'))
    print(f"Encoding {len(frame_files)} video frames...")
    preview_saved = False
    with open(output_path, 'wb') as out:
        for fname in frame_files:
            img = Image.open(os.path.join(tmp_dir, fname))
            data, preview = image_to_bin(img, gamma_mode)
            out.write(data)
            if not preview_saved:
                preview.save(output_path.rsplit('.', 1)[0] + '_preview.png')
                preview_saved = True
    for f in frame_files:
        os.remove(os.path.join(tmp_dir, f))
    os.rmdir(tmp_dir)
    print(f"Encoded video: {output_path} ({len(frame_files)} frames)")


def decode_bin(bin_path: str, output_path: str, frame: int = 0):
    """Return preview PNG (from saved preview file, or placeholder)."""
    if frame == 0:
        preview_path = bin_path.rsplit('.', 1)[0] + '_preview.png'
        if os.path.exists(preview_path):
            import shutil
            shutil.copy(preview_path, output_path)
            return Image.open(output_path)
    size = 512
    img = Image.new('RGB', (size, size), (30, 30, 30))
    from PIL import ImageDraw
    ImageDraw.Draw(img).ellipse([10, 10, size-10, size-10], outline=(80, 80, 80), width=3)
    img.save(output_path)
    return img


def count_frames(bin_path: str) -> int:
    return os.path.getsize(bin_path) // FRAME_SIZE


if __name__ == '__main__':
    import sys
    if len(sys.argv) < 3:
        print("Usage: encoder.py encode <img> <out.bin>  [gamma 0/1/2]")
        print("       encoder.py encode-gif <gif> <out.bin>")
        print("       encoder.py encode-video <vid> <out.bin>")
        sys.exit(1)
    cmd = sys.argv[1]
    gm = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    if cmd == 'encode':
        encode_still(sys.argv[2], sys.argv[3], gm)
    elif cmd == 'encode-gif':
        encode_gif(sys.argv[2], sys.argv[3], gamma_mode=gm)
    elif cmd == 'encode-video':
        encode_video(sys.argv[2], sys.argv[3], gamma_mode=gm)
