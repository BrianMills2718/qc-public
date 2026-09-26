#!/usr/bin/env python3
"""Verify the provider-free public-demo browser paths in Chromium."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import Page, expect, sync_playwright


def _assert_no_overflow(page: Page) -> None:
    assert not page.evaluate(
        "document.documentElement.scrollWidth > document.documentElement.clientWidth"
    )


def _assert_report_source_links(page: Page, base_url: str) -> None:
    hrefs = list(
        dict.fromkeys(
            page.locator('.report-references a[href^="/public/example/"]').evaluate_all(
                "links => links.map(link => link.getAttribute('href'))"
            )
        )
    )
    assert hrefs
    for href in hrefs:
        resource_path = href.split("#", 1)[0]
        assert page.request.get(f"{base_url}{resource_path}").ok, href
        page.goto(f"{base_url}{href}", wait_until="networkidle")
        fragment = urlsplit(href).fragment
        if fragment:
            assert page.evaluate(
                "target => document.getElementById(target) !== null",
                unquote(fragment),
            ), href
    page.goto(f"{base_url}/public/example/report", wait_until="networkidle")


def _wait_for_live_analysis(
    page: Page,
    status_url: str,
    *,
    attempts: int = 120,
    poll_interval_ms: int = 3_000,
) -> None:
    """Poll the stable JSON boundary without competing with the view's refresh."""
    for _ in range(attempts):
        response = page.context.request.get(status_url)
        if not response.ok:
            raise AssertionError(
                f"Public-demo status read failed with HTTP {response.status}"
            )
        status = response.json()["status"]
        if status == "completed":
            return
        if status == "failed":
            raise AssertionError("Paid public-demo canary failed")
        page.wait_for_timeout(poll_interval_ms)
    raise AssertionError("Paid public-demo canary did not finish in ten minutes")


def _open_first_evidence_bearing_code(page: Page) -> None:
    """Open a matrix code whose displayed direct-evidence count is positive."""
    cards = page.locator("article.code")
    for index in range(cards.count()):
        card = cards.nth(index)
        count_text = card.locator("p strong").first.inner_text().replace(",", "")
        if int(count_text) > 0:
            link = card.get_by_role("link", name="Inspect source evidence")
            expect(link).to_be_visible()
            link.click()
            return
    raise AssertionError("Analysis matrix contains no evidence-bearing code")


