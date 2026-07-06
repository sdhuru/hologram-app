"""
Quick standalone upload test — run while connected to fan WiFi.
Usage:  python3 test_upload.py <file.bin>
        python3 test_upload.py  (uses a tiny black test frame)
"""
import sys, os, tempfile
sys.path.insert(0, os.path.dirname(__file__))
from device_upload import upload_bin, test_connection

DEVICE_IP = '192.168.4.1'

# Check connectivity first
print(f"Checking connection to {DEVICE_IP}:20320...")
if not test_connection(DEVICE_IP):
    print("✗ Cannot reach device. Are you connected to 3D_Cricle_xxxxxx WiFi?")
    sys.exit(1)
print("✓ Device reachable\n")

if len(sys.argv) > 1:
    bin_path = sys.argv[1]
else:
    # Create a minimal 1-frame all-black BIN for testing
    print("No file given — creating a tiny black test frame...")
    tmp = tempfile.NamedTemporaryFile(suffix='.bin', delete=False)
    tmp.write(bytes(224 * 3 * 288))  # one black frame
    tmp.close()
    bin_path = tmp.name
    print(f"Created test BIN: {bin_path}\n")

# Try with a short simple filename first
try:
    upload_bin(bin_path, filename='test.bin', device_ip=DEVICE_IP)
    print('\n✓ SUCCESS! Upload worked.')
except Exception as e:
    print(f"\n✗ FAILED: {e}")
    print("\nTrying alternate filename 'a.bin'...")
    try:
        upload_bin(bin_path, filename='a.bin', device_ip=DEVICE_IP)
        print("\n✓ SUCCESS with 'a.bin'!")
    except Exception as e2:
        print(f"\n✗ FAILED again: {e2}")
        print("\nCheck the raw response bytes above for clues.")
