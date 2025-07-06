import cv2
import numpy as np
import easyocr

class OCRZoomRecognizer:
    def __init__(self):
        """Initialize OCR zoom recognizer"""
        self.ocr_reader = None
        
        # Initialize OCR reader
        try:
            self.ocr_reader = easyocr.Reader(['en'])
            print("OCR reader initialized successfully")
        except Exception as e:
            print(f"Failed to initialize OCR reader: {e}")
            self.ocr_reader = None

    def process_frame(self, frame):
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
                        print(f"OCR detected zoom level: {zoom_level}x (confidence: {confidence:.2f})")
                        return zoom_level
                        
            return None
                
        except Exception as e:
            print(f"Error in OCR processing: {e}")
            return None 