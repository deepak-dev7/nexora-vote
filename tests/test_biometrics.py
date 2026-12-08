import base64
import io
import os
from datetime import timedelta
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image
from sqlalchemy import select

from app.models import DEFAULT_FACE_THRESHOLD, BiometricTemplate, VerificationEvent, Voter, db, now
from app.services.biometrics import CameraError, engine, prune_expired, similarity, unprotect
from tests.conftest import csrf, send
from tests.test_workflows import create_draft, request_identity, transition


def frame(value):
    output = io.BytesIO()
    Image.new("RGB", (320, 240), (value, value, value)).save(output, "JPEG")
    return base64.b64encode(output.getvalue()).decode()


class MockEngine:
    def ready(self):
        return True

    def embedding(self, pixels):
        vector = np.zeros(128, np.float32)
        vector[int(pixels[0, 0, 0] > 120)] = 1
        return vector


def test_workflow_with_mock_camera(app, staff, monkeypatch):
    monkeypatch.setitem(app.extensions, "nexora_vision", MockEngine())
    election, _, _ = create_draft(app, staff)
    with app.app_context():
        voter_id = db.session.scalar(select(Voter.id).where(Voter.identifier == "DEMO-001"))
    root = f"/admin/voters/{voter_id}"
    cameras = {"frames": [frame(value) for value in (90, 91, 92)]}
    headers = {"X-CSRFToken": csrf(staff, root + "/enroll")}
    assert b"Informed consent" in staff.get(root + "/enroll").data
    assert b"data-camera-start" not in staff.get(root + "/enroll").data
    assert staff.post(root + "/camera", json=cameras, headers=headers).status_code == 403
    assert send(staff, root + "/enroll", {"consent": "yes"}).status_code == 302
    assert staff.post(root + "/camera", json={"frames": [frame(91)] * 3}, headers=headers).status_code == 422
    assert staff.post(root + "/camera", json=cameras, headers=headers).status_code == 200
    with app.app_context():
        template = db.session.get(BiometricTemplate, voter_id)
        feature = unprotect(template)
        assert feature[0] == 1 and feature.tobytes() not in template.ciphertext
    assert transition(staff, election, "open").status_code == 302
    voter = app.test_client()
    assert request_identity(voter, election).status_code == 302
    headers = {"X-CSRFToken": csrf(voter, "/terminal/verify")}
    assert voter.post("/terminal/camera", json={"frame": frame(180)}, headers=headers).status_code == 422
    assert send(voter, "/terminal/manual", source="/terminal/verify").status_code == 302
    assert b"Pending requests" in staff.get("/admin/verification").data
    response = voter.post("/terminal/camera", json={"frame": frame(92)}, headers=headers)
    assert response.status_code == 200 and response.json["next"] == "/terminal/ballot"
    with app.app_context():
        assert list(db.session.scalars(select(VerificationEvent.success).order_by(VerificationEvent.id))) == [False, True]
    assert send(staff, root + "/withdraw").status_code == 302
    with app.app_context():
        assert db.session.get(BiometricTemplate, voter_id) is None


def test_expired_template_purge(app, staff, monkeypatch):
    monkeypatch.setitem(app.extensions, "nexora_vision", MockEngine())
    create_draft(app, staff)
    with app.app_context():
        voter_id = db.session.scalar(select(Voter.id).where(Voter.identifier == "DEMO-001"))
    root = f"/admin/voters/{voter_id}"
    assert send(staff, root + "/enroll", {"consent": "yes"}).status_code == 302
    response = staff.post(root + "/camera", json={"frames": [frame(i) for i in (90, 91, 92)]},
                          headers={"X-CSRFToken": csrf(staff, root + "/enroll")})
    assert response.status_code == 200
    with app.app_context():
        db.session.get(BiometricTemplate, voter_id).expires_at = now() - timedelta(days=1)
        db.session.commit()
        assert not db.session.get(Voter, voter_id).enrolled
        prune_expired()
        assert db.session.get(BiometricTemplate, voter_id) is None


