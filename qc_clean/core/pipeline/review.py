"""
Human review logic for the analysis pipeline.

Supports reviewing codes, code applications, and codebook modifications.
When codes are modified, creates a new codebook version and supports
re-coding the corpus with the refined codebook.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional

from pydantic import BaseModel, ValidationError

from qc_clean.schemas.domain import (
    AbductiveCandidateExplanation,
    AbductiveExplanationStatus,
    AnalyticClaim,
    ClaimAdjudicationStatus,
    ClaimRevision,
    Code,
    CodeApplication,
    CodeRelationship,
    DomainEntityRelationship,
    HumanReviewDecision,
    PipelineStatus,
    ProjectState,
    Provenance,
    ReviewAction,
    ReviewSummary,
)

logger = logging.getLogger(__name__)


def _revalidate(model: BaseModel) -> None:
    """Re-run this model's Pydantic validators after a raw ``setattr`` mutation.

    ``setattr`` on a Pydantic model does not re-run field/model validators, so
    a review edit could otherwise write an out-of-range or wrong-type value
    that only surfaces as a `ValidationError` the next time the persisted
    `ProjectState` is loaded, by which point the write has already happened.
    Reject the edit immediately instead.
    """
    try:
        type(model).model_validate(model.model_dump())
    except ValidationError as exc:
        raise ValueError(f"Invalid modification for {type(model).__name__}: {exc}") from exc


def _normalize_code_hierarchy(codes: List[Code]) -> None:
    """Validate one rooted code forest and derive levels deterministically."""
    by_id = {code.id: code for code in codes}
    if len(by_id) != len(codes):
        raise ValueError("Code hierarchy contains duplicate IDs")
    for code in codes:
        if code.parent_id == code.id:
            raise ValueError("A code cannot be its own parent")
        if code.parent_id is not None and code.parent_id not in by_id:
            raise ValueError(f"Code parent does not exist: {code.parent_id}")
    visiting, levels = set(), {}

    def level_for(code: Code) -> int:
        if code.id in levels:
            return levels[code.id]
        if code.id in visiting:
            raise ValueError("Code hierarchy contains a cycle")
        visiting.add(code.id)
        level = 0 if code.parent_id is None else level_for(by_id[code.parent_id]) + 1
        visiting.remove(code.id)
        levels[code.id] = level
        return level

    for code in codes:
        code.level = level_for(code)


def _descendant_code_ids(codes: List[Code], code_id: str) -> set[str]:
    children_by_parent: Dict[str, List[str]] = {}
    for code in codes:
        if code.parent_id is not None:
            children_by_parent.setdefault(code.parent_id, []).append(code.id)
    descendants, pending = set(), list(children_by_parent.get(code_id, []))
    while pending:
        child_id = pending.pop()
        if child_id in descendants:
            continue
        descendants.add(child_id)
        pending.extend(children_by_parent.get(child_id, []))
    return descendants


class ReviewManager:
    """Manage human review of analysis artifacts."""

    def __init__(self, state: ProjectState):
        self.state = state

    # ------------------------------------------------------------------
    # Query pending items
    # ------------------------------------------------------------------

    def get_pending_codes(self) -> List[Code]:
        """Get all codes in the current codebook for review."""
        return list(self.state.codebook.codes)

    def get_pending_applications(self, code_id: Optional[str] = None) -> List[CodeApplication]:
        """Get code applications for review, optionally filtered by code."""
        if code_id:
            return [a for a in self.state.code_applications if a.code_id == code_id]
        return list(self.state.code_applications)

    def get_pending_claims(self) -> List[AnalyticClaim]:
        """Get all analytic claims available for review."""
        return list(self.state.claims)

    def get_pending_relationships(self) -> List[Dict]:
        """Get code and entity relationships available for review."""
        code_names = {code.id: code.name for code in self.state.codebook.codes}
        entity_names = {entity.id: entity.name for entity in self.state.entities}
        rows: List[Dict] = []

        for rel in self.state.code_relationships:
            rows.append({
                "target_type": "code_relationship",
                "relationship_family": "code",
                "id": rel.id,
                "source_id": rel.source_code_id,
                "target_id": rel.target_code_id,
                "source_name": code_names.get(rel.source_code_id, rel.source_code_id),
                "target_name": code_names.get(rel.target_code_id, rel.target_code_id),
                "relationship_type": rel.relationship_type,
                "strength": rel.strength,
                "evidence": list(rel.evidence),
                "evidence_count": len(rel.evidence),
                "conditions": list(rel.conditions),
                "consequences": list(rel.consequences),
            })

        for rel in self.state.entity_relationships:
            rows.append({
                "target_type": "entity_relationship",
                "relationship_family": "entity",
                "id": rel.id,
                "source_id": rel.entity_1_id,
                "target_id": rel.entity_2_id,
                "source_name": entity_names.get(rel.entity_1_id, rel.entity_1_id),
                "target_name": entity_names.get(rel.entity_2_id, rel.entity_2_id),
                "relationship_type": rel.relationship_type,
                "strength": rel.strength,
                "evidence": list(rel.supporting_evidence),
                "evidence_count": len(rel.supporting_evidence),
            })

        return rows

    def get_pending_abductive_candidates(self) -> List[Dict]:
        """Get provisional abductive candidates available for review."""
        rows: List[Dict] = []
        for candidate in self.state.abductive_explanations:
            rows.append({
                "target_type": "abductive_candidate",
                "id": candidate.id,
                "source_stage": candidate.source_stage,
                "source_pattern_ids": list(candidate.source_pattern_ids),
                "explanation_text": candidate.explanation_text,
                "mechanism_summary": candidate.mechanism_summary,
                "rival_explanations": list(candidate.rival_explanations),
                "observable_implications": list(candidate.observable_implications),
                "evidence_gaps": list(candidate.evidence_gaps),
                "confidence": candidate.confidence,
                "status": candidate.status.value,
                "created_by": candidate.created_by.value,
                "created_at": candidate.created_at,
            })
        return rows

    def is_target_reviewable(self, target_type: str, target_id: str) -> bool:
        """Return whether no active human decision closes this exact target."""
        return not any(
            decision.is_active
            and decision.target_type == target_type
            and decision.target_id == target_id
            for decision in self.state.review_decisions
        )

    def get_review_summary(self) -> ReviewSummary:
        """Summary of what's available for review."""
        active_decisions = sum(1 for decision in self.state.review_decisions if decision.is_active)
        return ReviewSummary(
            codes_count=len(self.state.codebook.codes),
            applications_count=len(self.state.code_applications),
            claims_count=len(self.state.claims),
            relationships_count=(
                len(self.state.code_relationships) + len(self.state.entity_relationships)
            ),
            abductive_candidates_count=len(self.state.abductive_explanations),
            existing_decisions=len(self.state.review_decisions),
            active_decisions=active_decisions,
            inactive_decisions=len(self.state.review_decisions) - active_decisions,
            pipeline_status=self.state.pipeline_status.value,
            current_phase=self.state.current_phase,
        )

    # ------------------------------------------------------------------
    # Apply decisions
    # ------------------------------------------------------------------

    def apply_decision(self, decision: HumanReviewDecision) -> None:
        """Apply a single review decision to the project state."""
        if decision.target_type == "code":
            self._apply_code_decision(decision)
        elif decision.target_type == "code_application":
            self._apply_application_decision(decision)
        elif decision.target_type == "codebook":
            self._apply_codebook_decision(decision)
        elif decision.target_type == "claim":
            self._apply_claim_decision(decision)
        elif decision.target_type == "code_relationship":
            self._apply_code_relationship_decision(decision)
        elif decision.target_type == "entity_relationship":
            self._apply_entity_relationship_decision(decision)
        elif decision.target_type == "abductive_candidate":
            self._apply_abductive_candidate_decision(decision)
        else:
            raise ValueError(
                f"Unknown target_type: '{decision.target_type}'. "
                "Must be 'code', 'code_application', 'codebook', 'claim', "
                "'code_relationship', 'entity_relationship', or 'abductive_candidate'."
            )

        self.state.review_decisions.append(decision)
        self.state.touch()

    def apply_decisions(self, decisions: List[HumanReviewDecision]) -> Dict:
        """Apply a batch of review decisions. Returns summary."""
        applied = 0
        for d in decisions:
            self.apply_decision(d)
            applied += 1
        return {"applied": applied}

    def approve_all_codes(self) -> Dict:
        """Approve all codes in the current codebook."""
        decisions = []
        for code in self.state.codebook.codes:
            d = HumanReviewDecision(
                target_type="code",
                target_id=code.id,
                action=ReviewAction.APPROVE,
                rationale="Bulk approved",
            )
            decisions.append(d)
        return self.apply_decisions(decisions)

    # ------------------------------------------------------------------
    # Resume pipeline
    # ------------------------------------------------------------------

    def can_resume(self) -> bool:
        """Check if the pipeline can be resumed after review."""
        return self.state.pipeline_status == PipelineStatus.PAUSED_FOR_REVIEW

    def prepare_for_resume(self) -> str:
        """
        Prepare state for pipeline resumption.

        Returns the phase name to resume from.
        """
        if not self.can_resume():
            raise ValueError(
                f"Cannot resume: pipeline is {self.state.pipeline_status.value}"
            )

        # Check if codebook was modified -- if so, bump version
        code_modifications = [
            d for d in self.state.review_decisions
            if d.target_type == "code" and d.action in (
                ReviewAction.MODIFY, ReviewAction.MERGE, ReviewAction.SPLIT,
                ReviewAction.REJECT, ReviewAction.CREATE, ReviewAction.DEPRECATE,
                ReviewAction.RESTORE,
            )
        ]
        if code_modifications:
            self._bump_codebook_version()

        resume_from = self.state.current_phase
        self.state.pipeline_status = PipelineStatus.RUNNING
        return resume_from

    # ------------------------------------------------------------------
    # Internal decision handlers
    # ------------------------------------------------------------------

    def _apply_code_decision(self, decision: HumanReviewDecision) -> None:
        action = decision.action
        code = self.state.codebook.get_code(decision.target_id)

        if action == ReviewAction.CREATE:
            if code is not None or not decision.new_value:
                raise ValueError("Create requires an unused target ID and code payload")
            payload = dict(decision.new_value)
            payload["id"] = decision.target_id
            new_code = Code(provenance=Provenance.HUMAN, **payload)
            candidate = [item.model_copy(deep=True) for item in self.state.codebook.codes] + [new_code]
            _normalize_code_hierarchy(candidate)
            self.state.codebook.codes = candidate
        elif action == ReviewAction.DEPRECATE:
            if code is None:
                raise ValueError("Code to deprecate was not found")
            code.deprecated = True
            code.provenance = Provenance.HUMAN
        elif action == ReviewAction.RESTORE:
            if code is None:
                raise ValueError("Code to restore was not found")
            code.deprecated = False
            code.provenance = Provenance.HUMAN
        elif action == ReviewAction.APPROVE:
            if code:
                code.provenance = Provenance.HUMAN
            logger.info("Approved code: %s", decision.target_id)

        elif action == ReviewAction.REJECT:
            if code:
                if any(c.parent_id == code.id for c in self.state.codebook.codes):
                    raise ValueError("Cannot reject a code with children; reparent them first")
                self.state.codebook.codes = [
                    c for c in self.state.codebook.codes if c.id != decision.target_id
                ]
                # Also remove related applications
                self.state.code_applications = [
                    a for a in self.state.code_applications if a.code_id != decision.target_id
                ]
            logger.info("Rejected code: %s", decision.target_id)

        elif action == ReviewAction.MODIFY:
            if code and decision.new_value:
                allowed = {"name", "description", "definition", "parent_id"}
                unknown = set(decision.new_value) - allowed
                if unknown:
                    raise ValueError("Unsupported code modification fields: " + ", ".join(sorted(unknown)))
                candidate = [item.model_copy(deep=True) for item in self.state.codebook.codes]
                updated = next(item for item in candidate if item.id == code.id)
                for key, value in decision.new_value.items():
                    setattr(updated, key, value)
                _revalidate(updated)
                _normalize_code_hierarchy(candidate)
                self.state.codebook.codes = candidate
                code = self.state.codebook.get_code(decision.target_id)
                code.provenance = Provenance.HUMAN
            logger.info("Modified code: %s", decision.target_id)

        elif action == ReviewAction.MERGE:
            # new_value should contain {"merge_into": "target_code_id"}
            if decision.new_value and "merge_into" in decision.new_value:
                merge_target = decision.new_value["merge_into"]
                # Validate merge target exists
                if code is None:
                    raise ValueError("Code to merge was not found")
                if merge_target == code.id:
                    raise ValueError("A code cannot merge into itself")
                if not self.state.codebook.get_code(merge_target):
                    raise ValueError(f"Merge target code does not exist: {merge_target}")
                if merge_target in _descendant_code_ids(self.state.codebook.codes, code.id):
                    raise ValueError("Cannot merge a code into one of its descendants")
                candidate = [
                    item.model_copy(deep=True)
                    for item in self.state.codebook.codes
                    if item.id != code.id
                ]
                for item in candidate:
                    if item.parent_id == code.id:
                        item.parent_id = merge_target
                _normalize_code_hierarchy(candidate)
                # Re-assign applications from source to target
                for app in self.state.code_applications:
                    if app.code_id == code.id:
                        app.code_id = merge_target
                # Remove the merged-away code
                self.state.codebook.codes = candidate
            else:
                raise ValueError("Merge requires merge_into")
            logger.info("Merged code %s", decision.target_id)

        elif action == ReviewAction.SPLIT:
            # new_value should contain {"new_codes": [{"id": ..., "name": ..., ...}]}
            if decision.new_value and "new_codes" in decision.new_value:
                if code is None:
                    raise ValueError("Code to split was not found")
                raw_new_codes = decision.new_value["new_codes"]
                if not isinstance(raw_new_codes, list) or len(raw_new_codes) < 2:
                    raise ValueError("Split requires at least two new codes")
                new_codes = [
                    Code(provenance=Provenance.HUMAN, parent_id=code.parent_id, **item)
                    for item in raw_new_codes
                ]
                new_ids = [item.id for item in new_codes]
                existing_ids = {item.id for item in self.state.codebook.codes}
                if len(set(new_ids)) != len(new_ids) or any(item_id in existing_ids for item_id in new_ids):
                    raise ValueError("Split code IDs must be new and unique")
                source_apps = [app for app in self.state.code_applications if app.code_id == code.id]
                assignments = decision.new_value.get("application_assignments")
                if not isinstance(assignments, dict) or set(assignments) != {app.id for app in source_apps}:
                    raise ValueError("Split requires an explicit assignment for every source application")
                if set(assignments.values()) - set(new_ids):
                    raise ValueError("Split application assignments must target a new split code")
                children = [item for item in self.state.codebook.codes if item.parent_id == code.id]
                child_assignments = decision.new_value.get("child_parent_assignments", {})
                if set(child_assignments) != {item.id for item in children}:
                    raise ValueError("Split requires an explicit parent assignment for every child code")
                if set(child_assignments.values()) - set(new_ids):
                    raise ValueError("Split child assignments must target a new split code")
                updated_codes = [item.model_copy(deep=True) for item in self.state.codebook.codes if item.id != code.id]
                for item in updated_codes:
                    if item.id in child_assignments:
                        item.parent_id = child_assignments[item.id]
                updated_codes.extend(new_codes)
                _normalize_code_hierarchy(updated_codes)
                for app in source_apps:
                    app.code_id = assignments[app.id]
                self.state.codebook.codes = updated_codes
            else:
                raise ValueError("Split requires new_codes and explicit redistribution")
            logger.info("Split code %s", decision.target_id)

    def _apply_application_decision(self, decision: HumanReviewDecision) -> None:
        if decision.action == ReviewAction.REJECT:
            self.state.code_applications = [
                a for a in self.state.code_applications if a.id != decision.target_id
            ]
            logger.info("Rejected application: %s", decision.target_id)
        elif decision.action == ReviewAction.APPROVE:
            for app in self.state.code_applications:
                if app.id == decision.target_id:
                    app.applied_by = Provenance.HUMAN
            logger.info("Approved application: %s", decision.target_id)
        elif decision.action == ReviewAction.MODIFY:
            if decision.new_value:
                allowed = {"speaker", "confidence"}
                unknown = set(decision.new_value) - allowed
                if unknown:
                    raise ValueError(
                        "Unsupported code_application modification fields: "
                        + ", ".join(sorted(unknown))
                    )
                app = next(
                    (a for a in self.state.code_applications if a.id == decision.target_id),
                    None,
                )
                if app is None:
                    raise ValueError(f"Code application not found: {decision.target_id}")
                trial = app.model_copy(deep=True)
                for key, value in decision.new_value.items():
                    setattr(trial, key, value)
                trial.applied_by = Provenance.HUMAN
                _revalidate(trial)
                for key, value in decision.new_value.items():
                    setattr(app, key, value)
                app.applied_by = Provenance.HUMAN
            logger.info("Modified application: %s", decision.target_id)
        else:
            raise ValueError(
                f"Action '{decision.action.value}' not supported for code_application targets. "
                f"Supported: approve, reject, modify."
            )

    def _apply_codebook_decision(self, decision: HumanReviewDecision) -> None:
        if decision.action == ReviewAction.APPROVE:
            for code in self.state.codebook.codes:
                code.provenance = Provenance.HUMAN
            logger.info("Codebook approved (all codes marked human-reviewed)")
        else:
            raise ValueError(
                f"Action '{decision.action.value}' not supported for codebook targets. "
                f"Supported: approve."
            )

    def _apply_claim_decision(self, decision: HumanReviewDecision) -> None:
        claim = self._get_claim(decision.target_id)
        if claim is None:
            raise ValueError(f"Claim not found: {decision.target_id}")

        if decision.action == ReviewAction.APPROVE:
            claim.adjudication_status = ClaimAdjudicationStatus.RETAINED
            claim.revision_history.append(ClaimRevision(
                actor=Provenance.HUMAN,
                action=decision.action.value,
                rationale=decision.rationale,
            ))
            logger.info("Approved claim: %s", decision.target_id)
        elif decision.action == ReviewAction.REJECT:
            claim.adjudication_status = ClaimAdjudicationStatus.WITHDRAWN
            claim.revision_history.append(ClaimRevision(
                actor=Provenance.HUMAN,
                action=decision.action.value,
                rationale=decision.rationale,
            ))
            logger.info("Rejected claim: %s", decision.target_id)
        elif decision.action == ReviewAction.MODIFY:
            previous_text = claim.claim_text
            if decision.new_value and "claim_text" in decision.new_value:
                claim.claim_text = str(decision.new_value["claim_text"])
            claim.adjudication_status = ClaimAdjudicationStatus.REVISED
            claim.revision_history.append(ClaimRevision(
                actor=Provenance.HUMAN,
                action=decision.action.value,
                rationale=decision.rationale,
                previous_claim_text=previous_text,
                new_claim_text=claim.claim_text,
            ))
            logger.info("Modified claim: %s", decision.target_id)
        else:
            raise ValueError(
                f"Action '{decision.action.value}' not supported for claim targets. "
                f"Supported: approve, reject, modify."
            )

    def _get_claim(self, claim_id: str) -> AnalyticClaim | None:
        """Return a claim by ID."""
        for claim in self.state.claims:
            if claim.id == claim_id:
                return claim
        return None

    def _apply_code_relationship_decision(self, decision: HumanReviewDecision) -> None:
        rel = self._get_code_relationship(decision.target_id)
        if rel is None:
            raise ValueError(f"Code relationship not found: {decision.target_id}")

        if decision.action == ReviewAction.APPROVE:
            logger.info("Approved code relationship: %s", decision.target_id)
        elif decision.action == ReviewAction.REJECT:
            self.state.code_relationships = [
                r for r in self.state.code_relationships if r.id != decision.target_id
            ]
            logger.info("Rejected code relationship: %s", decision.target_id)
        elif decision.action == ReviewAction.MODIFY:
            self._update_relationship_fields(
                rel,
                decision,
                allowed_fields={
                    "relationship_type",
                    "strength",
                    "evidence",
                    "conditions",
                    "consequences",
                },
                target_label="code_relationship",
            )
            logger.info("Modified code relationship: %s", decision.target_id)
        else:
            raise ValueError(
                f"Action '{decision.action.value}' not supported for code_relationship targets. "
                f"Supported: approve, reject, modify."
            )

    def _apply_entity_relationship_decision(self, decision: HumanReviewDecision) -> None:
        rel = self._get_entity_relationship(decision.target_id)
        if rel is None:
            raise ValueError(f"Entity relationship not found: {decision.target_id}")

        if decision.action == ReviewAction.APPROVE:
            logger.info("Approved entity relationship: %s", decision.target_id)
        elif decision.action == ReviewAction.REJECT:
            self.state.entity_relationships = [
                r for r in self.state.entity_relationships if r.id != decision.target_id
            ]
            logger.info("Rejected entity relationship: %s", decision.target_id)
        elif decision.action == ReviewAction.MODIFY:
            self._update_relationship_fields(
                rel,
                decision,
                allowed_fields={"relationship_type", "strength", "supporting_evidence"},
                target_label="entity_relationship",
            )
            logger.info("Modified entity relationship: %s", decision.target_id)
        else:
            raise ValueError(
                f"Action '{decision.action.value}' not supported for entity_relationship targets. "
                f"Supported: approve, reject, modify."
            )

    def _get_code_relationship(self, relationship_id: str) -> CodeRelationship | None:
        """Return a code relationship by ID."""
        for rel in self.state.code_relationships:
            if rel.id == relationship_id:
                return rel
        return None

    def _get_entity_relationship(
        self,
        relationship_id: str,
    ) -> DomainEntityRelationship | None:
        """Return an entity relationship by ID."""
        for rel in self.state.entity_relationships:
            if rel.id == relationship_id:
                return rel
        return None

    def _apply_abductive_candidate_decision(self, decision: HumanReviewDecision) -> None:
        candidate = self._get_abductive_candidate(decision.target_id)
        if candidate is None:
            raise ValueError(f"Abductive candidate not found: {decision.target_id}")

        if decision.action == ReviewAction.APPROVE:
            candidate.status = AbductiveExplanationStatus.NEEDS_EVIDENCE_REVIEW
            logger.info("Approved abductive candidate for evidence review: %s", decision.target_id)
        elif decision.action == ReviewAction.REJECT:
            candidate.status = AbductiveExplanationStatus.REJECTED
            logger.info("Rejected abductive candidate: %s", decision.target_id)
        elif decision.action == ReviewAction.MODIFY:
            self._update_abductive_candidate_fields(candidate, decision)
            logger.info("Modified abductive candidate: %s", decision.target_id)
        else:
            raise ValueError(
                f"Action '{decision.action.value}' not supported for abductive_candidate targets. "
                f"Supported: approve, reject, modify."
            )

    def _get_abductive_candidate(
        self,
        candidate_id: str,
    ) -> AbductiveCandidateExplanation | None:
        """Return an abductive candidate by ID."""
        for candidate in self.state.abductive_explanations:
            if candidate.id == candidate_id:
                return candidate
        return None

    def _update_abductive_candidate_fields(
        self,
        candidate: AbductiveCandidateExplanation,
        decision: HumanReviewDecision,
    ) -> None:
        """Apply an abductive-candidate modification after rejecting unknown fields."""
        if not decision.new_value:
            return

        allowed_fields = {
            "explanation_text",
            "mechanism_summary",
            "rival_explanations",
            "observable_implications",
            "evidence_gaps",
            "confidence",
            "status",
        }
        unknown_fields = sorted(set(decision.new_value) - allowed_fields)
        if unknown_fields:
            raise ValueError(
                "Unsupported fields for abductive_candidate modify: "
                f"{', '.join(unknown_fields)}"
            )

        trial = candidate.model_copy(deep=True)
        for key, value in decision.new_value.items():
            if key == "status":
                trial.status = AbductiveExplanationStatus(value)
            else:
                setattr(trial, key, value)
        _revalidate(trial)

        for key, value in decision.new_value.items():
            if key == "status":
                candidate.status = AbductiveExplanationStatus(value)
            else:
                setattr(candidate, key, value)

    def _update_relationship_fields(
        self,
        rel: CodeRelationship | DomainEntityRelationship,
        decision: HumanReviewDecision,
        *,
        allowed_fields: set[str],
        target_label: str,
    ) -> None:
        """Apply a relationship modification after rejecting unknown fields."""
        if not decision.new_value:
            return

        unknown_fields = sorted(set(decision.new_value) - allowed_fields)
        if unknown_fields:
            raise ValueError(
                f"Unsupported fields for {target_label} modify: {', '.join(unknown_fields)}"
            )

        trial = rel.model_copy(deep=True)
        for key, value in decision.new_value.items():
            setattr(trial, key, value)
        _revalidate(trial)

        for key, value in decision.new_value.items():
            setattr(rel, key, value)

    def _bump_codebook_version(self) -> None:
        """Save current codebook to history and create new version."""
        import copy
        old_codebook = copy.deepcopy(self.state.codebook)
        self.state.codebook_history.append(old_codebook)
        self.state.codebook.version += 1
        self.state.codebook.created_by = Provenance.HUMAN
        logger.info("Codebook bumped to version %d", self.state.codebook.version)
