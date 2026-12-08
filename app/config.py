import os
from datetime import timedelta
from pathlib import Path
from secrets import token_urlsafe

from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parent.parent


def data_directory():
    override = os.environ.get("NEXORA_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if os.name == "nt":
        return Path(os.environ["LOCALAPPDATA"]) / "NEXORA Vote"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "nexora-vote"


def local_key(root, name, factory):
    value = os.getenv("NEXORA_" + name.upper().replace("-", "_"))
    if value:
        return value
    folder = root / "keys"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / (name + ".key")
    try:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as file:
            file.write(factory())
    except FileExistsError:
        pass
    return path.read_text(encoding="ascii").strip()


def settings(test_config):
    test_config = test_config or {}
    root = Path(test_config.get("DATA_DIR") or data_directory())
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    https = os.environ.get("NEXORA_REQUIRE_HTTPS") == "1"
    return {
        "DATA_DIR": root,
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(root / 'nexora.sqlite3').as_posix()}",
        "SQLALCHEMY_ENGINE_OPTIONS": {"connect_args": {"timeout": 10}},
        "MODEL_DIR": Path(os.getenv("NEXORA_MODEL_DIR", ROOT / "models")),
        "SECRET_KEY": test_config.get("SECRET_KEY") or local_key(root, "secret-key", token_urlsafe),
        "BIOMETRIC_KEY": test_config.get("BIOMETRIC_KEY") or local_key(root, "biometric-key", lambda: Fernet.generate_key().decode()),
        "TRUSTED_HOSTS": os.environ.get("NEXORA_TRUSTED_HOSTS", "localhost,127.0.0.1,[::1]").split(","),
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SECURE": https,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "PERMANENT_SESSION_LIFETIME": timedelta(minutes=20),
        "WTF_CSRF_TIME_LIMIT": 30 * 60,
        "MAX_CONTENT_LENGTH": 7 * 1024 * 1024,
        "MAX_FORM_MEMORY_SIZE": 200_000,
        "MAX_FORM_PARTS": 1000,
        **test_config,
    }
