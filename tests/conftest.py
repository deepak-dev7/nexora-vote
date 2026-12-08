import re

import pytest
from cryptography.fernet import Fernet

from app import create_app
from run import prepare

PASSWORD = "Testing-only 2026 phrase"


@pytest.fixture
def app(tmp_path):
    app = create_app({
        "DATA_DIR": tmp_path,
        "TESTING": True,
        "SECRET_KEY": "test-session-secret",
        "BIOMETRIC_KEY": Fernet.generate_key(),
    })
    prepare(app)
    return app


def csrf(client, path="/"):
    response = client.get(path, follow_redirects=True)
    assert response.status_code == 200, response.get_data(as_text=True)
    content = response.get_data(as_text=True)
    return re.search(r'<meta name="csrf-token" content="([^"]+)"', content).group(1)


def send(client, path, fields=None, *, source="/", **kwargs):
    return client.post(path, data={"csrf_token": csrf(client, source), **(fields or {})}, **kwargs)


def setup(client, demo=False):
    return send(client, "/setup", {
        "organization": "Fictional College", "kind": "College", "timezone": "Asia/Kolkata",
        "username": "admin", "password": PASSWORD, "confirm_password": PASSWORD, "demo": "yes" if demo else "",
    }, source="/setup")


@pytest.fixture
def staff(app):
    client = app.test_client()
    assert setup(client).status_code == 302
    return client
