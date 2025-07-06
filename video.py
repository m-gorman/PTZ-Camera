import cv2
import socket
import time

# === CONFIG ===
CAMERA_IP = '192.168.1.118'
CAMERA_PORT = 52381  # VISCA UDP port
VIDEO_INDEX = 0  # USB camera index (usually 0 or 1)

# === VISCA SEND ===
def send_visca(hex_cmd):
    cmd = bytes.fromhex(hex_cmd)
    sock.sendto(cmd, (CAMERA_IP, CAMERA_PORT))

# VISCA COMMANDS
STOP = '81 01 06 01 00 00 03 03 FF'
ZOOM_IN = '81 01 04 07 20 FF'
ZOOM_OUT = '81 01 04 07 30 FF'

def pan_left(): send_visca('81 01 06 01 01 01 02 03 FF')
def pan_right(): send_visca('81 01 06 01 01 01 01 03 FF')
def tilt_up(): send_visca('81 01 06 01 01 01 03 01 FF')
def tilt_down(): send_visca('81 01 06 01 01 01 03 02 FF')
def stop(): send_visca(STOP)
def zoom_in(): send_visca(ZOOM_IN)
def zoom_out(): send_visca(ZOOM_OUT)

# === INIT ===
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
cap = cv2.VideoCapture(VIDEO_INDEX)
face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')

frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
frame_center = (frame_width // 2, frame_height // 2)
tracking = False
last_move = 0

print("🎯 Tracking started. Press 'q' to quit.")

while True:
    ret, frame = cap.read()
    if not ret:
        print("⚠️ Frame grab failed.")
        break

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.1, 5)

    if len(faces) == 0:
        if tracking:
            zoom_out()
            stop()
            tracking = False
        cv2.imshow('Tracking', frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
        continue

    # Track the largest face
    tracking = True
    face = max(faces, key=lambda f: f[2] * f[3])
    (x, y, w, h) = face
    face_center = (x + w // 2, y + h // 2)

    # Draw face box
    cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)

    dx = face_center[0] - frame_center[0]
    dy = face_center[1] - frame_center[1]

    # Pan/tilt logic
    threshold = 150
    now = time.time()
    if now - last_move > 0.4:  # Limit movement rate
        if dx < -threshold:
            pan_left()
        elif dx > threshold:
            pan_right()
        if dy < -threshold:
            tilt_up()
        elif dy > threshold:
            tilt_down()
        last_move = now

    # Zoom logic (face is large enough)
    if w < 400:
        zoom_in()
    elif w > 500:
        zoom_out()

    cv2.imshow('Tracking', frame)
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

# Cleanup
stop()
cap.release()
cv2.destroyAllWindows()
sock.close()
