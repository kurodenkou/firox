#!/usr/bin/python3
"""Check tracked scripts, packaged launchers and local documentation links."""
import ast
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import sys
from urllib.parse import unquote, urlsplit


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.ids.add(attrs.get("id"))
        for key in ("href", "src", "poster"):
            if attrs.get(key):
                self.links.append(attrs[key])


def main():
    files = subprocess.check_output(["git", "ls-files", "-z"]).decode().rstrip("\0").split("\0")
    pages = {}
    errors = []
    for name in files:
        path = Path(name)
        if path.is_symlink():
            continue
        with path.open("rb") as fh:
            head = fh.readline(200)
        try:
            if path.suffix == ".py" or head.startswith(b"#!") and b"python" in head:
                ast.parse(path.read_bytes(), name)
            elif head.startswith(b"#!") and b"sh" in head:
                subprocess.run(["bash", "-n", name], check=True)
            elif path.suffix == ".js":
                subprocess.run(["node", "--check", name], check=True)
            elif path.suffix == ".desktop" and path.parent.name == "applications":
                subprocess.run(["desktop-file-validate", name], check=True)
            elif path.suffix == ".html" and path.parts[0] == "docs":
                page = Page()
                page.feed(path.read_text())
                pages[path.resolve()] = page
        except (SyntaxError, subprocess.CalledProcessError) as error:
            errors.append(f"{path}: {error}")
    for path, page in pages.items():
        for link in page.links:
            url = urlsplit(link)
            if url.scheme or url.netloc:
                continue
            name = unquote(url.path)
            base = Path("docs") if name.startswith("/") else path.parent
            target = (base / name.lstrip("/")).resolve() if name else path
            if target.is_dir():
                target /= "index.html"
            if not target.exists() or (target in pages and url.fragment
                                       and unquote(url.fragment) not in pages[target].ids):
                errors.append(f"{path}: broken link {link}")
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
