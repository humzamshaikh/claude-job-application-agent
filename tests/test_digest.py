from __future__ import annotations

import json

from jobagent.cli import main
from jobagent.digest import run_digest, to_markdown

from .conftest import FIXTURES, NOW


def test_end_to_end_digest(cfg, fake_http):
    result = run_digest(cfg, NOW, fetch=fake_http)
    titles = {(j.company, j.title) for j in result.jobs}

    assert ("Old Corp", "Software Engineer I") not in titles  # outside the window
    assert ("Tailspin Labs", "Senior Software Engineer") not in titles  # senior
    assert not any(j.title == "Backend Engineer" for j in result.jobs)  # 5+ years
    assert [j.company for j in result.excluded] == ["Lucky Dice Co"]  # screen
    assert any("Moved Co" in e for e in result.errors)  # bad board reported, run continues

    # Duplicate guard: Contoso is in the tracker, so it's skipped and reported
    assert not any(j.company.startswith("Contoso") for j in result.jobs)
    assert [j.company for j in result.already_applied] == ["Contoso Cloud Inc."]
    assert result.counts["skipped_already_applied"] == 1

    northwind = [j for j in result.jobs if j.company == "Northwind Payments"]
    assert len(northwind) == 1 and northwind[0].also_seen_on == ["greenhouse:northwind"]

    canada = next(j for j in result.jobs if j.company == "Tailspin Labs")
    assert canada.location_tier == 4

    scores = [j.score for j in result.jobs]
    assert scores == sorted(scores, reverse=True)
    assert result.counts["excluded_by_screen"] == 1

    md = to_markdown(result)
    assert "Northwind Payments" in md and "Sources not read" in md
    assert "Already applied (skipped): Contoso Cloud Inc." in md
    json.dumps(result.to_dict())  # serializable


def test_duplicate_guard_can_be_turned_off(cfg, fake_http):
    cfg.search.skip_already_applied = False
    result = run_digest(cfg, NOW, fetch=fake_http)
    contoso = next(j for j in result.jobs if j.company.startswith("Contoso"))
    assert contoso.already_applied and any("repost" in r for r in contoso.reasons)


def test_cli_followups_and_log(tmp_path, capsys):
    config = tmp_path / "jobagent.toml"
    tracker = tmp_path / "apps.csv"
    tracker.write_text((FIXTURES / "applications.csv").read_text())
    config.write_text(f'[tracker]\npath = "{tracker}"\n')

    assert main(["--config", str(config), "followups", "--today", "2026-12-21"]) == 0
    items = json.loads(capsys.readouterr().out)
    assert [i["company"] for i in items] == ["Woodgrove", "Contoso Cloud"]

    assert (
        main(
            [
                "--config",
                str(config),
                "log",
                "--company",
                "Acme",
                "--role",
                "SWE",
                "--date",
                "2026-12-21",
            ]
        )
        == 0
    )
    assert "Acme,SWE" in tracker.read_text()

    assert (
        main(["--config", str(config), "followed-up", "Contoso Cloud", "--today", "2026-12-21"])
        == 0
    )
    assert (
        main(["--config", str(config), "followups", "--today", "2026-12-21", "--format", "md"]) == 0
    )
    assert "Contoso" not in capsys.readouterr().out.split("followed up.")[-1]


def test_international_candidate_excludes_no_sponsorship_roles(cfg):
    from datetime import UTC, datetime

    from jobagent.config import CandidateConfig
    from jobagent.digest import process
    from jobagent.models import Job

    cfg.candidate = CandidateConfig(type="masters", degree="Master's", needs_sponsorship=True,
                                    work_authorization="f1-opt")  # fmt: skip
    posted = datetime(2026, 12, 20, tzinfo=UTC)
    jobs = [
        Job("t", "Acme", "Software Engineer", "u1", ["Remote"], posted, remote=True,
            description="We are unable to sponsor visas."),
        Job("t", "Beta", "Software Engineer", "u2", ["Remote"], posted, remote=True,
            description="H-1B sponsorship available."),
    ]  # fmt: skip
    result = process(jobs, cfg, NOW.replace(day=18), [], today=NOW.date())
    assert [(j.company, j.screen) for j in result.excluded] == [
        ("Acme", "excluded: visa: no sponsorship")
    ]
    assert [j.company for j in result.jobs] == ["Beta"]
    assert "+10 offers visa sponsorship" in result.jobs[0].reasons
