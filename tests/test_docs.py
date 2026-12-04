"""Docs say what the code does and carry no internal process notes."""

import re

from tests.conftest import ROOT


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_readmes_explain_scaling_by_the_smaller_factor():
    en = read("README.md")
    assert "everything scales to the output size" not in en
    assert "smaller of the two" in en and "vertical" in en
    tr = read("README.tr.md")
    assert "her şey çıktı boyutuna göre ölçeklenir" not in tr
    assert "küçüğü" in tr and "dikey" in tr


def test_turkish_readme_has_no_circumflex_or_long_dashes():
    assert not re.search("[âîûÂÎÛ—–]", read("README.tr.md"))


def test_design_docs_have_no_process_notes():
    for rel in ("docs/PLAN.md", "docs/STATUS.md"):
        text = read(rel).lower()
        for phrase in ("author is already configured", "never change it", "no windows", "rules said",
                       "do not open", "browsers during"):
            assert phrase not in text, (rel, phrase)


def test_status_mentions_tested_host_and_origin_checks():
    s = read("docs/STATUS.md")
    assert "Origin" in s and "Host" in s
