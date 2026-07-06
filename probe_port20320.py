"""
Cypress H16 Hologram Fan - Port 20320 Protocol Probe
The device has ONE open port: 20320. This script tries to speak its language.

Run while connected to the fan's WiFi:
    python3 probe_port20320.py

Results saved to port20320_results.txt
"""
import socket, time, sys, os, struct

DEVICE_IP = '192.168.4.1'
PORT = 20320
RESULTS = []

def log(msg):
    print(msg)
    RESULTS.append(str(msg))

def save():
    with open('port20320_results.txt', 'w') as f:
        f.write('\n'.join(RESULTS))

def connect(timeout=5.0):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    s.connect((DEVICE_IP, PORT))
    return s

def try_cmd(label, data, wait=1.5):
    """Send data, collect response, return (sent_hex, received_hex)."""
    try:
        s = connect()
        # First listen for any banner
        try:
            s.settimeout(0.5)
            banner = s.recv(256)
            if banner:
                log(f'  [{label}] Device sent banner first: {banner.hex()}  {repr(banner[:40])}')
        except socket.timeout:
            pass

        s.settimeout(wait)
        s.sendall(data)
        time.sleep(0.1)
        resp = b''
        try:
            while True:
                chunk = s.recv(4096)
                if not chunk:
                    break
                resp += chunk
        except socket.timeout:
            pass
        s.close()

        if resp:
            log(f'  [{label}] sent: {data.hex()[:40]}  GOT RESPONSE ({len(resp)} bytes):')
            log(f'           hex: {resp.hex()[:120]}')
            log(f'           txt: {repr(resp[:80])}')
        else:
            log(f'  [{label}] sent: {data.hex()[:40]}  → (no response)')
        return resp
    except Exception as e:
        log(f'  [{label}] ERROR: {e}')
        return b''

# ── Confirm device is up ──────────────────────────────────────────
log('='*55)
log('  Port 20320 Protocol Probe')
log('='*55)
r = os.system(f'ping -c 1 -W 1000 {DEVICE_IP} > /dev/null 2>&1')
if r != 0:
    log('✗ Device not reachable. Connect to 3D_Cricle_xxxxxx WiFi first.')
    save(); sys.exit(1)
log(f'✓ Device at {DEVICE_IP}, probing port {PORT}\n')

# ── SECTION 1: Known hologram fan commands ────────────────────────
log('\n--- 1. Known 3-byte control commands (0x5B prefix) ---')
cmds_5b = [
    ('Power ON',        bytes([0x5B, 0x01, 0x00])),
    ('Power OFF',       bytes([0x5B, 0x02, 0x00])),
    ('Play',            bytes([0x5B, 0x03, 0x00])),
    ('Pause',           bytes([0x5B, 0x04, 0x00])),
    ('Stop',            bytes([0x5B, 0x05, 0x00])),
    ('Next file',       bytes([0x5B, 0x06, 0x00])),
    ('Prev file',       bytes([0x5B, 0x07, 0x00])),
    ('Brightness+',     bytes([0x5B, 0x08, 0x00])),
    ('Brightness-',     bytes([0x5B, 0x09, 0x00])),
    ('Query status',    bytes([0x5B, 0x00, 0x00])),
]
for label, cmd in cmds_5b:
    try_cmd(label, cmd)

# ── SECTION 2: Null / single bytes ───────────────────────────────
log('\n--- 2. Single byte probes ---')
for b in [0x00, 0x01, 0xFF, 0xAA, 0x55, 0x7E, 0xA5]:
    try_cmd(f'byte 0x{b:02X}', bytes([b]))

# ── SECTION 3: Common protocol prefixes ──────────────────────────
log('\n--- 3. Common protocol magic bytes / headers ---')
probes = [
    ('zeros-4',     b'\x00\x00\x00\x00'),
    ('ones-4',      b'\xFF\xFF\xFF\xFF'),
    ('AT',          b'AT\r\n'),
    ('AT+hello',    b'AT+HELLO\r\n'),
    ('HELLO',       b'HELLO\r\n'),
    ('GET /',       b'GET / HTTP/1.0\r\n\r\n'),
    ('HEAD /',      b'HEAD / HTTP/1.0\r\n\r\n'),
    ('magic-AA55',  bytes([0xAA, 0x55, 0x00, 0x00])),
    ('magic-55AA',  bytes([0x55, 0xAA, 0x00, 0x00])),
    ('magic-A5A5',  bytes([0xA5, 0xA5, 0x00, 0x00])),
    ('start-0xA0',  bytes([0xA0, 0x01, 0x00, 0x00])),
    ('start-0xB0',  bytes([0xB0, 0x01, 0x00, 0x00])),
    ('start-0xC0',  bytes([0xC0, 0x01, 0x00, 0x00])),
    ('start-0xF0',  bytes([0xF0, 0x01, 0x00, 0x00])),
    ('len-prefix-1',struct.pack('>I', 1) + b'\x01'),
    ('len-prefix-4',struct.pack('<I', 4) + b'\x01\x02\x03\x04'),
]
for label, data in probes:
    try_cmd(label, data)