def verify(base_url: str, artifact_dir: Path) -> None:
    artifact_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        request = playwright.request.new_context(base_url=base_url)
        for path in ("/docs", "/ui", "/projects/reviewer-demo"):
            assert request.get(path).status == 404
        request.dispose()

        for width, height, label in [(1280, 900, "desktop")]:
            page = browser.new_page(viewport={"width": width, "height": height})
            errors: list[str] = []
            page.on(
                "console",
                lambda message: (
                    errors.append(f"console: {message.text}")
                    if message.type == "error"
                    else None
                ),
            )
            page.on("pageerror", lambda error: errors.append(f"page: {error}"))
            page.goto(base_url, wait_until="networkidle")
            expect(
                page.get_by_role("heading", name="About Super Qualitative Analysis")
            ).to_be_visible()
            expect(
                page.get_by_text("scale scarce researcher labor", exact=False)
            ).to_be_visible()
            expect(
                page.get_by_text("automate intensive corpus-wide work", exact=False)
            ).to_be_visible()
            expect(page.get_by_role("heading", name="Walkthrough")).to_have_count(0)
            assert "When running your own analysis" not in page.locator("body").inner_text()
            expect(
                page.get_by_role("link", name="Examine the completed analysis")
            ).to_be_visible()
            expect(
                page.get_by_role("link", name="Analyze your documents")
            ).to_be_visible()
            _assert_no_overflow(page)
            page.screenshot(path=artifact_dir / f"home-{label}.png", full_page=True)

            page.get_by_role("link", name="Examine the completed analysis").click()
            expect(page.locator(".stats")).to_contain_text("25 interviews")
            expect(page.locator(".stats")).to_contain_text("34 hierarchical codes")
            expect(page.locator(".stats")).to_contain_text(
                "991 evidence-linked code decisions"
            )
            expect(
                page.get_by_role("link", name="Open code hierarchy and evidence")
            ).to_be_visible()
            expect(
                page.get_by_role("link", name="Explore interviewee profiles")
            ).to_be_visible()
            expect(
                page.get_by_role(
                    "link", name="Explore cross-case analysis"
                )
            ).to_be_visible()
            expect(
                page.get_by_role("link", name="Open research goal and corpus")
            ).to_be_visible()
            expect(page.get_by_role("link", name="Read sourced findings")).to_be_visible()
            expect(page.get_by_role("link", name="Explore advanced insights")).to_be_visible()
            expect(
                page.get_by_role("link", name="Explore relationships and mechanisms")
            ).to_be_visible()
            expect(page.get_by_role("link", name="Read the analysis paper")).to_be_visible()
            expect(page.get_by_text("Review preview", exact=True)).to_have_count(0)
            expect(page.get_by_role("link", name="Compare both analyses")).to_be_visible()
            expect(
                page.get_by_text("comparison is temporarily unavailable", exact=False)
            ).to_have_count(0)
            report_link = page.get_by_role("link", name="Open the research report")
            if report_link.count():
                expect(report_link).to_be_visible()
                report_link.click()
                expect(page.get_by_role("heading", name="Research report")).to_be_visible()
                expect(page.get_by_text("Complete report", exact=True)).to_be_visible()
                expect(page.get_by_text("Medium thinking level", exact=False)).to_be_visible()
                expect(page.locator(".report-section")).to_have_count(3)
                expect(page.locator(".report-answer")).to_have_count(3)
                expect(page.locator(".report-block.finding")).to_have_count(6)
                expect(page.locator(".report-block.case_variation")).to_have_count(5)
                expect(
                    page.locator(
                        ".report-block.qualification, .report-block.negative_case"
                    )
                ).to_have_count(3)
                expect(page.locator(".report-block.relationship")).to_have_count(3)
                expect(page.locator(".report-block.conclusion")).to_have_count(1)
                expect(
                    page.locator(
                        '.report-contents[aria-label="Research question contents"]'
                    )
                ).to_be_visible()
                expect(
                    page.get_by_role("link", name="Next: Research question 2")
                ).to_be_visible()
                expect(
                    page.get_by_role("link", name="Next: Research question 3")
                ).to_be_visible()
                rq2_link = page.locator('.report-contents a[href="#rq-2"]')
                rq2_link.focus()
                page.keyboard.press("Enter")
                expect(page.locator("#rq-2")).to_be_in_viewport()
                expect(page.get_by_role("link", name="View source evidence").first).to_be_visible()
                report_response = page.request.get(
                    f"{base_url}/public/example/data/report"
                )
                assert report_response.ok
                report_payload = report_response.json()
                assert report_payload["coverage"] == "complete"
                assert report_payload["included_rq_indexes"] == [1, 2, 3]
                assert len(report_payload["sections"]) == 3
                markdown_response = page.request.get(
                    f"{base_url}/public/example/report.md"
                )
                assert markdown_response.ok
                markdown = markdown_response.text()
                assert "## RQ1:" in markdown
                assert "## RQ2:" in markdown
                assert "## RQ3:" in markdown
                _assert_no_overflow(page)
                page.screenshot(path=artifact_dir / f"report-{label}.png", full_page=True)
                _assert_report_source_links(page, base_url)
                page.goto(f"{base_url}/public/example", wait_until="networkidle")
            assert "Read-only analysis" not in page.locator("body").inner_text()
            assert "general superiority claim" not in page.locator("body").inner_text()
            _assert_no_overflow(page)
            page.screenshot(path=artifact_dir / f"example-{label}.png", full_page=True)

            page.get_by_role("link", name="Open research goal and corpus").click()
            expect(page.get_by_role("heading", name="Research questions")).to_be_visible()
            expect(page.get_by_role("heading", name="Corpus scope")).to_be_visible()
            expect(page.locator(".help").first).to_be_visible()
            expect(
                page.get_by_role("link", name="Next: Research report")
            ).to_have_count(2)
            page.screenshot(path=artifact_dir / f"research-{label}.png", full_page=True)
            page.get_by_role("link", name="Next: Research report").first.click()
            expect(page.get_by_role("heading", name="Research report")).to_be_visible()
            expect(
                page.get_by_role("link", name="Next: Analysis paper")
            ).to_have_count(2)
            page.get_by_role("link", name="Next: Analysis paper").first.click()
            expect(page.locator(".paper>h1")).to_contain_text(
                "Open Science in Linguistics: Meanings, Learning Pathways"
            )
            expect(page.get_by_role("heading", name="Abstract")).to_be_visible()
            expect(page.locator(".paper-section#results h3")).to_have_count(6)
            expect(page.locator(".appendix-entry")).not_to_have_count(0)
            expect(page.get_by_text("gpt-5.6-luna · medium thinking")).to_be_visible()
            assert "original researcher analysis" not in page.locator("body").inner_text()
            paper_response = page.request.get(
                f"{base_url}/public/example/data/paper"
            )
            assert paper_response.ok
            paper_data = paper_response.json()
            assert len(paper_data["results"]) == 6
            expected_quote_count = sum(
                len(paragraph.get("quotes", []))
                for section in [
                    paper_data["introduction"],
                    paper_data["methods"],
                    *paper_data["results"],
                    paper_data["discussion"],
                    paper_data["limitations"],
                    paper_data["conclusion"],
                ]
                for paragraph in section["paragraphs"]
            ) + len(paper_data["abstract"].get("quotes", []))
            expect(page.locator(".paper-quote")).to_have_count(expected_quote_count)
            baseline_response = page.request.get(
                f"{base_url}/public/example/data/paper/baseline"
            )
            markdown_response = page.request.get(
                f"{base_url}/public/example/paper.md"
            )
            assert markdown_response.ok
            assert "## Results" in markdown_response.text()
            if paper_data["revision"] == "revised":
                expect(
                    page.get_by_text("Revised reader manuscript", exact=True)
                ).to_be_visible()
                expect(
                    page.get_by_role("link", name="View frozen baseline")
                ).to_be_visible()
                assert baseline_response.ok
                assert baseline_response.json()["revision"] == "baseline"
                page.get_by_role("link", name="View frozen baseline").click()
                expect(
                    page.get_by_text("Frozen pre-revision baseline", exact=True)
                ).to_be_visible()
                expect(
                    page.get_by_role("link", name="View revised paper")
                ).to_be_visible()
                page.get_by_role("link", name="View revised paper").click()
            else:
                expect(
                    page.get_by_text("Source-audited analysis paper", exact=True)
                ).to_be_visible()
                expect(
                    page.get_by_role("link", name="View frozen baseline")
                ).to_have_count(0)
                assert not baseline_response.ok
            page.locator(".appendix-catalog>summary").click()
            first_appendix_link = page.locator(
                '.appendix-entry a[href^="/public/example/"]'
            ).first
            expect(first_appendix_link).to_be_visible()
            assert page.request.get(
                f"{base_url}{first_appendix_link.get_attribute('href')}"
            ).ok
            page.screenshot(path=artifact_dir / f"paper-{label}.png", full_page=True)
            page.get_by_role("link", name="Next: Code and evidence explorer").click()
            expect(
                page.get_by_role("heading", name="Code and evidence explorer")
            ).to_be_visible()
            expect(page.get_by_role("link", name="← Analysis paper")).to_have_count(2)
            expect(page.get_by_role("heading", name="Code hierarchy")).to_be_visible()
            expect(page.locator(".hierarchy-tree")).to_be_visible()
            page.screenshot(path=artifact_dir / f"codes-{label}.png", full_page=True)
            _open_first_evidence_bearing_code(page)
            expect(page.locator(".quote").first).to_be_visible()
            expect(page.locator(".evidence-emphasis").first).to_be_visible()
            expect(page.locator(".quote footer").first).to_contain_text("primary evidence")
            expect(page.locator(".speaker-context").first).to_contain_text("context only")
            expect(page.get_by_role("link", name="Analysis overview")).to_be_visible()
            page.screenshot(path=artifact_dir / f"evidence-{label}.png", full_page=True)

            page.goto(
                f"{base_url}/public/example/codes/"
                "TRAINING_MENTORSHIP_AND_LOW_THRESHOLD_OUTREACH",
                wait_until="networkidle",
            )
            reported_quote = page.locator(".quote").filter(
                has_text="come into contact through courses"
            )
            expect(reported_quote).to_have_count(1)
            expect(reported_quote.locator(".evidence-emphasis")).to_have_text(
                "come into contact through courses"
            )
            expect(reported_quote).to_contain_text(
                "curricula are already very like full"
            )
            expect(reported_quote.locator("footer")).to_contain_text(
                "Interviewee 10 · primary evidence"
            )
            expect(reported_quote.locator(".speaker-context")).to_contain_text(
                "Interviewer · context only"
            )
            assert len(reported_quote.locator(".primary-evidence").inner_text()) > 400
            _assert_no_overflow(page)

            page.get_by_role("link", name="Next: Interviewee profiles").click()
            expect(
                page.get_by_role("heading", name="Interviewee patterns and profiles")
            ).to_be_visible()
            expect(
                page.get_by_role("heading", name="How participant types differ")
            ).to_be_visible()
            expect(
                page.get_by_role(
                    "heading", name="Data affordances versus situated constraints"
                )
            ).to_be_visible()
            expect(page.locator(".case-card")).to_have_count(25)
            page.screenshot(path=artifact_dir / f"case-profiles-{label}.png", full_page=True)
            page.get_by_role(
                "link", name="Read this interviewee profile", exact=False
            ).first.click()
            expect(page.get_by_role("heading", name="Case overview")).to_be_visible()
            expect(
                page.get_by_role("heading", name="Positions and experiences")
            ).to_be_visible()
            expect(
                page.get_by_role("heading", name="Tensions and qualifications")
            ).to_be_visible()
            expect(page.get_by_text("Supporting passage 1", exact=False).first).to_be_visible()
            page.get_by_text("Supporting passage 1", exact=False).first.click()
            expect(page.locator(".supporting blockquote").first).to_be_visible()
            _assert_no_overflow(page)
            page.screenshot(path=artifact_dir / f"case-profile-{label}.png", full_page=True)
            page.get_by_role("link", name="Next: Cross-case knowledge").click()
            expect(
                page.get_by_role("heading", name="Cross-case analysis")
            ).to_be_visible()
            expect(page.get_by_role("heading", name="Ask the corpus")).to_be_visible()
            expect(
                page.get_by_role(
                    "heading", name="How participants define and delimit key concepts"
                )
            ).to_be_visible()
            expect(page.locator(".depth-facet")).to_have_count(17)
            expect(page.locator(".trajectory-card")).to_have_count(8)
            expect(page.locator(".mechanism-card")).to_have_count(6)
            page.locator(".trajectory-card").first.locator(":scope > summary").click()
            expect(
                page.locator(".trajectory-card").first.locator(".trajectory-stage")
            ).to_have_count(5)
            page.locator(".mechanism-card").first.locator(":scope > summary").click()
            expect(
                page.locator(".mechanism-card").first.locator(".mechanism-chain article")
            ).to_have_count(5)
            expect(page.get_by_label("Choose a code")).to_be_visible()
            expect(page.locator(".position-row").first).to_be_visible()
            expect(page.locator(".knowledge-relationship")).to_have_count(35)
            knowledge_response = page.request.get(
                f"{base_url}/public/example/data/knowledge"
            )
            assert knowledge_response.ok
            knowledge_payload = knowledge_response.json()
            assert knowledge_payload["position_count"] == 125
            assert knowledge_payload["case_count"] == 25
            assert len(knowledge_payload["relationships"]) == 35
            depth_response = page.request.get(
                f"{base_url}/public/example/data/analytic-depth"
            )
            assert depth_response.ok
            depth_payload = depth_response.json()
            assert len(depth_payload["concept_boundaries"]) == 3
            assert len(depth_payload["trajectories"]) == 8
            assert len(depth_payload["mechanism_chains"]) == 6
            assert all(
                relationship["relationship_label"]
                and relationship["analytic_role"]
                and relationship["research_question_indices"]
                and relationship["selection_reason"]
                and relationship["supporting_passage_count"] > 0
                for relationship in knowledge_payload["relationships"]
            )
            for relationship in knowledge_payload["relationships"]:
                assert page.request.get(
                    f'{base_url}/public/example/relationships/{relationship["relationship_id"]}'
                ).ok
            rare_relationship = next(
                item
                for item in knowledge_payload["relationships"]
                if item["supporting_document_count"] == 1
            )
            rare_html = page.request.get(
                f'{base_url}/public/example/relationships/{rare_relationship["relationship_id"]}'
            ).text()
            assert "1</strong> interviews with support" in rare_html
            contradiction_relationship = next(
                item
                for item in knowledge_payload["relationships"]
                if next(
                    row["passage_count"]
                    for row in item["dispositions"]
                    if row["disposition"] == "contradictory"
                )
                > 0
            )
            contradiction_html = page.request.get(
                f'{base_url}/public/example/relationships/{contradiction_relationship["relationship_id"]}'
            ).text()
            assert "Points against · 0 passages" not in contradiction_html
            selected_value = page.get_by_label("Choose a code").input_value()
            page.reload(wait_until="networkidle")
            expect(page.get_by_label("Choose a code")).to_have_value(selected_value)
            page.get_by_role(
                "link", name="Open this position in its interviewee profile"
            ).first.click()
            expect(page.get_by_role("heading", name="Case overview")).to_be_visible()
            page.go_back(wait_until="networkidle")
            page.get_by_role(
                "link", name="Inspect the complete relationship audit"
            ).first.click()
            expect(page.get_by_text("Direct support", exact=False).first).to_be_visible()
            expect(page.get_by_text("Adds a condition", exact=False).first).to_be_visible()
            expect(page.get_by_text("Points against", exact=False).first).to_be_visible()
            expect(page.get_by_text("Other reviewed", exact=False).first).to_be_visible()
            expect(page.locator(".disposition[open]")).to_have_count(0)
            page.screenshot(
                path=artifact_dir / f"relationship-audit-{label}.png",
                full_page=True,
            )
            page.locator(".disposition.supporting summary").click()
            expect(page.locator(".audit-passage").first).to_be_visible()
            _assert_no_overflow(page)
            page.get_by_role("link", name="← Cross-case knowledge").first.click()
            page.wait_for_load_state("networkidle")
            _assert_no_overflow(page)
            page.screenshot(
                path=artifact_dir / f"cross-case-knowledge-{label}.png",
                full_page=True,
            )
            expect(
                page.get_by_role("link", name="Next: Candidate grounded theory")
            ).to_have_count(2)
            page.get_by_role(
                "link", name="Next: Candidate grounded theory"
            ).first.click()
            expect(page.get_by_role("heading", name="Integrated explanation").first).to_be_visible()
            expect(
                page.get_by_role("heading", name="How this theory was developed")
            ).to_be_visible()
            expect(page.locator(".gt-incident")).to_have_count(8)
            expect(page.locator(".gt-comparison")).to_have_count(8)
            expect(page.locator('.gt-comparison a[href^="#gt-incident-"]')).not_to_have_count(0)
            expect(page.locator(".gt-iteration")).to_have_count(5)
            expect(page.locator(".gt-category")).to_have_count(8)
            expect(page.locator(".gt-memo")).to_have_count(3)
            expect(page.locator(".gt-relationship")).to_have_count(8)
            expect(page.locator(".gt-proposition")).to_have_count(6)
            expect(page.locator(".gt-appraisal")).to_have_count(6)
            expect(page.locator(".gt-appraisal-outcome")).to_have_count(5)
            expect(page.locator(".gt-appraisal .revision-comparison")).to_have_count(1)
            expect(page.locator(".gt-appraisal summary strong")).to_contain_text(
                ["Retain", "Retain", "Retain", "Split", "Retain", "Retain"]
            )
            expect(page.locator(".gt-adequacy")).to_have_count(8)
            expect(page.locator(".gt-sampling-question")).to_have_count(5)
            expect(page.locator(".gt-development")).to_contain_text(
                "codex/gpt-5.6-terra · medium thinking"
            )
            expect(page.locator(".gt-appraisal").first).to_contain_text(
                "Appraised by codex/gpt-5.6-terra with medium thinking"
            )
            page.locator(".gt-incident summary").first.click()
            expect(page.locator(".gt-incident .gt-evidence summary").first).to_be_visible()
            page.locator(".gt-incident .gt-evidence summary").first.click()
            expect(page.locator(".gt-incident .theory-passage").first).to_be_visible()
            expect(
                page.get_by_role("heading", name="Earlier code-derived propositions")
            ).to_be_visible()
            expect(page.locator(".theory-category")).to_have_count(6)
            expect(page.locator(".theory-relationship")).to_have_count(6)
            expect(page.locator(".theory-proposition")).to_have_count(4)
            expect(page.locator(".theory-quality-audit")).to_have_count(4)
            expect(page.locator(".theory-revision")).to_have_count(1)
            expect(
                page.get_by_role(
                    "heading", name="How the evidence changes this proposition"
                )
            ).to_be_visible()
            expect(
                page.locator(".theory-revision").get_by_role(
                    "heading", name="Original proposition"
                )
            ).to_be_visible()
            expect(
                page.locator(".theory-revision").get_by_role(
                    "heading", name="Proposed proposition"
                )
            ).to_be_visible()
            expect(page.locator(".theory-revision .revision-proposed")).to_contain_text(
                "practical, legal, ethical, and career barriers"
            )
            expect(page.locator(".theory-revision .revision-run")).to_contain_text(
                "codex/gpt-5.6-luna with medium thinking"
            )
            page.locator(".theory-revision .theory-evidence summary").first.click()
            expect(page.locator(".theory-revision .theory-passage").first).to_be_visible()
            _assert_no_overflow(page)
            page.screenshot(
                path=artifact_dir / f"candidate-grounded-theory-{label}.png",
                full_page=True,
            )
            expect(
                page.get_by_role("link", name="Next: Grounded-theory report")
            ).to_have_count(2)
            page.get_by_role(
                "link", name="Next: Grounded-theory report"
            ).first.click()
            expect(
                page.get_by_role("heading", name="Grounded-theory report")
            ).to_be_visible()
            expect(
                page.get_by_role(
                    "heading",
                    name="Provisional grounded-theory account of workable openness in linguistics",
                )
            ).to_be_visible()
            expect(page.get_by_text("Openness becomes reviewable", exact=False)).to_be_visible()
            expect(page.locator(".gt-report-card")).to_have_count(22)
            expect(page.locator(".gt-report-iteration")).to_have_count(5)
            expect(page.locator(".gt-sampling-question")).to_have_count(5)
            expect(page.locator(".gt-full-audit")).not_to_have_attribute("open", "")
            page.locator(".gt-full-audit > summary").click()
            expect(
                page.get_by_role("heading", name="Evidence-appraised propositions")
            ).to_be_visible()
            expect(page.locator(".gt-challenge-search")).to_have_count(6)
            expect(page.locator(".gt-challenge-search").first).to_contain_text(
                "630 participant passages across 25 interviews"
            )
            expect(
                page.locator(".gt-challenge-search").first.get_by_text(
                    "Not challenging", exact=False
                )
            ).not_to_have_count(0)
            page.locator(
                ".gt-challenge-search .theory-evidence summary"
            ).first.click()
            expect(
                page.locator(".gt-challenge-search .theory-passage").first
            ).to_be_visible()
            page.locator(".gt-report-lead .theory-evidence summary").click()
            expect(
                page.locator(".gt-report-lead .theory-passage").first
            ).to_be_visible()
            expect(
                page.locator(".gt-report-lead .theory-passage a").first
            ).to_have_attribute("href", re.compile(r"^/public/example/cases/"))
            _assert_no_overflow(page)
            page.screenshot(
                path=artifact_dir / f"grounded-theory-report-{label}.png",
                full_page=True,
            )
            expect(
                page.get_by_role("link", name="Next: Sourced findings")
            ).to_have_count(2)
            page.get_by_role("link", name="Next: Sourced findings").first.click()
            expect(page.get_by_role("heading", name="Sourced findings")).to_be_visible()
            expect(page.get_by_role("heading", name="Research goal")).to_have_count(0)
            expect(
                page.get_by_role("link", name="Next: Advanced insights")
            ).to_have_count(2)
            expect(page.locator(".audit-heading h2").first).to_be_visible()
            expect(page.locator(".audit-card")).to_have_count(7)
            expect(page.locator('.contents[aria-label="Finding contents"]')).to_be_visible()
            page.get_by_role("button", name="Collapse all").click()
            expect(page.locator(".audit-card[open]")).to_have_count(0)
            page.get_by_role("button", name="Expand all").click()
            expect(page.locator(".audit-card[open]")).to_have_count(7)
            page.locator(".audit-card summary.audit-heading").first.click()
            expect(page.locator(".audit-card").first).not_to_have_attribute("open", "")
            page.locator(".audit-card summary.audit-heading").first.click()
            expect(page.locator(".audit-card").first).to_have_attribute("open", "")
            expect(page.get_by_text("72 candidate passages reviewed", exact=False).first).to_be_visible()
            expect(page.get_by_text("95 candidate passages reviewed", exact=False).first).to_be_visible()
            page.locator(".exemplar-disclosure summary").first.click()
            expect(page.get_by_role("link", name="Open full supporting passage 1", exact=False).first).to_be_visible()
            expect(
                page.get_by_role("link", name="View the complete evidence audit").first
            ).to_be_visible()
            page.screenshot(path=artifact_dir / f"findings-{label}.png", full_page=True)

            page.get_by_role("link", name="Open full supporting passage 1", exact=False).first.click()
            expect(page.get_by_role("heading", name="Complete evidence audit")).to_be_visible()
            expect(page.get_by_text("Direct support —", exact=False).first).to_be_visible()
            expect(page.get_by_text("Adds a condition —", exact=False).first).to_be_visible()
            expect(page.get_by_text("Other reviewed —", exact=False).first).to_be_visible()
            expect(page.locator(".audit-quote").first).to_be_visible()
            _assert_no_overflow(page)
            page.screenshot(path=artifact_dir / f"evidence-audit-{label}.png", full_page=True)

            page.goto(f"{base_url}/public/example/insights", wait_until="networkidle")
            expect(page.get_by_role("heading", name="Advanced insights")).to_be_visible()
            expect(page.get_by_role("heading", name="Cross-cutting patterns", exact=True)).to_be_visible()
            expect(page.locator(".audit-card")).to_have_count(5)
            expect(page.get_by_text("Broadly represented topic", exact=False).first).to_be_visible()
            expect(page.get_by_text("Consensus code", exact=True)).to_have_count(0)
            expect(page.get_by_role("heading", name="Limits on specific code interpretations", exact=False)).to_be_visible()
            expect(page.locator(".negative .target-claim")).to_have_count(5)
            expect(page.locator(".pattern-group")).to_have_count(3)
            page.locator(".pattern-group summary").first.click()
            expect(page.locator(".pattern-group").first).not_to_have_attribute("open", "")
            expect(page.get_by_text("1,139 grounded claims", exact=False)).to_be_visible()
            page.screenshot(path=artifact_dir / f"insights-{label}.png", full_page=True)

            page.get_by_role(
                "link", name="Next: Relationships and pathways"
            ).click()
            expect(
                page.get_by_role("heading", name="Relationships and mechanisms")
            ).to_be_visible()
            expect(
                page.get_by_role("heading", name="How analytic concepts connect")
            ).to_be_visible()
            expect(page.locator("#analytic-graph canvas").first).to_be_visible(
                timeout=15_000
            )
            expect(page.locator("#analytic-graph-count")).to_contain_text(
                "29 analytic codes"
            )
            expect(page.locator("#analytic-graph-count")).to_contain_text(
                "35 audited relationships"
            )
            relationship_graph_response = page.request.get(
                f"{base_url}/public/example/data/analytic-relationship-graph"
            )
            assert relationship_graph_response.ok
            relationship_graph = relationship_graph_response.json()
            assert relationship_graph["node_count"] == 29
            assert relationship_graph["edge_count"] == 35
            assert relationship_graph["component_count"] == 2
            assert relationship_graph["canvas_renderable"] is True
            assert page.evaluate(
                "analyticCy.nodes().length === 29 && analyticCy.edges().length === 35"
            )
            assert page.evaluate(
                """() => analyticCy.edges().every(
                  edge => edge.style('source-label') === edge.data('label')
                )"""
            )
            assert page.evaluate(
                """() => {
                  const boxes = analyticCy.nodes().map(node => node.renderedBoundingBox());
                  return boxes.every((left, index) => boxes.slice(index + 1).every(right =>
                    left.x2 <= right.x1 || right.x2 <= left.x1 ||
                    left.y2 <= right.y1 || right.y2 <= left.y1));
                }"""
            )
            analytic_node_position = page.evaluate(
                """() => {
                  const position = analyticCy.nodes().first().renderedPosition();
                  return {x: position.x, y: position.y};
                }"""
            )
            page.locator("#analytic-graph").click(position=analytic_node_position)
            expect(page.locator("#analytic-detail-kind")).to_have_text("Analytic code")
            expect(
                page.get_by_role("link", name="Open every coded passage")
            ).to_be_visible()
            analytic_edge_positions = page.evaluate(
                """() => analyticCy.edges().map(edge => {
                  const position = edge.renderedMidpoint();
                  return {x: position.x, y: position.y};
                })"""
            )
            for analytic_edge_position in analytic_edge_positions:
                page.locator("#analytic-graph").click(position=analytic_edge_position)
                if page.locator("#analytic-detail-kind").inner_text() == "Audited relationship":
                    break
            expect(page.locator("#analytic-detail-kind")).to_have_text(
                "Audited relationship"
            )
            assert page.evaluate(
                """() => analyticCy.edges().every(
                  edge => edge.style('source-label') === edge.data('label')
                )"""
            )
            expect(
                page.get_by_role("link", name="Open the complete evidence audit")
            ).to_be_visible()
            expect(page.locator("#analytic-detail-content .analytic-meta")).to_be_visible()
            page.locator("#analytic-rq-filter").select_option("1")
            assert page.evaluate(
                "analyticCy.edges().filter(edge => edge.style('display') !== 'none').length < 35"
            )
            page.locator("#analytic-rq-filter").select_option("")
            page.locator("#analytic-role-filter").select_option("tension")
            assert page.evaluate(
                "analyticCy.edges().filter(edge => edge.style('display') !== 'none').length > 0"
            )
            assert page.evaluate(
                """() => analyticCy.edges()
                  .filter(edge => edge.style('display') !== 'none')
                  .every(edge => edge.style('source-label') === edge.data('label'))"""
            )
            page.locator("#analytic-role-filter").select_option("")
            page.locator("#analytic-graph-search").fill("privacy")
            assert page.evaluate(
                "analyticCy.nodes('.dimmed').length > 0 && analyticCy.nodes().not('.dimmed').length > 0"
            )
            page.get_by_role("button", name="Fit network").click()
            page.locator("#analytic-graph-search").fill("")
            page.reload(wait_until="networkidle")
            expect(page.locator("#analytic-graph canvas").first).to_be_visible(
                timeout=15_000
            )
            expected_error_start = len(errors)
            page.route(
                "**/public/example/data/analytic-relationship-graph",
                lambda route: route.fulfill(
                    status=503,
                    content_type="application/json",
                    body='{"detail":"simulated unavailable graph"}',
                ),
            )
            page.reload(wait_until="networkidle")
            expect(page.locator("#analytic-loading")).to_contain_text(
                "The complete evidence list remains available below."
            )
            expect(
                page.locator('[data-panel="codes"] .relationship-card')
            ).to_have_count(35)
            assert errors[expected_error_start:] == [
                "console: Failed to load resource: the server responded with a status of 503 (Service Unavailable)"
            ]
            del errors[expected_error_start:]
            page.unroute("**/public/example/data/analytic-relationship-graph")
            page.reload(wait_until="networkidle")
            expect(page.locator("#analytic-graph canvas").first).to_be_visible(
                timeout=15_000
            )
            expect(
                page.locator('[data-panel="codes"] .relationship-card')
            ).to_have_count(35)
            expect(page.get_by_text("Why the analysis proposed this link").first).to_be_visible()
            expect(page.get_by_text("Why this belongs in the core", exact=False).first).to_be_visible()
            expect(
                page.get_by_text("Evidence selected by the relationship analysis").first
            ).to_be_visible()
            expect(
                page.get_by_text("source-bound supporting passages", exact=False).first
            ).to_be_visible()
            expect(
                page.get_by_role(
                    "link",
                    name="Inspect supporting, qualifying, contradictory, and other reviewed passages",
                ).first
            ).to_be_visible()
            page.get_by_text("Evidence selected by the relationship analysis").first.click()
            expect(page.locator(".relationship-sources blockquote").first).to_be_visible()
            expect(page.get_by_role("link", name="Transparency, Reproducibility", exact=False).first).to_be_visible()
            expect(page.get_by_text("Claim 1", exact=True)).to_have_count(0)
            page.locator(".analytic-graph-workspace").screenshot(
                path=artifact_dir / f"graphs-code-{label}.png"
            )
            page.get_by_role("tab", name="Concept and mechanism map").click()
            expect(page.locator("#graph canvas").first).to_be_visible(timeout=15_000)
            expect(page.locator("#graph-count")).to_contain_text(
                "18 selected research-setting concepts · 26 source-linked pathways"
            )
            expect(
                page.locator('[data-panel="entities"] .relationship-card')
            ).to_have_count(26)
            assert page.evaluate(
                """() => {
                  const boxes = entityCy.nodes().map(node => node.renderedBoundingBox());
                  return boxes.every((left, index) => boxes.slice(index + 1).every(right =>
                    left.x2 <= right.x1 || right.x2 <= left.x1 ||
                    left.y2 <= right.y1 || right.y2 <= left.y1));
                }"""
            )
            page.evaluate("entityCy.nodes().first().emit('tap')")
            expect(page.locator("#graph-detail")).to_be_visible()
            page.get_by_role("button", name="Close graph details").click()
            expect(page.locator("#graph-detail")).to_be_hidden()
            expect(page.get_by_role("tab", name="Counterexamples and limits")).to_have_count(0)
            page.locator('[data-panel="entities"]').screenshot(
                path=artifact_dir / f"graphs-entities-{label}.png"
            )

            expect(
                page.get_by_role("link", name="Next: Researcher comparison")
            ).to_have_count(1)
            page.get_by_role("link", name="Next: Researcher comparison").first.click()
            expect(
                page.get_by_role("heading", name="Compare the two qualitative analyses")
            ).to_be_visible()
            expect(
                page.get_by_role("navigation", name="Comparison contents")
            ).to_be_visible()
            comparison_response = page.request.get(
                f"{base_url}/public/example/data/comparison"
            )
            assert comparison_response.ok
            comparison_data = comparison_response.json()
            assert comparison_data["judges"]
            result_labels = {
                "system": "Super Qualitative Analysis",
                "human": "Researcher analysis",
                "tie": "Tie",
                "tradeoff": "Stable tradeoff",
                "mixed": "Order-sensitive",
            }
            for judge in comparison_data["judges"]:
                card = page.locator(".judge-grid article").filter(
                    has_text=judge["model_name"].rsplit("/", 1)[-1]
                )
                expect(
                    card.get_by_text(
                        f"Overall: {result_labels[judge['overall_result']]}",
                        exact=True,
                    )
                ).to_be_visible()
            page.screenshot(
                path=artifact_dir / f"comparison-{label}.png", full_page=True
            )

            page.goto(f"{base_url}/public/start", wait_until="networkidle")
            expect(page.get_by_role("heading", name="Analyze your documents")).to_be_visible()
            expect(page.locator("#documents")).to_be_visible()
            expect(page.locator("#questions")).to_be_visible()
            expect(page.locator("#approach")).to_have_value(
                "qualitative_content_analysis"
            )
            expect(page.locator("#category-development")).to_have_value("hybrid")
            expect(page.locator("#intended-use")).to_have_value(
                "descriptive_mapping"
            )
            expect(page.get_by_text("Requested outputs", exact=False).first).to_be_visible()
            expect(page.locator("#phenomenon")).to_be_visible()
            expect(
                page.get_by_role("button", name="Analyze with these settings")
            ).to_be_visible()
            assert "model" not in page.locator("body").inner_text().lower()
            assert "budget" not in page.locator("body").inner_text().lower()
            _assert_no_overflow(page)
            page.screenshot(path=artifact_dir / f"start-{label}.png", full_page=True)
            assert not errors, errors
            page.close()
        browser.close()


