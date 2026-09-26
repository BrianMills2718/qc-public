#!/usr/bin/env python3
"""Build a new public package with participant-only primary evidence."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import shutil
from pathlib import Path

from qc_clean.core.case_profiles import (
    CaseProfilePackage,
    prune_case_profile_references,
)
from qc_clean.core.public_demo import (
    PublicExampleManifest,
    load_public_example,
    verify_public_example,
)
from qc_clean.core.source_roles import (
    project_target_speaker_evidence,
    rebuild_application_dependent_derivations,
)


def _json_bytes(payload: object) -> bytes:
    return (
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")


def _write_gzip(path: Path, payload: bytes) -> None:
    with path.open("wb") as stream:
        with gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0) as archive:
            archive.write(payload)


def _target_speakers(state) -> dict[str, list[str]]:
    targets = {}
    for document in state.corpus.documents:
        participant_id = document.metadata.get("source_participant_id", "")
        if not participant_id.startswith("A") or not participant_id[1:].isdigit():
            raise ValueError(
                f"Document {document.id} lacks an Open Science participant ID"
            )
        targets[document.id] = [f"Interviewee {participant_id[1:]}"]
    return targets


def rebuild(source: Path, output: Path) -> dict[str, object]:
    if output.exists():
        raise ValueError(f"Refusing to overwrite output package: {output}")
    manifest, state = load_public_example(source)
    targets = _target_speakers(state)
    projected, source_role_audit = project_target_speaker_evidence(
        state,
        target_speakers_by_document=targets,
    )
    rebuilt = rebuild_application_dependent_derivations(
        projected,
        target_speakers_by_document=targets,
        audit=source_role_audit,
    )

    case_package = CaseProfilePackage.model_validate_json(
        (source / "case_profiles.json").read_bytes()
    )
    case_package, case_prune_audit = prune_case_profile_references(
        case_package, rebuilt
    )

    output.mkdir(parents=True)
    state_payload = _json_bytes(rebuilt.model_dump(mode="json"))
    _write_gzip(output / "project_state.json.gz", state_payload)
    case_payload = _json_bytes(case_package.model_dump(mode="json"))
    (output / "case_profiles.json").write_bytes(case_payload)
    audit_payload = _json_bytes({
        "schema_version": 1,
        "source_role_projection": source_role_audit.model_dump(mode="json"),
        "case_profile_reference_pruning": case_prune_audit.model_dump(mode="json"),
    })
    (output / "source_role_audit.json").write_bytes(audit_payload)
    if (source / "ATTRIBUTION.md").is_file():
        shutil.copy2(source / "ATTRIBUTION.md", output / "ATTRIBUTION.md")

    corrected_manifest = PublicExampleManifest(
        schema_version=3,
        title=manifest.title,
        source_basis=manifest.source_basis,
        state_sha256=hashlib.sha256(state_payload).hexdigest(),
        claim_boundary=manifest.claim_boundary,
        case_profiles_path="case_profiles.json",
        case_profiles_sha256=hashlib.sha256(case_payload).hexdigest(),
        source_role_audit_path="source_role_audit.json",
        source_role_audit_sha256=hashlib.sha256(audit_payload).hexdigest(),
    )
    (output / "public_example.json").write_bytes(
        _json_bytes(corrected_manifest.model_dump(mode="json"))
    )
    verification = verify_public_example(output)
    return {
        "manifest": corrected_manifest.model_dump(mode="json"),
        "source_role_audit": source_role_audit.model_dump(mode="json"),
        "case_profile_reference_pruning": case_prune_audit.model_dump(mode="json"),
        "verification": verification.model_dump(mode="json"),
        "invalidated_until_regenerated": [
            "evidence_audit.json",
            "research_report.json",
            "public_comparison.json",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(rebuild(args.source.resolve(), args.output.resolve()), indent=2))


if __name__ == "__main__":
    main()
