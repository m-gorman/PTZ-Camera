import socket
import curses
import time

# === CONFIG ===
CAMERA_IP = '192.168.1.118'
CAMERA_PORT = 52381  # Replace with correct UDP VISCA port

# === VISCA COMMANDS ===
def visca_cmd(hex_str):
    return bytes.fromhex(hex_str)

def make_pan_tilt_cmd(direction, speed):
    # direction: 'up', 'down', 'left', 'right'
    # speed: int 1-9 (VISCA: 0x01-0x09)
    speed_hex = f'{speed:02X}'
    if direction == 'up':
        return visca_cmd(f'81 01 06 01 {speed_hex} {speed_hex} 03 01 FF')
    elif direction == 'down':
        return visca_cmd(f'81 01 06 01 {speed_hex} {speed_hex} 03 02 FF')
    elif direction == 'left':
        return visca_cmd(f'81 01 06 01 {speed_hex} {speed_hex} 01 03 FF')
    elif direction == 'right':
        return visca_cmd(f'81 01 06 01 {speed_hex} {speed_hex} 02 03 FF')
    elif direction == 'stop':
        return visca_cmd('81 01 06 01 00 00 03 03 FF')
    else:
        raise ValueError('Unknown direction')

def make_zoom_cmd(action):
    # action: 'in', 'out', 'stop'
    if action == 'in':
        return visca_cmd('81 01 04 07 20 FF')
    elif action == 'out':
        return visca_cmd('81 01 04 07 30 FF')
    elif action == 'stop':
        return visca_cmd('81 01 04 07 00 FF')
    else:
        raise ValueError('Unknown zoom action')

# === UDP Socket ===
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
LOCAL_IP = '192.168.1.100'  # Your computer's IP on the Ethernet interface
sock.bind((LOCAL_IP, 0))  # 0 means use any available local port


def send_command(cmd):
    stop = bytes.fromhex("81 01 06 01 01 01 03 03 FF")
    sock.sendto(cmd, (CAMERA_IP, CAMERA_PORT))
    sock.sendto(stop, (CAMERA_IP, CAMERA_PORT))

# === UI ===
def main(stdscr):
    curses.cbreak()
    stdscr.nodelay(True)
    stdscr.clear()
    stdscr.addstr(0, 0, "Control the PTZ Camera (WASD = move, Space = stop, Q = quit, 1-9 = speed, Z/X = zoom in/out):")
    speed = 1
    last_msg = ''
    while True:
        stdscr.addstr(1, 0, f"Current speed: {speed}   ")
        key = stdscr.getch()
        if key == -1:
            continue
        try:
            ch = chr(key).lower()
        except Exception:
            continue
        if ch == 'q':
            break
        elif ch in 'wsad':
            if ch == 'w':
                send_command(make_pan_tilt_cmd('up', speed))
            elif ch == 's':
                send_command(make_pan_tilt_cmd('down', speed))
            elif ch == 'a':
                send_command(make_pan_tilt_cmd('left', speed))
            elif ch == 'd':
                send_command(make_pan_tilt_cmd('right', speed))
            last_msg = f"Sent command for '{ch}' at speed {speed}         "
        elif ch == 'z':
            send_command(make_zoom_cmd('in'))
            last_msg = "Zooming in         "
        elif ch == 'x':
            send_command(make_zoom_cmd('out'))
            last_msg = "Zooming out         "
        elif ch == ' ':
            send_command(make_pan_tilt_cmd('stop', speed))
            send_command(make_zoom_cmd('stop'))
            last_msg = "Sent stop command         "
        elif ch in '123456789':
            speed = int(ch)
            last_msg = f"Speed set to {speed}         "
        else:
            last_msg = f"Unknown key: {ch}              "
        stdscr.addstr(2, 0, last_msg)
        stdscr.refresh()

    stdscr.addstr(4, 0, "Exiting...")
    stdscr.refresh()

curses.wrapper(main)
