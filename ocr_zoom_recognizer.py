import cv2
import numpy as np
import easyocr
import threading
import time


class OCRZoomRecognizer:
    def __init__(self):
        """Initialize OCR zoom recognizer"""
        self.ocr_reader = None
        self.frame = None
        self.zoom = None
        self.running = False
        self.thread = None
        self._frame_lock = threading.Lock()
        self._last_frame_id = None
        
        # Initialize OCR reader
        try:
            self.ocr_reader = easyocr.Reader(['en'])
            print("OCR reader initialized successfully")
        except Exception as e:
            print(f"Failed to initialize OCR reader: {e}")
            self.ocr_reader = None

    def start(self):
        """Start the continuous OCR processing loop"""
        if not self.running:
            self.running = True
            self.thread = threading.Thread(target=self._process_loop, daemon=True)
            self.thread.start()
            print("OCR processing loop started")

    def stop(self):
        """Stop the continuous OCR processing loop"""
        self.running = False
        if self.thread and self.thread.is_alive():
            self.thread.join()
            print("OCR processing loop stopped")

    def update_frame(self, frame):
        """Update the frame to be processed"""
        with self._frame_lock:
            self.frame = frame.copy() if frame is not None else None
            # Use frame's data pointer as a simple frame ID
            self._last_frame_id = id(frame) if frame is not None else None

    def _process_loop(self):
        """Continuous processing loop"""
        current_frame_id = None
        
        while self.running:
            try:
                # Check if frame has changed
                with self._frame_lock:
                    if (self.frame is not None and 
                        self._last_frame_id != current_frame_id):
                        # Frame has changed, process it
                        frame_to_process = self.frame.copy()
                        current_frame_id = self._last_frame_id
                    else:
                        frame_to_process = None

                # Process frame if it changed
                if frame_to_process is not None:
                    zoom_result = self._process_frame(frame_to_process)
                    if zoom_result is not None:
                        self.zoom = zoom_result
                        print(f"Detected zoom level: {self.zoom}x")

                # Small sleep to prevent excessive CPU usage
                time.sleep(0.01)
                
            except Exception as e:
                print(f"Error in OCR processing loop: {e}")
                time.sleep(0.1)  # Longer sleep on error

    def _process_frame(self, frame):
        """Process a frame and return the detected zoom level"""
        if self.ocr_reader is None:
            return None
            
        try:
            # Convert frame to RGB if needed
            if len(frame.shape) == 3 and frame.shape[2] == 3:
                # Convert BGR to RGB
                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            else:
                frame_rgb = frame
                
            # Read text from the frame
            results = self.ocr_reader.readtext(frame_rgb)
            
            # Look for zoom pattern (e.g., "14x", "10x", etc.)
            for (bbox, text, confidence) in results:
                # Clean up the text
                text = text.strip().lower()
                
                # Look for patterns like "14x", "10x", etc.
                if 'x' in text and any(c.isdigit() for c in text):
                    # Extract the number before 'x'
                    parts = text.split('x')
                    if parts[0].isdigit():
                        zoom_level = int(parts[0])
                        return zoom_level
                        
            return None
                
        except Exception as e:
            print(f"Error in OCR processing: {e}")
            return None 