# ── SECTION 4: File-transfer style openers ────────────────────────
log('\n--- 4. File transfer protocol probes ---')
# Many custom protocols announce filename + size first
test_name = b'TEST.BIN'
test_size = 100
file_probes = [
    ('name+size LE',    test_name + b'\x00' + struct.pack('<I', test_size)),
    ('name+size BE',    test_name + b'\x00' + struct.pack('>I', test_size)),
    ('size+name',       struct.pack('<I', test_size) + test_name + b'\x00'),
    ('cmd+name',        bytes([0x01]) + test_name + b'\x00'),
    ('cmd+size+name',   bytes([0x01]) + struct.pack('<I', test_size) + test_name + b'\x00'),
    ('upload-str',      b'UPLOAD:TEST.BIN:100\r\n'),
    ('put-str',         b'PUT TEST.BIN 100\r\n'),
    ('file-str',        b'FILE TEST.BIN\r\n'),
    ('send-str',        b'SEND TEST.BIN 100\r\n'),
]
for label, data in file_probes:
    try_cmd(label, data)

# ── SECTION 5: Send tiny real BIN data ───────────────────────────
log('\n--- 5. Send actual BIN payload (tiny black frame chunk) ---')
# One angular column of black = 672 zero bytes
tiny_payload = bytes(672)  # one black column
tiny_probes = [
    ('raw-672-zeros',   tiny_payload),
    ('size-then-data',  struct.pack('<I', len(tiny_payload)) + tiny_payload),
    ('name-size-data',  b'TEST.BIN\x00' + struct.pack('<I', len(tiny_payload)) + tiny_payload),
]
for label, data in tiny_probes:
    try_cmd(label, data, wait=2.0)

# ── SECTION 6: Long listen — maybe device broadcasts on connect ───
log('\n--- 6. Connect and listen silently for 5 seconds ---')
try:
    log('  Connecting and listening...')
    s = connect(timeout=6.0)
    s.settimeout(5.0)
    received = b''
    deadline = time.time() + 5
    while time.time() < deadline:
        remaining = int(deadline - time.time())
        print(f'  Listening... {remaining}s', end='\r', flush=True)
        try:
            chunk = s.recv(1024)
            if chunk:
                received += chunk
                log(f'\n  ✓ Device spontaneously sent {len(chunk)} bytes: {chunk.hex()[:80]}')
                log(f'    ascii: {repr(chunk[:60])}')
        except socket.timeout:
            pass
    print()
    if not received:
        log('  Device sent nothing unprompted.')
    s.close()
except Exception as e:
    log(f'  ERROR: {e}')

# ── SECTION 7: APK string search clues ───────────────────────────
log('\n--- 7. App APK protocol clues (check ~/Desktop/spin/3D Circle.apk) ---')
apk = os.path.expanduser('~/Desktop/spin/3D Circle.apk')
if os.path.exists(apk):
    log(f'  APK found at {apk}')
    log(f'  Running strings search for protocol hints...')
    import subprocess, zipfile

    # Extract and search the APK (it's a ZIP)
    keywords = [b'20320', b'upload', b'UPLOAD', b'send', b'SEND', b'0x5B',
                b'.bin', b'.BIN', b'socket', b'TCP', b'port', b'PORT',
                b'connect', b'CONNECT', b'file', b'FILE']
    hits = []
    try:
        with zipfile.ZipFile(apk, 'r') as z:
            for name in z.namelist():
                if name.endswith('.dex') or name.endswith('.so') or 'classes' in name:
                    data = z.read(name)
                    for kw in keywords:
                        idx = 0
                        while True:
                            pos = data.find(kw, idx)
                            if pos == -1:
                                break
                            context = data[max(0,pos-20):pos+60]
                            # Filter to printable context
                            printable = bytes(b if 32 <= b < 127 else 46 for b in context)
                            hit = f'{name}@{pos}: {printable.decode()}'
                            if hit not in hits:
                                hits.append(hit)
                                log(f'  FOUND: {hit}')
                            idx = pos + 1
    except Exception as e:
        log(f'  APK parse error: {e}')
    if not hits:
        log('  No keyword hits in APK')
else:
    log(f'  APK not found at {apk}')

# ── Done ──────────────────────────────────────────────────────────
log('\n' + '='*55)
log('  DONE — share port20320_results.txt')
log('='*55)
save()
print(f'\n✓ Complete! Results → port20320_results.txt')
