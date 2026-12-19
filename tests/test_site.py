"""The public site: built from the registry, current, and free of what must stay private."""
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("site_build", ROOT / "site" / "build.py")
site_build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site_build)

# Venues, datasets, method names and results of unpublished work do not belong on the site.
PRIVATE = re.compile(r"usenix|ndss|oakland|ieee s&p|ccs 20|socgraph|blast radius|mimicry|self-denial|"
                     r"4open|anonymous\.|under review|submitted to|accepted at|\d+(\.\d+)?\s?%", re.I)


def test_committed_pages_match_a_fresh_build():
    for name, text in site_build.build().items():
        assert (ROOT / "site" / name).read_text(encoding="utf-8") == text, f"{name} is stale: run site/build.py"


def test_every_registered_module_has_a_page_with_its_registry_status():
    pages = site_build.build()
    for m in site_build.registry():
        text = pages[f"modules/{m['id'].lower()}.html"]
        assert f"badge-{m['status']}" in text and m["name"] in text.replace("&amp;", "&")


def test_no_results_venues_or_private_names_on_the_site():
    for name, text in site_build.build().items():
        visible = re.sub(r"<[^>]+>", " ", text)
        assert not PRIVATE.search(visible), f"{name}: {PRIVATE.search(visible).group(0)!r}"
    assert not PRIVATE.search((ROOT / "site" / "content.py").read_text())
