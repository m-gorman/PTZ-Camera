# PTZ Camera Control with AI Object Detection

A PyQt5-based application that provides intelligent PTZ (Pan-Tilt-Zoom) camera control with real-time YOLO object detection, joystick control, and OCR-based zoom level recognition.

## Features

- **Real-time Object Detection**: Uses YOLOv8 for detecting and tracking objects (person, car, dog)
- **PTZ Camera Control**: Full pan, tilt, and zoom control via VISCA protocol over UDP
- **Joystick Control**: Xbox controller support for intuitive camera movement
- **OCR Zoom Recognition**: Automatically detects zoom level displayed on camera feed
- **Detection Smoothing**: Stabilizes object tracking and reduces false positives

## Upcoming Features

- **Real-time Object Tracking**: Command camera to follow objects as they move

## System Requirements

- Python 3.13+
- OpenCV
- PyQt5
- YOLO model (yolov8n.pt)
- PTZ camera with VISCA protocol support
- Xbox-compatible joystick/gamepad (optional)

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd cam
```

2. Create a virtual environment and activate it:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Ensure you have the YOLO model file:
   - The application expects `yolov8n.pt` in the project root
   - This will be downloaded automatically on first run if not present

## Configuration

### Camera Settings
Edit the camera configuration in `ptz_control.py`:
```python
CAMERA_IP = '192.168.1.118'      # Your camera's IP address
LOCAL_IP = '192.168.1.100'       # Your computer's IP address
CAMERA_PORT = 52381              # VISCA UDP port
```

### Video Source
Modify the video capture source in `app.py`:
```python
self.cap = cv2.VideoCapture(0)   # Change 0 to your camera index or RTSP URL
```

## Usage

### Main Application
Run the main GUI application:
```bash
python app.py
```

**Controls:**
- **'t' key**: Toggle YOLO object detection on/off
- **Mouse click**: Click on video feed to move camera to that position
- **Object list**: Select detected objects from the overlay list

### Standalone PTZ Control
For basic camera movement without GUI:
```bash
python cam.py
```

**Keyboard controls:**
- **WASD**: Pan and tilt camera
- **1-9**: Set movement speed
- **Z/X**: Zoom in/out
- **Space**: Stop movement
- **Q**: Quit

### Joystick Control
Connect an Xbox-compatible controller and run:
```bash
python controller.py
```

**Joystick controls:**
- **Left stick**: Pan and tilt
- **Right stick (vertical)**: Zoom in/out
- **Button 6**: Enable autofocus
- **Button 7**: Manual focus near
- **Button 8**: Manual focus far

## Architecture

### Core Components

- **`app.py`**: Main PyQt5 GUI application with integrated object detection
- **`controller.py`**: Joystick controller interface using HID
- **`ptz_control.py`**: PTZ camera control via VISCA protocol
- **`yolo_worker.py`**: Threaded YOLO object detection worker
- **`detection_smoother.py`**: Object tracking stabilization and persistence
- **`ocr_zoom_recognizer.py`**: OCR-based zoom level detection
- **`cam.py`**: Standalone camera control utility

### Detection System

The application uses YOLOv8 for object detection with the following features:
- **Supported objects**: person, car, dog
- **Object tracking**: Persistent IDs across frames
- **Detection smoothing**: Reduces jitter and false negatives
- **Fun metadata**: Generates random personal information for detected people

### PTZ Protocol

Communicates with PTZ cameras using the VISCA protocol over UDP:
- **Pan/Tilt**: Variable speed movement in 8 directions
- **Zoom**: Continuous zoom in/out with speed control
- **Focus**: Manual and automatic focus modes
- **Command throttling**: Prevents command flooding

## Troubleshooting

### Camera Connection Issues
1. Verify camera IP address and network connectivity
2. Check that VISCA protocol is enabled on your camera
3. Ensure UDP port 52381 is not blocked by firewall
4. Try the standalone `cam.py` script for basic testing

### Joystick Not Detected
1. Check that your controller is recognized by the OS
2. Verify HID device enumeration in device manager
3. Try running `controller.py` standalone to test input

### YOLO Performance
1. Ensure adequate GPU memory for model inference
2. Consider using CPU mode for older hardware
3. Adjust detection interval in `app.py` if needed

### OCR Issues
1. Verify EasyOCR installation: `pip install easyocr`
2. Check that zoom level text is clearly visible in video feed
3. Adjust OCR processing interval if needed

## Dependencies

Key libraries and their purposes:
- **ultralytics**: YOLOv8 model and inference
- **PyQt5**: GUI framework
- **opencv-python**: Computer vision and video processing
- **easyocr**: Optical character recognition
- **hid**: USB HID device communication for joystick
- **pygame**: Alternative joystick support
- **torch/torchvision**: Deep learning framework for YOLO

## Network Configuration

For optimal performance:
- Use wired Ethernet connection to camera
- Ensure camera and computer are on same subnet
- Configure static IP addresses to avoid conflicts

