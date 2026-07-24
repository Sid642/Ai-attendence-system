import cv2
import numpy as np
import face_recognition


def detect_faces(frame):
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    locations = face_recognition.face_locations(rgb)
    return locations


def get_face_quality(frame, face_location):
    top, right, bottom, left = face_location
    face = frame[top:bottom, left:right]
    if face.size == 0:
        return False, 0.0
    gray = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY)
    brightness = np.mean(gray)
    contrast = np.std(gray)
    quality_score = min(1.0, max(0.0, (brightness / 255.0) * 0.4 + (contrast / 255.0) * 0.6))
    return quality_score > 0.25, quality_score
