#!/usr/bin/env python3
"""Run only the narrow public QC demo surface."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qc_clean.core.public_demo import (
    GuestBudgetLedger,
    GuestRequestRateLimiter,
    GuestSessionStore,
    PublicDemoPolicy,
    verify_public_example,
)
from qc_clean.plugins.api.api_server import QCAPIServer


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8014)
    return parser.parse_args()


def _require_runtime_configuration(policy: PublicDemoPolicy) -> None:
    missing = [
        name
        for name in ("QC_PUBLIC_EXAMPLE_DIR", "QC_PUBLIC_GUEST_DIR")
        if not os.getenv(name)
    ]
    if policy.live_analysis_enabled and not os.getenv("OPENROUTER_API_KEY"):
        missing.append("OPENROUTER_API_KEY")
    if policy.live_analysis_enabled and not os.getenv("QC_PUBLIC_RATE_SECRET"):
        missing.append("QC_PUBLIC_RATE_SECRET")
    if missing:
        raise SystemExit(
            "Public demo configuration is incomplete; missing: "
            + ", ".join(missing)
        )
    example_root = Path(os.environ["QC_PUBLIC_EXAMPLE_DIR"])
    guest_root = Path(os.environ["QC_PUBLIC_GUEST_DIR"])
    verify_public_example(example_root)
    GuestSessionStore(guest_root, policy)
    GuestBudgetLedger(guest_root / "guest_budget.sqlite3")
    if policy.live_analysis_enabled:
        GuestRequestRateLimiter(
            guest_root / "guest_requests.sqlite3",
            os.environ["QC_PUBLIC_RATE_SECRET"],
        )


async def _run(host: str, port: int) -> None:
    policy = PublicDemoPolicy.from_environment()
    _require_runtime_configuration(policy)
    secure_cookie = os.getenv("QC_PUBLIC_COOKIE_SECURE", "false").lower()
    if secure_cookie not in {"true", "false"}:
        raise SystemExit("QC_PUBLIC_COOKIE_SECURE must be 'true' or 'false'")
    server = QCAPIServer(
        {
            "public_demo_enabled": True,
            "enable_docs": False,
            "public_cookie_secure": secure_cookie == "true",
            "public_trust_forwarded_for": os.getenv(
                "QC_PUBLIC_TRUST_FORWARDED_FOR", "false"
            ).lower()
            == "true",
        }
    )
    started = await server.start_server(host, port)
    if not started:
        raise SystemExit("Public demo server failed to start")


if __name__ == "__main__":
    arguments = _arguments()
    try:
        asyncio.run(_run(arguments.host, arguments.port))
    except KeyboardInterrupt:
        pass
