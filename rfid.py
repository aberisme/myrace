import usb.core
import usb.util

# Find the RFID reader
dev = usb.core.find(idVendor=0x04d8, idProduct=0x033f)
if dev is None:
    raise ValueError('RFID Reader not found')

# Detach kernel driver if active
if dev.is_kernel_driver_active(0):
    dev.detach_kernel_driver(0)

# Set configuration
dev.set_configuration()

# Get endpoint
cfg = dev.get_active_configuration()
intf = cfg[(0,0)]
ep = usb.util.find_descriptor(
    intf,
    custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_IN
)

def decode_rfid_data(data):
    """
    Decode RFID data to readable format
    The tag ID is typically in ASCII format in the data packet
    """
    # Convert to string, looking for ASCII printable characters
    rfid_string = ""
    for byte in data:
        # Check if byte is printable ASCII (numbers, letters)
        if 32 <= byte <= 126:  # Printable ASCII range
            rfid_string += chr(byte)
    
    return rfid_string.strip()

# Alternative method: Extract specific bytes if you know the format
def decode_rfid_specific(data):
    """
    If RFID data is in specific byte positions
    Looking at your data: [23, 204, 255, 255, 32, 5, 16, 0, 48, 0, ...]
    Bytes 13-20 contain: 80, 52, 77, 80, 81, 27, 185, 45
    Where 80='P', 52='4', 77='M', 80='P', 81='Q'
    """
    # Extract bytes that might contain the tag ID
    # Adjust these indices based on your actual data format
    tag_bytes = data[8:16]  # Try different ranges
    
    result = ""
    for byte in tag_bytes:
        if 48 <= byte <= 57:  # Numbers 0-9
            result += chr(byte)
        elif 65 <= byte <= 90:  # Uppercase letters
            result += chr(byte)
        elif 97 <= byte <= 122:  # Lowercase letters
            result += chr(byte)
    
    return result

def extract_id(epc, start=24, end=-4):
    """
    Extracts a substring from the EPC between given indexes.
    Example: extract_epc_subpart('e2806894000050344d50511bc521')
             -> substring from index 30 to -4
    """
    if not epc:
        return None
    return epc[start:end]


# Read data
try:
    print("Scan RFID tag...")
    
    while True:
        data = ep.read(ep.wMaxPacketSize, timeout=5000)
        # print("Raw data received:", list(data))
        
        # Try decoding
        # rfid_id = decode_rfid_data(data)
        # print(f"Decoded RFID: {rfid_id}")
        
        # Or use specific decoding
        # rfid_specific = decode_rfid_specific(data)
        # print(f"Specific decode: {rfid_specific}")
        
        # Show hex representation
        hex_string = ''.join([f'{b:02x}' for b in data if b != 0])
        print(extract_id(hex_string))
        
        # print("-" * 50)
        
    #data = ep.read(ep.wMaxPacketSize, timeout=5000)
    #hex_string = ''.join([f'{b:02x}' for b in data if b != 0])
    #print(f"Hex data: {hex_string}")
    
except usb.core.USBError as e:
    print(f"USB Error: {e}")
except KeyboardInterrupt:
    print("\nStopped by user")
finally:
    # Reattach kernel driver
    usb.util.release_interface(dev, 0)
    if not dev.is_kernel_driver_active(0):
        dev.attach_kernel_driver(0)
