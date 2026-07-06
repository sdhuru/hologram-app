"""
Cypress H16 Hologram Fan - Device Probe Script
Run this while connected to the device's WiFi (3D_Cricle_xxxxxx).
No internet needed. Results saved to probe_results.txt

Usage:  python3 probe_device.py
"""
import socket, time, os, sys, threading, ftplib, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

DEVICE_IP = '192.168.4.1'
RESULTS = []

def log(msg):
    print(msg)
    RESULTS.append(msg)

def section(title):
    log('\n' + '='*55)
    log(f'  {title}')
    log('='*55)

def progress(done, total, label=''):
    pct = int(done * 40 / total)
    bar = '█' * pct + '░' * (40 - pct)
    print(f'  [{bar}] {done}/{total}  {label}', end='\r', flush=True)

# ── 1. Confirm device is reachable ───────────────────────────────
section('STEP 1/8 — Basic Connectivity')
r = os.system(f'ping -c 1 -W 1000 {DEVICE_IP} > /dev/null 2>&1')
if r == 0:
    log(f'✓ Device reachable at {DEVICE_IP}')
else:
    log(f'✗ Cannot reach {DEVICE_IP}')
    log('  Make sure you are connected to 3D_Cricle_xxxxxx WiFi.')
    open('probe_results.txt','w').write('\n'.join(RESULTS))
    sys.exit(1)

# ── 2. TCP Port Scan (parallel, fast) ────────────────────────────
section('STEP 2/8 — TCP Port Scan (parallel, ~60 sec)')
log('  Scanning all 65535 ports with 200 threads...')
open_tcp = []
scanned = [0]
lock = threading.Lock()

def check_port(port):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.5)
        result = s.connect_ex((DEVICE_IP, port))
        s.close()
        with lock:
            scanned[0] += 1
            if scanned[0] % 1000 == 0:
                progress(scanned[0], 65535, f'port {port}')
        return port if result == 0 else None
    except:
        with lock:
            scanned[0] += 1
        return None

with ThreadPoolExecutor(max_workers=200) as ex:
    futures = {ex.submit(check_port, p): p for p in range(1, 65536)}
    for f in as_completed(futures):
        result = f.result()
        if result:
            open_tcp.append(result)

print()  # newline after progress bar
open_tcp.sort()
if open_tcp:
    for p in open_tcp:
        log(f'  TCP PORT {p}: OPEN ✓')
else:
    log('  No open TCP ports found')
log(f'  Result: {open_tcp}')

# ── 3. UDP Probe ─────────────────────────────────────────────────
section('STEP 3/8 — UDP Probe')
udp_ports = [50200, 50100, 9999, 8888, 6666, 5000, 4444, 3333, 1234, 7777, 12345, 54321, 80, 8080]
udp_responses = []
log(f'  Probing {len(udp_ports)} UDP ports...')
for i, port in enumerate(udp_ports):
    progress(i+1, len(udp_ports), f'port {port}')
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(1.0)
        s.sendto(b'\x00\x00\x00\x00', (DEVICE_IP, port))
        try:
            data, addr = s.recvfrom(1024)
            log(f'\n  UDP PORT {port}: RESPONSE ✓  {data.hex()[:60]}')
            udp_responses.append((port, data))
        except socket.timeout:
            pass
        s.close()
    except Exception as e:
        pass
print()
if not udp_responses:
    log('  No UDP responses received')

# ── 4. Known TCP control commands ────────────────────────────────
section('STEP 4/8 — TCP Control Commands (port 50200)')
CONTROL_CMDS = [
    ('Power ON',      bytes([0x5B, 0x01, 0x00])),
    ('Stop playback', bytes([0x5B, 0x03, 0x00])),
    ('Play',          bytes([0x5B, 0x02, 0x00])),
    ('Brightness +',  bytes([0x5B, 0x05, 0x00])),
    ('Query status',  bytes([0x5B, 0x00, 0x00])),
]
log('  Trying to connect to port 50200...')
try:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(3.0)
    s.connect((DEVICE_IP, 50200))
    log('  ✓ Connected to TCP port 50200!')
    for i, (name, cmd) in enumerate(CONTROL_CMDS):
        progress(i+1, len(CONTROL_CMDS), name)
        try:
            s.sendall(cmd)
            time.sleep(0.4)
            s.settimeout(1.5)
            try:
                resp = s.recv(256)
                log(f'\n  CMD {name}: sent {cmd.hex()}  → got: {resp.hex()}')
            except socket.timeout:
                log(f'\n  CMD {name}: sent {cmd.hex()}  → (no response)')
        except Exception as e:
            log(f'\n  CMD {name}: ERROR {e}')
    print()
    s.close()
