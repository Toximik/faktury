"""Upload confinement and authentication before the request body is parsed."""

from __future__ import annotations

import pytest
from starlette.formparsers import MultiPartParser

from tests.conftest import ORIGIN, bearer, make_user

PASSWORD = "password-1234"


@pytest.fixture
def parsed(monkeypatch):
    """Record every multipart body the app starts to parse."""
    calls = []
    original = MultiPartParser.parse

    async def spy(self):
        calls.append(1)
        return await original(self)

    monkeypatch.setattr(MultiPartParser, "parse", spy)
    return calls


def _login(client, username):
    r = client.post("/login", data={"username": username, "password": PASSWORD},
                    follow_redirects=False)
    assert r.status_code == 303


def _import(client, **kwargs):
    return client.post(
        "/ui/admin/zaloha/import", data={"target": "1"},
        files={"archive": ("x.zip", b"0" * 200_000)},
        follow_redirects=False, **kwargs)


# ── /uploads/ confinement ─────────────────────────────────────────────────────

@pytest.mark.parametrize("template", [
    "/uploads/{me}/..%2f{other}/expenses/1.pdf",
    "/uploads/{me}/%2e%2e%2f{other}/expenses/1.pdf",
    "/uploads/{me}/expenses/..%2f..%2f{other}/expenses/1.pdf",
    "/uploads/{me}/%2e%2e/{other}/expenses/1.pdf",
    "/uploads/{other}/expenses/1.pdf",
])
def test_user_cannot_read_another_users_upload(client, db_engine, uploads_dir, template):
    me, other = make_user(db_engine, "alice"), make_user(db_engine, "bob")
    for uid, content in ((me, b"%PDF-mine"), (other, b"%PDF-secret")):
        d = uploads_dir / str(uid) / "expenses"
        d.mkdir(parents=True)
        (d / "1.pdf").write_bytes(content)
    _login(client, "alice")

    r = client.get(template.format(me=me, other=other), follow_redirects=False)
    assert r.status_code == 404
    assert b"secret" not in r.content

    own = client.get(f"/uploads/{me}/expenses/1.pdf")
    assert (own.status_code, own.content) == (200, b"%PDF-mine")


def test_similar_id_prefix_and_nul_byte_are_rejected(client, db_engine, uploads_dir):
    me = make_user(db_engine, "alice")
    (uploads_dir / f"{me}0").mkdir()
    (uploads_dir / f"{me}0" / "logo.png").write_bytes(b"secret")
    _login(client, "alice")
    assert client.get(f"/uploads/{me}/..%2f{me}0/logo.png").status_code == 404
    assert client.get(f"/uploads/{me}/logo%00.png").status_code == 404


# ── No body parsing before authentication ─────────────────────────────────────

def test_anonymous_upload_is_refused_before_parsing(client, parsed):
    r = _import(client)
    assert (r.status_code, r.headers["location"]) == (303, "/login")
    r = client.post("/invoices", files={"x": ("x", b"0" * 200_000)})
    assert r.status_code == 401
    assert parsed == []


def test_invalid_cookie_is_refused_before_parsing(client, parsed):
    r = _import(client, headers={**ORIGIN, "Cookie": "access_token=forged"})
    assert (r.status_code, r.headers["location"]) == (303, "/login")
    assert parsed == []


def test_bearer_header_does_not_open_ui_uploads(client, db_engine, parsed):
    make_user(db_engine, "root", is_admin=True)
    r = _import(client, headers=bearer(client, "root"))
    assert r.status_code == 303
    assert parsed == []


def test_non_admin_import_is_refused_before_parsing(client, db_engine, parsed):
    make_user(db_engine, "alice")
    _login(client, "alice")
    assert _import(client, headers=ORIGIN).status_code == 403
    assert parsed == []


def test_admin_import_still_reaches_the_handler(client, db_engine, parsed):
    make_user(db_engine, "root", is_admin=True)
    _login(client, "root")
    assert _import(client, headers=ORIGIN).status_code == 409  # not a valid zip
    assert parsed == [1]


@pytest.mark.parametrize("path", ["/login", "/token"])
def test_login_body_is_small_and_sized(client, parsed, path):
    big = {"username": "a", "password": "b" * 20_000}
    assert client.post(path, data=big).status_code == 413
    assert client.post(path, content=iter([b"username=a&password=b"]), headers={
        "Content-Type": "application/x-www-form-urlencoded"}).status_code == 411
    assert client.post(path, files={"x": ("x", b"0" * 200_000)}).status_code == 413
    assert parsed == []
