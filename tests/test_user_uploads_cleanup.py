"""A new user must not inherit files left behind by a deleted user's id."""

from __future__ import annotations

import pytest
from sqlmodel import Session, select

from app import uploads_util
from app.backup import export_user
from app.models import User
from tests.conftest import ORIGIN, make_user


@pytest.fixture
def admin(client, db_engine):
    make_user(db_engine, "master", is_admin=True)
    client.post("/login", data={"username": "master", "password": "password-1234"},
                headers=ORIGIN)
    return client


def _leftovers(uploads_dir, user_id):
    for uid in (1, user_id):
        (uploads_dir / str(uid) / "expenses").mkdir(parents=True)
        (uploads_dir / str(uid) / "logo.png").write_bytes(b"old")
        (uploads_dir / str(uid) / "expenses" / "scan.pdf").write_bytes(b"old")


def _create(client):
    return client.post("/ui/admin/uzivatele/novy", headers=ORIGIN, follow_redirects=False,
                       data={"username": "newbie", "password": "password-1234"})


def _user(engine, username):
    with Session(engine) as s:
        return s.exec(select(User).where(User.username == username)).first()


def test_new_user_with_reused_id_gets_empty_uploads(admin, db_engine, uploads_dir):
    old_id = make_user(db_engine, "old")
    assert admin.post(f"/ui/admin/uzivatele/{old_id}/smazat", headers=ORIGIN,
                      follow_redirects=False).status_code == 303
    _leftovers(uploads_dir, old_id)

    assert _create(admin).status_code == 303
    assert _user(db_engine, "newbie").id == old_id  # the id really is reused
    assert not (uploads_dir / str(old_id)).exists()
    assert (uploads_dir / "1" / "logo.png").exists()  # other users untouched


def test_import_into_new_user_clears_leftovers(admin, db_engine, uploads_dir):
    with Session(db_engine) as s:
        archive = export_user(s, s.get(User, 1))
    _leftovers(uploads_dir, 2)

    r = admin.post("/ui/admin/zaloha/import", headers=ORIGIN,
                   data={"target": "__new__", "new_username": "restored",
                         "new_password": "password-1234"},
                   files={"archive": ("b.zip", archive, "application/zip")})
    assert r.status_code == 200, r.text
    assert _user(db_engine, "restored").id == 2
    assert not (uploads_dir / "2" / "logo.png").exists()
    assert not (uploads_dir / "2" / "expenses").exists()
    assert (uploads_dir / "1" / "logo.png").exists()


def test_user_is_not_created_when_cleanup_fails(admin, db_engine, monkeypatch):
    def fail(_user_id):
        raise PermissionError("read-only")
    monkeypatch.setattr(uploads_util, "clear_user_uploads", fail)
    with pytest.raises(PermissionError):
        _create(admin)
    assert _user(db_engine, "newbie") is None
