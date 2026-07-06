"""
Cypress H16 - Device Command Protocol
Uses the MainActivity handshake (C0EEB7C9BAA3) for status + commands.
"""
import socket, time, struct

DEVICE_IP   = '192.168.4.1'
DEVICE_PORT = 20320
MAIN_HANDSHAKE = b"C0EEB7C9BAA3C0EEBDF9E5B7"


def _encode_cmd_length(length: int) -> bytes:
    return bytes([
        length // 323,
        ((length // 17) % 19) + 99,
        ((length % 323) % 17) + 98,
    ])

def _make_command(cmd: str) -> bytes:
    payload = cmd.encode('gb2312')
    return b"C0EEB7C9BAA3" + _encode_cmd_length(len(payload)) + payload + b"C0EEBDF9E5B7"


def _decode_response_length(b12, b13, b14):
    return (b12 * 323) + ((b13 - 99) * 17) + (b14 - 98)


def get_status(device_ip=DEVICE_IP):
    """
    Connect with main handshake, read file list + device status.
    Returns dict with keys: files, current_play, device_type, power_mode,
    brightness, loop_mode, play_mode, hw_audio.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(6.0)
    s.connect((device_ip, DEVICE_PORT))
    s.sendall(MAIN_HANDSHAKE)

    data = b''
    deadline = time.time() + 6
    while time.time() < deadline:
        try:
            chunk = s.recv(4096)
            if chunk:
                data += chunk
                if data.endswith(b'C0EEBDF9E5B7'):
                    break
        except socket.timeout:
            break
    s.close()

    if len(data) < 27:
        raise RuntimeError(f"Response too short: {len(data)} bytes")

    try:
        decoded = data.decode('gb2312', errors='replace')
    except Exception:
        decoded = data.decode('ascii', errors='replace')

    if decoded[:12] != 'C0EEB7C9BAA3' or decoded[-12:] != 'C0EEBDF9E5B7':
        raise RuntimeError("Bad header/trailer in response")

    payload_len = _decode_response_length(data[12], data[13], data[14])
    msg_type    = data[15]  # 105='i' file info, 114='r' password

    if msg_type != 105:
        raise RuntimeError(f"Unexpected message type: {msg_type}")

    payload = data[16:-12]
    if len(payload) < 16:
        raise RuntimeError("Payload too short")

    status = payload[-16:]
    file_data = payload[:-16]

    files = []
    i = 0
    while i < len(file_data):
        name_len = file_data[i]
        if name_len == 0 or i + 1 + name_len > len(file_data):
            break
        name_bytes = file_data[i+1:i+1+name_len]
        try:
            name = name_bytes.decode('gb2312')
        except Exception:
            name = name_bytes.decode('ascii', errors='replace')
        files.append(name)
        i += 1 + name_len

    brightness_labels = ['High', 'Medium', 'Low']
    brightness_val = status[4]

    return {
        'files':        files,
        'current_play': int(status[0]),
        'device_type':  int(status[1]),
        'hw_audio':     int(status[2]),
        'power_mode':   int(status[3]),   # 0=on, else=sleep
        'brightness':   brightness_val,   # 0=high, 1=med, 2=low
        'brightness_label': brightness_labels[brightness_val] if brightness_val < 3 else str(brightness_val),
        'loop_mode':    int(status[5]),   # 0=loop-all, 1=loop-one
        'play_mode':    int(status[6]),   # 0=playing, 1=paused
    }


def send_command(cmd: str, device_ip=DEVICE_IP):
    """Send a single command string and optionally read back a response."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(4.0)
    s.connect((device_ip, DEVICE_PORT))
    s.sendall(MAIN_HANDSHAKE)

    # Read and discard initial status packet
    time.sleep(0.3)
    try:
        s.settimeout(1.0)
        s.recv(4096)
    except socket.timeout:
        pass

    s.settimeout(3.0)
    s.sendall(_make_command(cmd))
    time.sleep(0.2)
    s.close()


# ── Convenience wrappers ──────────────────────────────────────────────────────

def power_toggle(ip=DEVICE_IP):      send_command("a", ip)
def prev_file(ip=DEVICE_IP):         send_command("d", ip)
def next_file(ip=DEVICE_IP):         send_command("c", ip)
def play_pause(ip=DEVICE_IP):        send_command("e", ip)
def loop_all(ip=DEVICE_IP):          send_command("g", ip)
def loop_one(ip=DEVICE_IP):          send_command("h", ip)
def brightness_up(ip=DEVICE_IP):     send_command("m", ip)
def brightness_down(ip=DEVICE_IP):   send_command("l", ip)
def rotate_cw(ip=DEVICE_IP):         send_command("p", ip)
def rotate_ccw(ip=DEVICE_IP):        send_command("q", ip)
def clear_cache(ip=DEVICE_IP):       send_command("k", ip)
def format_sd(ip=DEVICE_IP):         send_command("j", ip)

def play_file(index: int, ip=DEVICE_IP):
    send_command("B" + chr(index), ip)

def delete_file(index: int, ip=DEVICE_IP):
    send_command("A" + chr(index), ip)

def set_duration(seconds: int, ip=DEVICE_IP):
    send_command("C" + chr(max(1, min(255, seconds))), ip)
