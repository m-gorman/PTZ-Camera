from PyQt5.QtCore import QThread, pyqtSignal
import cv2
import time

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
