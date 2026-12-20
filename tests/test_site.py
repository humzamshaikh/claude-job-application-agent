"""Keep the guide site's profile picker in sync with the Python presets."""

from __future__ import annotations

import re
from pathlib import Path

from jobagent.config import WORK_AUTHORIZATION
from jobagent.presets import CANDIDATE_PRESETS, ROLE_FAMILIES

SITE = Path(__file__).parent.parent / "site"


def _values(js: str, name: str) -> list[str]:
    block = re.search(rf"var {name} = \[(.*?)\];", js, re.S)
    assert block, name
    return re.findall(r'value: "([^"]+)"', block.group(1))


def test_picker_matches_presets():
    js = (SITE / "assets" / "picker.js").read_text()
    assert _values(js, "TYPES") == list(CANDIDATE_PRESETS)
    assert _values(js, "FAMILIES") == list(ROLE_FAMILIES)
    assert _values(js, "AUTH") == list(WORK_AUTHORIZATION)
    for name, preset in CANDIDATE_PRESETS.items():
        assert f'"{name}": {preset.max_years_experience}' in js  # EXPERIENCE table


def test_picker_output_is_a_valid_config():
    """The block the picker produces (same shape as render_candidate_block) loads cleanly."""
    from jobagent.config import config_from_dict
    from jobagent.profile import render_candidate_block

    block = render_candidate_block({
        "type": "internship", "role_families": ["data", "ux"], "degree": "Bachelor's",
        "graduation": "2028-05", "terms": ["Summer 2027"], "needs_sponsorship": True,
        "work_authorization": "f1-cpt",
    })  # fmt: skip
    import tomllib

    config_from_dict(tomllib.loads(block))


def test_site_links_and_assets():
    html = (SITE / "index.html").read_text()
    for asset in re.findall(r'(?:href|src)="(assets/[^"]+)"', html):
        if asset != "assets/demo.gif":  # added after the demo is recorded
            assert (SITE / asset).exists(), asset
    assert "innerHTML" not in (SITE / "assets" / "picker.js").read_text()
