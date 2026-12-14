"""Tests for production SPA static serving fallback in FastAPI."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import backend.app.main as app_main


class SpaServingTests(unittest.TestCase):
    def test_serves_built_spa_and_preserves_api_404(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dist_dir = Path(tmp) / "dist"
            assets_dir = dist_dir / "assets"
            images_dir = dist_dir / "images"
            assets_dir.mkdir(parents=True)
            images_dir.mkdir(parents=True)
            (dist_dir / "index.html").write_text("<html><body>FasalMitra SPA</body></html>", encoding="utf-8")
            (assets_dir / "app.js").write_text("console.log('ok');", encoding="utf-8")

            with patch.object(app_main, "FRONTEND_DIST_DIR", dist_dir):
                client = TestClient(app_main.create_app())

                root_resp = client.get("/")
                self.assertEqual(root_resp.status_code, 200)
                self.assertIn("FasalMitra SPA", root_resp.text)

                asset_resp = client.get("/assets/app.js")
                self.assertEqual(asset_resp.status_code, 200)
                self.assertIn("console.log", asset_resp.text)

                api_404 = client.get("/api/v1/does-not-exist")
                self.assertEqual(api_404.status_code, 404)


if __name__ == "__main__":
    unittest.main()
