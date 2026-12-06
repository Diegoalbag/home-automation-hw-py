"""The pages work with no internet: vendored libraries, local references only, Spanish text (QUAL-01, QUAL-02).

`test_parallel_asset_requests` runs a real uvicorn server (`backend_server`), so it comes last.
"""
import hashlib
import http.client
import re
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "backend" / "app"
STATIC = APP / "static"
VENDOR = STATIC / "vendor"
TEMPLATES = APP / "templates"

EXPECTED = {
    "htmx.min.js": "htmx.org@2.0.11",
    "pico.min.css": "@picocss/pico@2.1.1",
    "chart.umd.min.js": "chart.js@4.6.1",
}
PICO, HTMX, CHART = ("/static/vendor/" + n for n in ("pico.min.css", "htmx.min.js", "chart.umd.min.js"))
ENGLISH = re.compile(r"\b(login|logout|password|submit|sign)\b", re.IGNORECASE)


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lang = None
        self.refs = []
        self.text = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        for key in ("href", "src"):
            if key in a:
                self.refs.append(a[key])
        if tag in ("script", "style"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.text.append(data.strip())


def parse(html):
    p = Page()
    p.feed(html)
    return p


def manifest():
    entries = {}
    for line in (VENDOR / "MANIFEST.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        name, package, digest = line.split()
        assert digest.startswith("sha256=")
        entries[name] = (package, digest[len("sha256="):])
    return entries


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rendered_pages(client):
    """login and register anonymously, then every logged-in page (house, alerts, sensors, settings, history, charts, report)."""
    pages = {"/login": client.get("/login").text, "/register": client.get("/register").text}
    r = client.post("/register", data={"username": "ana", "password": "contraseña-larga", "password2": "contraseña-larga"})
    assert r.status_code == 303
    pages["/"] = client.get("/").text
    pages["/alertas"] = client.get("/alertas").text
    pages["/sensores"] = client.get("/sensores").text
    pages["/ajustes"] = client.get("/ajustes").text
    pages["/historial"] = client.get("/historial").text
    pages["/graficas"] = client.get("/graficas").text
    pages["/reporte"] = client.get("/reporte").text
    return pages


def test_every_reference_is_local_and_answers_200(client):
    pages = rendered_pages(client)
    seen = set()
    for name, html in pages.items():
        refs = parse(html).refs
        assert refs, name
        for ref in refs:
            assert ref.startswith("/") and not ref.startswith("//"), (name, ref)
            assert not re.match(r"^[a-z][a-z0-9+.-]*:", ref), (name, ref)
            seen.add(ref)
    assert PICO in seen and HTMX in seen and "/static/app.css" in seen
    dash = parse(pages["/"]).refs
    assert "/static/dashboard.js" in dash
    for ref in sorted(seen):
        r = client.get(ref)
        assert r.status_code == 200 and len(r.content) > 0, ref


def test_authored_files_hold_no_external_url():
    files = sorted(TEMPLATES.glob("*.html")) + [STATIC / "app.css", STATIC / "dashboard.js", STATIC / "charts.js"]
    assert len(files) >= 7
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert not re.search(r"https?://", text), f.name
        assert "@import" not in text, f.name
        assert not re.search(r"(href|src|action)\s*=\s*[\"']//", text), f.name
        assert not re.search(r"url\(\s*[\"']?//", text), f.name


def test_vendored_files_match_the_manifest():
    entries = manifest()
    assert {name: pkg for name, (pkg, _) in entries.items()} == EXPECTED
    for name, (_, digest) in entries.items():
        path = VENDOR / name
        assert path.stat().st_size > 0, name
        assert sha256(path) == digest, name
    assert sorted(p.name for p in VENDOR.iterdir()) == sorted(list(EXPECTED) + ["MANIFEST.txt"])


def test_pico_has_only_data_uris_in_url():
    css = (VENDOR / "pico.min.css").read_text(encoding="utf-8")
    targets = [m.group(2) for m in re.finditer(r"url\(\s*([\"']?)(.*?)\1\s*\)", css)]
    assert targets
    assert all(t.startswith("data:") for t in targets), [t for t in targets if not t.startswith("data:")]
    assert "@import" not in css


def test_load_order_pico_before_app_css_and_htmx_before_dashboard_js(client):
    html = rendered_pages(client)["/"]
    assert html.index(PICO) < html.index("/static/app.css")
    assert html.index(HTMX) < html.index("/static/dashboard.js")
    login = parse(client.get("/login").text).refs
    assert login.index(PICO) < login.index("/static/app.css")


def test_each_library_is_referenced_once_across_all_templates():
    refs = []
    for f in sorted(TEMPLATES.glob("*.html")):
        refs += re.findall(r"""(?:href|src)\s*=\s*["'](/static/[^"']+)["']""", f.read_text(encoding="utf-8"))
    vendor_refs = [r for r in refs if r.startswith("/static/vendor/")]
    assert sorted(vendor_refs) == sorted([PICO, HTMX, CHART])  # exactly once each
    charts_users = [f.name for f in sorted(TEMPLATES.glob("*.html")) if CHART in f.read_text(encoding="utf-8")]
    assert charts_users == ["charts.html"]  # Chart.js is loaded by the charts page only
    assert sorted(set(refs) - set(vendor_refs)) == ["/static/app.css", "/static/charts.js", "/static/dashboard.js"]


def test_pages_are_spanish(client):
    for name, html in rendered_pages(client).items():
        p = parse(html)
        assert p.lang == "es", name
        visible = " ".join(p.text)
        assert not ENGLISH.search(visible), (name, ENGLISH.search(visible).group(0))


def test_layout_has_projector_and_phone_rules():
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    assert re.search(r"@media\s*\(min-width:\s*1200px\)", css)
    assert re.search(r"@media\s*\(max-width:\s*600px\)", css)
    projector = css[css.index("min-width: 1200px"):css.index("max-width: 600px")]
    assert re.search(r"font-size:\s*125%", projector)  # 20 px base on the projector


# ------------------------------------------------------------------ real server

def test_parallel_asset_requests(backend_server):
    host, port = backend_server
    entries = manifest()
    paths = ["/static/vendor/" + n for n in entries] + ["/static/app.css", "/static/dashboard.js", "/static/charts.js"]
    jobs = paths * 4  # 24 requests, 10 at a time

    def fetch(path):
        conn = http.client.HTTPConnection(host, port, timeout=10)
        try:
            conn.request("GET", path)
            resp = conn.getresponse()
            return path, resp.status, resp.read()
        finally:
            conn.close()

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(fetch, jobs))
    assert len(results) == 24
    for path, status, body in results:
        assert status == 200 and body, path
        name = path.rsplit("/", 1)[1]
        if name in entries:
            assert hashlib.sha256(body).hexdigest() == entries[name][1], path
        else:
            assert body == (STATIC / name).read_bytes(), path
