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
from yolo_worker import YoloWorker

class ClickableLabel(QLabel):
    clicked = pyqtSignal(int, int)  # Signal to emit x, y coordinates
    wheel_zoomed = pyqtSignal(int)  # Signal to emit zoom direction (1 for in, -1 for out)
    
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(event.x(), event.y())
        super().mousePressEvent(event)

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

        self.ocr_recognizer.start()

        self.detections = []
        self.last_frame = None
        self.target_found = False
        self.smoother = DetectionSmoother(min_frames=1, max_miss=2)
        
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
                # Send frame to OCR recognizer
                self.ocr_recognizer.update_frame(self.last_frame)
                # Check for updated zoom level
                if self.ocr_recognizer.zoom is not None:
                    self.ptz.update_zoom_level(self.ocr_recognizer.zoom)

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

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.overlay_list.move(10, 10)
        self.zoom_label.move(10, self.image_label.height() - self.zoom_label.height() - 10)

    def closeEvent(self, event):
        self.worker.stop()
        self.ocr_recognizer.stop()  # Stop OCR recognizer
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
