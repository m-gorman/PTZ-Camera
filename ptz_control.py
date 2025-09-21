import socket
import time

class PtzControl:
    def __init__(self, camera_ip="192.168.1.118", local_ip="192.168.1.100", port=52381):
        self.camera_ip = camera_ip
        self.camera_port = port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

        self.last_pan_dir = 0x03  # start as 'stop'
        self.last_tilt_dir = 0x03

        if local_ip:
            self.sock.bind((local_ip, 0))  # Bind to specific local IP

        # PTZ state
        self.last_pan_dir = 0x03  # 0x03 = stop
        self.last_tilt_dir = 0x03
        self.last_ptz_time = 0
        self.throttle_interval = 0.3  # in seconds

        self.has_moved_since_last_stop = True

        # Zoom level attribute (updated by external OCR)
        self.zoom_level = None

        self.autofocus_on()

    def send(self, visca_bytes):
        self.sock.sendto(visca_bytes, (self.camera_ip, self.camera_port))

    def send_with_response(self, visca_bytes, timeout=1.0):
        """Send VISCA command and wait for response"""
        
        # Set socket timeout
        self.sock.settimeout(timeout)
        
        try:
            # Send the command
            self.sock.sendto(visca_bytes, (self.camera_ip, self.camera_port))
            
            # Wait for response
            response, addr = self.sock.recvfrom(1024)
            print(f"Received response from {addr}: {response.hex()}")
            return response
        except socket.timeout:
            print("Timeout waiting for response")
            return None
        except Exception as e:
            print(f"Error receiving response: {e}")
            return None
        finally:
            # Reset socket to blocking mode
            self.sock.settimeout(None)

    def update_zoom_level(self, zoom_level):
        """Update the zoom level (called by external OCR)"""
        self.zoom_level = zoom_level

    def get_zoom_level(self):
        """Get the current zoom level"""
        return self.zoom_level

    def autofocus_on(self):
        # Command to enable autofocus
        self.send(bytes([0x81, 0x01, 0x04, 0x38, 0x02, 0xFF]))

    def autofocus_off(self):
        # Command to disable autofocus (manual focus mode)
        self.send(bytes([0x81, 0x01, 0x04, 0x38, 0x03, 0xFF]))

    def focus_near(self, level=0x03):
        # Focus near (variable speed 0x00 to 0x07)
        self.send(bytes([0x81, 0x01, 0x04, 0x08, 0x20 + level, 0xFF]))

    def focus_far(self, level=0x03):
        # Focus far (variable speed 0x00 to 0x07)
        self.send(bytes([0x81, 0x01, 0x04, 0x08, 0x30 + level, 0xFF]))

    def focus_stop(self):
        # Stop focus movement
        self.send(bytes([0x81, 0x01, 0x04, 0x08, 0x00, 0xFF]))

    def zoom_in(self, level=0x03):
        # Zoom in (variable speed 0x00 to 0x07)
        self.send(bytes([0x81, 0x01, 0x04, 0x07, 0x20 + level, 0xFF]))

    def zoom_out(self, level=0x03):
        self.send(bytes([0x81, 0x01, 0x04, 0x07, 0x30 + level, 0xFF]))

    def zoom_stop(self):
        self.send(bytes([0x81, 0x01, 0x04, 0x07, 0x00, 0xFF]))

    def pan_tilt(self, pan_speed, tilt_speed, pan_dir, tilt_dir):
        now = time.time()

        self.has_moved_since_last_stop = True

        # Only send if direction changed or enough time has passed
        if (pan_dir != self.last_pan_dir or tilt_dir != self.last_tilt_dir or
            now - self.last_ptz_time > self.throttle_interval):

            cmd = bytes([
                0x81, 0x01, 0x06, 0x01,
                pan_speed, tilt_speed,
                pan_dir, tilt_dir,
                0xFF
            ])
            self.send(cmd)

            self.last_pan_dir = pan_dir
            self.last_tilt_dir = tilt_dir
            self.last_ptz_time = now

    def stop(self):
        
        if not self.has_moved_since_last_stop:
            return
        
                # Stop movement (send only if not already stopped)
        self.pan_tilt(0x00, 0x00, 0x03, 0x03)
        self.has_moved_since_last_stop = False
