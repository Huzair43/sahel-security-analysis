import json
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest


class Scripts(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.scripts = []
        self.current = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.current = {"attrs": dict(attrs), "source": ""}

    def handle_data(self, data):
        if self.current is not None:
            self.current["source"] += data

    def handle_endtag(self, tag):
        if tag == "script" and self.current is not None:
            self.scripts.append(self.current)
            self.current = None


def test_rendered_javascript_and_interactions(client):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is needed for frontend regression checks.")
    scripts = []
    for url in ["/", "/map", "/trends", "/hotspots", "/bayesian", "/about"]:
        scripts.extend(Scripts(client.get(url).text).scripts)
    executable = [script["source"] for script in scripts if not script["attrs"].get("src") and script["attrs"].get("type") != "application/json"]
    base = (Path(__file__).resolve().parents[1] / "flask_app" / "static" / "js" / "app.js").read_text()
    executable.append(base)
    map_script = next(source for source in executable if "function renderScatter" in source)
    map_config = next(json.loads(script["source"]) for script in scripts if script["attrs"].get("id") == "map-config")
    result = subprocess.run(
        [node, str(Path(__file__).with_name("frontend_checks.cjs"))],
        input=json.dumps({"scripts": executable, "base": base, "map": map_script, "mapConfig": map_config}),
        text=True, capture_output=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
