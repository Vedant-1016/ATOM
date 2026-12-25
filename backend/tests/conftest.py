from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

# Force safe isolated test environment BEFORE importing app modules.
os.environ["APP_ENV"] = "test"
os.environ["LLM_MODE"] = "mock"
os.environ["EMBEDDING_MODE"] = "mock"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["GMAIL_MODE"] = "mock"
os.environ["BROWSER_SUBMIT_MODE"] = "dry_run"
os.environ["SEED_DEFAULT_OWNER"] = "true"
os.environ["OWNER_EMAIL"] = "vedant@test.atom"
os.environ["OWNER_PASSWORD"] = "TestPassword!123"
os.environ["AUTO_CREATE_TABLES"] = "false"

from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.seed import seed_initial_owner  # noqa: E402
from app.db.session import build_engine, get_db  # noqa: E402
from app.main import create_app  # noqa: E402


def make_minimal_pdf(text: str) -> bytes:
    """Create a real, valid, readable PDF containing the given plain text."""
    safe_text = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").replace("\r", "")
    lines = safe_text.split("\n")
    content_ops = ["BT", "/F1 11 Tf", "50 750 Td", "14 TL"]
    for i, line in enumerate(lines):
        if i == 0:
            content_ops.append(f"({line}) Tj")
        else:
            content_ops.append(f"T* ({line}) Tj")
    content_ops.append("ET")
    stream = "\n".join(content_ops).encode("latin-1", errors="replace")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R "
            b"/Resources << /Font << /F1 4 0 R >> >> "
            b"/MediaBox [0 0 612 792] /Contents 5 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        f"5 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii")
        + stream
        + b"\nendstream\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n"
    )
    out.extend(trailer.encode("ascii"))
    return bytes(out)


@pytest.fixture()
def test_env(tmp_path: Path):
    db_file = tmp_path / "test_atom.db"
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir()
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file}"
    os.environ["STORAGE_LOCAL_PATH"] = str(storage_dir)
    get_settings.cache_clear()

    engine = build_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    with TestingSession() as db:
        seed_initial_owner(db)

    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield app, TestingSession, storage_dir
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture()
def client(test_env) -> Generator[TestClient, None, None]:
    app, _, _ = test_env
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth_client(client: TestClient) -> TestClient:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "vedant@test.atom", "password": "TestPassword!123"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client