def verify_live_canary(base_url: str, artifact_dir: Path, document_path: Path) -> None:
    """Submit one explicitly authorized paid canary and inspect its result paths."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        errors: list[str] = []
        page.on(
            "console",
            lambda message: (
                errors.append(f"console: {message.text}")
                if message.type == "error"
                else None
            ),
        )
        page.on("pageerror", lambda error: errors.append(f"page: {error}"))
        page.goto(f"{base_url}/public/start", wait_until="networkidle")
        page.locator("#documents").set_input_files(document_path)
        page.locator("#questions").fill(
            "What helps or hinders equitable volunteer participation?"
        )
        page.locator("#phenomenon").fill("Equitable volunteer participation")
        page.locator("#population").fill("Participants in the uploaded material")
        page.get_by_role("button", name="Analyze with these settings").click()
        page.wait_for_url("**/public/analyses/*/view", timeout=30_000)
        view_url = page.url
        # The pending-result page owns an HTML meta refresh. Leave it before
        # polling so no browser-initiated navigation can race the verifier.
        page.goto(f"{base_url}/public/start", wait_until="networkidle")
        _wait_for_live_analysis(page, view_url.removesuffix("/view"))
        page.goto(view_url, wait_until="networkidle")
        expect(page.get_by_role("heading", name="Analysis configuration")).to_be_visible()
        expect(
            page.get_by_text("Equitable volunteer participation", exact=True)
        ).to_be_visible()
        expect(page.get_by_role("link", name="Open evidence matrix")).to_be_visible()
        expect(page.get_by_role("link", name="Open sourced write-up")).to_be_visible()
        page.screenshot(path=artifact_dir / "live-canary-result.png", full_page=True)
        page.get_by_role("link", name="Open evidence matrix").click()
        page.wait_for_url("**/matrix", wait_until="networkidle")
        expect(
            page.get_by_role("heading", name="Code and evidence explorer")
        ).to_be_visible()
        _open_first_evidence_bearing_code(page)
        expect(page.locator(".quote").first).to_be_visible()
        page.go_back(wait_until="networkidle")
        page.go_back(wait_until="networkidle")
        page.get_by_role("link", name="Open sourced write-up").click()
        expect(page.get_by_role("heading", name="Research goal")).to_be_visible()
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8014")
    parser.add_argument(
        "--artifact-dir",
        type=Path,
        default=Path("test_output/public_demo_browser"),
    )
    parser.add_argument("--live-canary-file", type=Path)
    arguments = parser.parse_args()
    verify(arguments.base_url, arguments.artifact_dir)
    if arguments.live_canary_file is not None:
        verify_live_canary(
            arguments.base_url,
            arguments.artifact_dir,
            arguments.live_canary_file,
        )
