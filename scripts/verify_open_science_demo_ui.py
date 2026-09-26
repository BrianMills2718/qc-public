#!/usr/bin/env python3
"""Verify the real-demo and focused-review browser flows in Chromium."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright


PROJECT_ID = "open-science-demo-a14-a16-a22-v1"


def _status(status: str, error: str | None = None) -> str:
    return json.dumps(
        {
            "schema_version": 1,
            "project_id": PROJECT_ID,
            "status": status,
            "current_phase": None,
            "error": error,
            "manifest": None,
            "run_request": None,
            "code_count": 0,
            "application_count": 0,
            "observed_usage": None,
            "analysis_condition": None,
        }
    )


def _assert_no_overflow(page: Page) -> None:
    assert not page.evaluate(
        "document.documentElement.scrollWidth > document.documentElement.clientWidth"
    )


def _assert_compact_desktop_review(page: Page) -> None:
    height = page.evaluate("document.documentElement.scrollHeight")
    assert height < 3000, f"review page is unexpectedly tall: {height}px"


def verify(base_url: str, artifact_dir: Path) -> None:
    artifact_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        for width, height, label in [(1280, 900, "desktop"), (390, 844, "mobile")]:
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
            page.goto(f"{base_url}/review/reviewer-demo", wait_until="networkidle")
            expect(page.locator(".cards > .card.focused")).to_have_count(1)
            page.get_by_role("tab", name="Claims").focus()
            page.keyboard.press("ArrowRight")
            expect(page.get_by_role("tab", name="Negative Cases")).to_have_attribute(
                "aria-selected", "true"
            )
            expect(page.locator(".cards > .card.focused")).to_have_count(1)
            _assert_no_overflow(page)
            if label == "desktop":
                _assert_compact_desktop_review(page)
            page.screenshot(path=artifact_dir / f"review-{label}.png")
            assert not errors, errors
            page.close()

        page = browser.new_page(viewport={"width": 1280, "height": 900})
        errors = []
        page.on(
            "console",
            lambda message: (
                errors.append(f"console: {message.text}")
                if message.type == "error"
                else None
            ),
        )
        page.on("pageerror", lambda error: errors.append(f"page: {error}"))
        page.goto(f"{base_url}/demo/open-science", wait_until="networkidle")
        status_text = page.locator("#statusTitle").inner_text()
        assert status_text in {"Ready for a real run", "Run complete"}
        if status_text == "Run complete":
            expect(page.locator(".metric")).to_have_count(4)
            expect(page.locator(".journeycard")).to_have_count(8)
            expect(
                page.get_by_text("Real public corpus", exact=True).first
            ).to_be_visible()
            expect(
                page.get_by_text("Synthetic workflow fixture", exact=True).first
            ).to_be_visible()
            condition_text = page.locator("#statusDetail").inner_text()
            assert (
                "Participant responses are primary evidence" in condition_text
                or "Recovery recomparison:" in condition_text
                or "Whole source segments are primary evidence" in condition_text
            )
            if "Recovery recomparison:" in condition_text:
                assert "historical Packet 4.7 usage:" in condition_text
            first_record = page.locator("[data-record]").first
            first_record.click()
            expect(page.locator("#drawer")).to_be_visible()
            expect(page.locator("#drawerContent .quote")).to_be_visible()
            page.locator("#drawerClose").click()
            prior_error_count = len(errors)
            page.locator("#missingEvidenceCheck").click()
            expect(page.get_by_text("Failed loud as intended.")).to_be_visible()
            expected_errors = errors[prior_error_count:]
            assert len(expected_errors) == 1
            assert "404" in expected_errors[0]
            del errors[prior_error_count:]

            analysis_page = browser.new_page(viewport={"width": 1280, "height": 900})
            analysis_page.goto(
                f"{base_url}/graph/{PROJECT_ID}?view=matrix",
                wait_until="networkidle",
            )
            expect(
                analysis_page.get_by_role("tab", name="Evidence Matrix")
            ).to_have_attribute("aria-selected", "true")
            analysis_page.close()

            review_page = browser.new_page(viewport={"width": 1280, "height": 900})
            review_errors: list[str] = []
            review_page.on(
                "console",
                lambda message: (
                    review_errors.append(f"console: {message.text}")
                    if message.type == "error"
                    else None
                ),
            )
            review_page.on(
                "pageerror", lambda error: review_errors.append(f"page: {error}"),
            )
            review_page.goto(
                f"{base_url}/review/{PROJECT_ID}?mode=codes",
                wait_until="networkidle",
            )
            expect(review_page.locator(".cards > .card.focused")).to_have_count(1)
            _assert_no_overflow(review_page)
            _assert_compact_desktop_review(review_page)
            review_page.screenshot(path=artifact_dir / "open-science-review.png")
            assert not review_errors, review_errors
            review_page.close()

            fallback_page = browser.new_page(viewport={"width": 1280, "height": 900})
            fallback_page.goto(
                f"{base_url}/graph/{PROJECT_ID}?view=not-a-view",
                wait_until="networkidle",
            )
            expect(
                fallback_page.get_by_role("tab", name="Walkthrough")
            ).to_have_attribute("aria-selected", "true")
            fallback_page.close()

            writeup_page = browser.new_page(viewport={"width": 1280, "height": 900})
            writeup_page.goto(
                f"{base_url}/graph/reviewer-demo?view=writeup",
                wait_until="networkidle",
            )
            expect(
                writeup_page.get_by_role("tab", name="Write-up")
            ).to_have_attribute("aria-selected", "true")
            expect(
                writeup_page.get_by_role(
                    "heading",
                    name="Sourced Analysis — Reviewer Demo: Shift Coordination",
                )
            ).to_be_visible()
            writeup_page.close()
        _assert_no_overflow(page)
        page.screenshot(path=artifact_dir / "open-science.png")
        assert not errors, errors

        page.route(
            "**/demo/open-science/status",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=_status("not_prepared"),
            ),
        )
        page.reload(wait_until="networkidle")
        expect(page.get_by_text("Setup required")).to_be_visible()
        expect(page.locator("#runButton")).to_be_disabled()
        page.unroute("**/demo/open-science/status")

        page.route(
            "**/demo/open-science/status",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=_status("failed", "Synthetic provider failure"),
            ),
        )
        page.reload(wait_until="networkidle")
        expect(page.get_by_text("Run failed")).to_be_visible()
        expect(page.locator("#statusDetail")).to_have_text("Synthetic provider failure")
        page.close()

        page = browser.new_page(viewport={"width": 390, "height": 844})
        errors = []
        page.on(
            "console",
            lambda message: (
                errors.append(f"console: {message.text}")
                if message.type == "error"
                else None
            ),
        )
        page.on("pageerror", lambda error: errors.append(f"page: {error}"))
        page.goto(f"{base_url}/demo/open-science", wait_until="networkidle")
        expect(page.get_by_text("Run complete")).to_be_visible()
        expect(page.locator(".journeycard")).to_have_count(8)
        mobile_condition = page.locator("#statusDetail").inner_text()
        assert (
            "Participant responses are primary evidence" in mobile_condition
            or "Recovery recomparison:" in mobile_condition
            or "Whole source segments are primary evidence" in mobile_condition
        )
        _assert_no_overflow(page)
        page.screenshot(
            path=artifact_dir / "open-science-mobile.png", full_page=True
        )
        assert not errors, errors
        page.close()
        browser.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8016")
    parser.add_argument(
        "--artifact-dir",
        type=Path,
        default=Path("test_output/open_science_demo/browser"),
    )
    args = parser.parse_args()
    verify(args.base_url.rstrip("/"), args.artifact_dir)
    print("Open Science demo and focused Review UI verification passed.")


if __name__ == "__main__":
    main()
