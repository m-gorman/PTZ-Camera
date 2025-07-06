#!/usr/bin/env python3
"""
Test script for OCR zoom level detection
"""

import cv2
import sys

def test_ocr_installation():
    """Test if easyocr is properly installed"""
    try:
        import easyocr
        print("✓ easyocr is installed successfully")
        return True
    except ImportError:
        print("✗ easyocr is not installed")
        print("Install it with: pip install easyocr")
        return False

def test_ocr_on_image(image_path):
    """Test OCR on a specific image"""
    if not test_ocr_installation():
        return
        
    try:
        import easyocr
        
        # Initialize OCR reader
        print("Initializing OCR reader...")
        reader = easyocr.Reader(['en'])
        
        # Read image
        print(f"Reading image: {image_path}")
        image = cv2.imread(image_path)
        if image is None:
            print(f"Failed to read image: {image_path}")
            return
            
        # Convert BGR to RGB
        image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        
        # Perform OCR
        print("Performing OCR...")
        results = reader.readtext(image_rgb)
        
        print(f"Found {len(results)} text regions:")
        for i, (bbox, text, confidence) in enumerate(results):
            print(f"  {i+1}. '{text}' (confidence: {confidence:.2f})")
            
            # Check for zoom pattern
            text_clean = text.strip().lower()
            if 'x' in text_clean and any(c.isdigit() for c in text_clean):
                parts = text_clean.split('x')
                if parts[0].isdigit():
                    zoom_level = int(parts[0])
                    print(f"    → Found zoom level: {zoom_level}x")
                    
    except Exception as e:
        print(f"Error during OCR test: {e}")

def test_camera_ocr():
    """Test OCR on live camera feed"""
    if not test_ocr_installation():
        return
        
    try:
        import easyocr
        
        # Initialize OCR reader
        print("Initializing OCR reader...")
        reader = easyocr.Reader(['en'])
        
        # Open camera
        print("Opening camera...")
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            print("Failed to open camera")
            return
            
        print("Press 'q' to quit, 's' to save frame and test OCR")
        
        while True:
            ret, frame = cap.read()
            if not ret:
                print("Failed to read frame")
                break
                
            # Display frame
            cv2.imshow('Camera Feed', frame)
            
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                break
            elif key == ord('s'):
                # Save frame and test OCR
                cv2.imwrite('test_frame.jpg', frame)
                print("Saved frame as 'test_frame.jpg'")
                test_ocr_on_image('test_frame.jpg')
                
        cap.release()
        cv2.destroyAllWindows()
        
    except Exception as e:
        print(f"Error during camera OCR test: {e}")

if __name__ == "__main__":
    print("OCR Zoom Level Detection Test")
    print("=" * 40)
    
    if len(sys.argv) > 1:
        # Test on specific image
        image_path = sys.argv[1]
        test_ocr_on_image(image_path)
    else:
        # Test installation and offer camera test
        if test_ocr_installation():
            print("\nOptions:")
            print("1. Test on camera feed (press 's' to save and test OCR)")
            print("2. Test on specific image: python test_ocr.py <image_path>")
            
            choice = input("\nTest camera feed? (y/n): ").lower().strip()
            if choice == 'y':
                test_camera_ocr() 