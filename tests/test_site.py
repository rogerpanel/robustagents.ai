"""The public site: built from the registry, current, and free of what must stay private."""
import importlib.util
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("site_build", ROOT / "site" / "build.py")
site_build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site_build)

sys.path.insert(0, str(ROOT / "site"))
m8, m10 = site_build.m8, site_build.m10

# Venues and review status do not belong on the site or in the package.
PRIVATE = re.compile(r"usenix|sec\W?'?27|ndss|oakland|ieee s&p|ccs 20|"
                     r"4open|anonymous\.|under review|double.blind|submitted to|accepted at|manuscript", re.I)
SECRETS = re.compile(r"@gmail|sk-(or|ant|proj)-[a-z0-9-]{12,}", re.I)
# Names that must not appear are not listed here, because this file is public. A maintainer keeps them, one
# pattern a line, in the ignored internal/ folder, and the check below picks them up.
_names = ROOT / "internal" / "private-names.txt"
NAMES = [re.compile(x) if x.startswith("\\b") else re.compile(x, re.I)
         for x in (_names.read_text(encoding="utf-8").split("\n") if _names.exists() else []) if x]
PERCENT = re.compile(r"\d+(\.\d+)?\s?%")


def visible(text):
    return re.sub(r"<[^>]+>", " ", re.sub(r"<head>.*?</head>", " ", text, flags=re.S))


def test_committed_pages_match_a_fresh_build():
    for name, text in site_build.build().items():
        assert (ROOT / "site" / name).read_text(encoding="utf-8") == text, f"{name} is stale: run site/build.py"


def test_the_downloads_hold_the_current_packages():
    for m in (m8, m10):
        with zipfile.ZipFile(ROOT / "site" / m.ZIP) as z:
            assert {n: z.read(n) for n in z.namelist()} == m.package_files(), f"{m.ZIP} is stale: run site/build.py"


def test_every_registered_module_has_a_page_with_its_registry_status():
    pages = site_build.build()
    for m in site_build.registry():
        text = pages[f"modules/{m['id'].lower()}.html"]
        assert f"badge-{m['status']}" in text and m["name"] in text.replace("&amp;", "&")


def test_no_venues_or_private_names_on_the_site_or_in_the_package():
    texts = dict(site_build.build())
    texts.update({n: d.decode("utf-8") for n, d in {**m8.package_files(), **m10.package_files()}.items()
                  if not n.endswith("/LICENSE")})        # the Apache text itself says "submitted to"
    texts.update({p.name: p.read_text(encoding="utf-8") for p in (ROOT / "site").glob("*.py")})
    for name, text in texts.items():
        for rule in (PRIVATE, SECRETS, *NAMES):
            assert not rule.search(text), f"{name}: {rule.search(text).group(0)!r}"


def test_only_evaluated_modules_show_rates():
    """A percentage may appear only where the build computed it from recorded results."""
    pages = site_build.build()
    for name, text in pages.items():
        if name.startswith("modules/") or name in ("progress.html", "audiences.html"):
            assert not PERCENT.search(visible(text)), name


def test_pages_with_results_are_kept_out_of_search_engines():
    for name, text in site_build.build().items():
        if name.endswith(".html"):
            assert ("noindex" in text) == name.startswith(("results", "demo", "code", "audiences")), name


def test_every_tested_module_has_a_demo_and_results():
    tested = {m["id"] for m in site_build.registry() if m["status"] == "tested"}
    assert tested == set(site_build.EVIDENCE)


def test_every_internal_link_and_anchor_exists():
    pages = {n: t for n, t in site_build.build().items() if n.endswith(".html")}
    for name, text in pages.items():
        for link in re.findall(r'(?:href|src)="([^"]+)"', text):
            if re.match(r"https?:|mailto:|data:", link):
                continue
            path, _, anchor = link.partition("#")
            path = path.partition("?")[0]
            target = ((ROOT / "site" / name).parent / path).resolve() if path else (ROOT / "site" / name)
            assert target.exists(), f"{name} -> {link}"
            if anchor:
                assert f'id="{anchor}"' in pages[target.relative_to(ROOT / "site").as_posix()], f"{name} -> {link}"


def test_the_pages_run_no_inline_script():
    """The server's content policy allows scripts from files only."""
    for name, text in site_build.build().items():
        if name.endswith(".html"):
            assert not re.search(r"<script(?![^>]*\bsrc=)|\son[a-z]+=\"", text), name


def test_the_practitioner_example_prints_what_the_page_says():
    done = subprocess.run([sys.executable, "-c", site_build.text.SNIPPET], capture_output=True, text=True,
                          cwd=ROOT / "research" / "soc-response", env={"PYTHONPATH": f".{os.pathsep}{ROOT}"})
    assert done.stdout.strip() == site_build.text.SNIPPET_OUT, done.stderr


def test_every_asset_link_carries_the_hash_of_the_file_it_loads():
    """Without this a returning visitor can see a new page with an old stylesheet."""
    for name, text in site_build.build().items():
        if name.endswith(".html"):
            links = re.findall(r'(?:href|src)="(?:\.\./)*assets/([^"]+)"', text)
            assert links, name
            for link in links:
                file, _, version = link.partition("?v=")
                assert version == m8.sha256((ROOT / "site" / "assets" / file).read_bytes())[:10], f"{name}: {link}"