except Exception as e:
    log(f'  ✗ Could not connect to port 50200: {e}')

# ── 5. Banner grab on open ports ─────────────────────────────────
if open_tcp:
    section('STEP 5/8 — Banner Grab on Open Ports')
    for i, port in enumerate(open_tcp):
        progress(i+1, len(open_tcp), f'port {port}')
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(2.0)
            s.connect((DEVICE_IP, port))
            try:
                banner = s.recv(256)
                log(f'\n  Port {port} banner (hex): {banner.hex()[:80]}')
                log(f'  Port {port} banner (txt): {repr(banner[:60])}')
            except socket.timeout:
                log(f'\n  Port {port}: connected, no banner sent')
            try:
                s.sendall(b'GET / HTTP/1.0\r\nHost: ' + DEVICE_IP.encode() + b'\r\n\r\n')
                resp = s.recv(512)
                log(f'  Port {port} HTTP resp: {repr(resp[:200])}')
            except:
                pass
            s.close()
        except Exception as e:
            log(f'\n  Port {port}: {e}')
    print()
else:
    section('STEP 5/8 — Banner Grab')
    log('  (skipped — no open TCP ports)')

# ── 6. FTP ───────────────────────────────────────────────────────
section('STEP 6/8 — FTP Check (port 21)')
log('  Trying FTP...')
try:
    ftp = ftplib.FTP()
    ftp.connect(DEVICE_IP, 21, timeout=3)
    log(f'  ✓ FTP connected! Welcome: {ftp.getwelcome()}')
    for user, pwd in [('anonymous','anon@'), ('admin','admin'), ('root','root'), ('','')]:
        try:
            ftp.login(user, pwd)
            log(f'  ✓ Login OK with user="{user}"')
            log(f'  Files: {ftp.nlst()}')
            break
        except Exception as e:
            log(f'  Login user="{user}": {e}')
    ftp.quit()
except Exception as e:
    log(f'  ✗ FTP not available: {e}')

# ── 7. HTTP ──────────────────────────────────────────────────────
section('STEP 7/8 — HTTP Check')
http_ports = [80, 8080, 8888, 5000, 443, 3000, 4000, 9000]
log(f'  Trying {len(http_ports)} HTTP ports...')
for i, port in enumerate(http_ports):
    progress(i+1, len(http_ports), f'port {port}')
    try:
        url = f'http://{DEVICE_IP}:{port}/'
        req = urllib.request.urlopen(url, timeout=2)
        body = req.read(500)
        log(f'\n  ✓ HTTP port {port}: status {req.status} — {repr(body[:100])}')
    except urllib.error.HTTPError as e:
        log(f'\n  HTTP port {port}: HTTP {e.code} (server IS there!)')
    except Exception as e:
        pass
print()

# ── 8. UDP Broadcast Discovery ───────────────────────────────────
section('STEP 8/8 — UDP Broadcast Discovery')
log('  Sending broadcast probes and listening 5 seconds...')
try:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(1.0)
    for probe in [b'\xff\xff\xff\xff', b'SEARCH', b'\x5b\x00\x00', b'WHO', b'\x00'*8]:
        for bcast in ['255.255.255.255', '192.168.4.255']:
            for port in [50200, 9999, 8888, 5000]:
                try:
                    s.sendto(probe, (bcast, port))
                except:
                    pass
    deadline = time.time() + 5
    found = False
    while time.time() < deadline:
        remaining = int(deadline - time.time())
        progress(5 - remaining, 5, f'{remaining}s remaining')
        try:
            data, addr = s.recvfrom(1024)
            log(f'\n  ✓ Response from {addr}: {data.hex()[:60]}')
            found = True
        except socket.timeout:
            pass
    print()
    if not found:
        log('  No broadcast responses')
    s.close()
except Exception as e:
    log(f'  Broadcast error: {e}')

# ── Summary ───────────────────────────────────────────────────────
section('SUMMARY')
log(f'  Open TCP ports : {open_tcp if open_tcp else "none"}')
log(f'  UDP responses  : {[(p, d.hex()[:20]) for p,d in udp_responses] if udp_responses else "none"}')
log(f'\n  Save probe_results.txt and share it to identify the upload protocol.')

out = '\n'.join(RESULTS)
with open('probe_results.txt', 'w') as f:
    f.write(out)
print(f'\n✓ Done! Results saved to probe_results.txt')
