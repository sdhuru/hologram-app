"""Upload an original demo BIN from the SD card to confirm device format."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from device_upload import upload_bin, test_connection

DEVICE_IP = '192.168.4.1'

if not test_connection(DEVICE_IP):
    print("✗ Not connected to fan WiFi")
    sys.exit(1)
print("✓ Device reachable\n")

# Upload the smallest original demo file
bin_path = os.path.expanduser('~/Desktop/spin/120.BIN')
print(f"Uploading ORIGINAL demo file: 120.BIN")
print("Watch the fan — if it shows a recognisable pattern, format is correct.\n")
upload_bin(bin_path, filename='demo120.bin', device_ip=DEVICE_IP)
