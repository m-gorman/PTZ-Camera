import socket

# === CONFIG ===
camera_ip = '192.168.1.118'
camera_port = 52381  # replace with your camera's VISCA port

# VISCA over IP uses a header + body
# Example VISCA pan left (slow):  81 01 06 01 01 02 03 01 FF
visca_pan_left = bytes.fromhex('81 01 06 01 01 02 03 01 FF')
visca_stop = bytes.fromhex('81 01 06 01 00 00 03 03 FF')


# === SEND COMMAND ===
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.sendto(visca_stop, (camera_ip, camera_port))
print("Sent VISCA pan-left command to camera.")
