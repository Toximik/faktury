"""Sessions, usernames, inline scripts, import colour and scan cleanup."""

from __future__ import annotations

import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import jwt
import pytest
from sqlmodel import Session, select

from app.auth import create_access_token, create_access_token_for_user
from app.config import ALGORITHM, DEFAULT_BRAND_COLOR, SECRET_KEY
from app.models import Expense, SupplierProfile, User
from tests.conftest import ORIGIN, bearer, make_user

PASSWORD = "password-1234"
ROOT = Path(__file__).resolve().parent.parent


def _login(client, username):
    client.cookies.clear()
    r = client.post("/login", data={"username": username, "password": PASSWORD},
                    follow_redirects=False)
    assert r.status_code == 303
    return client.cookies["access_token"]


def _works(client, token):
    client.cookies.clear()
    return client.get("/api/contacts",
                      headers={"Authorization": f"Bearer {token}"}).status_code == 200


# ── Sessions ──────────────────────────────────────────────────────────────────

def test_logout_ends_the_session_everywhere(client, db_engine):
    make_user(db_engine, "alice")
    make_user(db_engine, "bob")
    other_device, bob = _login(client, "alice"), _login(client, "bob")
    token = _login(client, "alice")
    r = client.post("/logout", headers=ORIGIN, follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, "/login")
    assert not _works(client, token) and not _works(client, other_device)
    assert _works(client, bob)
    assert _works(client, _login(client, "alice"))


def test_logout_without_or_with_bad_session_still_redirects(client):
    assert client.post("/logout", follow_redirects=False).status_code == 303
    r = client.post("/logout", follow_redirects=False,
                    headers={**ORIGIN, "Cookie": "access_token=garbage"})
    assert r.status_code == 303


def test_old_token_cannot_reach_a_new_owner_of_the_username(client, db_engine):
    uid = make_user(db_engine, "alice")
    token = _login(client, "alice")
    r = client.post("/ui/ucet", headers=ORIGIN,
                    data={"new_username": "alice2", "current_password": PASSWORD})
    assert r.status_code == 200
    make_user(db_engine, "alice")
    client.cookies.clear()
    page = client.get("/ucet", headers={"Cookie": f"access_token={token}"}).text
    assert "alice2" in page          # still the original account
    with Session(db_engine) as s:    # and gone once that account is gone
        s.delete(s.get(User, uid))
        s.commit()
    assert not _works(client, token)


def test_tokens_with_username_subject_or_missing_claims_are_rejected(client, db_engine):
    make_user(db_engine, "alice")
    with Session(db_engine) as s:
        user = s.exec(select(User)).one()
        good, key, ver = create_access_token_for_user(user), user.session_key, user.token_version
    assert _works(client, good)
    assert not _works(client, create_access_token({"sub": "alice", "ver": ver}))
    assert not _works(client, create_access_token({"sub": key}))
    assert not _works(client, jwt.encode({"sub": key, "ver": ver}, SECRET_KEY, ALGORITHM))
    claims = jwt.decode(good, options={"verify_signature": False})
    assert not _works(client, jwt.encode(claims, None, algorithm="none"))
    assert not _works(client, jwt.encode(claims, "x" * 64, ALGORITHM))


# ── Usernames and inline scripts ──────────────────────────────────────────────

EVIL = "');alert(1)//"


@pytest.mark.parametrize("name", [EVIL, "<b>bold", "a b c", "žofie", "ab", "a" * 65, "abc\n"])
def test_unsafe_usernames_are_refused(client, db_engine, name):
    make_user(db_engine, "root", is_admin=True)
    _login(client, "root")
    client.post("/ui/ucet", headers=ORIGIN,
                data={"new_username": name, "current_password": PASSWORD})
    if name.strip() == name:
        client.post("/ui/admin/uzivatele/novy", headers=ORIGIN,
                    data={"username": name, "password": PASSWORD})
    with Session(db_engine) as s:
        names = s.exec(select(User.username)).all()
    assert names in (["root"], [name.strip()] if name == "abc\n" else ["root"])


def test_templates_have_no_inline_javascript():
    for path in (ROOT / "app/templates").glob("*.html"):
        html = path.read_text()
        assert not re.search(r"<script(?![^>]*\bsrc=)", html), path.name
        assert not re.search(r"\son[a-z]+\s*=", html), path.name
        assert "javascript:" not in html, path.name


def test_hostile_names_stay_data_in_confirm_attributes(client, db_engine):
    make_user(db_engine, "root", is_admin=True)
    make_user(db_engine, EVIL + '" onclick="x')   # as if stored before the username rule
    _login(client, "root")
    html = client.get("/admin/uzivatele").text
    assert "onsubmit" not in html and '" onclick="x' not in html
    assert "data-confirm=" in html


def test_static_scripts_are_linked_and_served(client, db_engine):
    make_user(db_engine, "root", is_admin=True)
    _login(client, "root")
    for page, script in (("/", "base"), ("/faktury/nova", "invoice_form"), ("/ucet", "iban"),
                         ("/kontakty/novy", "contact_form"), ("/admin/uzivatele", "admin_users")):
        url = re.search(rf'src="(/static/js/{script}\.js\?v=\w+)"', client.get(page).text)[1]
        assert client.get(url).status_code == 200


def test_api_schema_is_hidden_in_production():
    code = ("import os; os.environ.update(APP_ENV='production', SECRET_KEY='x'*64);"
            "from app.main import app; print([r.path for r in app.routes if hasattr(r, 'path')"
            " and r.path in ('/openapi.json', '/docs', '/redoc')], app.openapi_url)")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert out.stdout.strip() == "[] None", out.stderr


# ── Backup import colour, scan cleanup ────────────────────────────────────────

@pytest.mark.parametrize("color, stored", [
    ("red;} body{background:url(http://x/)}", DEFAULT_BRAND_COLOR), (None, DEFAULT_BRAND_COLOR),
    (123, DEFAULT_BRAND_COLOR), (DEFAULT_BRAND_COLOR.lower(), DEFAULT_BRAND_COLOR)])
def test_import_accepts_only_palette_colours(client, db_engine, color, stored):
    from app.backup import import_user
    uid = make_user(db_engine, "alice")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("manifest.json", json.dumps({"format_version": 1}))
        z.writestr("data.json", json.dumps({"supplier_profile": {"brand_color": color}}))
    with Session(db_engine) as s:
        import_user(s, s.get(User, uid), buf.getvalue())
        assert s.exec(select(SupplierProfile)).one().brand_color == stored


@pytest.mark.parametrize("via_api", [True, False])
def test_deleting_an_expense_deletes_its_scan(client, db_engine, uploads_dir, via_api):
    uid = make_user(db_engine, "alice")
    headers = bearer(client, "alice")
    _login(client, "alice")
    for _ in range(2):
        r = client.post("/ui/naklady/novy", headers=ORIGIN, follow_redirects=False,
                        data={"date": "2026-01-01", "category": "x", "amount": "1", "description": "x"},
                        files={"scan": ("a.pdf", b"%PDF-1", "application/pdf")})
        assert r.status_code == 303
    with Session(db_engine) as s:
        first, second = s.exec(select(Expense.id).order_by(Expense.id)).all()
    scans = uploads_dir / str(uid) / "expenses"
    assert len(list(scans.iterdir())) == 2
    if via_api:
        assert client.delete(f"/expenses/{first}", headers=headers).status_code == 204
    else:
        client.post(f"/ui/naklady/{first}/smazat", headers=ORIGIN)
    assert [p.name for p in scans.iterdir()] == [f"{second}.pdf"]
