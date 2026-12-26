"""Start Chromium and serve the app from memory. All external requests are blocked."""
import os
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2] / "app"
ORIGIN = "http://127.0.0.1:39100"


def launch(pw):
    return pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)


def load_app(page, *, real=False):
    def respond(route):
        parts = urlparse(route.request.url)
        name = parts.path.lstrip("/")
        if parts.netloc != "127.0.0.1:39100" or "/" in name or not (ROOT / name).is_file():
            route.abort()
        elif name == "lw.js" and not real:
            route.fulfill(path=Path(__file__).with_name("stub_lw.js"), content_type="application/javascript")
        else:
            route.fulfill(path=ROOT / name)
    page.set_default_timeout(10000)
    page.route("**/*", respond)
    page.goto(ORIGIN + "/index.html")
