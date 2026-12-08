import base64
import binascii
import io
from datetime import timedelta
from threading import Lock

import cv2
import numpy as np
from cryptography.fernet import Fernet, InvalidToken
from flask import current_app
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select

from app.models import DEFAULT_FACE_THRESHOLD, BiometricTemplate, VoterConsent, db, now
from app.security import Rejected, audit, writing

DETECTOR = "face_detection_yunet_2023mar.onnx"
RECOGNIZER = "face_recognition_sface_2021dec.onnx"
SAMPLES = 3


class CameraError(Rejected):
    def __init__(self, message):
        super().__init__(message, 422)


class OpenCVEngine:
    def __init__(self, folder):
        self.folder = folder
        self.detector = None
        self.recognizer = None
        self.lock = Lock()

    def load(self):
        if self.recognizer is not None:
            return
        try:
            self.detector = cv2.FaceDetectorYN.create(str(self.folder / DETECTOR), "", (320, 320), 0.8, 0.3, 500)
            self.recognizer = cv2.FaceRecognizerSF.create(str(self.folder / RECOGNIZER), "")
        except cv2.error as error:
            raise Rejected("The OpenCV models are unavailable. Use officer verification or install the official models.", 503) from error

    def ready(self):
        if not all((self.folder / filename).is_file() for filename in (DETECTOR, RECOGNIZER)):
            return False
        try:
            with self.lock:
                self.load()
            return True
        except Rejected:
            return False

    def embedding(self, frame):
        height, width = frame.shape[:2]
        if min(height, width) < 240:
            raise CameraError("Camera resolution is too low. Use a camera with at least 240 pixels on its shorter side.")
        if max(height, width) > 800:
            ratio = 800 / max(height, width)
            frame = cv2.resize(frame, (int(width * ratio), int(height * ratio)))
            height, width = frame.shape[:2]
        with self.lock:
            self.load()
            self.detector.setInputSize((width, height))
            _, faces = self.detector.detect(frame)
            if faces is None or not len(faces):
                raise CameraError("No face detected. Position your face inside the guide.")
            if len(faces) != 1:
                raise CameraError("Multiple faces detected. Keep only the participant in the frame.")
            face = faces[0]
            x, y, w, h = face[:4].astype(int)
            if min(w, h) < 75 or x < 0 or y < 0 or x + w > width or y + h > height:
                raise CameraError("Keep your entire face inside the frame and move slightly closer.")
            gray = cv2.cvtColor(frame[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY)
            if not 45 <= gray.mean() <= 215:
                raise CameraError("Improve lighting. Use even light from in front of you.")
            if cv2.Laplacian(gray, cv2.CV_64F).var() < 30:
                raise CameraError("The face is blurry. Hold still and clean the camera lens if needed.")
            eyes = face[4:8].reshape(2, 2)
            eye_gap = abs(float(eyes[1, 0] - eyes[0, 0]))
            if eye_gap < w * 0.23 or abs(float(eyes[1, 1] - eyes[0, 1])) > eye_gap * 0.4:
                raise CameraError("Face the camera directly and keep your head level.")
            aligned = self.recognizer.alignCrop(frame, face)
            return normalize(self.recognizer.feature(aligned).copy().reshape(-1))


def engine():
    app = current_app._get_current_object()
    return app.extensions["nexora_vision"]


def normalize(values):
    values = np.asarray(values, dtype=np.float32)
    length = np.linalg.norm(values)
    if values.shape != (128,) or not np.isfinite(length) or length <= 0:
        raise CameraError("The model could not extract a usable face template.")
    return values / length


def similarity(left, right):
    return float(np.clip(np.dot(normalize(left), normalize(right)), -1, 1))


def decode_frame(value):
    if not isinstance(value, str) or len(value) > 1_800_000:
        raise CameraError("Capture one JPEG camera frame of at most 1.3 MB.")
    try:
        data = base64.b64decode(value, validate=True)
        with Image.open(io.BytesIO(data)) as image:
            if image.format != "JPEG" or max(image.size) > 1920:
                raise CameraError("Capture a JPEG camera frame up to 1920 pixels wide.")
            return cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2BGR)
    except (binascii.Error, UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise CameraError("The camera frame is unreadable. Try capturing again.") from error


def representative(frames):
    if not isinstance(frames, list) or len(frames) != SAMPLES or any(not isinstance(frame, str) for frame in frames):
        raise CameraError(f"Capture exactly {SAMPLES} JPEG samples.")
    if len(set(frames)) != SAMPLES:
        raise CameraError("Capture three separate samples from the live preview.")
    embeddings = [engine().embedding(decode_frame(frame)) for frame in frames]
    if any(similarity(item, embeddings[0]) < DEFAULT_FACE_THRESHOLD for item in embeddings[1:]):
        raise CameraError("The samples are inconsistent. Capture all samples from the same participant.")
    return normalize(np.mean(embeddings, axis=0))


def cipher():
    value = current_app.config["BIOMETRIC_KEY"]
    return Fernet(value.encode("ascii") if isinstance(value, str) else value)


def protect(feature, voter_id):
    return cipher().encrypt(f"{voter_id}:".encode() + normalize(feature).astype("<f4").tobytes())


def unprotect(record):
    try:
        prefix, feature = cipher().decrypt(record.ciphertext).split(b":", 1)
        if prefix != str(record.voter_id).encode() or len(feature) != 512:
            raise InvalidToken
        return np.frombuffer(feature, dtype="<f4")
    except (InvalidToken, ValueError) as error:
        raise Rejected("The stored template is unavailable. Use officer verification.", 503) from error


def active_consent(voter_id):
    return db.session.scalar(select(VoterConsent).where(
        VoterConsent.voter_id == voter_id, VoterConsent.withdrawn_at.is_(None)
    ).order_by(VoterConsent.id.desc()).limit(1))


def enroll(voter, consent, feature, preferences):
    if not consent or not voter.active:
        raise Rejected("Active registration and explicit consent are required.", 403)
    record = voter.template or BiometricTemplate(voter_id=voter.id)
    record.consent_id = consent.id
    record.ciphertext = protect(feature, voter.id)
    record.expires_at = now() + timedelta(days=preferences.retention_days)
    db.session.add(record)
    audit("Biometric enrollment recorded", "voter", voter.id)


def withdraw(voter):
    for consent in db.session.scalars(select(VoterConsent).where(
        VoterConsent.voter_id == voter.id, VoterConsent.withdrawn_at.is_(None)
    )):
        consent.withdrawn_at = now()
    if voter.template:
        db.session.delete(voter.template)
    audit("Biometric enrollment removed and consent withdrawn", "voter", voter.id)


def purge_expired():
    for record in db.session.scalars(select(BiometricTemplate).where(BiometricTemplate.expires_at <= now())):
        db.session.delete(record)


def prune_expired():
    with writing():
        purge_expired()
