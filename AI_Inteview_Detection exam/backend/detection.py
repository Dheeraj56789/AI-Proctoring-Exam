# pyrefly: ignore [missing-import]
import cv2
import numpy as np
from typing import Optional
import base64
import os

# ─── OPENCV HAAR CASCADES INITIALIZATION ─────────────────────────────────────
# OpenCV's Haar Cascade Classifiers use pre-trained machine learning models to detect
# objects in an image. They work by running a sliding window over the frame and calculating
# rectangular Haar-like features (e.g. edge features, line features) at different scales.
# - `haarcascade_frontalface_default.xml`: Trained specifically to identify frontal, upright human faces.
# - `haarcascade_eye.xml`: Trained to identify open human eyes.
FACE_CASCADE = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
EYE_CASCADE = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_eye.xml")

SCREENSHOTS_DIR = "screenshots"
os.makedirs(SCREENSHOTS_DIR, exist_ok=True)


def decode_frame(b64_data: str) -> Optional[np.ndarray]:
    """
    Decodes a base64 encoded JPEG image buffer into a standard OpenCV BGR image matrix.
    
    Parameters:
    - b64_data (str): Base64 string from frontend (e.g., "data:image/jpeg;base64,/9j/4AAQ...")
    
    Returns:
    - np.ndarray or None: Reconstructed BGR image array or None if the decoding fails.
    """
    try:
        # Strip the data URI scheme prefix (e.g. 'data:image/jpeg;base64,') if present
        if "," in b64_data:
            b64_data = b64_data.split(",")[1]
            
        # Decode base64 bytes to standard raw binary representation
        img_bytes = base64.b64decode(b64_data)
        
        # Convert binary data to a 1D NumPy array of unsigned 8-bit integers
        np_arr = np.frombuffer(img_bytes, np.uint8)
        
        # Decode the 1D raw JPEG data into a 3D BGR (Blue, Green, Red) image array
        frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        return frame
    except Exception:
        # Gracefully handle corrupted frame transmission or base64 parsing anomalies
        return None


