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
from ptz_control import PtzControl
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
        self.ptz = PtzControl()
        self.ocr_recognizer = OCRZoomRecognizer()

        self.layout = QHBoxLayout()
        self.setLayout(self.layout)

        self.image_label = ClickableLabel()
        self.image_label.setScaledContents(True)
        self.image_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.image_label.setAlignment(Qt.AlignCenter)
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
        
        # YOLO detection toggle state
        self.yolo_enabled = True
    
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

    def set_zoom_thresholds(self, min_size=None, max_size=None):
        """Set zoom thresholds for automatic zoom control"""
        if min_size is not None:
            self.min_target_size = min_size
        if max_size is not None:
            self.max_target_size = max_size
        print(f"[ZOOM] Zoom thresholds updated - min: {self.min_target_size:.3f}, max: {self.max_target_size:.3f}")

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
