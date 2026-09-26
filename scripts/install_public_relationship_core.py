#!/usr/bin/env python3
"""Build and install the audited relationship core into a public example package."""

from __future__ import annotations

import argparse
from pathlib import Path

from qc_clean.core.public_demo import (
    load_public_example,
    write_public_relationship_core_package,
)
from qc_clean.core.public_relationship_core import (
    build_public_relationship_core_package,
)
from qc_clean.core.relationship_consolidation import RelationshipConsolidationCheckpoint
from qc_clean.core.relationship_core import RelationshipCoreCheckpoint
from qc_clean.core.relationship_core_audit import CoreRelationshipAuditPackage
from qc_clean.core.relationship_discovery import RelationshipDiscoveryCheckpoint


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Install a validated, hash-bound public relationship core"
    )
    parser.add_argument("package_root", type=Path)
    parser.add_argument("discovery_checkpoint", type=Path)
    parser.add_argument("consolidation_checkpoint", type=Path)
    parser.add_argument("core_checkpoint", type=Path)
    parser.add_argument("core_audit_checkpoint", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    _, state = load_public_example(args.package_root)
    discovery = RelationshipDiscoveryCheckpoint.model_validate_json(
        args.discovery_checkpoint.read_bytes()
    )
    consolidation = RelationshipConsolidationCheckpoint.model_validate_json(
        args.consolidation_checkpoint.read_bytes()
    )
    core = RelationshipCoreCheckpoint.model_validate_json(
        args.core_checkpoint.read_bytes()
    )
    audit = CoreRelationshipAuditPackage.model_validate_json(
        args.core_audit_checkpoint.read_bytes()
    )
    package = build_public_relationship_core_package(
        state, discovery, consolidation, core, audit
    )
    read = write_public_relationship_core_package(args.package_root, package)
    print(
        f"Installed {len(read.relationships)} audited core relationships "
        f"from {read.model_name} ({read.reasoning_effort} reasoning)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
