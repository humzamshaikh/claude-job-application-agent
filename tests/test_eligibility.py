from __future__ import annotations

from datetime import date

import pytest

from jobagent import eligibility as el
from jobagent.config import CandidateConfig, ProfileConfig
from jobagent.models import Job
from jobagent.scoring import score_job

TODAY = date(2026, 12, 20)


def job(**kw) -> Job:
    base = {"source": "t", "company": "Acme", "title": "Software Engineer Intern", "url": "u"}
    base.update(kw)
    return Job(**base)


@pytest.mark.parametrize(
    ("text", "flag"),
    [
        ("We are unable to sponsor visas for this role.", "no sponsorship"),
        ("This company does not offer visa sponsorship.", "no sponsorship"),
        ("Candidates must be authorized to work without sponsorship.", "no sponsorship"),
        ("Must be a U.S. citizen.", "US citizenship required"),
        ("This role is subject to ITAR.", "US citizenship required"),
        ("Active TS/SCI clearance.", "security clearance"),
        ("We will sponsor H-1B visas for strong candidates.", "offers sponsorship"),
        ("Open to students on OPT or STEM OPT.", "mentions OPT/CPT"),
    ],
)
def test_visa_flags(text, flag):
    assert flag in el.visa_flags(job(description=text))


def test_visa_flags_from_simplify_field_and_no_false_positive():
    assert el.visa_flags(job(sponsorship="Does Not Offer Sponsorship")) == ["no sponsorship"]
    assert el.visa_flags(job(description="We value optimism and options.")) == []


def test_visa_blockers_depend_on_candidate():
    intl = CandidateConfig(needs_sponsorship=True, work_authorization="f1-opt")
    citizen = CandidateConfig()
    resident = CandidateConfig(work_authorization="permanent-resident")
    assert el.visa_blocker(["no sponsorship"], intl) == "visa: no sponsorship"
    assert el.visa_blocker(["no sponsorship"], citizen) == ""
    assert el.visa_blocker(["US citizenship required"], resident).startswith("visa")
    assert el.visa_blocker(["US citizenship required"], citizen) == ""


def test_terms_and_graduation():
    summer27 = job(terms=["Summer 2027"])
    assert el.term_matches(summer27, ["Summer 2027"])
    assert not el.term_matches(summer27, ["Fall 2026"])
    assert el.term_matches(job(), ["Summer 2027"])  # no terms listed: no constraint
    assert el.starts_after_graduation(job(terms=["Fall 2027"]), date(2027, 6, 1))
    assert not el.starts_after_graduation(summer27, date(2027, 12, 1))


def test_return_to_school_conflict_like_a_june_grad():
    candidate = CandidateConfig(type="internship", graduation="2027-06")
    j = job(
        terms=["Summer 2027"],
        description="Applicants must be returning to school after the internship.",
    )
    assert el.check(j, candidate, TODAY) == ""
    assert "requires returning to school, but you graduate by then" in j.flags
    score_job(j, ProfileConfig(), candidate, TODAY)
    assert any(r.startswith("-30 requires returning to school") for r in j.reasons)

    later = CandidateConfig(type="internship", graduation="2028-06")
    j2 = job(terms=["Summer 2027"], description="Must be returning to school in the fall.")
    el.check(j2, later, TODAY)
    assert "requires returning to school (check your dates)" in j2.flags


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Application deadline: January 15, 2027.", date(2027, 1, 15)),
        ("Apply by Jan 5", date(2027, 1, 5)),  # December today -> next January
        ("Applications close 02/01/2027", date(2027, 2, 1)),
        ("No deadline mentioned", None),
    ],
)
def test_find_deadline(text, expected):
    assert el.find_deadline(text, TODAY) == expected


def test_passed_deadline_blocks():
    j = job(description="Applications close 12/01/2026")
    assert el.check(j, CandidateConfig(), TODAY) == "deadline passed"


def test_degree_mismatch_and_bonus():
    ms = CandidateConfig(type="masters", degree="Master's")
    phd_only = job(degrees=["PhD"])
    el.check(phd_only, ms, TODAY)
    assert phd_only.flags == ["lists degrees: PhD"]
    score_job(phd_only, ProfileConfig(), ms, TODAY)
    assert any(r.startswith("-25 lists degrees: PhD") for r in phd_only.reasons)

    open_to_ms = job(degrees=["Bachelor's", "Master's"])
    el.check(open_to_ms, ms, TODAY)
    score_job(open_to_ms, ProfileConfig(), ms, TODAY)
    assert "+5 open to Master's grads" in open_to_ms.reasons


def test_sponsorship_bonus_for_international_candidate():
    intl = CandidateConfig(needs_sponsorship=True, work_authorization="f1-stem-opt")
    j = job(description="We sponsor H-1B visas. STEM OPT welcome.")
    el.check(j, intl, TODAY)
    score_job(j, ProfileConfig(), intl, TODAY)
    assert "+10 offers visa sponsorship" in j.reasons and "+5 mentions OPT/CPT" in j.reasons
