#!/usr/bin/env python3
"""Verify the Open Science interview-comparator's Manuscript and Human Comparison tabs."""

from __future__ import annotations

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

PROJECT_ID = "open-science-interview-comparator-v1"


def verify(base_url: str, artifact_dir: Path) -> None:
    artifact_dir.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.on(
            "console",
            lambda message: errors.append(f"console: {message.text}")
            if message.type == "error"
            else None,
        )
        page.on("requestfailed", lambda request: errors.append(f"request: {request.url}"))
        page.on(
            "response",
            lambda response: errors.append(f"response: {response.status} {response.url}")
            if response.status >= 400
            else None,
        )

        page.goto(f"{base_url.rstrip('/')}/graph/{PROJECT_ID}", wait_until="networkidle")

        page.get_by_role("tab", name="Manuscript/Paper").click()
        page.get_by_text("Analysis manuscript").wait_for(state="visible")
        if page.locator("#matrixContent").inner_text().strip() == "":
            raise AssertionError("Manuscript tab rendered no content")
        page.screenshot(path=artifact_dir / "comparator-manuscript.png", full_page=True)

        page.get_by_role("tab", name="Human Comparison").click()
        page.get_by_role(
            "heading", name="Blind judge comparison vs. human coding"
        ).wait_for(state="visible")
        if page.get_by_text("Bounded conclusion:").count() == 0:
            raise AssertionError("Human comparison tab did not render the bounded conclusion")
        page.screenshot(path=artifact_dir / "comparator-human-comparison.png", full_page=True)

        browser.close()

    if errors:
        raise AssertionError("Browser/runtime errors:\n" + "\n".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument(
        "--artifact-dir",
        type=Path,
        default=Path("test_output/open_science_comparator_tabs_ui"),
    )
    args = parser.parse_args()
    verify(args.base_url, args.artifact_dir)
    print("open science comparator tabs: passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