def analyze_frame(frame: np.ndarray) -> dict:
    """
    Performs comprehensive visual proctoring analysis on a single video frame.
    
    Visual metrics checked:
    1. Face Presence: Ensures exactly one candidate is present in the frame.
    2. Gaze Tracking Heuristic: Evaluates horizontal and vertical eye positions to detect if 
       the candidate looks LEFT, RIGHT, UP, or DOWN away from the screen.
    3. Whispering/Speaking Heuristic: Evaluates localized lip-region variance to detect talking.
    4. Head Pose Heuristic: Uses bounding box aspect ratio to flag rapid profile/head turns.
    
    Parameters:
    - frame (np.ndarray): The raw BGR image array.
    
    Returns:
    - dict: Structural detection outcome detailing gaze direction, alert status, and risk weight.
    """
    # Convert BGR frame to Grayscale.
    # Grayscale is standard for Haar Cascades and variance calculation because color information
    # is highly redundant for shape and texture analyses, and reducing color channels increases
    # performance by 3x.
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    h, w = frame.shape[:2]

    # Dynamic minimum face size threshold: at least 8% of the shorter frame dimension
    # (e.g. 38px on a 480p stream). This ensures that tiny, far-away face artifacts or wall-poster
    # faces in the background are safely ignored by the sliding window detector.
    min_face_dim = max(80, int(min(h, w) * 0.08))

    # Run the Haar Cascade face detector on the grayscale frame.
    # Parameters:
    # - scaleFactor=1.1: Downscales the image progressively by 10% to detect faces of different sizes.
    # - minNeighbors=5: Specifies how many adjacent boxes must agree there's a face to prevent false positives.
    # - minSize: Smallest face bounding box allowed.
    raw_faces = FACE_CASCADE.detectMultiScale(
        gray, scaleFactor=1.1, minNeighbors=5, minSize=(min_face_dim, min_face_dim)
    )

    result = {
        "face_count": 0,
        "gaze_direction": "CENTER",
        "confidence": 1.0,
        "flagged": False,
        "alert_type": None,
        "severity": None,
        "description": None,
        "risk_delta": 0.0,
    }

    # ── CASE 1: NO FACE DETECTED ─────────────────────────────────────────────
    if len(raw_faces) == 0:
        # If no face is found, the candidate has likely stepped away or covered the camera.
        # This is a major proctoring violation.
        result.update({
            "face_count": 0,
            "gaze_direction": "NONE",
            "flagged": True,
            "alert_type": "NO_FACE",
            "severity": "HIGH",
            "description": "No face detected — candidate may have left the seat.",
            "risk_delta": 15.0, # Moderately high penalty for stepping away
        })
        return result

    # ── CASE 2: FILTERING OUT POSTERS & BACKGROUND PERSONS ───────────────────
    # We sort all raw detections by area (width * height) in descending order.
    # The LARGEST bounding box is assumed to be the primary candidate sitting closest to the camera.
    sorted_faces = sorted(raw_faces, key=lambda f: f[2] * f[3], reverse=True)
    primary_area = sorted_faces[0][2] * sorted_faces[0][3]

    # Noise Mitigation Filter:
    # Only count secondary faces if they are at least 25% of the primary candidate's face area.
    # This ignores small background figures or poster artifacts while properly detecting another 
    # person sitting adjacent to the candidate (indicates cheating/assistance).
    significant_faces = [
        f for f in sorted_faces
        if (f[2] * f[3]) >= primary_area * 0.25
    ]
    face_count = len(significant_faces)
    result["face_count"] = face_count

    # ── CASE 3: MULTIPLE SIGNIFICANT FACES DETECTED ──────────────────────────
    if face_count > 1:
        # Having multiple people in the room is highly suspicious.
        result.update({
            "flagged": True,
            "alert_type": "MULTIPLE_FACES",
            "severity": "HIGH",
            "description": f"{face_count} faces detected — possible third-party assistance.",
            "risk_delta": 20.0, # High penalty for unauthorized presence
        })
        return result

    # ── CASE 4: SINGLE CANDIDATE PRESENT — EVALUATING GAZE & POSE ─────────────
    # Standardize on the primary face bounding box: x, y, width, height.
    fx, fy, fw, fh = significant_faces[0]
    
    # Crop the candidate's face region of interest (ROI) from the grayscale frame
    face_roi_gray = gray[fy:fy + fh, fx:fx + fw]
    
    # Calculate the absolute center of the face box relative to the original frame
    face_cx = fx + fw // 2
    face_cy = fy + fh // 2

    # GAZE HEURISTIC A: Face Position relative to Frame Margins.
    # If the candidate leans their entire head significantly left/right/up/down,
    # the face center will cross these predefined threshold margins (20% boundary).
    gaze_direction = "CENTER"
    h_margin = w * 0.20
    v_margin_top = h * 0.20
    v_margin_bottom = h * 0.20

    if face_cx < h_margin:
        gaze_direction = "LEFT"
    elif face_cx > w - h_margin:
        gaze_direction = "RIGHT"
    elif face_cy < v_margin_top:
        gaze_direction = "UP"
    elif face_cy > h - v_margin_bottom:
        gaze_direction = "DOWN"

    # GAZE HEURISTIC B: Eye Tracking inside the Face ROI.
    # Detect eyes inside the face crop area.
    # - scaleFactor=1.05: Slower, more precise scale increments for eyes (which are smaller).
    # - minNeighbors=3: Lower threshold because eyes are often partially occluded or squinted.
    eyes = EYE_CASCADE.detectMultiScale(face_roi_gray, scaleFactor=1.05, minNeighbors=3, minSize=(15, 15))
    
    # If both eyes are detected successfully, we evaluate the eye-center-to-face-width ratio.
    if len(eyes) >= 2:
        # We sort by horizontal placement to identify left/right eyes, and use the first two
        eyes_sorted = sorted(eyes[:2], key=lambda e: e[0])
        eye_centers = [(ex + ew // 2, ey + eh // 2) for (ex, ey, ew, eh) in eyes_sorted]
        
        # Calculate the average relative position of eyes inside the face crop box
        avg_eye_x = sum(e[0] for e in eye_centers) / 2
        avg_eye_y = sum(e[1] for e in eye_centers) / 2
        
        # Ratios between 0.0 and 1.0 representing where the eyes lie inside the face bounding box
        eye_x_ratio = avg_eye_x / fw
        eye_y_ratio = avg_eye_y / fh

        # Thresholds determined empirically:
        # - Left Eye offset < 0.35: Eyes shifted strongly to the candidate's right (looking left)
        # - Right Eye offset > 0.65: Eyes shifted strongly to the candidate's left (looking right)
        # - Top Eye offset < 0.30: Looking up
        # - Bottom Eye offset > 0.60: Looking down
        if eye_x_ratio < 0.35:
            gaze_direction = "LEFT"
        elif eye_x_ratio > 0.65:
            gaze_direction = "RIGHT"
        elif eye_y_ratio < 0.30:
            gaze_direction = "UP"
        elif eye_y_ratio > 0.60:
            gaze_direction = "DOWN"
        else:
            gaze_direction = "CENTER"

    # LIP MOVEMENT HEURISTIC: Brightness Variance inside the mouth/chin ROI.
    # The lower 35% of the face ROI represents the mouth region.
    lower_face = face_roi_gray[int(fh * 0.65):, :]
    
    # Calculate statistical variance of pixel intensities in the mouth region.
    # When a person talks or whispers, the movement of lips and shadows causes a significant
    # shift in local brightness patterns, producing high variance.
    # A variance threshold > 800 is an indicator of active mouth/lip movement.
    lip_variance = float(np.var(lower_face)) if lower_face.size > 0 else 0.0
    lip_moving = lip_variance > 800

    # RAPID HEAD POSE / TURN HEURISTIC:
    # A standard front-facing face bounding box is roughly square (aspect ratio ~ 0.8 to 1.1).
    # When a candidate turns their head sideways into profile view, the frontal cascade struggles,
    # or the bounding box narrows significantly as the width collapses relative to height.
    # An aspect ratio below 0.55 flags a rapid or deep profile turn away from the screen.
    aspect_ratio = fw / fh if fh > 0 else 1.0
    rapid_head_turn = aspect_ratio < 0.55

    # ── EVALUATING HIGHEST PRIORITIES & COMPILING ALERTS ─────────────────────
    if gaze_direction != "CENTER":
        # Candidate is looking away (e.g. checking notes, secondary screens)
        result.update({
            "gaze_direction": gaze_direction,
            "flagged": True,
            "alert_type": "GAZE_OFF",
            "severity": "MEDIUM",
            "description": f"Candidate looking {gaze_direction}.",
            "risk_delta": 5.0, # Incremental medium penalty
        })
    elif rapid_head_turn:
        # Candidate has turned head into profile view
        result.update({
            "gaze_direction": gaze_direction,
            "flagged": True,
            "alert_type": "HEAD_TURN_RAPID",
            "severity": "MEDIUM",
            "description": "Rapid head turn detected.",
            "risk_delta": 8.0, # Profile turn risk increment
        })
    elif lip_moving:
        # Candidate's lips are moving (possible speaking or whispering)
        result.update({
            "gaze_direction": gaze_direction,
            "flagged": True,
            "alert_type": "LIP_MOVEMENT",
            "severity": "LOW",
            "description": "Lip movement detected — possible whispering.",
            "risk_delta": 3.0, # Low incremental warning penalty
        })
    else:
        # Candidate is behaving completely normal and looking straight
        result["gaze_direction"] = gaze_direction

    return result


def save_screenshot(session_id: int, frame: np.ndarray, alert_type: str) -> str:
    """
    Saves the frame matrix as a physical JPEG screenshot on the local disk.
    This acts as audit-log visual evidence that proctors can review later.
    
    Parameters:
    - session_id (int): Foreign key session ID.
    - frame (np.ndarray): The captured BGR frame.
    - alert_type (str): The name of the violation.
    
    Returns:
    - str: Local file path where the screenshot JPEG was written.
    """
    import time
    filename = f"{SCREENSHOTS_DIR}/session_{session_id}_{alert_type}_{int(time.time())}.jpg"
    cv2.imwrite(filename, frame)
    return filename


def get_verdict(risk_score: float) -> str:
    """
    Resolves the mathematical proctoring risk score into a human-readable evaluation verdict.
    
    Parameters:
    - risk_score (float): The total computed risk score (from 0.0 to 100.0).
    
    Returns:
    - str: 'TRUSTED', 'SUSPICIOUS', or 'HIGH RISK'.
    """
    if risk_score < 40:
        return "TRUSTED"
    elif risk_score < 70:
        return "SUSPICIOUS"
    else:
        return "HIGH RISK"