@pytest.mark.model
def test_actual_models_load_and_reject_empty_frame(app):
    with app.app_context():
        if not engine().ready():
            pytest.skip("Download the official models with scripts/fetch_models.py.")
        with pytest.raises(CameraError, match="No face detected"):
            engine().embedding(np.full((480, 640, 3), 130, np.uint8))


@pytest.mark.model
def test_actual_models_on_synthetic_identity_variation(app):
    location = Path(os.environ.get("NEXORA_TEST_FACE_SHEET", Path(__file__).parent / "fixtures" / "synthetic-face-sheet.png"))
    if not location.is_file():
        pytest.skip("Set NEXORA_TEST_FACE_SHEET to a synthetic 2-by-2 portrait sheet.")
    with app.app_context():
        if not engine().ready():
            pytest.skip("Download the official models with scripts/fetch_models.py.")
        sheet = cv2.imdecode(np.frombuffer(location.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
        height, width = sheet.shape[:2]
        tiles = [sheet[y * height // 2:(y + 1) * height // 2, x * width // 2:(x + 1) * width // 2]
                 for y, x in ((0, 0), (0, 1), (1, 0), (1, 1))]
        features = [engine().embedding(tile) for tile in tiles]
        assert all(feature.shape == (128,) for feature in features)
        assert all(similarity(features[0], sample) >= DEFAULT_FACE_THRESHOLD for sample in features[1:3])
        assert similarity(features[0], features[3]) < DEFAULT_FACE_THRESHOLD
        darker = cv2.convertScaleAbs(tiles[0], alpha=0.83)
        assert similarity(features[0], engine().embedding(darker)) >= DEFAULT_FACE_THRESHOLD
        composite = np.concatenate([cv2.resize(tile, (340, 300)) for tile in (tiles[0], tiles[3])], axis=1)
        with pytest.raises(CameraError, match="Multiple faces"):
            engine().embedding(composite)


@pytest.mark.model
def test_http_enrollment_and_verification_with_real_models(app, staff):
    location = Path(os.environ.get("NEXORA_TEST_FACE_SHEET", Path(__file__).parent / "fixtures" / "synthetic-face-sheet.png"))
    if not location.is_file():
        pytest.skip("Synthetic face fixture is unavailable.")
    with app.app_context():
        if not engine().ready():
            pytest.skip("Download the official models with scripts/fetch_models.py.")
    sheet = cv2.imdecode(np.frombuffer(location.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
    height, width = sheet.shape[:2]
    tiles = [sheet[y * height // 2:(y + 1) * height // 2, x * width // 2:(x + 1) * width // 2]
             for y, x in ((0, 0), (0, 1), (1, 0), (1, 1))]

    def jpeg(pixels):
        return base64.b64encode(cv2.imencode(".jpg", pixels)[1]).decode()

    election, _, _ = create_draft(app, staff)
    with app.app_context():
        voter_id = db.session.scalar(select(Voter.id).where(Voter.identifier == "DEMO-001"))
    root = f"/admin/voters/{voter_id}"
    assert send(staff, root + "/enroll", {"consent": "yes"}).status_code == 302
    response = staff.post(root + "/camera", json={"frames": [jpeg(tile) for tile in tiles[:3]]},
                          headers={"X-CSRFToken": csrf(staff, root + "/enroll")})
    assert response.status_code == 200, response.json
    assert transition(staff, election, "open").status_code == 302
    voter = app.test_client()
    assert request_identity(voter, election).status_code == 302
    headers = {"X-CSRFToken": csrf(voter, "/terminal/verify")}
    response = voter.post("/terminal/camera", json={"frame": jpeg(tiles[3])}, headers=headers)
    assert response.status_code == 422 and "did not match" in response.json["message"]
    # Smaller face, shifted camera framing, and a modest lighting change on the same synthetic identity.
    smaller = cv2.resize(tiles[1], None, fx=.78, fy=.78)
    adjusted = cv2.copyMakeBorder(cv2.convertScaleAbs(smaller, alpha=.92), 35, 61, 16, 73, cv2.BORDER_REPLICATE)
    response = voter.post("/terminal/camera", json={"frame": jpeg(adjusted)}, headers=headers)
    assert response.status_code == 200 and response.json["next"] == "/terminal/ballot"
    assert voter.get("/terminal/ballot").status_code == 200
