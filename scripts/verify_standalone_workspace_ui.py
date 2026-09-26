#!/usr/bin/env python3
"""Verify the shareable workspace entry, walkthrough, and sample-start controls."""

from __future__ import annotations

import argparse

from playwright.sync_api import sync_playwright


def verify(base_url: str) -> None:
    errors: list[str] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.on(
            "console",
            lambda message: errors.append(f"console: {message.text}")
            if message.type == "error"
            else None,
        )
        page.on("requestfailed", lambda request: errors.append(f"request: {request.url}"))
        page.goto(f"{base_url.rstrip('/')}/workspace", wait_until="networkidle")
        page.get_by_role("link", name="Explore the completed analysis").click()
        page.wait_for_url("**/graph/1e50b623-1598-40aa-884a-abcbb56df01f?view=walkthrough")
        if page.get_by_text("Walkthrough").count() == 0:
            raise AssertionError("Walkthrough page did not render its walkthrough control")
        page.goto(f"{base_url.rstrip('/')}/workspace", wait_until="networkidle")
        page.get_by_role("link", name="Methodology").first.click()
        page.wait_for_url("**/workspace/methodology")
        executive_summary = page.get_by_role("heading", name="Executive summary")
        executive_summary.wait_for(state="visible")
        if executive_summary.count() != 1:
            raise AssertionError("Methodology page did not render its executive summary")
        page.locator(".term-help").first.focus()
        if page.locator(".term-help:focus").count() != 1:
            raise AssertionError("Contextual methodology help was not keyboard focusable")
        page.goto(f"{base_url.rstrip('/')}/workspace/walkthrough/your-analysis")
        page.wait_for_url("**/workspace/new#before-you-start")
        if page.get_by_role("heading", name="Before you start").count() != 1:
            raise AssertionError("Integrated own-analysis guidance did not render")
        if page.get_by_role("heading", name="Questions before starting").count() != 1:
            raise AssertionError("Integrated start FAQ did not render")
        page.locator(".start .term-help").first.focus()
        if page.locator(".start .term-help:focus").count() != 1:
            raise AssertionError("Start-form contextual help was not keyboard focusable")
        page.get_by_role("button", name="Use this sample").first.click()
        if page.locator("#submit").inner_text() != "Start selected sample analysis":
            raise AssertionError("Sample selection did not prepare the analysis form")
        if page.locator("#documents").count() != 1:
            raise AssertionError("Custom document upload control is missing")
        browser.close()
    if errors:
        raise AssertionError("Browser errors:\n" + "\n".join(errors))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    args = parser.parse_args()
    verify(args.base_url)
    print("standalone workspace continuity: passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
