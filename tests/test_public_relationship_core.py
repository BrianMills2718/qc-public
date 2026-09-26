from __future__ import annotations

from pathlib import Path
import shutil

import pytest

from qc_clean.core.public_demo import (
    PublicExampleError,
    load_public_relationship_evidence_audit,
)
from qc_clean.core.public_relationship_core import PublicRelationshipCorePackage


def _packaged_example() -> Path:
    return Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"


def test_packaged_relationship_core_is_complete_and_semantically_typed() -> None:
    package_root = _packaged_example()
    package = PublicRelationshipCorePackage.model_validate_json(
        (package_root / "relationship_core.json").read_bytes()
    )
    read = load_public_relationship_evidence_audit(package_root)

    assert len(package.relationships) == len(read.relationships) == 35
    assert {item.analytic_role for item in read.relationships} == {
        "mechanism",
        "qualification",
        "tension",
        "contextual_variation",
    }
    assert {index for item in read.relationships for index in item.research_question_indices} == {
        1,
        2,
        3,
    }
    assert all(item.relationship_label for item in read.relationships)
    assert all(item.selection_reason for item in read.relationships)
    assert all(item.supporting_passage_count > 0 for item in read.relationships)
    assert sum(item.supporting_passage_count for item in read.relationships) == 655
    assert sum(
        row.passage_count
        for item in read.relationships
        for row in item.dispositions
        if row.disposition == "qualifying"
    ) == 698
    assert sum(
        row.passage_count
        for item in read.relationships
        for row in item.dispositions
        if row.disposition == "contradictory"
    ) == 42


def test_packaged_relationship_core_fails_closed_on_artifact_tamper(
    tmp_path: Path,
) -> None:
    package_root = tmp_path / "example"
    shutil.copytree(_packaged_example(), package_root)
    (package_root / "relationship_core.json").write_text("{}\n", encoding="utf-8")

    with pytest.raises(PublicExampleError, match="relationship core hash mismatch"):
        load_public_relationship_evidence_audit(package_root)
