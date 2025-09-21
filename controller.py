import hid
import time
from PyQt5.QtCore import QThread, pyqtSignal
from ptz_control import PtzControl

REPORT_LEN = 8  # Your joystick sends 8 bytes

# Mapping
AXIS_MAP = {
    "LX": 0,  # Left stick X
    "LY": 1,  # Left stick Y
    "RX": 3,  # Right stick X
    "RY": 4,  # Right stick Y
}
BUTTON_BYTE = 5  # Byte containing main buttons
SHOULDER_BYTE = 6  # Byte for shoulders (optional)

class JoystickController(QThread):
    button_pressed = pyqtSignal(int)
    button_released = pyqtSignal(int)
    joystick_moved = pyqtSignal(str, int)

    def __init__(self, vendor_id=None, product_id=None, parent=None, ptz_camera=None):
        super().__init__(parent)
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.running = False
        self.device = None
        
        # PTZ camera control
        self.ptz = ptz_camera or PtzControl()
        
        # Joystick state for PTZ control
        self.joystick_deadzone = 20
        self.joystick_values = {"LX": 128, "LY": 128, "RX": 128, "RY": 128}
        self.last_joystick_change_time = 0
        self.joystick_settle_time = 0.1  # Wait 100ms after last joystick change before sending command
        self.pending_ptz_update = False
        
        # Focus mode tracking
        self.manual_focus_mode = False

        # Back-compat callbacks (optional to override)
        # These are invoked in addition to signals
        # so existing code that overrides these still works
        # while Qt code can connect to the signals.
        #
        # Example connections in Qt code:
        # controller.button_pressed.connect(handler)
        # controller.joystick_moved.connect(handler)
        #
        # Default implementations just print.
        # Override in subclasses if needed.

    def on_button_press(self, button_num):
        # print(f"Button {button_num} pressed")
        
        if button_num == 6:
            print("[FOCUS] Switching to manual focus mode")
            self.ptz.autofocus_on()
        # Handle focus controls
        elif button_num == 7:
            if not self.manual_focus_mode:
                print("[FOCUS] Switching to manual focus mode")
                self.ptz.autofocus_off()
                self.manual_focus_mode = True
            print("[FOCUS] Focus near")
            self.ptz.focus_near(0x03)
        elif button_num == 8:
            if not self.manual_focus_mode:
                print("[FOCUS] Switching to manual focus mode")
                self.ptz.autofocus_off()
                self.manual_focus_mode = True
            print("[FOCUS] Focus far")
            self.ptz.focus_far(0x03)

    def on_button_release(self, button_num):
        print(f"Button {button_num} released")
        
        # Stop focus movement when buttons are released
        if button_num in [7, 8]:
            print("[FOCUS] Focus stop")
            self.ptz.focus_stop()

    def on_joystick_move(self, axis_name, value):
        # print(f"{axis_name} moved to {value}")
        
        # Update joystick values and mark that we need a PTZ update
        if axis_name in self.joystick_values:
            self.joystick_values[axis_name] = value
            self.last_joystick_change_time = time.time()
            self.pending_ptz_update = True

    def _open_device(self):
        vid, pid = self.vendor_id, self.product_id
        if vid is None or pid is None:
            for d in hid.enumerate():
                if "joystick" in (d.get("product_string") or "").lower():
                    vid, pid = d["vendor_id"], d["product_id"]
                    break
        if vid is None or pid is None:
            raise RuntimeError("No joystick found")
        print(f"Opened {vid:04x}:{pid:04x}")
        self.device = hid.Device(vid=vid, pid=pid)

    def run(self):
        self.running = True
        try:
            self._open_device()
        except Exception as exc:
            print(f"[JoystickController] Failed to open device: {exc}")
            return

        prev_axes = {axis: None for axis in AXIS_MAP}
        prev_buttons = 0

        while self.running:
            try:
                data = self.device.read(REPORT_LEN, timeout=10)
            except Exception as exc:
                print(f"[JoystickController] Read error: {exc}")
                break

            if not data:
                # Check if joystick has settled and we need to send a PTZ update
                self._check_joystick_settled()
                continue

            # Axes
            for axis, idx in AXIS_MAP.items():
                val = data[idx]
                if val != prev_axes[axis]:
                    prev_axes[axis] = val
                    if "Y" in axis:
                        val = 255 - val
                    self.joystick_moved.emit(axis, val)
                    self.on_joystick_move(axis, val)

            # Buttons
            btn_mask = data[BUTTON_BYTE]
            for i in range(8):
                mask = 1 << i
                prev_state = bool(prev_buttons & mask)
                curr_state = bool(btn_mask & mask)
                if curr_state != prev_state:
                    if curr_state:
                        self.button_pressed.emit(i + 1)
                        self.on_button_press(i + 1)
                    else:
                        self.button_released.emit(i + 1)
                        self.on_button_release(i + 1)
            prev_buttons = btn_mask
            
            self._check_joystick_settled()

        # Cleanup
        try:
            if self.device is not None:
                self.device.close()
        except Exception:
            pass

    def stop(self):
        self.running = False
        # Stop PTZ movement when shutting down
        if hasattr(self, 'ptz'):
            self.ptz.stop()
            self.ptz.zoom_stop()
        # run() loops with a 10ms timeout so it exits promptly
        self.quit()
        self.wait()

    def _check_joystick_settled(self):
        """Check if joystick has settled and send PTZ command if needed"""
        if not self.pending_ptz_update:
            return
            
        now = time.time()
        if now - self.last_joystick_change_time >= self.joystick_settle_time:
            print(f">>> JOYSTICK SETTLED: Sending command after {(now - self.last_joystick_change_time)*1000:.1f}ms")
            self.pending_ptz_update = False
            self.update_ptz_from_joystick()

    def update_ptz_from_joystick(self):
        """Update PTZ camera based on current joystick state"""
        
        lx = self.joystick_values.get("LX", 128)
        ly = self.joystick_values.get("LY", 128)
        ry = self.joystick_values.get("RY", 128)
        dz = self.joystick_deadzone

        # Pan (LX): Left stick horizontal
        pan_dir = 0x03  # stop
        pan_speed = 0x00
        # print(f"LX: {lx}, LY: {ly}, RY: {ry}")

        if lx < 127:
            pan_dir = 0x01  # left
        elif lx > 129:
            pan_dir = 0x02  # right
        pan_pct = abs(128 - lx) / 128.0
        pan_speed = self._map_pct_to_speed(pan_pct)

        # Tilt (LY): Left stick vertical (already inverted in controller)
        tilt_dir = 0x03  # stop
        tilt_speed = 0x00
        
        if ly > 129:
            tilt_dir = 0x01  # up
        elif ly < 127:
            tilt_dir = 0x02  # down
        tilt_pct = abs(128 - ly) / 128.0
       # print(f"Tilt pct: {tilt_pct}", "Pan pct: {pan_pct}")
        tilt_speed = self._map_pct_to_speed(tilt_pct)

        print(f"Pan dir: {pan_dir}, Pan speed: {pan_speed}, Tilt dir: {tilt_dir}, Tilt speed: {tilt_speed}")

        # Apply pan/tilt movement
        if pan_dir != 0x03 or tilt_dir != 0x03:
            print(f">>> CALLING PT: pan_speed={pan_speed:02x}, tilt_speed={tilt_speed:02x}, pan_dir={pan_dir}, tilt_dir={tilt_dir}")
            self.ptz.pan_tilt(pan_speed, tilt_speed, pan_dir, tilt_dir)
        else:
            self.ptz.stop()

        # Zoom (RY): Right stick vertical
        if abs(ry - 128) > dz:
            zoom_pct = min(1.0, max(0.0, (abs(ry - 128) - dz) / (127 - dz)))
            zoom_speed = self._map_pct_to_speed(zoom_pct)
            if ry > 128 + dz:
                self.ptz.zoom_in(zoom_speed)  # up = zoom in
            else:
                self.ptz.zoom_out(zoom_speed)  # down = zoom out
        else:
            self.ptz.zoom_stop()

    def _map_pct_to_speed(self, pct):
       # print(f"Mapping {pct} to speed")
        """Map 0..1 percentage to VISCA speed 0x01..0x0F"""
        if pct < 0.8:
            return 0x01
        elif pct < 0.30:
            return 0x02
        elif pct < 0.50:
            return 0x03
        elif pct < 0.27:
            return 0x04
        elif pct < 0.34:
            return 0x05
        elif pct < 0.41:
            return 0x06
        elif pct < 0.48:
            return 0x07
        elif pct < 0.55:
            return 0x08
        elif pct < 0.62:
            return 0x09
        elif pct < 0.69:
            return 0x0A
        elif pct < 0.76:
            return 0x0B
        elif pct < 0.83:
            return 0x0C
        elif pct < 0.9:
            return 0x0D
        elif pct < 0.96:
            return 0x0E
        else:
            return 0x0F

    def set_deadzone(self, deadzone):
        """Set joystick deadzone (0-127)"""
        self.joystick_deadzone = max(0, min(127, deadzone))
        print(f"[JOYSTICK] Deadzone set to {self.joystick_deadzone}")

    def set_settle_time(self, settle_seconds):
        """Set the joystick settle time before sending PTZ commands in seconds"""
        self.joystick_settle_time = max(0.01, settle_seconds)  # Minimum 10ms
        print(f"[PTZ] Joystick settle time set to {self.joystick_settle_time:.3f} seconds")

    def get_ptz_camera(self):
        """Get the PTZ camera instance"""
        return self.ptz

    def toggle_focus_mode(self):
        """Toggle between auto and manual focus modes"""
        if self.manual_focus_mode:
            print("[FOCUS] Switching to auto focus mode")
            self.ptz.autofocus_on()
            self.manual_focus_mode = False
        else:
            print("[FOCUS] Switching to manual focus mode")
            self.ptz.autofocus_off()
            self.manual_focus_mode = True
        return self.manual_focus_mode

    def get_focus_mode(self):
        """Get current focus mode"""
        return "manual" if self.manual_focus_mode else "auto"

if __name__ == "__main__":
    controller = JoystickController()
    controller.start()
    while 1:
        continue
