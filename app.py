import sys
import cv2
import time
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QListWidget, QListWidgetItem,
    QHBoxLayout, QSizePolicy
)
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtCore import QTimer, QThread, pyqtSignal, Qt
from PyQt5.QtGui import QMouseEvent
from ultralytics import YOLO
from control import PtzCamera
from detection_smoother import DetectionSmoother
from ocr_zoom_recognizer import OCRZoomRecognizer
from controller import JoystickController


class KeyboardHandler(QThread):
    """Separate thread for handling keyboard input"""
    
    # Signals for different keyboard events
    toggle_yolo_signal = pyqtSignal()
    key_pressed_signal = pyqtSignal(str)  # Generic signal for any key press
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.running = False
        self.parent_widget = parent
        
    def run(self):
        """Main thread loop - this will be expanded for more complex keyboard handling"""
        self.running = True
        # Note: This thread monitors keyboard events through the parent widget's events
        # The actual event handling is done through Qt's event system
        while self.running:
            self.msleep(10)  # Small delay to prevent high CPU usage
    
    def stop(self):
        """Stop the keyboard handler thread"""
        self.running = False
        self.quit()
        self.wait()
    
    def handle_key_press(self, key_text):
        """Process keyboard input and emit appropriate signals"""
        key_lower = key_text.lower()
        
        # Emit specific signals for known commands
        if key_lower == 't':
            self.toggle_yolo_signal.emit()
        
        # Emit generic signal for any key press (for future extensions)
        self.key_pressed_signal.emit(key_lower)


class ClickableLabel(QLabel):
    clicked = pyqtSignal(int, int)  # Signal to emit x, y coordinates
    wheel_zoomed = pyqtSignal(int)  # Signal to emit zoom direction (1 for in, -1 for out)
    
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(event.x(), event.y())
        super().mousePressEvent(event)
    
    def wheelEvent(self, event):
        # Get the wheel delta (positive = scroll up, negative = scroll down)
        delta = event.angleDelta().y()
        if delta > 0:
            self.wheel_zoomed.emit(1)  # Zoom in
        elif delta < 0:
            self.wheel_zoomed.emit(-1)  # Zoom out
        event.accept()


class YoloWorker(QThread):
    result_ready = pyqtSignal(list)

    def __init__(self, model):
        super().__init__()
        self.model = model
        self.frame = None
        self.running = True

    def run(self):
        while self.running:
            if self.frame is not None:
                results = self.model.track(self.frame, persist=True, verbose=False)[0]
                detections = []
                for box in results.boxes:
                    x1, y1, x2, y2 = map(int, box.xyxy[0])
                    label = self.model.names[int(box.cls[0])]
                    track_id = int(box.id[0]) if box.id is not None else -1
                    detections.append({
                        'label': label,
                        'id': track_id,
                        'bbox': (x1, y1, x2, y2)
                    })
                self.result_ready.emit(detections)
            time.sleep(0.01)

    def update_frame(self, frame):
        self.frame = frame.copy()

    def stop(self):
        self.running = False
        self.quit()
        self.wait()


