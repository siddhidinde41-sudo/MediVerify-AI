"""Image preprocessing and optional Tesseract OCR integration."""

import logging
import os

import cv2
import numpy as np

from config import TESSERACT_CMD


def _as_array(image):
    if isinstance(image, str):
        array = cv2.imread(image)
        if array is None:
            raise ValueError("The uploaded image could not be read.")
        return array
    if hasattr(image, "convert"):
        return cv2.cvtColor(np.array(image.convert("RGB")), cv2.COLOR_RGB2BGR)
    if isinstance(image, np.ndarray):
        return image.copy()
    raise TypeError("Image must be a file path, Pillow image, or OpenCV array.")


def preprocess_image(image):
    """Return a thresholded image using the required OpenCV pipeline."""
    array = _as_array(image)
    grayscale = cv2.cvtColor(array, cv2.COLOR_BGR2GRAY) if len(array.shape) == 3 else array
    blurred = cv2.GaussianBlur(grayscale, (5, 5), 0)
    return cv2.adaptiveThreshold(
        blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
    )


def extract_text(image):
    """Extract text and an estimated OCR confidence; missing Tesseract is non-fatal."""
    processed = preprocess_image(image)
    try:
        import pytesseract

        if os.path.isfile(TESSERACT_CMD):
            pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
        data = pytesseract.image_to_data(
            processed, output_type=pytesseract.Output.DICT, config="--psm 6", timeout=4
        )
        lines = {}
        confidences = []
        text_words = data.get("text", [])
        raw_confidences = data.get("conf", [])
        line_parts = ("block_num", "par_num", "line_num")
        for index, (word, raw_confidence) in enumerate(zip(text_words, raw_confidences)):
            word = word.strip()
            try:
                confidence = float(raw_confidence)
            except (TypeError, ValueError):
                confidence = -1
            if word and confidence >= 0:
                line_key = tuple(
                    data.get(part, [0] * len(text_words))[index] for part in line_parts
                )
                lines.setdefault(line_key, []).append(word)
                confidences.append(confidence)
        text = "\n".join(" ".join(words) for words in lines.values())
        confidence = sum(confidences) / len(confidences) if confidences else 0.0
        return text, round(confidence, 2)
    except Exception as error:
        logging.getLogger(__name__).warning("Tesseract OCR is unavailable: %s", error)
        return "", 0.0


def image_blur_score(image):
    """Measure focus with Laplacian variance (lower values are blurrier)."""
    array = _as_array(image)
    grayscale = cv2.cvtColor(array, cv2.COLOR_BGR2GRAY) if len(array.shape) == 3 else array
    return float(cv2.Laplacian(grayscale, cv2.CV_64F).var())
