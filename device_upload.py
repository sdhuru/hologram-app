"""
Cypress H16 Hologram Fan - WiFi Upload Protocol
Reverse-engineered from com.femto.circle.BaseTransferActivity

Protocol summary (TCP port 20320, IP 192.168.4.1):
  1. Connect
  2. Send handshake:   b"B2DDDDEDC0EEBDF9E5B7"
  3. Send file request packet (filename encoded, with header/trailer)
  4. Read device response (28 bytes) → must validate and return 0 for OK
  5. Stream BIN file data raw
  6. Send end marker:  b"B2DDDDEDC0EEBDF9E5B7"
  7. Close socket
"""
import socket, struct, time, os, sys

DEVICE_IP   = '192.168.4.1'
DEVICE_PORT = 20320
TIMEOUT     = 10.0

HANDSHAKE  = b"B2DDDDEDC0EEBDF9E5B7"
END_MARKER = b"B2DDDDEDC0EEBDF9E5B7"
HEADER_MAGIC  = b"B2DDDDED"   # 8 bytes
TRAILER_MAGIC = b"C0EEBDF9E5B7"  # 12 bytes


def _compute_crc(filename: str) -> int:
    """Compute Check_Start_Send_Result exactly as the app does in getFileRequestCRC()."""
    name_bytes = filename.encode('gb2312')
    n = len(name_bytes)
    total = n + 23
    arr = [0] * total
    arr[0]=66; arr[1]=50; arr[2]=68; arr[3]=68
    arr[4]=68; arr[5]=68; arr[6]=69; arr[7]=68
    arr[8]  = n // 15
    arr[9]  = ((n // 3) % 5) + 106
    arr[10] = ((n % 15) % 3) + 99
    for i, b in enumerate(name_bytes):
        arr[11 + i] = b & 0xFF
    for i, b in enumerate([67,48,69,69,66,68,70,57,69,53,66,55]):  # "C0EEBDF9E5B7"
        arr[11 + n + i] = b
    counts = [0] * 8
    for bit in range(8):
        mask = 128 >> bit
        for val in arr:
            if val & mask:
                counts[bit] += 1
    c = counts
    result = c[0]+c[1]+c[2]+c[3]+c[4]+c[5]+c[6]+c[7]
    result += (c[0] + 199211) * 10
    result += (c[1] + 199306) * 12
    result += (c[2] + 202003) * 20
    result += (c[3] | 90)    * 31
    result += (c[4] | 165)   * 53
    result += (c[5] | 195)   * 79
    result  = result | ((c[6] << 15) + (c[7] << 23))
    return result & 0xFFFFFFFF


def _make_file_request(filename: str) -> bytes:
    """Build the sendFileRequest packet exactly as the app does."""
    name_bytes = filename.encode('gb2312')
    n = len(name_bytes)
    packet = bytearray(n + 23)

    # Fixed 8-byte header: "B2DDDDED"
    packet[0] = 66   # B
    packet[1] = 50   # 2
    packet[2] = 68   # D
    packet[3] = 68   # D
    packet[4] = 68   # D
    packet[5] = 68   # D
    packet[6] = 69   # E
    packet[7] = 68   # D

    # 3-byte encoded length (positions 8-10)
    packet[8]  = n // 15
    packet[9]  = ((n // 3) % 5) + 106
    packet[10] = ((n % 15) % 3) + 99

    # Filename bytes at positions 11 .. 11+n-1
    for i, b in enumerate(name_bytes):
        packet[11 + i] = b

    # Fixed 12-byte trailer: "C0EEBDF9E5B7"
    tail = b"C0EEBDF9E5B7"
    for i, b in enumerate(tail):
        packet[11 + n + i] = b

    return bytes(packet)


def _decode_length_from_response(resp: bytes) -> int:
    """Decode the 3-byte obfuscated length in bytes 8-10."""
    return (resp[8] * 15) + ((resp[9] - 106) * 3) + (resp[10] - 99)


def _check_response(resp: bytes, filename: str) -> int:
    """
    Validate device response (28 bytes).
    The device has two response modes depending on byte[11]:
      - byte[11] == 0: simple status in byte[12] (0=OK, 1=SD error, 2=busy, 4=copyright)
      - byte[11] != 0: CRC-challenge mode — bytes[12-15] are a 32-bit CRC the app
                       must verify matches its own pre-computed Check_Start_Send_Result.
                       Match → 0 (OK), mismatch → -1 (rejected).
    Returns: 0=OK to proceed, anything else=error.
    """
    if len(resp) < 23:
        print(f"  Response too short: {len(resp)} bytes")
        return -1

    header  = resp[:8].decode('ascii', errors='replace')
    trailer = resp[len(resp)-12:].decode('ascii', errors='replace')
    if header != "B2DDDDED" or trailer != "C0EEBDF9E5B7":
        print(f"  Bad header/trailer: '{header}' / '{trailer}'")
        return -1

    payload_len = _decode_length_from_response(resp)
    if payload_len != len(resp) - 23 or payload_len != 5:
        print(f"  Length mismatch: payload={payload_len}, got {len(resp)-23}")
        return -1

    model_flags = resp[11]

    if model_flags == 0:
        # Simple mode: byte[12] is a raw status code
        return resp[12]

    # CRC-challenge mode (model_flags != 0)
    device_model = model_flags & 0x7F
    if device_model < 64:
        device_crc = ((resp[12] & 0xFF) << 24) | ((resp[13] & 0xFF) << 16) | \
                     ((resp[14] & 0xFF) << 8)  |  (resp[15] & 0xFF)
        expected_crc = _compute_crc(filename)
        print(f"  CRC check: device=0x{device_crc:08X}  expected=0x{expected_crc:08X}  {'✓ MATCH' if device_crc == expected_crc else '✗ MISMATCH'}")
        return 0 if device_crc == expected_crc else -1

    return 127  # unsupported model


def upload_bin(bin_path: str, filename: str = None,
               device_ip: str = DEVICE_IP, progress_cb=None) -> bool:
    """
    Upload a BIN file to the hologram fan over WiFi.

    Args:
        bin_path:    Local path to the .BIN file
        filename:    Name to give the file on the device (default: same as local name)
        device_ip:   Device IP (default 192.168.4.1)
        progress_cb: Optional callback(bytes_sent, total_bytes)

    Returns True on success, raises on failure.
    """
    if filename is None:
        filename = os.path.basename(bin_path)

    # Device requires lowercase .bin extension (exactly as the app does: filename += ".bin")
    stem = filename.rsplit('.', 1)[0] if '.' in filename else filename
    filename = stem.lower() + '.bin'

    file_size = os.path.getsize(bin_path)
    print(f"Uploading '{filename}' ({file_size:,} bytes) to {device_ip}:{DEVICE_PORT}")

    # ── 1. Connect ────────────────────────────────────────────────
    print("  Connecting...")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(TIMEOUT)
    s.connect((device_ip, DEVICE_PORT))
    print("  Connected ✓")

    try:
        # ── 2. Handshake ──────────────────────────────────────────
        print("  Sending handshake...")
        s.sendall(HANDSHAKE)
        time.sleep(0.1)

        # ── 3. File request ───────────────────────────────────────
        print(f"  Sending file request for '{filename}'...")
        req = _make_file_request(filename)
        s.sendall(req)

        # ── 4. Read device response ───────────────────────────────
        print("  Waiting for device response...")
        resp = s.recv(256)
        print(f"  Raw response  ({len(resp)} bytes): {resp.hex()}")
        print(f"  As ASCII:      {repr(resp)}")
        if len(resp) >= 12:
            print(f"  Bytes[0-7]:    {resp[:8].hex()}  (should be 42 32 44 44 44 44 45 44 = 'B2DDDDED')")
            print(f"  Bytes[8-10]:   {resp[8]:02x} {resp[9]:02x} {resp[10]:02x}  (encoded length)")
            if len(resp) >= 16:
                print(f"  Bytes[11]:     {resp[11]:02x}  (device model flags; 0=simple mode)")
                print(f"  Bytes[12]:     {resp[12]:02x} = {resp[12]}  (status code)")
                if len(resp) >= 23:
                    print(f"  Last 12 bytes: {resp[-12:].hex()}  (should be 'C0EEBDF9E5B7')")
        status = _check_response(resp, filename)

        if status != 0:
            msgs = {
                1: "SD card error on device",
                2: "Another device is already sending",
                4: "Copyright/CRC error",
                6: "Device busy or file rejected (try a shorter filename or power-cycle the fan)",
               -1: "Invalid/unrecognised response from device",
            }
            raise RuntimeError(f"Device rejected upload: {msgs.get(status, f'unknown error code {status}')}")

        print("  Device ready ✓")

        # ── 5. Stream file data ───────────────────────────────────
        print("  Streaming file data...")
        sent = 0
        chunk_size = 4096
        with open(bin_path, 'rb') as f:
            while True:
                chunk = f.read(chunk_size)
                if not chunk:
                    break
                s.sendall(chunk)
                sent += len(chunk)
                if progress_cb:
                    progress_cb(sent, file_size)
                else:
                    pct = int(sent * 40 / file_size)
                    bar = '█' * pct + '░' * (40 - pct)
                    print(f"  [{bar}] {sent:,}/{file_size:,}", end='\r', flush=True)
        print()
        print(f"  Sent {sent:,} bytes ✓")

        # ── 6. End marker ─────────────────────────────────────────
        print("  Sending end marker...")
        time.sleep(0.1)
        s.sendall(END_MARKER)
        time.sleep(0.1)

    finally:
        s.close()

    print(f"✓ Upload complete: {filename}")
    return True


def test_connection(device_ip: str = DEVICE_IP) -> bool:
    """Quick test: can we reach port 20320?"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(3.0)
        s.connect((device_ip, DEVICE_PORT))
        s.close()
        return True
    except:
        return False


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python3 device_upload.py <file.bin> [device_ip]")
        print("  python3 device_upload.py test [device_ip]")
        sys.exit(1)

    cmd = sys.argv[1]
    ip  = sys.argv[2] if len(sys.argv) > 2 else DEVICE_IP

    if cmd == 'test':
        ok = test_connection(ip)
        print(f"{'✓ Connected' if ok else '✗ Cannot reach'} {ip}:{DEVICE_PORT}")
    else:
        upload_bin(cmd, device_ip=ip)
