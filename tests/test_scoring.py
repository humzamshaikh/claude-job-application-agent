from __future__ import annotations

from jobagent.config import ProfileConfig
from jobagent.models import Job
from jobagent.scoring import score_job

PROFILE = ProfileConfig(graduation_years=[2027], skills=["python", "react", "aws"])


def job(**kw) -> Job:
    base = {"source": "t", "company": "Acme", "title": "Software Engineer", "url": "u"}
    base.update(kw)
    return Job(**base)


def test_reasons_explain_every_point():
    j = job(location_tier=1, description="Python, React and Go. Open to 2027 graduates.")
    score = score_job(j, PROFILE)
    assert score == 50 + 20 + 6 - 2 + 10
    text = " | ".join(j.reasons)
    assert "first-choice location" in text
    assert "skills match: python, react" in text
    assert "don't list: go" in text
    assert "graduation window includes [2027]" in text


def test_wrong_graduation_year_and_clearance_penalized():
    j = job(location_tier=3, description="Class of 2025 only. Active TS/SCI clearance required.")
    assert score_job(j, PROFILE) == 50 - 25 - 20
    assert any("clearance" in r for r in j.reasons)


def test_outside_country_and_repost():
    j = job(location_tier=4, already_applied=True)
    assert score_job(j, PROFILE) == 0  # clamped
    assert any("repost" in r for r in j.reasons)


def test_short_skill_names_match_whole_words():
    j = job(description="Experience with Django and golang")
    score_job(j, ProfileConfig(skills=["go"]))
    assert not any("skills match" in r for r in j.reasons)  # "go" inside "django" doesn't count
    j2 = job(description="We write Go services")
    score_job(j2, ProfileConfig(skills=["go"]))
    assert any("skills match: go" in r for r in j2.reasons)


def test_new_grad_year_in_title():
    j = job(title="Software Engineer, New Grad 2027")
    score_job(j, PROFILE)
    assert any("graduation window includes [2027]" in r for r in j.reasons)
