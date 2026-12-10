import io
import os
import shutil
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image as PILImage
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

_TEST_UPLOAD_DIR = tempfile.mkdtemp(prefix="personal_hub_test_uploads_")
os.environ["UPLOAD_DIR"] = _TEST_UPLOAD_DIR

from app.config import settings  # noqa: E402
settings.UPLOAD_DIR = _TEST_UPLOAD_DIR

from app.database import Base, get_db  # noqa: E402
import app.main as main_module  # noqa: E402
from app.services.auth import reset_login_rate_limiter  # noqa: E402

engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


@event.listens_for(engine, "connect")
def _enable_sqlite_fk(dbapi_conn, _connection_record):
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


def _make_jpeg_bytes(with_exif: bool = False) -> bytes:
    img = PILImage.new("RGB", (800, 600), color=(30, 144, 255))
    buf = io.BytesIO()
    if with_exif:
        exif = PILImage.Exif()
        exif[0x010F] = "TestCamera"
        exif[0x0110] = "ModelX"
        img.save(buf, format="JPEG", exif=exif.tobytes())
    else:
        img.save(buf, format="JPEG")
    return buf.getvalue()


class PersonalHubTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        main_module.app.dependency_overrides[get_db] = override_get_db
        cls._session_patcher = patch.object(main_module, "SessionLocal", TestingSessionLocal)
        cls._session_patcher.start()

    @classmethod
    def tearDownClass(cls):
        cls._session_patcher.stop()
        main_module.app.dependency_overrides.clear()
        shutil.rmtree(_TEST_UPLOAD_DIR, ignore_errors=True)

    def setUp(self):
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        reset_login_rate_limiter()
        for child in Path(_TEST_UPLOAD_DIR).iterdir():
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)

    def _auth_headers(self, client: TestClient) -> dict[str, str]:
        resp = client.post(
            "/auth/login",
            json={"username": settings.ADMIN_USERNAME, "password": settings.ADMIN_PASSWORD},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        token = resp.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    def test_healthz_checks_db(self):
        with TestClient(main_module.app) as client:
            resp = client.get("/healthz")
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.json(), {"ok": True, "db": "ok"})

    def test_admin_html_redirects_to_login_and_api_returns_401(self):
        with TestClient(main_module.app) as client:
            page_resp = client.get("/admin/posts?page=2", follow_redirects=False)
            self.assertEqual(page_resp.status_code, 303)
            self.assertEqual(
                page_resp.headers["location"],
                "/admin/login?next=/admin/posts%3Fpage%3D2",
            )

            api_resp = client.post("/api/tags", json={"name": "Python"})
            self.assertEqual(api_resp.status_code, 401)

    def test_login_form_safe_next_and_open_redirect_protection(self):
        with TestClient(main_module.app) as client:
            resp = client.post(
                "/auth/login-form",
                data={
                    "username": settings.ADMIN_USERNAME,
                    "password": settings.ADMIN_PASSWORD,
                    "next": "/admin/images",
                },
                follow_redirects=False,
            )
            self.assertEqual(resp.status_code, 303)
            self.assertEqual(resp.headers["location"], "/admin/images")
            self.assertIn("access_token", resp.cookies)

            # Reject external/open-redirect targets
            client.cookies.clear()
            bad_next = client.post(
                "/auth/login-form",
                data={
                    "username": settings.ADMIN_USERNAME,
                    "password": settings.ADMIN_PASSWORD,
                    "next": "//evil.example/phish",
                },
                follow_redirects=False,
            )
            self.assertEqual(bad_next.status_code, 303)
            self.assertEqual(bad_next.headers["location"], "/admin")

    def test_login_rate_limiting(self):
        with TestClient(main_module.app) as client:
            for _ in range(settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS):
                r = client.post(
                    "/auth/login",
                    json={"username": settings.ADMIN_USERNAME, "password": "wrong-password"},
                )
                self.assertEqual(r.status_code, 401)

            blocked = client.post(
                "/auth/login",
                json={"username": settings.ADMIN_USERNAME, "password": settings.ADMIN_PASSWORD},
            )
            self.assertEqual(blocked.status_code, 429)

            blocked_form = client.post(
                "/auth/login-form",
                data={"username": settings.ADMIN_USERNAME, "password": settings.ADMIN_PASSWORD},
                follow_redirects=False,
            )
            self.assertEqual(blocked_form.status_code, 303)
            self.assertIn("error=rate_limit", blocked_form.headers["location"])

    def test_csrf_origin_check_for_cookie_auth(self):
        with TestClient(main_module.app) as client:
            login = client.post(
                "/auth/login-form",
                data={"username": settings.ADMIN_USERNAME, "password": settings.ADMIN_PASSWORD},
                follow_redirects=False,
            )
            self.assertEqual(login.status_code, 303)

            # Cross-origin cookie request must be rejected
            rejected = client.post(
                "/api/tags",
                json={"name": "CSRF"},
                headers={"Origin": "https://evil.example"},
            )
            self.assertEqual(rejected.status_code, 403)

            # Same-origin cookie request succeeds
            allowed = client.post(
                "/api/tags",
                json={"name": "SafeTag"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(allowed.status_code, 200)

    def test_draft_posts_hidden_from_public_api_and_visible_to_admin(self):
        with TestClient(main_module.app) as client:
            headers = self._auth_headers(client)

            draft_resp = client.post(
                "/api/posts",
                headers=headers,
                json={"title": "Secret Draft", "content_md": "Hidden text", "status": "draft"},
            )
            self.assertEqual(draft_resp.status_code, 200, draft_resp.text)

            pub_resp = client.post(
                "/api/posts",
                headers=headers,
                json={"title": "Public Post", "content_md": "# Hello\n\nWorld", "status": "published"},
            )
            self.assertEqual(pub_resp.status_code, 200, pub_resp.text)

            # Unauthenticated API callers must not see drafts
            public_list = client.get("/api/posts")
            self.assertEqual(public_list.status_code, 200)
            self.assertEqual([p["slug"] for p in public_list.json()], ["public-post"])

            public_draft_filter = client.get("/api/posts?status=draft")
            self.assertEqual(public_draft_filter.status_code, 200)
            self.assertEqual(public_draft_filter.json(), [])

            public_detail = client.get("/api/posts/secret-draft")
            self.assertEqual(public_detail.status_code, 404)

            # Authenticated caller sees drafts
            admin_list = client.get("/api/posts?status=draft", headers=headers)
            self.assertEqual(admin_list.status_code, 200)
            self.assertEqual([p["slug"] for p in admin_list.json()], ["secret-draft"])

            admin_detail = client.get("/api/posts/secret-draft", headers=headers)
            self.assertEqual(admin_detail.status_code, 200)

            # Markdown preview endpoint
            preview = client.post(
                "/api/posts/preview",
                headers=headers,
                json={"content_md": "# Heading\n\n**bold**"},
            )
            self.assertEqual(preview.status_code, 200)
            self.assertIn("<h1>Heading</h1>", preview.json()["content_html"])
            self.assertIn("<strong>bold</strong>", preview.json()["content_html"])

    def test_validation_rejects_bad_post_project_and_tag_inputs(self):
        with TestClient(main_module.app) as client:
            headers = self._auth_headers(client)

            bad_status = client.post(
                "/api/posts",
                headers=headers,
                json={"title": "Bad", "status": "archived"},
            )
            self.assertEqual(bad_status.status_code, 422)

            empty_slug = client.post(
                "/api/posts",
                headers=headers,
                json={"title": "!!!"},
            )
            self.assertEqual(empty_slug.status_code, 422)

            bad_url = client.post(
                "/api/projects",
                headers=headers,
                json={"title": "XSS", "github_url": "javascript:alert(1)"},
            )
            self.assertEqual(bad_url.status_code, 422)

            bad_color = client.post(
                "/api/tags",
                headers=headers,
                json={"name": "BadColor", "color": "red; background:url(x)"},
            )
            self.assertEqual(bad_color.status_code, 422)

    def test_image_upload_verify_exif_strip_thumbnail_tag_and_delete(self):
        with TestClient(main_module.app) as client:
            headers = self._auth_headers(client)

            # Spoofed image payload must fail with 400
            spoofed = client.post(
                "/api/images",
                headers=headers,
                files={"file": ("fake.png", b"not actually a png", "image/png")},
            )
            self.assertEqual(spoofed.status_code, 400)

            # Oversized upload must fail with 413
            with patch.object(settings, "MAX_UPLOAD_SIZE_MB", 0):
                too_big = client.post(
                    "/api/images",
                    headers=headers,
                    files={"file": ("small.jpg", _make_jpeg_bytes(), "image/jpeg")},
                )
                self.assertEqual(too_big.status_code, 413)

            # Valid JPEG with EXIF -> strips EXIF & creates WebP thumbnail
            up = client.post(
                "/api/images",
                headers=headers,
                files={"file": ("photo.jpg", _make_jpeg_bytes(with_exif=True), "image/jpeg")},
                data={"alt_text": "Blue sky", "caption": "Test caption"},
            )
            self.assertEqual(up.status_code, 200, up.text)
            img_data = up.json()
            self.assertEqual(img_data["width"], 800)
            self.assertEqual(img_data["height"], 600)
            self.assertIn("/thumbs/", img_data["thumb_url"])
            self.assertTrue(img_data["thumb_url"].endswith(".webp"))

            orig_path = Path(_TEST_UPLOAD_DIR) / img_data["filename"]
            thumb_rel = img_data["thumb_url"].removeprefix("/uploads/")
            thumb_path = Path(_TEST_UPLOAD_DIR) / thumb_rel
            self.assertTrue(orig_path.is_file())
            self.assertTrue(thumb_path.is_file())

            with PILImage.open(orig_path) as saved:
                self.assertEqual(len(saved.getexif()), 0)
            with PILImage.open(thumb_path) as thumb:
                self.assertLessEqual(max(thumb.size), 640)

            # Create tag, attach to image, filter gallery by tag
            tag_resp = client.post(
                "/api/tags",
                headers=headers,
                json={"name": "Nature", "color": "#10b981"},
            )
            self.assertEqual(tag_resp.status_code, 200)
            tag_id = tag_resp.json()["id"]

            upd = client.put(
                f"/api/images/{img_data['id']}",
                headers=headers,
                json={"tag_ids": [tag_id], "caption": "Updated caption"},
            )
            self.assertEqual(upd.status_code, 200)
            self.assertEqual(len(upd.json()["tags"]), 1)

            gal = client.get("/gallery?tag=nature")
            self.assertEqual(gal.status_code, 200)
            self.assertIn("Updated caption", gal.text)
            self.assertIn(img_data["thumb_url"], gal.text)

            # Delete image -> removes both original and thumbnail
            deleted = client.delete(f"/api/images/{img_data['id']}", headers=headers)
            self.assertEqual(deleted.status_code, 200)
            self.assertFalse(orig_path.exists())
            self.assertFalse(thumb_path.exists())

    def test_dashboard_date_window_and_admin_pages(self):
        with TestClient(main_module.app) as client:
            headers = self._auth_headers(client)
            today = date.today()
            yesterday = today - timedelta(days=1)

            r1 = client.post(
                "/api/dashboard/study",
                headers=headers,
                json={"log_date": today.isoformat(), "subject": "FastAPI", "duration_minutes": 60},
            )
            r2 = client.post(
                "/api/dashboard/study",
                headers=headers,
                json={"log_date": yesterday.isoformat(), "subject": "SQL", "duration_minutes": 30},
            )
            r3 = client.post(
                "/api/dashboard/fitness",
                headers=headers,
                json={"log_date": today.isoformat(), "activity": "run", "duration_minutes": 45, "distance_km": 6.5},
            )
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(r3.status_code, 200)

            # days=1 should include only today (inclusive), not yesterday
            stats_1d = client.get("/api/dashboard/stats?days=1", headers=headers)
            self.assertEqual(stats_1d.status_code, 200)
            self.assertEqual(stats_1d.json()["study_total_minutes"], 60)
            self.assertEqual(stats_1d.json()["fitness_total_minutes"], 45)

            stats_7d = client.get("/api/dashboard/stats?days=7", headers=headers)
            self.assertEqual(stats_7d.status_code, 200)
            self.assertEqual(stats_7d.json()["study_total_minutes"], 90)
            self.assertEqual(stats_7d.json()["study_by_subject"], {"FastAPI": 60, "SQL": 30})

            # Admin pages render cleanly with fitness breakdown and tag management
            for path in ("/admin", "/admin/posts", "/admin/posts/new", "/admin/images", "/admin/projects", "/admin/tags", "/admin/logs"):
                res = client.get(path, headers=headers)
                self.assertEqual(res.status_code, 200, f"Failed on {path}: {res.text}")
            dash = client.get("/admin", headers=headers)
            self.assertIn("Fitness (7d)", dash.text)
            self.assertIn("0.8h", dash.text)


if __name__ == "__main__":
    unittest.main()
