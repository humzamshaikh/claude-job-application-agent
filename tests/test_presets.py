from __future__ import annotations

import pytest

from jobagent.config import config_from_dict
from jobagent.filters import matches_role
from jobagent.models import Job
from jobagent.presets import CANDIDATE_PRESETS, ROLE_FAMILIES, SIMPLIFY_INTERNSHIPS, expand


def job(title: str, **kw) -> Job:
    return Job(source="t", company="Acme", title=title, url="u", **kw)


def test_every_preset_and_family_expands():
    for name in CANDIDATE_PRESETS:
        expanded = expand(name, list(ROLE_FAMILIES))
        assert expanded.simplify_urls
        assert expanded.values["title_keywords"]


def test_unknown_names_are_rejected():
    with pytest.raises(ValueError, match="candidate type"):
        expand("astronaut", ["software"])
    with pytest.raises(ValueError, match="role families"):
        expand("new-grad", ["basket weaving"])


def test_internship_preset_requires_intern_titles():
    cfg = config_from_dict({"candidate": {"type": "internship", "role_families": ["software"]}})
    assert cfg.sources.simplify_urls == [SIMPLIFY_INTERNSHIPS]
    assert matches_role(job("Software Engineer Intern"), cfg.search)
    assert matches_role(job("Software Engineering Internship, Summer 2027"), cfg.search)
    assert not matches_role(job("Software Engineer"), cfg.search)
    # whole words: "internal tools" is not an internship
    assert not matches_role(job("Software Engineer, Internal Tools"), cfg.search)


def test_new_grad_preset_excludes_interns_and_senior():
    cfg = config_from_dict({"candidate": {"type": "new-grad"}})
    assert matches_role(job("Software Engineer, New Grad"), cfg.search)
    assert not matches_role(job("Software Engineer Intern"), cfg.search)
    assert not matches_role(job("Senior Software Engineer"), cfg.search)


def test_families_match_their_titles_only():
    cfg = config_from_dict({"candidate": {"type": "new-grad", "role_families": ["data", "ux"]}})
    assert matches_role(job("Data Scientist I"), cfg.search)
    assert matches_role(job("UX Designer, Early Career"), cfg.search)
    assert not matches_role(job("Software Engineer"), cfg.search)
    # short keywords are whole words: "ux" shouldn't match "luxury"
    assert not matches_role(job("Luxury Retail Associate"), cfg.search)
    # ux has no SimplifyJobs category, so category filtering is turned off
    assert cfg.search.simplify_categories == []


def test_ml_family_short_keywords():
    cfg = config_from_dict({"candidate": {"type": "masters", "role_families": ["ml_ai"]}})
    assert matches_role(job("ML Engineer, New Grad"), cfg.search)
    assert matches_role(job("AI Research Engineer"), cfg.search)
    assert not matches_role(job("Email Marketing Specialist"), cfg.search)  # "ai" inside "email"
    assert cfg.candidate.degree == "Master's"
    assert cfg.search.max_years_experience == 2


def test_explicit_search_keys_override_preset():
    cfg = config_from_dict(
        {"candidate": {"type": "new-grad"}, "search": {"max_years_experience": 3}}
    )
    assert cfg.search.max_years_experience == 3
    assert "intern" in cfg.search.exclude_title_keywords  # rest of the preset still applies


def test_recent_grad_counts_past_graduation_years():
    cfg = config_from_dict({"candidate": {"type": "recent-grad", "graduation": "2025-05"}})
    assert cfg.profile.graduation_years == [2023, 2024, 2025]


def test_bad_work_authorization():
    with pytest.raises(ValueError, match="work_authorization"):
        config_from_dict({"candidate": {"work_authorization": "tourist"}})


def test_example_configs_load():
    from pathlib import Path

    from jobagent.config import load_config

    root = Path(__file__).parent.parent
    files = sorted((root / "examples" / "configs").glob("*.toml"))
    assert len(files) >= 5
    for f in [*files, root / "config" / "jobagent.example.toml"]:
        load_config(f)  # raises on any unknown key or bad value
