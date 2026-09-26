"""Read-only codebook version and stale-application impact readouts."""

from qc_clean.schemas.domain import Codebook, ProjectState


def codebook_version_diff(state: ProjectState, from_version: int) -> dict:
    """Compare one persisted historical codebook to the active codebook."""
    previous = next((item for item in state.codebook_history if item.version == from_version), None)
    if previous is None:
        raise ValueError(f"Codebook history does not contain version {from_version}")
    current = state.codebook
    before, after = {code.id: code for code in previous.codes}, {code.id: code for code in current.codes}
    changed = []
    for code_id in sorted(set(before).intersection(after)):
        fields = [
            field for field in ("name", "description", "definition", "parent_id", "level", "deprecated")
            if getattr(before[code_id], field) != getattr(after[code_id], field)
        ]
        if fields:
            changed.append({"code_id": code_id, "changed_fields": fields})
    stale = [
        app for app in state.code_applications
        if app.codebook_version != current.version
    ]
    stale_by_code = {}
    for app in stale:
        stale_by_code[app.code_id] = stale_by_code.get(app.code_id, 0) + 1
    return {
        "from_version": previous.version,
        "to_version": current.version,
        "added_code_ids": sorted(set(after) - set(before)),
        "removed_code_ids": sorted(set(before) - set(after)),
        "changed_codes": changed,
        "stale_recode_required": state.stale_recode_required,
        "stale_application_count": len(stale),
        "stale_application_count_by_code": dict(sorted(stale_by_code.items())),
        "note": "Diff is structural and stale-impact accounting; it does not recode or alter applications.",
    }


def available_codebook_versions(state: ProjectState) -> list[int]:
    """Return persisted historical version identities in ascending order."""
    return sorted({item.version for item in state.codebook_history})
