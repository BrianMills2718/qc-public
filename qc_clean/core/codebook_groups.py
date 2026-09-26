"""Fail-loud mutually-exclusive codebook group configuration."""

from qc_clean.schemas.domain import MutuallyExclusiveGroupsRequest, ProjectState


def set_mutually_exclusive_groups(state: ProjectState, request: MutuallyExclusiveGroupsRequest):
    active_ids = {code.id for code in state.codebook.codes if not code.deprecated}
    group_ids = [group.id for group in request.groups]
    if len(set(group_ids)) != len(group_ids):
        raise ValueError("Mutually exclusive group IDs must be unique")
    unknown = sorted({code_id for group in request.groups for code_id in group.code_ids} - active_ids)
    if unknown:
        raise ValueError("Mutually exclusive groups reference unknown/deprecated codes: " + ", ".join(unknown))
    if state.codebook.mutually_exclusive_groups == request.groups:
        return state.codebook.mutually_exclusive_groups
    state.codebook_history.append(state.codebook.model_copy(deep=True))
    state.codebook.mutually_exclusive_groups = list(request.groups)
    state.codebook.version += 1
    state.stale_recode_required = bool(state.code_applications)
    return state.codebook.mutually_exclusive_groups
