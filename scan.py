import serial
import re
#import datetime

from datetime import datetime
from zoneinfo import ZoneInfo

serial_status = None
ser = None

"""
---------------------- antenna reader converter --------------------------
"""
def antenna_to_wedge(raw_hex: str) -> str:
    raw_bytes = bytes.fromhex(raw_hex)
    # Find EPC start (look for E2 header)
    idx = raw_bytes.find(b'\xE2')
    if idx == -1:
        return None
    
    epc = raw_bytes[idx:idx+12]  # EPC is 12 bytes
    # Take last 3 bytes in big endian
    wedge_id = int.from_bytes(epc[9:12], "big")
    return f"{wedge_id:08d}"  # zero-padded like wedge output

def extract_epc(frame_hex: str):
    """
    Extract EPC from the raw RFID reader frame.
    EPCs start with 'e280' (common for Gen2 UHF tags).
    """
    match = re.search(r"(e280[0-9a-f]{18})", frame_hex)
    if match:
        return match.group(1).upper()  # return EPC in uppercase
    return None
    
def extract_id(epc, start=30, end=-4):
    if not epc:
        return None
    return epc[start:end]
    
def connect_antenna():
    global ser, serial_status
    
    try:
        # Open serial port
        ser = serial.Serial(
            port='/dev/ttyUSB0',
            baudrate=57600,     # some readers use 115200, adjust if needed
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=0.3
        )
        
        serial_status = True
        print("Connected to UHF RFID reader")
        
    except KeyboardInterrupt:
        print("Exiting...")
    
    except serial.SerialException as e:
        print("No serial...")
        serial_status = False
        if 'ser' in locals() and ser.isOpen():
            ser.close()

def disconnect_antenna():
    global ser, serial_status
    
    if ser and ser.isOpen():
        ser.close()
        serial_status = None
        print("closing serial")
            
def start_scan():
    global ser
    sticker_C = "50344d50511b" #"E2806894000040344D5055"

    data = ser.read(64)  # read up to 64 bytes
    if data:
        frame_hex = data.hex()
        #print("Raw Data (hex):\t", frame_hex)

        sticker_id = extract_id(frame_hex)
        print("Scanning EPC ID:\t", sticker_id)
        now = datetime.now(ZoneInfo("Asia/Manila"))
        print("Time:\t\t", now)
        
        """
        if sticker_id:
            print("EPC ID:\t", sticker_id)
            now = datetime.now(ZoneInfo("Asia/Manila"))
            print("Time:\t\t", now)
                    
            if sticker_id == sticker_C:
                print("Sticker-ID:\tFOUND! ~C~")
            else:
                print("Sticker-ID:\tNOT FOUND")
                    
        else:
            print("Status:\tsticker not recognized....")
        """
        
        return sticker_id
