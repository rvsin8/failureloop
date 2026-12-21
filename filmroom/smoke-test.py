"""Build disposable fixture views; check navigation and refusal behavior."""

from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.links = []
        self.images = []
        self.overlays = 0
        self.current = []
        self.ids = set()
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and "href" in a:
            self.links.append(a["href"])
            if a.get("aria-current") == "page":
                self.current.append(a["href"])
        if tag == "image":
            self.images.append(a["href"])
        if tag == "rect":
            self.overlays += 1
        if "id" in a:
            self.ids.add(a["id"])


def exercise():
    with tempfile.TemporaryDirectory(prefix="filmroom-check-") as d:
        work = Path(d)
        out = work / "output"
        script = ["perl", str(HERE / "build.pl")]
        subprocess.run([*script, str(out)], check=True, capture_output=True)
        files = sorted(out.glob("*.html"))
        assert len(files) == 15
        assert len(list((out / "images").glob("*.png"))) == 7
        for path in files:
            page = Page(path)
            assert len(page.current) == 1
            assert len(page.images) == 2 and len(set(page.images)) == 1
            assert page.overlays == (0 if "clean" in path.name else 6)
            for image in page.images:
                assert (out / image).is_file()
            for link in page.links:
                if link.startswith("https:"):
                    continue
                target, _, fragment = link.partition("#")
                if target:
                    assert (out / target).is_file()
                if fragment:
                    assert fragment in Page(out / target if target else path).ids
            source = path.read_text(encoding="utf-8")
            assert re.findall(r"<dd>([0-9]+)</dd>", source) == list("121200")
        refusal = subprocess.run([*script, str(out)], capture_output=True, text=True)
        assert refusal.returncode != 0 and "Usage:" in refusal.stderr
        staged = work / "filmroom"
        staged.mkdir()
        for name in ("build.pl", "court.css"):
            shutil.copy2(HERE / name, staged / name)
        fixture = work / "examples" / "fixture-evidence"
        shutil.copytree(HERE.parent / "examples" / "fixture-evidence", fixture)
        with (fixture / "predictions_a.json").open("ab") as file:
            file.write(b" ")
        bad_out = work / "tampered-output"
        tamper = subprocess.run(["perl", str(staged / "build.pl"), str(bad_out)], capture_output=True, text=True)
        assert tamper.returncode != 0 and "Fixture digest mismatch" in tamper.stderr
        assert not bad_out.exists()
        print("PASS: all 15 views, linked files/anchors, recorded counts, image links, overlays, no-overwrite and tamper refusal")


if __name__ == "__main__":
    exercise()