class OCRWorker(QThread):
    zoom_level_ready = pyqtSignal(object)  # Signal to emit zoom level result

    def __init__(self, ocr_recognizer):
        super().__init__()
        self.ocr_recognizer = ocr_recognizer
        self.frame = None
        self.running = True

    def run(self):
        while self.running:
            if self.frame is not None:
                try:
                    # Process frame with OCR recognizer
                    zoom_level = self.ocr_recognizer.process_frame(self.frame)
                    self.zoom_level_ready.emit(zoom_level)
                except Exception as e:
                    print(f"OCR processing error: {e}")
                    self.zoom_level_ready.emit(None)
                self.frame = None  # Clear frame after processing
            time.sleep(0.01)

    def update_frame(self, frame):
        self.frame = frame.copy()

    def stop(self):
        self.running = False
        self.quit()
        self.wait()


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("YOLO Object Detection Viewer - Press 't' to toggle detection")
        self.setMinimumSize(800, 600)
        self.setFocusPolicy(Qt.StrongFocus)  # Enable keyboard focus
        self.ptz = PtzCamera()
        self.ocr_recognizer = OCRZoomRecognizer()

        self.layout = QHBoxLayout()
        self.setLayout(self.layout)

        self.image_label = ClickableLabel()
        self.image_label.setScaledContents(True)
        self.image_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.clicked.connect(self.handle_image_click)
        self.image_label.wheel_zoomed.connect(self.handle_wheel_zoom)
        self.layout.addWidget(self.image_label)

        self.overlay_list = QListWidget(self.image_label)
        self.overlay_list.setStyleSheet("""
            QListWidget {
                background-color: rgba(0, 0, 0, 128);
                color: white;
                font-size: 16px;
                border: none;
                padding: 5px;
            }
            QListWidget::item:selected {
                background-color: red;
                color: white;
            }
        """)
        self.overlay_list.setSelectionMode(QListWidget.SingleSelection)
        self.overlay_list.move(10, 10)
        self.overlay_list.resize(300, 400)
        self.overlay_list.itemClicked.connect(self.handle_item_clicked)
        self.selected_object_key = None

        self.zoom_label = QLabel(self.image_label)
        self.zoom_label.setStyleSheet("border: 2px solid red;")
        self.zoom_label.setFixedSize(400, 400)  # square zoom view
        self.zoom_label.move(10, self.image_label.height() - 170)
        self.zoom_label.hide()

        self.cap = cv2.VideoCapture(0)
        self.model = YOLO("yolov8n.pt")
        self.worker = YoloWorker(self.model)
        self.worker.result_ready.connect(self.handle_detections)
        self.worker.start()

        self.joystick_controller = JoystickController()
        self.joystick_controller.start()

        # Initialize OCR worker
        self.ocr_worker = OCRWorker(self.ocr_recognizer)
        self.ocr_worker.zoom_level_ready.connect(self.handle_ocr_result)
        self.ocr_worker.start()

        self.detections = []
        self.last_frame = None
        self.target_found = False
        self.had_target_previous_frame = False  # Track if we had a target in the previous frame
        self.smoother = DetectionSmoother(min_frames=1, max_miss=2)
        self.bbox_history = {}  # {id: [bbox, ...]}
        self.history_len = 1
        
        # Frame counter for OCR updates
        self.frame_counter = 0
        self.ocr_update_interval = 30  # Update OCR every 30 frames
        
        # Zoom control attributes
        self.zoom_threshold_x = 200  # pixels from center for zoom consideration
        self.zoom_threshold_y = 200
        self.min_target_size = 0.5  # minimum target size percentage to trigger zoom in
        self.max_target_size = 0.6   # maximum target size percentage before zoom out
        self.zoom_speed = 0x03       # default zoom speed (0x00-0x07)
        self.last_zoom_action = None  # track last zoom action to prevent oscillation
        self.zoom_cooldown = 0       # cooldown timer for zoom actions

        # Click indicator tracking
        self.click_indicator = None  # (x, y, frames_remaining)
        self.click_indicator_duration = 5  # frames to show the indicator

        self.timer = QTimer()
        self.timer.timeout.connect(self.update_frame)
        self.timer.start(16)
        
        # Timer for stopping camera movement after click
        self.movement_timer = QTimer()
        self.movement_timer.setSingleShot(True)
        self.movement_timer.timeout.connect(self.stop_camera_movement)
        
        # YOLO detection toggle state
        self.yolo_enabled = True
        
        # Initialize keyboard handler thread
        self.keyboard_handler = KeyboardHandler(self)
        self.keyboard_handler.toggle_yolo_signal.connect(self.toggle_yolo_detection)
        self.keyboard_handler.key_pressed_signal.connect(self.handle_generic_key_press)
        self.keyboard_handler.start()

    def keyPressEvent(self, event):
        """Handle keyboard events - now delegated to KeyboardHandler thread"""
        # Pass the key press to the keyboard handler
        self.keyboard_handler.handle_key_press(event.text())
        super().keyPressEvent(event)
    
    def handle_generic_key_press(self, key):
        """Handle generic key presses - can be extended for future functionality"""
        print(f"[KEYBOARD] Key pressed: {key}")
        # This method can be extended to handle additional keyboard commands
    
    def toggle_yolo_detection(self):
        """Toggle YOLO object detection on/off"""
        self.yolo_enabled = not self.yolo_enabled
        status = "ENABLED" if self.yolo_enabled else "DISABLED"
        print(f"[YOLO] Object detection {status}")
        
        # Clear detections when disabled
        if not self.yolo_enabled:
            self.detections = []
            self.overlay_list.clear()
            self.selected_object_key = None

    def update_frame(self):
        ret, frame = self.cap.read()
        if not ret:
            return

        self.last_frame = frame.copy()
        
        # Only send frame to YOLO worker if detection is enabled
        if self.yolo_enabled:
            self.worker.update_frame(frame)

        frame_h, frame_w = frame.shape[:2]
        self.target_found = False

        # Update OCR every 30 frames
        self.frame_counter += 1
        if self.frame_counter >= self.ocr_update_interval:
            self.frame_counter = 0
            if self.last_frame is not None:
                # Send frame to OCR worker thread instead of calling directly
                self.ocr_worker.update_frame(self.last_frame)

        # Draw click indicator
        if self.click_indicator is not None:
            x, y, frames_remaining = self.click_indicator
            # Draw white square around click position
            square_size = 20
            cv2.rectangle(frame, (x - square_size//2, y - square_size//2), 
                         (x + square_size//2, y + square_size//2), (255, 255, 255), 2)
            
            # Decrement frame counter
            frames_remaining -= 1
            if frames_remaining <= 0:
                self.click_indicator = None
            else:
                self.click_indicator = (x, y, frames_remaining)

        # Draw detection boxes
        for det in self.detections:
            if not self.yolo_enabled:
                continue
            x1, y1, x2, y2 = det['bbox']
            mp = det['mp']
            label = det['label']
            obj_id = det['id']
            label_text = f"{label} {obj_id}"
            key = label_text.lower().replace(" ", "_")

            color = (0, 0, 255) if key == self.selected_object_key else (0, 255, 0)
            mp_color = (255, 0, 0)
            mpx = int(mp[0])
            mpy = int(mp[1])
            cv2.rectangle(frame, (mpx - 10, mpy - 10), (mpx + 10, mpy + 10), mp_color, 5)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)

            cv2.putText(frame, label_text, (x1, y1 - 5),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)

            # If it's the selected target
            if key == self.selected_object_key:
                self.target_found = True
                cx = (x1 + x2) // 2
                cy = (y1 + y2) // 2
                box_width = x2 - x1
                box_height = y2 - y1

                # 🔧 CAMERA CONTROL LOGIC: Pan/tilt to (cx, cy), zoom in
                print(f"[PTZ] Follow target at ({cx}, {cy}), box size = {box_width}x{box_height}")
                print(f"[PTZ] FRAME DIMS ({frame_w}, {frame_h}")
                frame_cx = frame_w // 2
                frame_cy = frame_h // 2
                dx = cx - frame_cx
                dy = cy - frame_cy

                # Get current zoom level for speed calculation
                current_zoom = self.get_current_zoom_level()
                
                # Calculate PTZ speed and direction using the new function
                pan_speed, tilt_speed, pan_dir, tilt_dir = self.calculate_ptz_speed(
                    dx, dy, frame_w, frame_h, current_zoom
                )
                
                print(f"[PTZ] dx: {dx}, dy: {dy}, zoom: {current_zoom}")
                print(f"[PTZ] pan_speed: {pan_speed}, tilt_speed: {tilt_speed}")
                print(f"[PTZ] pan_dir: {pan_dir}, tilt_dir: {tilt_dir}")

                # Apply PTZ movement if needed
                if pan_dir != 0x03 or tilt_dir != 0x03:  # If either axis needs movement
                    self.ptz.pan_tilt(pan_speed, tilt_speed, pan_dir, tilt_dir)
                else:
                    self.ptz.stop()
                    self.ptz.zoom_stop()

                box_w_pct = box_width / frame_w
                box_h_pct = box_height / frame_h

                print(">>> ZOOM BOX", box_w_pct, box_h_pct)

                # 🔧 ZOOM CONTROL LOGIC: Automatic zoom based on target size and position
                self.handle_automatic_zoom(dx, dy, box_w_pct, box_h_pct, frame_w, frame_h)


                # Show zoom window (no boxes)
                if self.last_frame is not None:
                    h, w, _ = self.last_frame.shape
                    pad = 70  # Increased from 20 to 70 (20 + 50 for extra padding)
                    size = max(box_width, box_height) + pad
                    half = size // 2
                    x1_crop = max(0, cx - half)
                    y1_crop = max(0, cy - half)
                    x2_crop = min(w, cx + half)
                    y2_crop = min(h, cy + half)
                    crop = self.last_frame[y1_crop:y2_crop, x1_crop:x2_crop]
                    if crop.size > 0:
                        zoom_rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
                        qimg = QImage(zoom_rgb.data, zoom_rgb.shape[1], zoom_rgb.shape[0],
                                      zoom_rgb.strides[0], QImage.Format_RGB888)
                        pix = QPixmap.fromImage(qimg).scaled(
                            self.zoom_label.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
                        )
                        self.zoom_label.setPixmap(pix)
                        self.zoom_label.show()
                break

        # If not found
        if not self.selected_object_key or not self.target_found:
            self.zoom_label.hide()
            # 🔧 CAMERA CONTROL LOGIC: Only stop once when we lose the target
            if self.had_target_previous_frame:
                print("[CAMERA] Lost target - stopping movement and resetting zoom control")
                self.ptz.stop()
                self.ptz.zoom_stop()
                # Reset zoom tracking when we lose the target
                self.last_zoom_action = None
                self.zoom_cooldown = 0

        # Draw YOLO detection status indicator
        status_text = "YOLO: ON" if self.yolo_enabled else "YOLO: OFF"
        status_color = (0, 255, 0) if self.yolo_enabled else (0, 0, 255)  # Green if on, Red if off
        cv2.putText(frame, status_text, (frame_w - 150, 30), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, status_color, 2)
        
        # Show main feed
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb_frame.shape
        qimg = QImage(rgb_frame.data, w, h, ch * w, QImage.Format_RGB888)

        # Scale the image to fit the label while maintaining aspect ratio
        pix = QPixmap.fromImage(qimg).scaled(
            self.image_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self.image_label.setPixmap(pix)
        
        # Update target tracking state for next frame
        self.had_target_previous_frame = self.target_found

    def handle_detections(self, detections):
        # Smooth detections by id
        smoothed = self.smoother.update(detections)
        self.detections = smoothed
        selected_key = self.selected_object_key
        current_items = {
            self.overlay_list.item(i).text().lower().replace(" ", "_"): self.overlay_list.item(i)
            for i in range(self.overlay_list.count())
        }

        new_keys = set()
        for det in detections:
            label = det['label']
            obj_id = det['id']
            key = f"{label} {obj_id}"
            key_lower = key.lower().replace(" ", "_")
            new_keys.add(key_lower)
            if key_lower not in current_items:
                item = QListWidgetItem(key)
                self.overlay_list.addItem(item)

        for key, item in list(current_items.items()):
            if key not in new_keys:
                row = self.overlay_list.row(item)
                self.overlay_list.takeItem(row)

        for i in range(self.overlay_list.count()):
            item = self.overlay_list.item(i)
            key = item.text().lower().replace(" ", "_")
            item.setSelected(key == selected_key)

    def handle_item_clicked(self, item):
        if self.selected_object_key:
            self.selected_object_key = None
            self.overlay_list.setCurrentItem(None)
            return
        self.selected_object_key = item.text().lower().replace(" ", "_")
        self.overlay_list.setCurrentItem(item)

    def handle_image_click(self, x, y):            
        # Convert click coordinates to frame coordinates
        frame_coords = self.image_to_frame_coords(x, y)
        if frame_coords is None:
            return
            
        fx, fy = frame_coords
        
        # Find which detection box was clicked
        clicked_detection = None
        for det in self.detections:
            x1, y1, x2, y2 = det['bbox']
            if x1 <= fx <= x2 and y1 <= fy <= y2:
                clicked_detection = det
                break
        
        if clicked_detection:
            label = clicked_detection['label']
            obj_id = clicked_detection['id']
            key = f"{label} {obj_id}".lower().replace(" ", "_")
            
            # Toggle selection
            if self.selected_object_key == key:
                self.selected_object_key = None
                # Clear selection in list widget
                for i in range(self.overlay_list.count()):
                    item = self.overlay_list.item(i)
                    item.setSelected(False)
            else:
                self.selected_object_key = key
                # Update selection in list widget
                for i in range(self.overlay_list.count()):
                    item = self.overlay_list.item(i)
                    item_key = item.text().lower().replace(" ", "_")
                    item.setSelected(item_key == key)
        else:
            # Clicked outside any box - move camera to that position
            self.move_camera_to_position(fx, fy)
            
            # Clear selection
            self.selected_object_key = None
            for i in range(self.overlay_list.count()):
                item = self.overlay_list.item(i)
                item.setSelected(False)
        
        # Set click indicator at the clicked position
        self.click_indicator = (fx, fy, self.click_indicator_duration)

    def move_camera_to_position(self, x, y):
        """Move camera to face the specified position in the frame"""
        if self.last_frame is None:
            return
            
        frame_h, frame_w = self.last_frame.shape[:2]
        frame_cx = frame_w // 2
        frame_cy = frame_h // 2
        
        # Calculate distance from center
        dx = x - frame_cx
        dy = y - frame_cy
        
        # Get current zoom level for speed calculation
        current_zoom = self.get_current_zoom_level()
        
        # Calculate PTZ speed and direction using the new function
        pan_speed, tilt_speed, pan_dir, tilt_dir = self.calculate_ptz_speed(
            dx, dy, frame_w, frame_h, current_zoom
        )
        
        print(f"[CAMERA] Moving to ({x}, {y}), dx={dx}, dy={dy}, zoom={current_zoom}")
        print(f"[CAMERA] pan_speed: {pan_speed}, tilt_speed: {tilt_speed}")
        print(f"[CAMERA] pan_dir: {pan_dir}, tilt_dir: {tilt_dir}")
        
        # Send PTZ command
        self.ptz.pan_tilt(pan_speed, tilt_speed, pan_dir, tilt_dir)
        
        # Stop movement after a short time (adjust duration as needed)
        self.movement_timer.start(500)  # 500ms = 0.5 seconds

    def stop_camera_movement(self):
        """Stop camera movement"""
        print("[CAMERA] Stopping movement")
        self.ptz.stop()
        self.ptz.zoom_stop()
        # Reset zoom tracking for manual control
        if self.last_zoom_action and self.last_zoom_action.startswith("manual_"):
            self.last_zoom_action = None

    def handle_ocr_result(self, zoom_level):
        """Handle OCR result from worker thread"""
        if zoom_level is not None:
            # Update PTZ camera with the result
            self.ptz.update_zoom_level(zoom_level)

    def update_zoom_from_ocr(self):
        """Update zoom level from OCR every 10 frames - now handled by worker thread"""
        # This method is now deprecated - OCR processing is handled by OCRWorker
        pass

    def get_current_zoom_level(self):
        """Get the current zoom level from PTZ camera"""
        return self.ptz.get_zoom_level()

    def handle_wheel_zoom(self, direction):
        """Handle mouse wheel zoom commands"""
        if direction == 1:
            print(f"[CAMERA] Manual zoom in (scroll up, speed: {self.zoom_speed})")
            self.ptz.zoom_in(self.zoom_speed)
            # Reset automatic zoom tracking since this is manual control
            self.last_zoom_action = "manual_zoom_in"
        elif direction == -1:
            print(f"[CAMERA] Manual zoom out (scroll down, speed: {self.zoom_speed})")
            self.ptz.zoom_out(self.zoom_speed)
            # Reset automatic zoom tracking since this is manual control
            self.last_zoom_action = "manual_zoom_out"
        
        # Stop zoom after a short time
        self.movement_timer.start(500)  # 500ms for zoom

    def image_to_frame_coords(self, x, y):
        """Convert image label coordinates to frame coordinates"""
        if self.last_frame is None:
            return None
            
        # Get the current pixmap and its position within the label
        pixmap = self.image_label.pixmap()
        if pixmap is None:
            return None
            
        # Get frame dimensions
        frame_h, frame_w = self.last_frame.shape[:2]
        
        # Calculate the actual displayed image area
        label_size = self.image_label.size()
        pixmap_size = pixmap.size()
        
        # Calculate scaling to fit the label while maintaining aspect ratio
        scale_x = label_size.width() / pixmap_size.width()
        scale_y = label_size.height() / pixmap_size.height()
        scale = min(scale_x, scale_y)
        
        # Calculate the actual displayed image size
        display_w = int(pixmap_size.width() * scale)
        display_h = int(pixmap_size.height() * scale)
        
        # Calculate the offset to center the image
        offset_x = (label_size.width() - display_w) // 2
        offset_y = (label_size.height() - display_h) // 2
        
        # Check if click is within the displayed image area
        if (x < offset_x or x > offset_x + display_w or 
            y < offset_y or y > offset_y + display_h):
            return None
        
        # Convert click coordinates to pixmap coordinates
        pixmap_x = (x - offset_x) / scale
        pixmap_y = (y - offset_y) / scale
        
        # Convert pixmap coordinates to frame coordinates
        # The pixmap is scaled from the original frame, so we can directly map
        frame_x = int(pixmap_x * frame_w / pixmap_size.width())
        frame_y = int(pixmap_y * frame_h / pixmap_size.height())
        
        # Check if coordinates are within frame bounds
        if 0 <= frame_x < frame_w and 0 <= frame_y < frame_h:
            return frame_x, frame_y
        return None

    def calculate_ptz_speed(self, dx, dy, frame_w, frame_h, zoom_level=None):
        """
        Calculate pan/tilt speed based on distance from center and zoom level.
        
        Args:
            dx: horizontal distance from center (positive = right, negative = left)
            dy: vertical distance from center (positive = down, negative = up)
            frame_w: frame width
            frame_h: frame height
            zoom_level: current zoom level (optional, for future use)
            
        Returns:
            tuple: (pan_speed, tilt_speed, pan_dir, tilt_dir)
        """
        frame_cx = frame_w // 2
        frame_cy = frame_h // 2
        
        # Calculate distance as percentage of frame
        xpct = abs(dx) / frame_cx if frame_cx > 0 else 0
        ypct = abs(dy) / frame_cy if frame_cy > 0 else 0
        
        # Base speed calculation on distance percentage
        # Speed ranges from 0x00 (stop) to 0x07 (fastest)
        def calculate_speed(percentage):
            if percentage < 0.1:
                return 0x00  # Stop
            elif percentage < 0.2:
                return 0x01  # Very slow
            elif percentage < 0.3:
                return 0x02  # Slow
            elif percentage < 0.5:
                return 0x03  # Medium
            elif percentage < 0.7:
                return 0x04  # Medium-fast
            else:
                return 0x05  # Fast
        
        pan_speed = calculate_speed(xpct)
        tilt_speed = calculate_speed(ypct)
        
        # Apply zoom level multiplier if available
        if zoom_level is not None:
            # Higher zoom levels should use slower speeds for more precise control
            # Zoom level goes from 0-20, so we scale it to 0-1 range
            zoom_multiplier = max(0.3, 1.0 - (zoom_level / 20.0))  # Reduce speed at higher zoom
            pan_speed = max(0x00, int(pan_speed * zoom_multiplier))
            tilt_speed = max(0x00, int(tilt_speed * zoom_multiplier))
        
        # Determine directions
        threshold_x = frame_w / 10  # Deadzone
        threshold_y = frame_h / 10
        
        if abs(dx) < threshold_x:
            pan_dir = 0x03  # Stop
        elif dx < 0:
            pan_dir = 0x01  # Left
        else:
            pan_dir = 0x02  # Right
            
        if abs(dy) < threshold_y:
            tilt_dir = 0x03  # Stop
        elif dy < 0:
            tilt_dir = 0x01  # Up
        else:
            tilt_dir = 0x02  # Down
            
        return pan_speed, tilt_speed, pan_dir, tilt_dir

    def handle_automatic_zoom(self, dx, dy, box_w_pct, box_h_pct, frame_w, frame_h):
        """
        Handle automatic zoom control based on target position and size.
        
        Args:
            dx: horizontal distance from center
            dy: vertical distance from center  
            box_w_pct: target width as percentage of frame width
            box_h_pct: target height as percentage of frame height
            frame_w: frame width
            frame_h: frame height
        """
        # Decrement zoom cooldown
        if self.zoom_cooldown > 0:
            self.zoom_cooldown -= 1
            return
            
        # Get current zoom level for adaptive behavior
        current_zoom = self.get_current_zoom_level()
        
        # Calculate target size (use the larger dimension)
        target_size = max(box_w_pct, box_h_pct)
        
        # Determine if target is centered enough for zoom consideration
        is_centered = (abs(dx) < self.zoom_threshold_x and abs(dy) < self.zoom_threshold_y)
        
        min_size = self.min_target_size  # Less sensitive to zoom in
        max_size = self.max_target_size  # More sensitive to zoom out
        
        print(f"[ZOOM] Target size: {target_size:.3f}, centered: {is_centered}, zoom: {current_zoom}")
        print(f"[ZOOM] Min size: {min_size:.3f}, max size: {max_size:.3f}")
        
        # Determine zoom action
        zoom_action = None
        
        if is_centered:
            if target_size < min_size:
                # Target is too small - zoom in
                zoom_action = "zoom_in"
                print(f"[ZOOM] Zooming IN - target too small ({target_size:.3f} < {min_size:.3f})")
            elif target_size > max_size:
                # Target is too large - zoom out
                zoom_action = "zoom_out"
                print(f"[ZOOM] Zooming OUT - target too large ({target_size:.3f} > {max_size:.3f})")
            else:
                # Target size is good - stop zooming
                zoom_action = "zoom_stop"
                print(f"[ZOOM] Stopping zoom - target size good ({min_size:.3f} <= {target_size:.3f} <= {max_size:.3f})")
        else:
            # Target not centered - stop zooming and let pan/tilt center it first
            zoom_action = "zoom_stop"
            print(f"[ZOOM] Stopping zoom - target not centered (dx={dx}, dy={dy})")
        
        # Prevent oscillation by checking if this is the same action as last time
        if zoom_action == self.last_zoom_action:
            # Same action - apply it
            self.apply_zoom_action(zoom_action)
        else:
            # Different action - apply it and update tracking
            self.apply_zoom_action(zoom_action)
            self.last_zoom_action = zoom_action
            # Set cooldown to prevent rapid changes
            self.zoom_cooldown = 10  # Wait 10 frames before next zoom change

    def apply_zoom_action(self, action):
        """Apply the specified zoom action to the camera"""
        if action == "zoom_in":
            print(f"[ZOOM] Executing: ZOOM IN (speed: {self.zoom_speed})")
            self.ptz.zoom_in(self.zoom_speed)
        elif action == "zoom_out":
            print(f"[ZOOM] Executing: ZOOM OUT (speed: {self.zoom_speed})")
            self.ptz.zoom_out(self.zoom_speed)
        elif action == "zoom_stop":
            print(f"[ZOOM] Executing: ZOOM STOP")
            self.ptz.zoom_stop()

    def set_zoom_speed(self, speed):
        """Set the zoom speed (0x00-0x07)"""
        if 0x00 <= speed <= 0x07:
            self.zoom_speed = speed
            print(f"[ZOOM] Zoom speed set to: {speed}")
        else:
            print(f"[ZOOM] Invalid zoom speed: {speed} (must be 0x00-0x07)")

    def set_zoom_thresholds(self, min_size=None, max_size=None):
        """Set zoom thresholds for automatic zoom control"""
        if min_size is not None:
            self.min_target_size = min_size
        if max_size is not None:
            self.max_target_size = max_size
        print(f"[ZOOM] Zoom thresholds updated - min: {self.min_target_size:.3f}, max: {self.max_target_size:.3f}")

    def get_zoom_status(self):
        """Get current zoom status information"""
        current_zoom = self.get_current_zoom_level()
        return {
            'current_zoom': current_zoom,
            'zoom_speed': self.zoom_speed,
            'min_target_size': self.min_target_size,
            'max_target_size': self.max_target_size,
            'last_action': self.last_zoom_action,
            'cooldown': self.zoom_cooldown
        }

    def reset_zoom_control(self):
        """Reset zoom control to default state"""
        print("[ZOOM] Resetting zoom control to default state")
        self.ptz.zoom_stop()
        self.last_zoom_action = None
        self.zoom_cooldown = 0
        # Reset to default thresholds
        self.min_target_size = 0.15
        self.max_target_size = 0.6
        self.zoom_speed = 0x03

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.overlay_list.move(10, 10)
        self.zoom_label.move(10, self.image_label.height() - self.zoom_label.height() - 10)

    def closeEvent(self, event):
        self.worker.stop()
        self.ocr_worker.stop()  # Stop OCR worker
        self.keyboard_handler.stop()  # Stop keyboard handler thread
        try:
            self.joystick_controller.stop()
        except Exception:
            pass
        self.cap.release()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
