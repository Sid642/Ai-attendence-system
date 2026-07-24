import os
import pickle
from typing import List

import cv2
import face_recognition
import numpy as np
from PIL import Image


def encode_image(image_path: str):
    image = face_recognition.load_image_file(image_path)
    encodings = face_recognition.face_encodings(image)
    if not encodings:
        raise ValueError("No face detected in uploaded image")
    return encodings[0]


def save_encoding(student_id: int, encoding, output_path: str):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "wb") as handle:
        pickle.dump(encoding, handle)


def load_encoding(path: str):
    with open(path, "rb") as handle:
        return pickle.load(handle)


def load_all_encodings(base_dir: str):
    encodings = []
    for name in os.listdir(base_dir):
        if name.endswith(".pkl"):
            with open(os.path.join(base_dir, name), "rb") as handle:
                encodings.append(pickle.load(handle))
    return encodings
