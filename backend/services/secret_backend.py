"""Resolve Isaac's encryption key for the application and admin CLI."""

import os
import secrets
import tempfile
from pathlib import Path

from dotenv import dotenv_values

BACKEND_FILE = "file"
DEFAULT_SECRET_KEY_FILE = Path(os.getenv("ISAAC_SECRET_KEY_FILE", "data/secret.key"))


class FileSecretBackend:
    def __init__(self, path: Path):
        self.path = path

    def write(self, key: str, overwrite=False):
        if not key.strip():
            raise ValueError("Empty SECRET_KEY")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as tmp:
            tmp_path = Path(tmp.name)
            try:
                tmp.write(key.encode())
                tmp.flush()
                os.fsync(tmp.fileno())
                if overwrite:
                    os.replace(tmp_path, self.path)
                else:
                    os.link(tmp_path, self.path)
            finally:
                tmp_path.unlink(missing_ok=True)

    def read(self):
        try:
            value = self.path.read_text().strip()
        except FileNotFoundError:
            return None
        if not value:
            raise RuntimeError(f"Empty secret file: {self.path}")
        return value


def resolve_secret_key(backend=BACKEND_FILE, *, file_backends=None):
    if backend != BACKEND_FILE:
        raise RuntimeError(f"Unsupported ISAAC_SECRET_BACKEND: {backend}")
    files = file_backends or [FileSecretBackend(DEFAULT_SECRET_KEY_FILE)]
    for source in files:
        key = source.read()
        if key:
            return key
    env_path = Path(__file__).resolve().parents[1] / ".env"
    key = os.getenv("SECRET_KEY") or dotenv_values(env_path).get("SECRET_KEY")
    if key:
        return key
    if os.getenv("ISAAC_ALLOW_KEY_INIT") == "1":
        try:
            files[0].write(secrets.token_urlsafe(32))
        except FileExistsError:
            pass  # Another worker initialized the key first.
        return files[0].read()
    raise RuntimeError("Set SECRET_KEY or initialize a key with the admin CLI.")
