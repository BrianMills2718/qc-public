from __future__ import annotations

import sys

import pytest

import qc_cli
from qc_clean.core.xai_fungi_token_cost_attribution import (
    CallAttribution,
    _attributed_data_block,
    _boundary_token_counts,
    _fit_application_prices,
)
from scripts import (
    build_xai_fungi_token_cost_attribution as build_script,
    verify_xai_fungi_token_cost_attribution as verify_script,
)


def test_attributed_data_block_reconstructs_multiline_payload() -> None:
    fragments = [
        ("primary_text", "alpha\n"),
        ("unit_structure", "\ntext="),
        ("context_text", "beta\ngamma"),
    ]
    result = _attributed_data_block(
        "Example",
        fragments,
        wrapper_section="unit_structure",
    )
    rendered = "".join(text for _, text in result)
    assert "DATA> alpha\nDATA> \nDATA> text=beta\nDATA> gamma" in rendered
    counts = _boundary_token_counts(result)
    assert sum(counts.values()) > 0
    assert counts["primary_text"] > 0
    assert counts["context_text"] > 0


def _call(prompt: int, completion: int, cost: float) -> CallAttribution:
    return CallAttribution(
        task="qualitative_coding.xai_fungi.coverage_application",
        model="openrouter/openai/gpt-5.6-luna",
        prompt_sha256="a" * 64,
        response_sha256="b" * 64,
        prompt_characters=100,
        response_characters=20,
        provider_prompt_tokens=prompt,
        provider_completion_tokens=completion,
        provider_total_tokens=prompt + completion,
        provider_cost_usd=cost,
        tokenizer_request_tokens=prompt,
        tokenizer_prompt_residual=0,
        visible_response_tokens=min(10, completion),
        unobserved_completion_tokens=max(0, completion - 10),
    )


def test_price_fit_recovers_linear_rates() -> None:
    calls = [
        _call(10_000, 2_000, 10_000 / 1_000_000 * 1.25 + 2_000 / 1_000_000 * 6),
        _call(20_000, 1_000, 20_000 / 1_000_000 * 1.25 + 1_000 / 1_000_000 * 6),
        _call(8_000, 3_000, 8_000 / 1_000_000 * 1.25 + 3_000 / 1_000_000 * 6),
    ]
    result = _fit_application_prices(calls)
    assert result.input_usd_per_million_tokens == pytest.approx(1.25)
    assert result.output_usd_per_million_tokens == pytest.approx(6.0)
    assert result.maximum_absolute_call_residual_usd < 1e-12


def test_price_fit_rejects_non_linear_costs() -> None:
    calls = [
        _call(10_000, 2_000, 0.1),
        _call(20_000, 1_000, 0.2),
        _call(8_000, 3_000, 0.9),
    ]
    with pytest.raises(ValueError, match="stable linear"):
        _fit_application_prices(calls)


def test_visible_completion_must_not_exceed_provider() -> None:
    with pytest.raises(ValueError):
        CallAttribution(
            task="qualitative_coding.xai_fungi.coverage_application",
            model="openrouter/openai/gpt-5.6-luna",
            prompt_sha256="a" * 64,
            response_sha256="b" * 64,
            prompt_characters=1,
            response_characters=1,
            provider_prompt_tokens=1,
            provider_completion_tokens=1,
            provider_total_tokens=2,
            provider_cost_usd=0,
            tokenizer_request_tokens=1,
            tokenizer_prompt_residual=0,
            visible_response_tokens=2,
            unobserved_completion_tokens=0,
        )


@pytest.mark.parametrize(
    ("script_module", "command", "expected"),
    [
        (
            build_script,
            [
                "build-xai-fungi-token-cost-attribution",
                "source",
                "preflight",
                "system",
                "comparison",
                "inference",
                "semantic",
                "database",
                "output",
            ],
            [
                "source",
                "preflight",
                "system",
                "comparison",
                "inference",
                "semantic",
                "database",
                "output",
            ],
        ),
        (
            verify_script,
            [
                "verify-xai-fungi-token-cost-attribution",
                "bundle",
                "source",
                "preflight",
                "system",
                "comparison",
                "inference",
                "semantic",
                "database",
            ],
            [
                "bundle",
                "source",
                "preflight",
                "system",
                "comparison",
                "inference",
                "semantic",
                "database",
            ],
        ),
    ],
)
def test_qc_cli_forwards_plan292_arguments(
    monkeypatch, script_module, command, expected
) -> None:
    captured = {}

    def fake_main(argv):
        captured["argv"] = argv
        return 0

    monkeypatch.setattr(script_module, "main", fake_main)
    monkeypatch.setattr(sys, "argv", ["qc_cli.py", *command])
    assert qc_cli.main() == 0
    assert captured["argv"] == expected
