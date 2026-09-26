#!/usr/bin/env python3
"""Execute the reviewer-demo analysis workspace in a real Chromium browser."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from playwright.sync_api import Page, expect, sync_playwright


def _assert_contains(page: Page, selector: str, text: str) -> None:
    expect(page.locator(selector)).to_contain_text(text)


def _accessibility_issues(page: Page) -> list[str]:
    return page.evaluate(
        """() => {
          const issues = [];
          const ids = [...document.querySelectorAll("[id]")].map(node => node.id);
          const duplicates = [...new Set(ids.filter((id, index) => ids.indexOf(id) !== index))];
          duplicates.forEach(id => issues.push("duplicate id: " + id));
          const nameOf = node => {
            const labelledBy = node.getAttribute("aria-labelledby");
            const labelledText = labelledBy
              ? labelledBy.split(/\\s+/).map(id => document.getElementById(id)?.textContent || "").join(" ")
              : "";
            const explicitLabel = node.id
              ? document.querySelector('label[for="' + CSS.escape(node.id) + '"]')?.textContent || ""
              : "";
            const wrappingLabel = node.closest("label")?.textContent || "";
            return [
              node.getAttribute("aria-label"),
              labelledText,
              explicitLabel,
              wrappingLabel,
              node.textContent,
              node.getAttribute("title"),
              node.getAttribute("placeholder"),
              node.getAttribute("alt")
            ].filter(Boolean).join(" ").trim();
          };
          document.querySelectorAll("button,a[href],input,select,textarea").forEach(node => {
            if (!nameOf(node)) issues.push("unnamed interactive element: " + node.tagName);
          });
          document.querySelectorAll("img").forEach(node => {
            if (!node.hasAttribute("alt")) issues.push("image missing alt");
          });
          if (!document.querySelector("main")) issues.push("missing main landmark");
          if (!document.querySelector("h1")) issues.push("missing h1");
          return issues;
        }"""
    )


def _new_local_page(browser, *, viewport: dict[str, int], errors: list[str]) -> Page:
    page = browser.new_page(viewport=viewport)

    def block_external(route) -> None:
        parsed = urlsplit(route.request.url)
        if parsed.scheme in {"http", "https"} and parsed.hostname not in {
            "127.0.0.1",
            "localhost",
        }:
            errors.append(f"external request: {route.request.url}")
            route.abort()
            return
        route.continue_()

    page.route("**/*", block_external)
    return page


def verify(url: str, artifact_dir: Path) -> dict:
    artifact_dir.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    split = urlsplit(url)
    missing_url = urlunsplit(
        (split.scheme, split.netloc, "/graph/ui-verification-missing", "", "")
    )

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        desktop = _new_local_page(
            browser,
            viewport={"width": 1280, "height": 900},
            errors=errors,
        )
        desktop.on(
            "console",
            lambda message: (
                errors.append(f"console: {message.text}")
                if message.type == "error"
                else None
            ),
        )
        desktop.on(
            "requestfailed",
            lambda request: errors.append(f"request: {request.url}"),
        )
        desktop.on(
            "response",
            lambda response: (
                errors.append(f"response: {response.status} {response.url}")
                if response.status >= 400
                else None
            ),
        )

        initial_load_started = time.perf_counter()
        response = desktop.goto(url)
        if response is None or response.status != 200:
            raise AssertionError(f"Workspace did not load successfully: {url}")
        desktop.get_by_role(
            "heading",
            name="Start with the evidence, then widen the view",
        ).wait_for()
        initial_load_seconds = time.perf_counter() - initial_load_started
        if initial_load_seconds > 10:
            raise AssertionError(
                f"Initial walkthrough exceeded 10 seconds: {initial_load_seconds:.3f}"
            )
        initial_accessibility_issues = _accessibility_issues(desktop)
        if initial_accessibility_issues:
            raise AssertionError(
                "Desktop accessibility scan failed: "
                + "; ".join(initial_accessibility_issues)
            )
        _assert_contains(desktop, "main", "4")
        _assert_contains(desktop, "main", "17")
        desktop.screenshot(
            path=artifact_dir / "desktop-walkthrough.png",
            full_page=True,
        )

        desktop.get_by_role("tab", name="Write-up").click()
        desktop.get_by_role(
            "heading",
            name="Sourced Analysis — Reviewer Demo: Shift Coordination",
        ).wait_for()
        _assert_contains(desktop, "main", "6")
        _assert_contains(desktop, "main", "12")
        _assert_contains(desktop, "main", "Needs evidence")
        _assert_contains(desktop, "main", "A_VISIBILITY_AVERY")
        _assert_contains(desktop, "main", "The triage board helps us see blocked intake work.")
        with desktop.expect_download() as download_info:
            desktop.get_by_role("button", name="Download Markdown").click()
        if download_info.value.suggested_filename != "reviewer-demo-sourced-analysis.md":
            raise AssertionError("Sourced write-up download filename is unstable")
        desktop.screenshot(
            path=artifact_dir / "desktop-sourced-writeup.png",
            full_page=True,
        )

        desktop.get_by_role("tab", name="Evidence Matrix").click()
        _assert_contains(desktop, "#matrixSummary", "8 codes")
        _assert_contains(desktop, "#matrixSummary", "4 documents")
        desktop.get_by_role(
            "button",
            name="Workflow Visibility, doc-avery: 1 records: 1 verified, 0 unanchored",
        ).click()
        drawer = desktop.locator("#evidenceDrawer")
        for expected in ["verified", "offsets:", "hash:"]:
            _assert_contains(desktop, "#evidenceDrawer", expected)
        desktop.keyboard.press("Escape")
        expect(drawer).to_be_hidden()
        desktop.get_by_role(
            "button",
            name="Workflow Visibility, doc-avery: 1 records: 1 verified, 0 unanchored",
        ).click()
        desktop.screenshot(
            path=artifact_dir / "desktop-matrix-evidence.png",
            full_page=True,
        )

        desktop.get_by_role("tab", name="Attention").click()
        desktop.get_by_role("heading", name="Attention").wait_for()
        if drawer.is_visible():
            raise AssertionError("Evidence drawer remained visible after switching views")

        desktop.get_by_role("tab", name="Relationships", exact=True).click()
        desktop.get_by_role("heading", name="Relationship explorer").wait_for()
        derived = desktop.locator(
            "article",
            has_text="Coordination Support ↔ Workflow Visibility",
        )
        derived.get_by_role("button", name="Inspect exact evidence").click()
        for expected in ["avery_operations_manager.txt", "offsets:", "hash:", "verified"]:
            _assert_contains(desktop, "#evidenceDrawer", expected)

        asserted = desktop.locator(
            "article",
            has_text="Workflow Visibility → Coordination Support",
        )
        asserted.get_by_role("button", name="Inspect asserted evidence").click()
        for expected in [
            "Asserted relationship evidence",
            "avery_operations_manager.txt",
            "offsets:",
            "hash:",
        ]:
            _assert_contains(desktop, "#evidenceDrawer", expected)
        desktop.screenshot(
            path=artifact_dir / "desktop-relationship-evidence.png",
            full_page=True,
        )

        desktop.get_by_role("tab", name="Saved Queries").click()
        desktop.get_by_role(
            "heading",
            name="Saved Boolean and proximity queries",
        ).wait_for()
        desktop.get_by_label("Name").fill("Visibility near monitoring")
        desktop.get_by_label("First code").select_option("C_VISIBILITY")
        desktop.get_by_label("Boolean operator").select_option("and")
        desktop.get_by_label("Second code (optional)").select_option(
            "C_MONITORING"
        )
        desktop.get_by_label("Use canonical-segment proximity").check()
        desktop.get_by_label("Maximum segment distance").fill("1")
        desktop.get_by_role("button", name="Save typed query").click()
        query_card = desktop.locator(
            ".query-card",
            has_text="Visibility near monitoring",
        )
        query_card.wait_for()
        query_card.get_by_role("button", name="Run query").click()
        desktop.get_by_role("heading", name="Query result").wait_for()
        for expected in [
            "deterministic result",
            "source verified",
            "Contributing coding records",
            "offsets:",
            "hash:",
        ]:
            _assert_contains(desktop, "#savedQueryResult", expected)
        desktop.screenshot(
            path=artifact_dir / "desktop-saved-query-result.png",
            full_page=True,
        )
        saved_read = desktop.request.get(
            urlunsplit(
                (
                    split.scheme,
                    split.netloc,
                    "/projects/reviewer-demo/analysis/saved-queries",
                    "",
                    "",
                )
            )
        )
        if saved_read.status != 200 or len(saved_read.json()["items"]) != 1:
            raise AssertionError("Saved query was not persisted through the API")

        stale = _new_local_page(
            browser,
            viewport={"width": 1280, "height": 900},
            errors=errors,
        )
        stale.route(
            "**/analysis/saved-queries/*/run*",
            lambda route: route.fulfill(
                status=409,
                content_type="application/json",
                body='{"detail":"Saved query source/segment basis no longer matches the project"}',
            ),
        )
        stale.goto(url)
        stale.get_by_role(
            "heading",
            name="Start with the evidence, then widen the view",
        ).wait_for()
        stale.get_by_role("tab", name="Saved Queries").click()
        stale.locator(
            ".query-card",
            has_text="Visibility near monitoring",
        ).get_by_role("button", name="Run query").click()
        _assert_contains(
            stale,
            "#savedQueryResult",
            "source/segment basis no longer matches",
        )
        stale.close()

        desktop.once("dialog", lambda dialog: dialog.accept())
        query_card.get_by_role("button", name="Delete").click()
        desktop.locator(".empty-state").filter(
            has_text="No saved queries yet"
        ).wait_for()
        deleted_read = desktop.request.get(
            urlunsplit(
                (
                    split.scheme,
                    split.netloc,
                    "/projects/reviewer-demo/analysis/saved-queries",
                    "",
                    "",
                )
            )
        )
        if deleted_read.status != 200 or deleted_read.json()["items"]:
            raise AssertionError("Deleted saved query remained in persisted state")

        desktop.get_by_role("tab", name="Cases & Attributes").click()
        desktop.get_by_role("heading", name="Cases & Attributes").wait_for()
        _assert_contains(desktop, "main", "4")
        desktop.locator('[data-case-label="case-avery"]').fill("Avery reviewed")
        desktop.get_by_role(
            "button",
            name="Save complete configuration",
        ).click()
        _assert_contains(desktop, "#analysisSubjectsStatus", "revision 2")
        subject_read = desktop.request.get(
            urlunsplit(
                (
                    split.scheme,
                    split.netloc,
                    "/projects/reviewer-demo/analysis-subjects",
                    "",
                    "",
                )
            )
        )
        if subject_read.status != 200:
            raise AssertionError("Saved case configuration could not be reloaded")
        cases = subject_read.json()["configuration"]["cases"]
        if next(item for item in cases if item["id"] == "case-avery")["label"] != "Avery reviewed":
            raise AssertionError("Case label was not persisted through the API")
        desktop.get_by_role("button", name="Run comparison").click()
        desktop.get_by_role("heading", name="Comparison result").wait_for()
        _assert_contains(desktop, "#attributeComparisonResult", "2 / 2")
        _assert_contains(desktop, "#attributeComparisonResult", "1 / 2")
        desktop.locator("[data-attribute-group]").first.click()
        desktop.get_by_role("heading", name="Exact group evidence").wait_for()
        for expected in ["Avery reviewed", "case-avery", "A_VISIBILITY_AVERY"]:
            _assert_contains(desktop, "#attributeComparisonResult", expected)
        desktop.screenshot(
            path=artifact_dir / "desktop-case-comparison.png",
            full_page=True,
        )

        desktop.get_by_role("tab", name="Source Sequence").click()
        desktop.get_by_role(
            "heading",
            name="Follow evidence through one source",
        ).wait_for()
        events = desktop.locator(".sequence-event")
        expect(events).to_have_count(3)
        expected_sequence = [
            ("SEG_doc-avery_0", "Workflow Visibility"),
            ("SEG_doc-avery_1", "Monitoring Concern"),
            ("SEG_doc-avery_2", "Fallback Workarounds"),
        ]
        for index, (segment_id, code_name) in enumerate(expected_sequence):
            expect(events.nth(index)).to_contain_text(segment_id)
            expect(events.nth(index)).to_contain_text(code_name)
        _assert_contains(desktop, "main", "not a media timeline")
        events.nth(1).click()
        for expected in [
            "Sequence event evidence",
            "SEG_doc-avery_1",
            "A_MONITORING_AVERY",
            "offsets:",
            "hash:",
        ]:
            _assert_contains(desktop, "#evidenceDrawer", expected)
        desktop.get_by_label("Direct code filter").select_option("C_MONITORING")
        desktop.get_by_role("button", name="Load sequence").click()
        expect(desktop.locator(".sequence-event")).to_have_count(1)
        expect(desktop.locator(".sequence-event")).to_contain_text(
            "SEG_doc-avery_1"
        )
        _assert_contains(desktop, "main", "Showing 1 of 1 matched event")
        desktop.evaluate("window.scrollTo(0, 0)")
        desktop.screenshot(
            path=artifact_dir / "desktop-source-sequence.png",
            full_page=True,
        )

        sequence_failure = _new_local_page(
            browser,
            viewport={"width": 1280, "height": 900},
            errors=errors,
        )
        sequence_failure.route(
            "**/analysis/sequence?*",
            lambda route: route.fulfill(
                status=409,
                content_type="application/json",
                body='{"detail":"Canonical segment source range is corrupt"}',
            ),
        )
        sequence_failure.goto(url)
        sequence_failure.get_by_role(
            "heading",
            name="Start with the evidence, then widen the view",
        ).wait_for()
        sequence_failure.get_by_role("tab", name="Source Sequence").click()
        _assert_contains(
            sequence_failure,
            "#matrixContent",
            "Canonical segment source range is corrupt",
        )
        sequence_failure.close()

        writeup_failure = _new_local_page(
            browser,
            viewport={"width": 1280, "height": 900},
            errors=errors,
        )
        writeup_failure.route(
            "**/analysis/sourced-writeup",
            lambda route: route.fulfill(
                status=409,
                content_type="application/json",
                body='{"detail":"Application source anchor is corrupt"}',
            ),
        )
        writeup_failure.goto(url)
        writeup_failure.get_by_role(
            "heading",
            name="Start with the evidence, then widen the view",
        ).wait_for()
        writeup_failure.get_by_role("tab", name="Write-up").click()
        _assert_contains(
            writeup_failure,
            "#matrixContent",
            "Application source anchor is corrupt",
        )
        writeup_failure.close()

        stale_subjects = _new_local_page(
            browser,
            viewport={"width": 1280, "height": 900},
            errors=errors,
        )
        def reject_subject_save(route):
            if route.request.method == "PUT":
                route.fulfill(
                    status=409,
                    content_type="application/json",
                    body='{"detail":"Analysis-subject configuration digest is stale"}',
                )
            else:
                route.continue_()
        stale_subjects.route("**/analysis-subjects", reject_subject_save)
        stale_subjects.goto(url)
        stale_subjects.get_by_role(
            "heading",
            name="Start with the evidence, then widen the view",
        ).wait_for()
        stale_subjects.get_by_role("tab", name="Cases & Attributes").click()
        stale_subjects.get_by_role(
            "button",
            name="Save complete configuration",
        ).click()
        _assert_contains(
            stale_subjects,
            "#analysisSubjectsStatus",
            "configuration digest is stale",
        )
        stale_subjects.screenshot(
            path=artifact_dir / "desktop-stale-case-save.png",
            full_page=True,
        )
        stale_subjects.close()

        graph_counts = {}
        for view in [
            "Code Hierarchy",
            "Code Network",
            "Entity Map",
            "Claim Graph",
        ]:
            desktop.get_by_role("tab", name=view).click()
            desktop.locator("#cy canvas").first.wait_for()
            counts = desktop.evaluate(
                "() => ({nodes: cy.nodes().length, edges: cy.edges().length})"
            )
            if counts["nodes"] <= 1 or counts["edges"] <= 0:
                raise AssertionError(f"{view} is unexpectedly sparse: {counts}")
            graph_counts[view] = counts
            desktop.screenshot(
                path=artifact_dir
                / f"desktop-{view.lower().replace(' ', '-')}.png",
                full_page=True,
            )

        mobile = _new_local_page(
            browser,
            viewport={"width": 390, "height": 844},
            errors=errors,
        )
        mobile.goto(url)
        mobile.get_by_role(
            "heading",
            name="Start with the evidence, then widen the view",
        ).wait_for()
        overflow = mobile.evaluate(
            "() => document.documentElement.scrollWidth "
            "- document.documentElement.clientWidth"
        )
        if overflow > 1:
            raise AssertionError(f"Mobile page overflows horizontally by {overflow}px")
        mobile_accessibility_issues = _accessibility_issues(mobile)
        if mobile_accessibility_issues:
            raise AssertionError(
                "Mobile accessibility scan failed: "
                + "; ".join(mobile_accessibility_issues)
            )
        mobile.get_by_role("tab", name="Walkthrough").focus()
        mobile.keyboard.press("ArrowRight")
        expect(
            mobile.get_by_role("tab", name="Write-up")
        ).to_have_attribute("aria-selected", "true")
        mobile.get_by_role(
            "heading",
            name="Sourced Analysis — Reviewer Demo: Shift Coordination",
        ).wait_for()
        writeup_overflow = mobile.evaluate(
            "() => document.documentElement.scrollWidth "
            "- document.documentElement.clientWidth"
        )
        if writeup_overflow > 1:
            raise AssertionError(
                f"Mobile write-up view overflows horizontally by {writeup_overflow}px"
            )
        mobile.screenshot(
            path=artifact_dir / "mobile-sourced-writeup.png",
            full_page=True,
        )
        mobile.get_by_role("tab", name="Evidence Matrix").click()
        mobile.locator(".matrix-table").wait_for()
        mobile.get_by_role("tab", name="Saved Queries").click()
        mobile.get_by_role("heading", name="Create a query").wait_for()
        query_overflow = mobile.evaluate(
            "() => document.documentElement.scrollWidth "
            "- document.documentElement.clientWidth"
        )
        if query_overflow > 1:
            raise AssertionError(
                f"Mobile saved-query view overflows horizontally by {query_overflow}px"
            )
        mobile.screenshot(
            path=artifact_dir / "mobile-saved-queries.png",
            full_page=True,
        )
        mobile.get_by_role("tab", name="Cases & Attributes").click()
        mobile.get_by_role("heading", name="Cases & Attributes").wait_for()
        cases_overflow = mobile.evaluate(
            "() => document.documentElement.scrollWidth "
            "- document.documentElement.clientWidth"
        )
        if cases_overflow > 1:
            raise AssertionError(
                f"Mobile cases view overflows horizontally by {cases_overflow}px"
            )
        mobile.get_by_role("button", name="Run comparison").click()
        mobile.get_by_role("heading", name="Comparison result").wait_for()
        _assert_contains(mobile, "#attributeComparisonResult", "2 / 2")
        _assert_contains(mobile, "#attributeComparisonResult", "1 / 2")
        mobile.locator("[data-attribute-group]").nth(1).click()
        mobile.get_by_role("heading", name="Exact group evidence").wait_for()
        _assert_contains(mobile, "#attributeComparisonResult", "case-morgan")
        mobile.screenshot(
            path=artifact_dir / "mobile-case-comparison.png",
            full_page=True,
        )
        mobile.get_by_role("tab", name="Source Sequence").click()
        mobile.get_by_role(
            "heading",
            name="Follow evidence through one source",
        ).wait_for()
        expect(mobile.locator(".sequence-event")).to_have_count(3)
        sequence_overflow = mobile.evaluate(
            "() => document.documentElement.scrollWidth "
            "- document.documentElement.clientWidth"
        )
        if sequence_overflow > 1:
            raise AssertionError(
                "Mobile source-sequence view overflows horizontally by "
                f"{sequence_overflow}px"
            )
        mobile.locator(".sequence-event").nth(2).click()
        _assert_contains(mobile, "#evidenceDrawer", "A_FALLBACK_AVERY")
        evidence_overflow = mobile.evaluate(
            "() => document.documentElement.scrollWidth "
            "- document.documentElement.clientWidth"
        )
        if evidence_overflow > 1:
            raise AssertionError(
                "Mobile sequence evidence overflows horizontally by "
                f"{evidence_overflow}px"
            )
        mobile.evaluate("window.scrollTo(0, 0)")
        mobile.screenshot(
            path=artifact_dir / "mobile-source-sequence.png",
            full_page=True,
        )

        missing = _new_local_page(
            browser,
            viewport={"width": 1280, "height": 900},
            errors=errors,
        )
        missing_response = missing.goto(missing_url)
        if missing_response is None or missing_response.status != 404:
            raise AssertionError("Missing-project route did not return HTTP 404")
        missing.get_by_role(
            "heading",
            name="Analysis workspace unavailable",
        ).wait_for()
        _assert_contains(missing, "main", "Project not found")

        partial = _new_local_page(
            browser,
            viewport={"width": 1280, "height": 900},
            errors=errors,
        )
        partial.route(
            "**/projects/reviewer-demo/graph/entities",
            lambda route: route.fulfill(
                status=503,
                content_type="application/json",
                body='{"detail":"Entity fixture intentionally unavailable"}',
            ),
        )
        partial.goto(url)
        partial.get_by_role(
            "heading",
            name="Start with the evidence, then widen the view",
        ).wait_for()
        partial.get_by_role("tab", name="Entity Map").click()
        partial.get_by_role("heading", name="Could not load entity map").wait_for()
        _assert_contains(partial, "#cy", "Entity fixture intentionally unavailable")
        partial.screenshot(
            path=artifact_dir / "desktop-partial-endpoint-error.png",
            full_page=True,
        )
        browser.close()

    if errors:
        raise AssertionError("Browser/runtime errors:\n" + "\n".join(errors))
    result = {
        "url": url,
        "browser": f"Chromium {browser.version}",
        "desktop_viewport": [1280, 900],
        "mobile_viewport": [390, 844],
        "graph_counts": graph_counts,
        "artifacts": str(artifact_dir),
        "initial_load_seconds": round(initial_load_seconds, 6),
        "network_policy": "local_only",
        "status": "passed",
    }
    print(json.dumps(result, indent=2, sort_keys=True))
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--url",
        default="http://127.0.0.1:8014/graph/reviewer-demo",
    )
    parser.add_argument(
        "--artifact-dir",
        type=Path,
        default=Path("test_output/ui_verification"),
    )
    args = parser.parse_args()
    verify(args.url, args.artifact_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
