"""
Cypress H16 - Device Info & File List
Sends the MainActivity handshake and parses the device response.
Run while connected to the fan's WiFi.

Usage: python3 device_info.py
"""
import socket, time, sys, os

DEVICE_IP   = '192.168.4.1'
DEVICE_PORT = 20320

# MainActivity uses a DIFFERENT handshake than upload
MAIN_HANDSHAKE = b"C0EEB7C9BAA3C0EEBDF9E5B7"
RESPONSE_HEADER  = "C0EEB7C9BAA3"   # 12 chars
RESPONSE_TRAILER = "C0EEBDF9E5B7"   # 12 chars

DEVICE_TYPES = {
    0: 'Type 0 (standard fan)',
    1: 'Type 1',
    2: 'Type 2',
    3: 'Type 3',
    4: 'Type 4',
    5: 'Type 5',
    6: 'Type 6',
}

def decode_length(b12, b13, b14):
    return (b12 * 323) + ((b13 - 99) * 17) + (b14 - 98)

def parse_response(data: bytes):
    """Parse the device's file-list response packet."""
    print(f"\nRaw response: {len(data)} bytes")
    print(f"Hex: {data.hex()}")
    print(f"ASCII: {repr(data[:40])}...")

    if len(data) < 27:
        print("Response too short to parse")
        return

    # Decode as GB2312 (same as the app)
    try:
        s = data.decode('gb2312', errors='replace')
    except:
        s = data.decode('ascii', errors='replace')

    print(f"\nHeader (bytes 0-11):  {repr(s[:12])}  (expect 'C0EEB7C9BAA3')")
    print(f"Trailer (last 12):    {repr(s[-12:])}  (expect 'C0EEBDF9E5B7')")

    if s[:12] != RESPONSE_HEADER or s[-12:] != RESPONSE_TRAILER:
        print("⚠ Header/trailer mismatch — raw dump:")
        for i in range(0, min(len(data), 64), 16):
            print(f"  {i:3d}: {data[i:i+16].hex()}  {repr(data[i:i+16])}")
        return

    # Decode payload length
    payload_len = decode_length(data[12], data[13], data[14])
    print(f"\nEncoded length bytes: {data[12]} {data[13]} {data[14]}")
    print(f"Decoded payload len:  {payload_len}")
    print(f"Total expected size:  {payload_len + 27} bytes, got {len(data)}")

    msg_type = data[15]
    print(f"Message type byte:    {msg_type} = 0x{msg_type:02x}  ", end='')
    if msg_type == 105:   # 'i'
        print("(file list info ✓)")
    elif msg_type == 114: # 'r'
        print("(password response)")
    else:
        print(f"(unknown type)")

    if msg_type != 105:
        return

    # Payload starts at byte 16, ends before last 12 bytes (trailer)
    payload = data[16:-12]
    print(f"\nPayload: {len(payload)} bytes")

    # Last 16 bytes of payload = device status
    if len(payload) < 16:
        print("Payload too short for status block")
        return

    status_block = payload[-16:]
    file_data    = payload[:-16]

    print(f"\n{'='*40}")
    print("  DEVICE STATUS")
    print(f"{'='*40}")
    current_play = status_block[0]
    device_type  = status_block[1]
    hw_audio     = status_block[2]
    power_mode   = status_block[3]
    brightness   = status_block[4]
    loop_mode    = status_block[5]
    play_mode    = status_block[6]

    print(f"  deviceType:     {device_type}  → {DEVICE_TYPES.get(device_type, 'unknown')}")
    print(f"  currentPlay:    #{current_play}")
    print(f"  powerMode:      {'ON' if power_mode == 0 else 'SLEEP/OFF'}")
    print(f"  brightness:     {['HIGH','MIDDLE','LOW'][brightness] if brightness < 3 else brightness}")
    print(f"  loopMode:       {'loop-all' if loop_mode == 0 else 'loop-one'}")
    print(f"  playMode:       {'playing' if play_mode == 0 else 'paused'}")
    print(f"  hwAudioVersion: {hw_audio}")
    print(f"  statusRaw:      {status_block.hex()}")

    # Parse file list entries: [1-byte len][filename bytes] repeated
    print(f"\n{'='*40}")
    print("  FILES ON DEVICE")
    print(f"{'='*40}")
    files = []
    i = 0
    while i < len(file_data):
        name_len = file_data[i]
        if name_len == 0 or i + 1 + name_len > len(file_data):
            break
        name_bytes = file_data[i+1 : i+1+name_len]
        try:
            name = name_bytes.decode('gb2312')
        except:
            name = name_bytes.decode('ascii', errors='replace')
        files.append(name)
        marker = ' ◀ CURRENTLY PLAYING' if len(files)-1 == current_play else ''
        print(f"  [{len(files)-1}] {name}{marker}")
        i += 1 + name_len

    if not files:
        print("  (no files found)")

    print(f"\nTotal: {len(files)} file(s) on device")
    return device_type, files

def main():
    print(f"Connecting to {DEVICE_IP}:{DEVICE_PORT}...")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(8.0)
    try:
        s.connect((DEVICE_IP, DEVICE_PORT))
    except Exception as e:
        print(f"✗ Cannot connect: {e}")
        print("  Make sure you're on the fan's WiFi (3D_Cricle_xxxxxx)")
        sys.exit(1)

    print(f"✓ Connected")
    print(f"Sending main handshake: {MAIN_HANDSHAKE}")
    s.sendall(MAIN_HANDSHAKE)

    print("Waiting for device response (up to 8 seconds)...")
    data = b''
    s.settimeout(8.0)
    deadline = time.time() + 8
    while time.time() < deadline:
        try:
            chunk = s.recv(4096)
            if chunk:
                data += chunk
                # Check if we have a complete packet (ends with trailer)
                if data.endswith(b'C0EEBDF9E5B7'):
                    break
        except socket.timeout:
            break

    s.close()

    if not data:
        print("✗ No response from device")
        sys.exit(1)

    parse_response(data)

if __name__ == '__main__':
    main()
