"""
Project management CLI command handlers.
"""

import asyncio
import json
import logging
import sys
from datetime import datetime
from math import ceil
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

from qc_clean.core.claims import (
    format_claim_anchor_details,
    format_claim_scope_summary,
    summarize_claim_ledger,
    summarize_claim_relationships,
    summarize_disconfirmation_coverage,
)
from qc_clean.core.abductive import (
    abductive_candidate_row,
    summarize_abductive_candidates,
)
from qc_clean.core.patterns import observed_pattern_row, summarize_observed_patterns
from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.schemas.domain import (
    AnalyticGoal,
    CodebookPolicy,
    CodebookPreset,
    CodebookProposalDecisionRequest,
    CodebookSeedRequest,
    CodebookSeedCompositionRequest,
    CodebookCsvImportRequest,
    CorpusScope,
    HumanCodingDecisionRequest,
    CalibrationRunRequest,
    AssistedCalibrationReviewRequest,
    Methodology,
    PipelineStatus,
    ProjectConfig,
    ProjectState,
)

logger = logging.getLogger(__name__)


def _print_project_run_preflight(
    state: ProjectState,
    *,
    exhaustive: bool,
    thematic_batch_size: int,
    thematic_max_concurrency: int,
) -> None:
    """Expose the primary-coding call graph before any provider dispatch."""
    from qc_clean.core.segmentation import segment_corpus

    segments = state.segments or segment_corpus(state.corpus.documents)
    segment_count = len(segments)

    print("Preflight execution topology:")
    print(f"  Canonical segments: {segment_count}")
    if state.config.methodology == Methodology.GROUNDED_THEORY:
        minimum_calls = segment_count * 2
        maximum_calls = segment_count * 3
        print(
            "  Primary coding calls: "
            f"{minimum_calls}-{maximum_calls} "
            "(2-3 full constant-comparison passes)"
        )
        print("  Execution: serial; each call receives the evolving codebook")
        print("  Checkpointing: after the grounded-theory stage, not per segment")
        if maximum_calls > 100:
            print(
                "  WARNING: high-call, non-resumable coding stage; "
                "inspect this topology before continuing"
            )
        return

    if exhaustive:
        application_batches = ceil(segment_count / thematic_batch_size)
        primary_calls = 1 + application_batches
        print(
            "  Primary coding calls: "
            f"{primary_calls} (1 discovery + {application_batches} application batches)"
        )
        print(f"  Application batch size: {thematic_batch_size}")
        print(f"  Application concurrency: up to {thematic_max_concurrency}")
        print("  Checkpointing: after each completed application batch")
        return

    print("  Primary coding calls: 1 non-exhaustive thematic coding call")
    print("  Checkpointing: after the thematic-coding stage")


def handle_project_command(args) -> int:
    """Route project subcommands."""
    projects_dir = getattr(args, "projects_dir", None)
    store = ProjectStore(Path(projects_dir) if projects_dir else None)

    if args.project_action == "create":
        return _create_project(store, args)
    elif args.project_action == "list":
        return _list_projects(store)
    elif args.project_action == "show":
        return _show_project(store, args)
    elif args.project_action == "claims":
        return _show_claims(store, args)
    elif args.project_action == "claim-review":
        return _review_claims(store, args)
    elif args.project_action == "patterns":
        return _show_patterns(store, args)
    elif args.project_action == "claim-relationships":
        return _show_claim_relationships(store, args)
    elif args.project_action == "abductive":
        return _show_abductive_candidates(store, args)
    elif args.project_action == "scope":
        return _show_or_update_scope(store, args)
    elif args.project_action == "goal":
        return _show_or_update_analytic_goal(store, args)
    elif args.project_action == "recode-policy":
        return _recode_policy(store, args)
    elif args.project_action == "add-docs":
        return _add_docs(store, args)
    elif args.project_action == "run":
        return _run_project(store, args)
    elif args.project_action == "export":
        return _export_project(store, args)
    elif args.project_action == "evidence":
        return _export_project_evidence(store, args)
    elif args.project_action == "adjudication-sample":
        return _export_adjudication_sample(store, args)
    elif args.project_action == "develop-theory":
        return _develop_theory(store, args)
    elif args.project_action == "irr":
        return _run_irr(store, args)
    elif args.project_action == "stability":
        return _run_stability(store, args)
    elif args.project_action == "recode":
        return _recode_project(store, args)
    elif args.project_action == "codebook":
        return _codebook_command(store, args)
    elif args.project_action == "manual-code":
        return _manual_code(store, args)
    elif args.project_action == "calibration-freeze":
        return _calibration_freeze(store, args)
    elif args.project_action == "calibration-blind-code":
        return _calibration_blind_code(store, args)
    elif args.project_action == "calibration-assisted-review":
        return _calibration_assisted_review(store, args)
    elif args.project_action == "calibration-readout":
        return _calibration_readout(store, args)
    else:
        print(f"Unknown project action: {args.project_action}", file=sys.stderr)
        return 1


def _create_project(store: ProjectStore, args) -> int:
    name = getattr(args, "name", "Untitled")
    methodology = getattr(args, "methodology", "default")

    try:
        meth = Methodology(methodology)
    except ValueError:
        meth = Methodology.DEFAULT

    state = ProjectState(
        name=name,
        config=ProjectConfig(
            methodology=meth,
            auto_refresh_higher_order_on_recode=bool(
                getattr(args, "auto_refresh_higher_order_on_recode", False)
            ),
        ),
    )
    state.corpus_scope = _scope_from_create_args(args)
    path = store.save(state)
    print(f"Created project: {state.id}")
    print(f"  Name: {state.name}")
    print(f"  Methodology: {meth.value}")
    if state.config.auto_refresh_higher_order_on_recode:
        print("  Auto refresh higher-order on recode: enabled")
    if state.corpus_scope is not None:
        print("  Corpus scope: set")
    print(f"  Saved to: {path}")
    return 0


def _codebook_command(store: ProjectStore, args) -> int:
    """Read/update the typed codebook-policy boundary from the project CLI."""
    try:
        state = store.load(args.project_id)
    except FileNotFoundError:
        print(f"Project not found: {args.project_id}", file=sys.stderr)
        return 1
    from qc_clean.core.codebook_policy import (
        apply_codebook_preset,
        apply_codebook_seed_merge_review,
        compose_native_seeds,
        csv_seed_request,
        decide_codebook_proposal,
        import_native_seed,
        policy_read,
        prepare_codebook_seed_merge_review,
        read_codebook_seed_merge_reviews,
        resolve_codebook_seed_merge_item,
        set_codebook_policy,
    )

    try:
        if args.codebook_action == "show-policy":
            print(policy_read(state).model_dump_json(indent=2))
            return 0
        if args.codebook_action == "set-preset":
            result = apply_codebook_preset(state, CodebookPreset(args.preset))
            store.save(state)
            print(result.model_dump_json(indent=2))
            return 0
        if args.codebook_action == "proposals":
            print(
                json.dumps(
                    {
                        "project_id": state.id,
                        "active_codebook_version": state.codebook.version,
                        "stale_recode_required": state.stale_recode_required,
                        "items": [
                            proposal.model_dump(mode="json")
                            for proposal in state.pending_codebook_proposals
                        ],
                    },
                    indent=2,
                )
            )
            return 0
        if args.codebook_action == "seed-reviews":
            print(
                json.dumps(
                    {
                        "project_id": state.id,
                        "items": [
                            item.model_dump(mode="json")
                            for item in read_codebook_seed_merge_reviews(state)
                        ],
                    },
                    indent=2,
                )
            )
            return 0
        if args.codebook_action == "decide-proposal":
            action = "approve" if args.approve else "reject"
            result = decide_codebook_proposal(
                state,
                args.proposal_id,
                CodebookProposalDecisionRequest(
                    action=action,
                    rationale=args.rationale or "",
                ),
            )
            store.save(state)
            print(result.model_dump_json(indent=2))
            return 0
        raw = None
        if args.codebook_action in {
            "set-policy",
            "import-native",
            "compose-native",
            "prepare-seed-review",
            "resolve-seed-conflict",
        }:
            raw = json.loads(Path(args.file).read_text(encoding="utf-8"))
        if args.codebook_action == "set-policy":
            result = set_codebook_policy(state, CodebookPolicy.model_validate(raw))
        elif args.codebook_action == "import-native":
            result = import_native_seed(state, CodebookSeedRequest.model_validate(raw))
        elif args.codebook_action == "compose-native":
            result = compose_native_seeds(
                state, CodebookSeedCompositionRequest.model_validate(raw)
            )
        elif args.codebook_action == "prepare-seed-review":
            from qc_clean.schemas.domain import CodebookSeedMergeReviewCreateRequest

            result = prepare_codebook_seed_merge_review(
                state, CodebookSeedMergeReviewCreateRequest.model_validate(raw)
            )
        elif args.codebook_action == "resolve-seed-conflict":
            from qc_clean.schemas.domain import CodebookSeedMergeResolutionRequest

            result = resolve_codebook_seed_merge_item(
                state,
                args.review_id,
                args.item_id,
                CodebookSeedMergeResolutionRequest.model_validate(raw),
            )
        elif args.codebook_action == "apply-seed-review":
            result = apply_codebook_seed_merge_review(state, args.review_id)
        elif args.codebook_action == "import-csv":
            result = import_native_seed(
                state,
                csv_seed_request(
                    CodebookCsvImportRequest(
                        csv_text=Path(args.file).read_text(encoding="utf-8"),
                        source_label=args.source_label or Path(args.file).name,
                    )
                ),
            )
        else:
            print(f"Unknown codebook action: {args.codebook_action}", file=sys.stderr)
            return 1
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Codebook operation failed: {exc}", file=sys.stderr)
        return 1
    store.save(state)
    print(result.model_dump_json(indent=2))
    return 0


def _manual_code(store: ProjectStore, args) -> int:
    """Record one strict HumanCodingDecisionRequest from a JSON file."""
    try:
        state = store.load(args.project_id)
        request = HumanCodingDecisionRequest.model_validate_json(
            Path(args.file).read_text(encoding="utf-8")
        )
        from qc_clean.core.manual_coding import record_manual_coding

        result = record_manual_coding(state, request)
    except (FileNotFoundError, OSError, ValueError) as exc:
        print(f"Manual coding operation failed: {exc}", file=sys.stderr)
        return 1
    store.save(state)
    print(result.model_dump_json(indent=2))
    return 0


def _calibration_freeze(store: ProjectStore, args) -> int:
    from qc_clean.core.calibration import freeze_calibration_run
    return _calibration_mutation(store, args, CalibrationRunRequest, freeze_calibration_run)


def _calibration_blind_code(store: ProjectStore, args) -> int:
    from qc_clean.core.calibration import record_blind_decision
    return _calibration_mutation(store, args, HumanCodingDecisionRequest, record_blind_decision)


def _calibration_assisted_review(store: ProjectStore, args) -> int:
    from qc_clean.core.calibration import record_assisted_review
    return _calibration_mutation(store, args, AssistedCalibrationReviewRequest, record_assisted_review)


def _calibration_mutation(store: ProjectStore, args, request_type, operation) -> int:
    try:
        state = store.load(args.project_id)
        request = request_type.model_validate_json(Path(args.file).read_text(encoding="utf-8"))
        result = operation(state, request) if args.project_action == "calibration-freeze" else operation(state, args.run_id, request)
    except (FileNotFoundError, OSError, ValueError) as exc:
        print(f"Calibration operation failed: {exc}", file=sys.stderr)
        return 1
    store.save(state)
    print(result.model_dump_json(indent=2))
    return 0


def _calibration_readout(store: ProjectStore, args) -> int:
    from qc_clean.core.calibration import calibration_readout
    try:
        print(json.dumps(calibration_readout(store.load(args.project_id), args.run_id), indent=2))
    except (FileNotFoundError, ValueError) as exc:
        print(f"Calibration readout failed: {exc}", file=sys.stderr)
        return 1
    return 0


def _list_projects(store: ProjectStore) -> int:
    projects = store.list_projects()
    if not projects:
        print("No projects found.")
        return 0

    print(f"{'ID':<40} {'Name':<30} {'Status':<15} {'Updated'}")
    print("-" * 100)
    for p in projects:
        print(f"{p['id']:<40} {p['name']:<30} {p.get('pipeline_status', ''):<15} {p.get('updated_at', '')[:19]}")
    return 0


def _show_project(store: ProjectStore, args) -> int:
    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    print(f"Project: {state.name}")
    print(f"  ID: {state.id}")
    print(f"  Methodology: {state.config.methodology.value}")
    print(f"  Pipeline: {state.pipeline_status.value}")
    print(f"  Documents: {state.corpus.num_documents}")
    print(f"  Codes: {len(state.codebook.codes)}")
    print(f"  Applications: {len(state.code_applications)}")
    print(f"  Claims: {len(state.claims)}")
    print(f"  Claim relationships: {len(state.claim_relationships)}")
    print(f"  Observed patterns: {len(state.observed_patterns)}")
    print(f"  Abductive candidates: {len(state.abductive_explanations)}")
    print(f"  Iteration: {state.iteration}")
    print(f"  Updated: {state.updated_at}")

    if state.phase_results:
        print("\n  Phases:")
        for pr in state.phase_results:
            print(f"    - {pr.phase_name}: {pr.status.value}")

    return 0


def _add_docs(store: ProjectStore, args) -> int:
    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    from qc_clean.core.cli.utils.file_handler import discover_files, read_file_content

    files = args.files or []
    if args.directory:
        files.extend(discover_files(args.directory))

    if not files:
        print("No files specified.", file=sys.stderr)
        return 1

    from qc_clean.schemas.domain import Document

    added = 0
    for file_path in files:
        try:
            content = read_file_content(file_path)
            doc = Document(name=Path(file_path).name, content=content)
            state.corpus.add_document(doc)
            added += 1
            print(f"  Added: {doc.name}")
        except Exception as e:
            print(f"  Failed to add {file_path}: {e}", file=sys.stderr)

    store.save(state)
    print(f"\nAdded {added} documents to project {state.name}")
    if added == 0:
        return 1

    if getattr(args, "recode", False):
        print("\nRunning incremental recode for newly added documents...")
        recode_args = SimpleNamespace(
            project_id=project_id,
            model=getattr(args, "model", None),
            refresh_higher_order=getattr(args, "refresh_higher_order", False),
            no_refresh_higher_order=getattr(args, "no_refresh_higher_order", False),
        )
        return _recode_project(store, recode_args)

    return 0


def _recode_policy(store: ProjectStore, args) -> int:
    """Show or update the project-level higher-order recode refresh policy."""
    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    if getattr(args, "enable_auto_refresh_higher_order", False):
        state.config.auto_refresh_higher_order_on_recode = True
        store.save(state)
    elif getattr(args, "disable_auto_refresh_higher_order", False):
        state.config.auto_refresh_higher_order_on_recode = False
        store.save(state)

    status = "enabled" if state.config.auto_refresh_higher_order_on_recode else "disabled"
    print(f"Recode policy for project: {state.name}")
    print(f"  auto_refresh_higher_order_on_recode: {status}")
    return 0


def _run_project(store: ProjectStore, args) -> int:
    """Run the analysis pipeline on a saved project."""
    requested_max_budget = getattr(args, "max_budget", None)
    requested_budget_reservation = getattr(args, "budget_reservation", None)
    if requested_max_budget is None or requested_budget_reservation is None:
        print(
            "project run requires both --max-budget and a positive "
            "--budget-reservation for pre-dispatch budget enforcement.",
            file=sys.stderr,
        )
        return 1

    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    if state.corpus.num_documents == 0:
        print("No documents in project. Add documents first with 'project add-docs'.", file=sys.stderr)
        return 1

    if state.pipeline_status == PipelineStatus.COMPLETED:
        print("Pipeline already completed for this project.", file=sys.stderr)
        print("  To re-run, create a new project or reset the pipeline status.")
        return 1

    requested_exhaustive = getattr(args, "exhaustive", None)
    policy = state.config.codebook_policy
    exhaustive = (
        policy is not None and policy.application_mode.value == "exhaustive"
        if requested_exhaustive is None
        else bool(requested_exhaustive)
    )
    if exhaustive and state.config.methodology == Methodology.GROUNDED_THEORY:
        print(
            "--exhaustive is only implemented for thematic_analysis; "
            "grounded_theory performs serial constant-comparison passes and "
            "does not use the checkpointed exhaustive batching route. "
            "Create a thematic_analysis project for exhaustive coded/no-code "
            "coverage, or omit --exhaustive to run grounded theory explicitly.",
            file=sys.stderr,
        )
        return 1

    narrow_evidence = bool(getattr(args, "narrow_evidence", False))
    if narrow_evidence and not exhaustive:
        print("--narrow-evidence requires --exhaustive.", file=sys.stderr)
        return 1

    # Determine review or explicit failed-run resume point.
    resume_from = None
    resume_context: dict[str, str] = {}
    if state.pipeline_status == PipelineStatus.PAUSED_FOR_REVIEW:
        from qc_clean.core.pipeline.review import ReviewManager
        from qc_clean.core.pipeline.pipeline_engine import load_pipeline_context

        rm = ReviewManager(state)
        if rm.can_resume():
            resume_from = rm.prepare_for_resume()
            if resume_from == "thematic_coding":
                from qc_clean.core.pipeline.pipeline_engine import (
                    PipelineContext,
                    persist_pipeline_context,
                )
                from qc_clean.schemas.adapters import codebook_to_code_hierarchy

                reviewed_phase1_json = codebook_to_code_hierarchy(
                    state.codebook
                ).model_dump_json(indent=2)
                resume_context = {"phase1_json": reviewed_phase1_json}
                persist_pipeline_context(
                    state,
                    PipelineContext(phase1_json=reviewed_phase1_json),
                    "phase1_json",
                )
            print(f"Resuming pipeline from: {resume_from}")
        else:
            print("Pipeline is paused but cannot resume. Check review status.", file=sys.stderr)
            return 1
    if state.pipeline_status == PipelineStatus.FAILED and getattr(args, "resume_failed", False):
        resume_from, required_context = _failed_run_resume_plan(state)
        from qc_clean.core.pipeline.pipeline_engine import load_pipeline_context
        resume_context = load_pipeline_context(state, *required_context)
        print(f"Resuming failed pipeline after: {resume_from}")

    # Build pipeline with save-after-each-stage callback
    from qc_clean.core.pipeline.pipeline_factory import create_pipeline

    async def save_callback(s):
        store.save(s)

    enable_review = getattr(args, "review", False)
    enable_abductive = getattr(args, "abductive", False)
    enable_theory_development = getattr(args, "develop_theory", False)
    pipeline = create_pipeline(
        methodology=state.config.methodology.value,
        on_stage_complete=save_callback,
        enable_human_review=enable_review,
        enable_abductive_synthesis=enable_abductive,
        enable_theory_development=enable_theory_development,
    )

    from qc_clean.core.pipeline.pipeline_engine import (
        PipelineContext,
        SynthesisEntailmentVerifierConfig,
    )
    requested_model = getattr(args, "model", None)
    model_name = requested_model or state.config.model_name
    reasoning_effort = getattr(args, "reasoning_effort", "none")
    requested_model_justification = getattr(args, "model_justification", None)
    # A stored project selection carries its rationale. An ad-hoc --model
    # override must supply one explicitly so the shared client can fail before
    # provider dispatch when a non-default route lacks an approved reason.
    model_justification = (
        requested_model_justification
        if requested_model_justification is not None
        else (
            state.config.model_justification
            if requested_model is None or requested_model == state.config.model_name
            else None
        )
    )
    exhaustive_allow_model_switch_for_testing = bool(
        getattr(args, "allow_exhaustive_model_switch_for_testing", False)
    )
    max_budget = float(requested_max_budget)
    budget_reservation = float(requested_budget_reservation)
    try:
        verifier_config = SynthesisEntailmentVerifierConfig(
            enabled=bool(getattr(args, "verify_synthesis_entailment", False)),
            model_name=getattr(args, "verifier_model", None),
            model_justification=getattr(args, "verifier_model_justification", None),
            max_budget=getattr(args, "verifier_max_budget", None),
            max_output_tokens=getattr(args, "verifier_max_output_tokens", None),
        )
    except ValueError as exc:
        print(f"Invalid synthesis entailment verifier configuration: {exc}", file=sys.stderr)
        return 1
    exhaustive_checkpoint = (
        store.projects_dir
        / ".checkpoints"
        / f"{state.id}.thematic_coverage.json"
        if exhaustive
        else None
    )
    narrow_evidence_checkpoint = (
        store.projects_dir
        / ".checkpoints"
        / f"{state.id}.narrow_evidence.json"
        if narrow_evidence
        else None
    )
    stage_max_output_tokens: dict[str, int] = {}
    grounded_downstream_options: dict[str, object] = {}
    if getattr(args, "downstream_corpus_mode", None) == "grounded_evidence_digest":
        # Same bounded settings the workspace uses: downstream stages read
        # grounded evidence digests instead of the full corpus text.
        from qc_clean.core.workspace import (
            WORKSPACE_CORPUS_LLM_MAX_OUTPUT_TOKENS,
            WORKSPACE_CORPUS_LLM_STAGES,
            WORKSPACE_DOWNSTREAM_EVIDENCE_MAX_CHARS,
            WORKSPACE_PERSPECTIVE_MAX_CONCURRENCY,
        )

        corpus_stage_tokens = int(
            getattr(args, "corpus_stage_max_output_tokens", None)
            or WORKSPACE_CORPUS_LLM_MAX_OUTPUT_TOKENS
        )
        stage_max_output_tokens.update(
            {stage: corpus_stage_tokens for stage in WORKSPACE_CORPUS_LLM_STAGES}
        )
        grounded_downstream_options = {
            "downstream_corpus_mode": "grounded_evidence_digest",
            "downstream_evidence_max_chars": WORKSPACE_DOWNSTREAM_EVIDENCE_MAX_CHARS,
            "perspective_max_concurrency": WORKSPACE_PERSPECTIVE_MAX_CONCURRENCY,
        }
    if getattr(args, "disconfirmation_retrieval_mode", None):
        grounded_downstream_options["disconfirmation_retrieval_mode"] = args.disconfirmation_retrieval_mode
    if getattr(args, "thematic_discovery_max_output_tokens", None) is not None:
        stage_max_output_tokens["thematic_coding"] = int(args.thematic_discovery_max_output_tokens)
    ctx = PipelineContext(
        model_name=model_name,
        model_justification=model_justification,
        reasoning_effort=reasoning_effort,
        trace_id=f"qualitative_coding/project/{state.id}",
        exhaustive_coding=exhaustive,
        exhaustive_checkpoint_file=(
            str(exhaustive_checkpoint) if exhaustive_checkpoint is not None else None
        ),
        exhaustive_allow_model_switch_for_testing=exhaustive_allow_model_switch_for_testing,
        narrow_evidence_coding=narrow_evidence,
        narrow_evidence_checkpoint_file=(
            str(narrow_evidence_checkpoint)
            if narrow_evidence_checkpoint is not None
            else None
        ),
        max_budget=max_budget,
        budget_reservation=budget_reservation,
        thematic_discovery_max_structural_repairs=int(
            getattr(args, "thematic_discovery_structural_repairs", 0) or 0
        ),
        thematic_application_max_concurrency=int(
            getattr(args, "thematic_application_max_concurrency", 3) or 3
        ),
        thematic_application_semantic_repairs=int(
            getattr(args, "thematic_application_semantic_repairs", 0) or 0
        ),
        llm_stage_max_output_tokens=stage_max_output_tokens,
        **grounded_downstream_options,
        synthesis_entailment_verifier=verifier_config,
        **resume_context,
    )
    if verifier_config.enabled:
        try:
            ctx.synthesis_entailment_call_options()
        except ValueError as exc:
            print(f"Invalid synthesis entailment verifier budget: {exc}", file=sys.stderr)
            return 1
    run_started_at = datetime.now().isoformat()
    run_started_monotonic = perf_counter()

    print(f"Running pipeline on project: {state.name}")
    print(f"  Methodology: {state.config.methodology.value}")
    print(f"  Documents: {state.corpus.num_documents}")
    print(f"  Model: {model_name}")
    print(f"  Reasoning effort: {reasoning_effort}")
    print(f"  Max budget: ${max_budget:.2f}")
    print(f"  Per-call budget reservation: ${budget_reservation:.2f}")
    if verifier_config.enabled:
        print(f"  Synthesis entailment verifier: {verifier_config.model_name} (opt-in)")
    if exhaustive:
        print("  Exhaustive coding: every segment decided (INV-8)")
    if narrow_evidence:
        print("  Narrow evidence: exact subspans selected after decisions freeze")
    if exhaustive_allow_model_switch_for_testing:
        print("  Testing override: exhaustive checkpoint may resume with a different model")
    if enable_review:
        print("  Human review: enabled")
    if enable_abductive:
        print("  Abductive synthesis: enabled (provisional candidates only)")
    print()
    _print_project_run_preflight(
        state,
        exhaustive=exhaustive,
        thematic_batch_size=ctx.thematic_application_batch_size,
        thematic_max_concurrency=ctx.thematic_application_max_concurrency,
    )
    print()

    try:
        state = asyncio.run(pipeline.run(state, ctx, resume_from=resume_from))
    except Exception as e:
        _record_project_run_timing(
            state,
            started_at=run_started_at,
            duration_s=perf_counter() - run_started_monotonic,
            status=PipelineStatus.FAILED.value,
            trace_id=ctx.trace_id,
            model_name=model_name,
            exhaustive=exhaustive,
            max_budget=max_budget,
            resume_from=resume_from,
        )
        store.save(state)
        print(f"\nPipeline failed: {e}", file=sys.stderr)
        return 1

    _record_project_run_timing(
        state,
        started_at=run_started_at,
        duration_s=perf_counter() - run_started_monotonic,
        status=state.pipeline_status.value,
        trace_id=ctx.trace_id,
        model_name=model_name,
        exhaustive=exhaustive,
        max_budget=max_budget,
        resume_from=resume_from,
    )
    store.save(state)

    # Print summary
    if state.pipeline_status == PipelineStatus.PAUSED_FOR_REVIEW:
        print(f"\nPipeline paused for human review after: {state.current_phase}")
        print(f"  Codes discovered: {len(state.codebook.codes)}")
        print(f"  Review in browser: http://localhost:8002/review/{project_id}")
        print(f"  Review with CLI:   qc_cli review {project_id}")
        print(f"  Then resume:       qc_cli project run {project_id}")
    elif state.pipeline_status == PipelineStatus.COMPLETED:
        print("\nPipeline completed successfully.")
        print(f"  Codes: {len(state.codebook.codes)}")
        print(f"  Applications: {len(state.code_applications)}")
        print(f"  Entities: {len(state.entities)}")
        if state.synthesis:
            print(f"  Key findings: {len(state.synthesis.key_findings)}")
            print(f"  Recommendations: {len(state.synthesis.recommendations)}")
        if state.core_categories:
            print(f"  Core categories: {len(state.core_categories)}")
        if state.theoretical_model:
            print(f"  Theoretical model: {state.theoretical_model.model_name}")
        if state.abductive_explanations:
            print(f"  Abductive candidates: {len(state.abductive_explanations)}")
        print(f"\n  Export with: qc_cli project export {project_id} --format json")
    else:
        print(f"\nPipeline ended with status: {state.pipeline_status.value}")

    return 0


def _failed_run_resume_plan(state: ProjectState) -> tuple[str, tuple[str, ...]]:
    """Return the last completed default stage and JSON it must restore."""
    plans = {
        "perspective": ("thematic_coding", ("phase1_json",)),
        "relationship": ("perspective", ("phase1_json", "phase2_json")),
        "synthesis": ("relationship", ("phase1_json", "phase2_json", "phase3_json")),
        "cross_interview": ("relationship", ("phase1_json", "phase2_json", "phase3_json")),
        "negative_case": ("synthesis", ("phase1_json", "phase2_json", "phase3_json")),
    }
    plan = plans.get(state.current_phase or "")
    if plan is None:
        raise RuntimeError(
            "Failed-run resume is unavailable before persisted thematic context; rerun normally."
        )
    return plan


def _export_project(store: ProjectStore, args) -> int:
    """Export project results to a file."""
    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    if len(state.codebook.codes) == 0 and state.pipeline_status == PipelineStatus.PENDING:
        print("No analysis results to export. Run the pipeline first.", file=sys.stderr)
        return 1

    from qc_clean.core.export.data_exporter import ProjectExporter

    fmt = getattr(args, "format", "json")
    output_file = getattr(args, "output_file", None)
    output_dir = getattr(args, "output_dir", None)
    markdown_profile = getattr(args, "markdown_profile", None)
    if not isinstance(markdown_profile, str):
        markdown_profile = "full"
    overwrite = not bool(vars(args).get("no_overwrite", False))
    audit_manifest = vars(args).get("audit_manifest")
    audit_log = vars(args).get("audit_log")
    audit_db = vars(args).get("audit_db")
    verify_audit_manifest = bool(vars(args).get("verify_audit_manifest", False))
    publish_preflight = bool(vars(args).get("publish_preflight", False))
    scope_lint = bool(vars(args).get("scope_lint", False))
    if verify_audit_manifest and not audit_manifest:
        print("--verify-audit-manifest requires --audit-manifest", file=sys.stderr)
        return 1
    if publish_preflight and not audit_manifest:
        print("--publish-preflight requires --audit-manifest", file=sys.stderr)
        return 1
    if scope_lint and not publish_preflight:
        print("--scope-lint requires --publish-preflight", file=sys.stderr)
        return 1
    if audit_log and not audit_manifest:
        print("--audit-log requires --audit-manifest", file=sys.stderr)
        return 1
    if audit_db and not audit_log:
        print("--audit-db requires --audit-log", file=sys.stderr)
        return 1

    try:
        exporter = ProjectExporter()
        artifact_paths: list[str] = []

        if fmt == "json":
            path = exporter.export_json(state, output_file, overwrite=overwrite)
            artifact_paths = [path]
            print(f"Exported JSON to: {path}")
        elif fmt == "csv":
            paths = exporter.export_csv(state, output_dir, overwrite=overwrite)
            artifact_paths = paths
            print("Exported CSV files:")
            for p in paths:
                print(f"  {p}")
        elif fmt == "markdown":
            path = exporter.export_markdown(
                state,
                output_file,
                overwrite=overwrite,
                markdown_profile=markdown_profile,
            )
            artifact_paths = [path]
            print(f"Exported Markdown to: {path}")
        elif fmt == "qdpx":
            path = exporter.export_qdpx(state, output_file, overwrite=overwrite)
            artifact_paths = [path]
            print(f"Exported QDPX to: {path}")
            print("  Compatible with ATLAS.ti, NVivo, MAXQDA")
        else:
            print(f"Unsupported format: {fmt}", file=sys.stderr)
            return 1

        if audit_manifest:
            _write_and_optionally_verify_export_manifest(
                state,
                fmt,
                artifact_paths,
                audit_manifest,
                verify_audit_manifest,
                audit_log,
                audit_db,
                publish_preflight,
                scope_lint,
            )
    except Exception as e:
        print(f"Export failed: {e}", file=sys.stderr)
        return 1

    return 0


def _export_project_evidence(store: ProjectStore, args) -> int:
    """Write one explicitly profiled dual-layer evidence artifact."""
    try:
        state = store.load(args.project_id)
    except FileNotFoundError:
        print(f"Project not found: {args.project_id}", file=sys.stderr)
        return 1
    output_file = Path(args.output_file)
    if output_file.exists() and bool(getattr(args, "no_overwrite", False)):
        print(f"Evidence export already exists: {output_file}", file=sys.stderr)
        return 1
    try:
        from qc_clean.core.dual_layer_evidence import (
            EvidenceConsumerProfile,
            dual_layer_consumer_payload,
            dual_layer_evidence_from_project_state,
        )

        profile = EvidenceConsumerProfile(args.profile)
        rows = dual_layer_evidence_from_project_state(state)
        payload = dual_layer_consumer_payload(rows, profile)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        temporary = output_file.with_name(f".{output_file.name}.tmp")
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        temporary.replace(output_file)
    except Exception as error:
        print(f"Evidence export failed: {error}", file=sys.stderr)
        return 1
    print(
        f"Exported {payload['selected_layer']} evidence "
        f"for {payload['target_count']} targets to: {output_file}"
    )
    return 0


def _write_and_optionally_verify_export_manifest(
    state: ProjectState,
    export_format: str,
    artifact_paths: list[str],
    manifest_output: str,
    verify: bool,
    audit_log: str | None = None,
    audit_db: str | None = None,
    publish_preflight: bool = False,
    scope_lint: bool = False,
) -> None:
    """Write an export audit manifest and optionally verify it immediately."""
    from qc_clean.core.export.audit_event_log import (
        append_export_audit_event,
        mirror_export_audit_event_log_to_sqlite,
    )
    from qc_clean.core.export.audit_manifest import (
        build_export_audit_manifest,
        verify_export_audit_manifest_payload,
        write_export_audit_manifest,
    )
    from qc_clean.core.export.publish_preflight import run_export_publish_preflight

    manifest_path = Path(manifest_output)
    base_dir = manifest_path.parent if str(manifest_path.parent) else Path(".")
    manifest = build_export_audit_manifest(
        state,
        export_format=export_format,  # type: ignore[arg-type]
        artifact_paths=artifact_paths,
        base_dir=base_dir,
    )
    written = write_export_audit_manifest(manifest, manifest_path)
    print(f"Export audit manifest: {written}")
    if audit_log:
        append_export_audit_event(
            audit_log,
            event_type="manifest_written",
            event_status="success",
            manifest_path=manifest_path,
            payload=manifest.model_dump(mode="json"),
        )

    verification_error = None
    if verify:
        report = verify_export_audit_manifest_payload(
            manifest,
            base_dir=base_dir,
            state=state,
        )
        if audit_log:
            append_export_audit_event(
                audit_log,
                event_type="manifest_verified",
                event_status=report.status,
                manifest_path=manifest_path,
                payload=report.model_dump(mode="json"),
            )
        if report.status != "verified":
            messages = "; ".join(failure.message for failure in report.failures)
            verification_error = RuntimeError(
                f"Export audit manifest verification failed: {messages}"
            )
        else:
            print("Verified export audit manifest")

    preflight_error = None
    if verification_error is None and publish_preflight:
        preflight_report = run_export_publish_preflight(
            manifest_path,
            base_dir=base_dir,
            state=state,
            scope_lint=scope_lint,
        )
        if audit_log:
            append_export_audit_event(
                audit_log,
                event_type="publish_preflight",
                event_status=preflight_report.status,
                manifest_path=manifest_path,
                payload=preflight_report.model_dump(mode="json"),
            )
        if preflight_report.status != "pass":
            messages = "; ".join(
                f"{failure.code}: {failure.message}"
                for failure in preflight_report.failures
            )
            preflight_error = RuntimeError(f"Export publish preflight failed: {messages}")
        else:
            print("Export publish preflight passed")

    if audit_log and audit_db:
        mirror_export_audit_event_log_to_sqlite(audit_log, audit_db)
        print(f"Export audit event DB: {audit_db}")
    if audit_log:
        print(f"Export audit event log: {audit_log}")
    if verification_error is not None:
        raise verification_error
    if preflight_error is not None:
        raise preflight_error


def _export_adjudication_sample(store: ProjectStore, args) -> int:
    """Export an unlabeled adjudication sample package for a project."""
    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    from qc_clean.core.adjudication_sample import (
        build_adjudication_sample_package,
        write_adjudication_sample_package,
    )

    package = build_adjudication_sample_package(
        state,
        limit_per_type=getattr(args, "limit_per_type", 20),
        context_chars=getattr(args, "context_chars", 120),
    )
    output_file = getattr(args, "output_file", None)
    if not output_file:
        print("--output-file is required", file=sys.stderr)
        return 1

    path = write_adjudication_sample_package(package, output_file)
    print(f"Exported adjudication sample to: {path}")
    print(f"  Items: {package.item_counts['returned']['total']}")
    print("  Note: package is unlabeled input, not validity evidence.")
    return 0


def _state_digest(state: ProjectState) -> str:
    """Stable content hash of a project state, used as the theory's custody anchor."""
    import hashlib

    encoded = json.dumps(
        state.model_dump(mode="json"), sort_keys=True, ensure_ascii=False
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def _develop_theory(store: ProjectStore, args) -> int:
    """Develop a grounded theory over this project's own corpus.

    The demonstration's grounded theory came from scripts pinned to five named
    Open Science interviews. This runs the same method over whatever documents
    the project actually holds.
    """
    from qc_clean.core.grounded_theory_production import (
        corpus_document_ids,
        develop_grounded_theory,
        development_preflight,
    )

    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    selected = getattr(args, "documents", None) or corpus_document_ids(state)
    known = {document.id for document in state.corpus.documents}
    unknown = [item for item in selected if item not in known]
    if unknown:
        print(f"Unknown document ids: {unknown}", file=sys.stderr)
        return 1
    if not selected:
        print("Project corpus is empty; add documents first.", file=sys.stderr)
        return 1

    preflight = development_preflight(state, selected)
    print(f"Grounded-theory development: {state.name}")
    for key in (
        "document_count",
        "source_unit_count",
        "source_character_count",
        "prompt_character_count",
    ):
        print(f"  {key}: {preflight[key]}")
    if getattr(args, "preflight_only", False):
        return 0

    package = asyncio.run(
        develop_grounded_theory(
            state,
            source_state_sha256=_state_digest(state),
            model_name=args.model,
            reasoning_effort=args.reasoning_effort,
            trace_id=args.trace_id or f"qualitative_coding.develop_theory.{project_id}",
            max_budget=args.max_budget,
            document_ids=selected,
        )
    )
    proposal = package.proposal
    print("  developed:")
    print(f"    incidents:      {len(proposal.incidents)}")
    print(f"    comparisons:    {len(proposal.comparisons)}")
    print(f"    categories:     {len(proposal.categories)}")
    print(f"    memos:          {len(proposal.memos)}")
    print(f"    relationships:  {len(proposal.relationships)}")
    print(f"    propositions:   {len(proposal.propositions)}")

    output = Path(getattr(args, "output", None) or f"{project_id}_grounded_theory.json")
    output.write_text(
        json.dumps(package.model_dump(mode="json"), indent=2, sort_keys=True, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )
    print(f"  written: {output}")
    return 0


def _run_irr(store: ProjectStore, args) -> int:
    """Run inter-rater reliability analysis on a project."""
    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    if state.corpus.num_documents == 0:
        print("No documents in project. Add documents first.", file=sys.stderr)
        return 1

    from qc_clean.core.pipeline.irr import run_irr_analysis

    num_passes = getattr(args, "passes", 3)
    model_name = getattr(args, "model", None) or state.config.model_name
    models = getattr(args, "models", None)
    application_level = bool(getattr(args, "application_level", False))

    print(f"Running IRR analysis on project: {state.name}")
    print(f"  Methodology: {state.config.methodology.value}")
    print(f"  Passes: {num_passes}")
    print(f"  Model: {model_name}")
    if models:
        print(f"  Model rotation: {', '.join(models)}")
    if application_level:
        print("  Application-level: exhaustive per-segment coding")
    print()

    try:
        result = asyncio.run(run_irr_analysis(
            state,
            num_passes=num_passes,
            model_name=model_name,
            models=models,
            application_level=application_level,
        ))
    except Exception as e:
        print(f"\nIRR analysis failed: {e}", file=sys.stderr)
        return 1

    state.irr_result = result
    store.save(state)

    # Print summary
    print("\nIRR Analysis Complete")
    print(f"  Passes: {result.num_passes}")
    print(f"  Aligned codes: {len(result.aligned_codes)}")
    print(f"  Unmatched codes: {len(result.unmatched_codes)}")
    print(f"  Percent agreement: {result.percent_agreement:.1%}")
    if result.cohens_kappa is not None:
        print(f"  Cohen's kappa: {result.cohens_kappa:.3f}")
    if result.fleiss_kappa is not None:
        print(f"  Fleiss' kappa: {result.fleiss_kappa:.3f}")
    if result.gwet_ac1 is not None:
        print(f"  Gwet's AC1: {result.gwet_ac1:.3f}")
    print(f"  Interpretation: {result.interpretation} (codebook-discovery agreement)")
    if result.application_level:
        print("\n  Application-level agreement:")
        print("    Positive code-application cells (segment x code):")
        print(f"      Units compared: {result.application_units} positive (segment, code) cells")
        if result.application_percent_agreement is not None:
            print(f"      Percent agreement: {result.application_percent_agreement:.1%}")
        if result.application_cohens_kappa is not None:
            print(f"      Cohen's kappa: {result.application_cohens_kappa:.3f}")
        if result.application_fleiss_kappa is not None:
            print(f"      Fleiss' kappa: {result.application_fleiss_kappa:.3f}")
        if result.application_gwet_ac1 is not None:
            print(f"      Gwet's AC1: {result.application_gwet_ac1:.3f}")
        print(f"      Interpretation: {result.application_interpretation}")

        print("    Segment decisions (coded / no_code / not_examined):")
        print(f"      Units compared: {result.segment_decision_units} segments")
        if result.segment_decision_percent_agreement is not None:
            print(f"      Percent agreement: {result.segment_decision_percent_agreement:.1%}")
        if result.segment_decision_cohens_kappa is not None:
            print(f"      Cohen's kappa: {result.segment_decision_cohens_kappa:.3f}")
        if result.segment_decision_fleiss_kappa is not None:
            print(f"      Fleiss' kappa: {result.segment_decision_fleiss_kappa:.3f}")
        if result.segment_decision_gwet_ac1 is not None:
            print(f"      Gwet's AC1: {result.segment_decision_gwet_ac1:.3f}")
        print(f"      Interpretation: {result.segment_decision_interpretation}")

    return 0


def _record_project_run_timing(
    state: ProjectState,
    *,
    started_at: str,
    duration_s: float,
    status: str,
    trace_id: str,
    model_name: str,
    exhaustive: bool,
    max_budget: float,
    resume_from: str | None,
) -> None:
    """Record last-run wall-clock metadata for D10 reporting."""
    state.config.extra = dict(state.config.extra)
    state.config.extra["run_timing"] = {
        "schema_version": 1,
        "started_at": started_at,
        "completed_at": datetime.now().isoformat(),
        "duration_s": max(0.0, duration_s),
        "status": status,
        "trace_id": trace_id,
        "model": model_name,
        "exhaustive_coding": exhaustive,
        "max_budget_usd": max_budget,
        "resume_from": resume_from,
        "document_count": state.corpus.num_documents,
        "phase_result_count": len(state.phase_results),
    }


def _review_claims(store: ProjectStore, args, call=None) -> int:
    """Run independent claim-discipline review and write it beside the project JSON."""
    from datetime import timezone

    from qc_clean.core.claim_discipline_review import review_findings

    try:
        state = store.load(args.project_id)
    except FileNotFoundError:
        print(f"Project not found: {args.project_id}", file=sys.stderr)
        return 1
    output = store.projects_dir / f"{state.id}.claim_discipline_review.json"
    if output.exists():
        print(f"Refusing to overwrite existing review: {output}", file=sys.stderr)
        return 2
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    trace_id = f"qualitative_coding/claim_discipline_review/{state.id}/{stamp}"
    if call is None:
        from qc_clean.core.llm.llm_handler import LLMHandler

        handler = LLMHandler(
            model_name=args.reviewer_model, model_justification=args.model_justification
        )

        async def call(prompt, schema):
            return await handler.extract_structured(
                prompt,
                schema,
                task="qualitative_coding.claim_discipline_review",
                trace_id=trace_id,
                max_budget=args.max_budget,
                budget_reservation=args.budget_reservation,
            )

    review = asyncio.run(review_findings(
        state,
        call=call,
        reviewer_model=args.reviewer_model,
        trace_id=trace_id,
        corpus_description=args.corpus_description,
    ))
    output.write_text(review.model_dump_json(indent=2), encoding="utf-8")
    print(f"Reviewed {len(review.findings)} findings; {review.violation_count} violate a non-claim.")
    print(f"  Review: {output}")
    print(f"  Trace:  {trace_id}")
    return 0


def _show_claims(store: ProjectStore, args) -> int:
    """Show a compact claim-ledger summary for a project."""
    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    limit = max(0, int(getattr(args, "limit", 20)))
    raw_offset = getattr(args, "offset", 0)
    offset = max(0, int(raw_offset if isinstance(raw_offset, int) else 0))
    summary = summarize_claim_ledger(state)
    disconfirmation = summarize_disconfirmation_coverage(state)
    print(f"Claim Ledger: {state.name}")
    print(f"  Total claims: {summary['total_claims']}")
    print(f"  Unsupported or needing anchors: {summary['unsupported_or_needing_anchor']}")
    print(
        "  Disconfirmation targets: "
        f"{disconfirmation['total_targets']} "
        f"({disconfirmation['challenged_targets']} challenged, "
        f"{disconfirmation['unchallenged_targets']} unchallenged, "
        f"{disconfirmation['challenged_rate']:.0%} challenged)"
    )
    print(f"  By kind: {summary['by_kind']}")
    print(f"  By stage: {summary['by_stage']}")
    print(f"  By adjudication: {summary['by_adjudication_status']}")
    print(f"  By support: {summary['by_support_status']}")

    if state.claims and limit:
        print("\n  Claims:")
        show_anchors = getattr(args, "show_anchors", False) is True
        show_scope = getattr(args, "show_scope", False) is True
        page = state.claims[offset : offset + limit]
        if offset or len(state.claims) > limit:
            start = offset + 1 if page else 0
            end = offset + len(page) if page else 0
            print(f"    Showing claims {start}-{end} of {len(state.claims)}")
        for claim in page:
            print(
                f"    - [{claim.claim_kind.value}/{claim.source_stage}/"
                f"{claim.support_status.value}] {claim.claim_text}"
            )
            if show_scope:
                print(f"      scope: {format_claim_scope_summary(claim.scope)}")
            if show_anchors:
                _print_claim_anchor_details("supporting", claim.supporting_anchors)
                _print_claim_anchor_details("contrary", claim.contrary_anchors)
        remaining = max(0, len(state.claims) - offset - len(page))
        if remaining:
            print(f"    ... and {remaining} more")

    return 0


def _show_patterns(store: ProjectStore, args) -> int:
    """Show a compact descriptive observed-pattern summary for a project."""
    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    limit = max(0, int(getattr(args, "limit", 20)))
    raw_offset = getattr(args, "offset", 0)
    offset = max(0, int(raw_offset if isinstance(raw_offset, int) else 0))
    summary = summarize_observed_patterns(state)
    print(f"Observed Patterns: {state.name}")
    print(f"  Total patterns: {summary['total_patterns']}")
    print(f"  By kind: {summary['by_kind']}")
    print(f"  By stage: {summary['by_stage']}")
    print(
        "  By causal interpretation status: "
        f"{summary['by_causal_interpretation_status']}"
    )
    print("  Caveat: descriptive observed patterns only; not causal proof.")

    if state.observed_patterns and limit:
        print("\n  Patterns:")
        show_anchors = getattr(args, "show_anchors", False) is True
        page = state.observed_patterns[offset : offset + limit]
        if offset or len(state.observed_patterns) > limit:
            start = offset + 1 if page else 0
            end = offset + len(page) if page else 0
            print(f"    Showing patterns {start}-{end} of {len(state.observed_patterns)}")
        for pattern in page:
            row = observed_pattern_row(
                pattern,
                include_anchor_details=show_anchors,
            )
            count_part = (
                f" ({row['count']}/{row['total']})"
                if row["total"]
                else ""
            )
            print(
                f"    - [{row['pattern_kind']}/{row['source_stage']}/"
                f"{row['causal_interpretation_status']}]{count_part} "
                f"{row['summary']}"
            )
            if row["code_ids"]:
                print(f"      codes: {', '.join(row['code_ids'])}")
            if row["doc_ids"]:
                print(f"      docs: {', '.join(row['doc_ids'])}")
            if row["application_ids"]:
                print(f"      applications: {', '.join(row['application_ids'])}")
            if show_anchors:
                _print_claim_anchor_details("support", pattern.support_anchors)
        remaining = max(0, len(state.observed_patterns) - offset - len(page))
        if remaining:
            print(f"    ... and {remaining} more")

    return 0


def _show_claim_relationships(store: ProjectStore, args) -> int:
    """Show a compact claim-relationship summary for a project."""
    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    limit = max(0, int(getattr(args, "limit", 20)))
    raw_offset = getattr(args, "offset", 0)
    offset = max(0, int(raw_offset if isinstance(raw_offset, int) else 0))
    summary = summarize_claim_relationships(state)
    claim_text_by_id = {claim.id: claim.claim_text for claim in state.claims}
    print(f"Claim Relationships: {state.name}")
    print(f"  Total relationships: {summary['total_relationships']}")
    print(f"  By type: {summary['by_type']}")
    print(f"  By stage: {summary['by_stage']}")

    if state.claim_relationships and limit:
        print("\n  Relationships:")
        page = state.claim_relationships[offset : offset + limit]
        if offset or len(state.claim_relationships) > limit:
            start = offset + 1 if page else 0
            end = offset + len(page) if page else 0
            print(
                f"    Showing relationships {start}-{end} "
                f"of {len(state.claim_relationships)}"
            )
        for relationship in page:
            source_text = claim_text_by_id.get(
                relationship.source_claim_id,
                relationship.source_claim_id,
            )
            target_text = claim_text_by_id.get(
                relationship.target_claim_id,
                relationship.target_claim_id,
            )
            print(
                f"    - [{relationship.relationship_type}/{relationship.source_stage}] "
                f"{source_text}"
            )
            print(f"      target: {target_text}")
            if relationship.rationale:
                print(f"      rationale: {relationship.rationale}")
        remaining = max(0, len(state.claim_relationships) - offset - len(page))
        if remaining:
            print(f"    ... and {remaining} more")

    return 0


def _show_abductive_candidates(store: ProjectStore, args) -> int:
    """Show compact provisional abductive candidate explanations."""
    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    limit = max(0, int(getattr(args, "limit", 20)))
    raw_offset = getattr(args, "offset", 0)
    offset = max(0, int(raw_offset if isinstance(raw_offset, int) else 0))
    summary = summarize_abductive_candidates(state)
    print(f"Abductive Candidate Explanations: {state.name}")
    print(f"  Total candidates: {summary['total_candidates']}")
    print(f"  By stage: {summary['by_stage']}")
    print(f"  By status: {summary['by_status']}")
    print("  Caveat: provisional hypotheses only; not causal proof.")

    if state.abductive_explanations and limit:
        print("\n  Candidates:")
        page = state.abductive_explanations[offset : offset + limit]
        if offset or len(state.abductive_explanations) > limit:
            start = offset + 1 if page else 0
            end = offset + len(page) if page else 0
            print(
                f"    Showing candidates {start}-{end} "
                f"of {len(state.abductive_explanations)}"
            )
        for candidate in page:
            row = abductive_candidate_row(candidate)
            print(
                f"    - [{row['status']}/{row['source_stage']}] "
                f"{row['explanation_text']}"
            )
            if row["source_pattern_ids"]:
                print(f"      source patterns: {', '.join(row['source_pattern_ids'])}")
            print(f"      mechanism: {row['mechanism_summary']}")
            if row["rival_explanations"]:
                print(f"      rivals: {'; '.join(row['rival_explanations'])}")
            if row["observable_implications"]:
                print(
                    "      observable implications: "
                    f"{'; '.join(row['observable_implications'])}"
                )
            if row["evidence_gaps"]:
                print(f"      evidence gaps: {'; '.join(row['evidence_gaps'])}")
            if row["confidence"] is not None:
                print(f"      provisional confidence: {row['confidence']:.2f}")
        remaining = max(0, len(state.abductive_explanations) - offset - len(page))
        if remaining:
            print(f"    ... and {remaining} more")

    return 0


def _print_claim_anchor_details(label: str, anchors) -> None:
    """Print bounded claim-anchor details for opt-in CLI inspection."""
    for detail in format_claim_anchor_details(anchors):
        start = detail["start_char"]
        end = detail["end_char"]
        span = f"{start}-{end}" if start is not None and end is not None else "unpositioned"
        hash_part = f" hash {detail['quote_hash']}" if detail["quote_hash"] else ""
        app_part = (
            f" app {detail['code_application_id']}"
            if detail["code_application_id"]
            else ""
        )
        print(f"      {label} anchor: {detail['doc_id']} {span}{hash_part}{app_part}")
        if detail["quote_text"]:
            print(f"        quote: {detail['quote_text']}")


def _show_or_update_scope(store: ProjectStore, args) -> int:
    """Show or update a project's corpus scope contract."""
    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    if _scope_update_requested(args):
        current = state.corpus_scope or CorpusScope()
        state.corpus_scope = CorpusScope(
            phenomenon=(
                args.phenomenon
                if getattr(args, "phenomenon", None) is not None
                else current.phenomenon
            ),
            population=(
                args.population
                if getattr(args, "population", None) is not None
                else current.population
            ),
            sampling_frame=(
                args.sampling_frame
                if getattr(args, "sampling_frame", None) is not None
                else current.sampling_frame
            ),
            inclusion_criteria=(
                list(args.inclusion_criteria)
                if getattr(args, "inclusion_criteria", None) is not None
                else list(current.inclusion_criteria)
            ),
            exclusion_criteria=(
                list(args.exclusion_criteria)
                if getattr(args, "exclusion_criteria", None) is not None
                else list(current.exclusion_criteria)
            ),
            notes=(
                args.notes
                if getattr(args, "notes", None) is not None
                else current.notes
            ),
        )
        state.touch()
        store.save(state)

    _print_scope(state)
    return 0


def _scope_update_requested(args) -> bool:
    """Return True when any scope update flag was supplied."""
    return any(
        getattr(args, field, None) is not None
        for field in (
            "phenomenon",
            "population",
            "sampling_frame",
            "inclusion_criteria",
            "exclusion_criteria",
            "notes",
        )
    )


def _scope_from_create_args(args) -> CorpusScope | None:
    """Build a corpus scope for project creation when scope fields are supplied."""
    if not _scope_update_requested(args):
        return None

    return CorpusScope(
        phenomenon=getattr(args, "phenomenon", None) or "",
        population=getattr(args, "population", None) or "",
        sampling_frame=getattr(args, "sampling_frame", None) or "",
        inclusion_criteria=list(getattr(args, "inclusion_criteria", None) or []),
        exclusion_criteria=list(getattr(args, "exclusion_criteria", None) or []),
        notes=getattr(args, "notes", None) or "",
    )


def _print_scope(state: ProjectState) -> None:
    """Print a human-readable corpus scope summary."""
    print(f"Corpus Scope: {state.name}")
    scope = state.corpus_scope
    if scope is None:
        print("  Not set.")
        return

    print(f"  Phenomenon: {scope.phenomenon or '(not specified)'}")
    print(f"  Population: {scope.population or '(not specified)'}")
    print(f"  Sampling frame: {scope.sampling_frame or '(not specified)'}")
    if scope.inclusion_criteria:
        print("  Inclusion criteria:")
        for criterion in scope.inclusion_criteria:
            print(f"    - {criterion}")
    else:
        print("  Inclusion criteria: (not specified)")
    if scope.exclusion_criteria:
        print("  Exclusion criteria:")
        for criterion in scope.exclusion_criteria:
            print(f"    - {criterion}")
    else:
        print("  Exclusion criteria: (not specified)")
    print(f"  Notes: {scope.notes or '(not specified)'}")


def _show_or_update_analytic_goal(store: ProjectStore, args) -> int:
    """Show or atomically replace a project's run-governing analytic goal."""
    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    if _analytic_goal_update_requested(args):
        required = (
            "analytic_profile",
            "research_questions",
            "intended_use",
            "requested_outputs",
        )
        missing = [name for name in required if not getattr(args, name, None)]
        if missing:
            print(
                "Replacing an analytic goal requires: " + ", ".join(missing),
                file=sys.stderr,
            )
            return 1
        state.config.analytic_goal = AnalyticGoal(
            analytic_profile=args.analytic_profile,
            category_development=getattr(args, "category_development", "inductive"),
            research_questions=list(args.research_questions),
            intended_use=args.intended_use,
            requested_outputs=list(args.requested_outputs),
            interpretive_focus=getattr(args, "interpretive_focus", None) or "",
            non_claims=list(getattr(args, "non_claims", None) or []),
        )
        state.touch()
        store.save(state)

    _print_analytic_goal(state)
    return 0


def _analytic_goal_update_requested(args) -> bool:
    return any(
        getattr(args, field, None) is not None
        for field in (
            "analytic_profile",
            "research_questions",
            "intended_use",
            "requested_outputs",
            "interpretive_focus",
            "non_claims",
        )
    )


def _print_analytic_goal(state: ProjectState) -> None:
    print(f"Analytic Goal: {state.name}")
    goal = state.config.analytic_goal
    if goal is None:
        print("  Not set.")
        return
    print(f"  Profile: {goal.analytic_profile}")
    print(f"  Category development: {goal.category_development}")
    print(f"  Intended use: {goal.intended_use}")
    print("  Research questions:")
    for question in goal.research_questions:
        print(f"    - {question}")
    print(f"  Requested outputs: {', '.join(goal.requested_outputs)}")
    print(f"  Interpretive focus: {goal.interpretive_focus or '(not specified)'}")
    if goal.non_claims:
        print("  Non-claims:")
        for non_claim in goal.non_claims:
            print(f"    - {non_claim}")
    if state.last_run_analytic_goal is not None:
        print(f"  Last run goal SHA-256: {state.last_run_analytic_goal.goal_sha256}")


def _run_stability(store: ProjectStore, args) -> int:
    """Run multi-run stability analysis on a project."""
    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    if state.corpus.num_documents == 0:
        print("No documents in project. Add documents first.", file=sys.stderr)
        return 1

    from qc_clean.core.pipeline.irr import run_stability_analysis

    num_runs = getattr(args, "runs", 5)
    model_name = getattr(args, "model", None) or state.config.model_name

    print(f"Running stability analysis on project: {state.name}")
    print(f"  Methodology: {state.config.methodology.value}")
    print(f"  Runs: {num_runs}")
    print(f"  Model: {model_name}")
    print()

    try:
        result = asyncio.run(run_stability_analysis(
            state,
            num_runs=num_runs,
            model_name=model_name,
        ))
    except Exception as e:
        print(f"\nStability analysis failed: {e}", file=sys.stderr)
        return 1

    state.stability_result = result
    store.save(state)

    # Print summary
    print("\nStability Analysis Complete")
    print(f"  Runs: {result.num_runs}")
    print(f"  Model: {result.model_name}")
    print(f"  Overall stability: {result.overall_stability:.1%}")
    print(f"  Stable codes (>= 80%): {len(result.stable_codes)}")
    print(f"  Moderate codes (50-79%): {len(result.moderate_codes)}")
    print(f"  Unstable codes (< 50%): {len(result.unstable_codes)}")

    if result.stable_codes:
        print("\n  Stable codes:")
        for code in result.stable_codes:
            score = result.code_stability.get(code, 0)
            print(f"    - {code}: {score:.0%}")

    if result.unstable_codes:
        print("\n  Unstable codes (may not be reliable):")
        for code in result.unstable_codes:
            score = result.code_stability.get(code, 0)
            print(f"    - {code}: {score:.0%}")

    return 0


def _recode_project(store: ProjectStore, args) -> int:
    """Incrementally code new documents added to a completed project."""
    project_id = args.project_id
    try:
        state = store.load(project_id)
    except FileNotFoundError:
        print(f"Project not found: {project_id}", file=sys.stderr)
        return 1

    if len(state.codebook.codes) == 0:
        print("No existing codebook. Run the pipeline first with 'project run'.", file=sys.stderr)
        return 1

    uncoded = state.get_uncoded_doc_ids()
    if not uncoded:
        print("All documents are already coded. Add new documents first with 'project add-docs'.", file=sys.stderr)
        return 1

    refresh_higher_order, refresh_source = _resolve_recode_refresh_policy(state, args)

    from qc_clean.core.pipeline.pipeline_factory import create_incremental_pipeline

    async def save_callback(s):
        store.save(s)

    pipeline = create_incremental_pipeline(
        methodology=state.config.methodology.value,
        on_stage_complete=save_callback,
        refresh_higher_order=refresh_higher_order,
    )

    from qc_clean.core.pipeline.pipeline_engine import PipelineContext
    model_name = getattr(args, "model", None) or state.config.model_name
    ctx = PipelineContext(
        model_name=model_name,
        trace_id=f"qualitative_coding/project/{state.id}/recode/{state.iteration + 1}",
    )

    print(f"Incremental re-coding on project: {state.name}")
    print(f"  Methodology: {state.config.methodology.value}")
    print(f"  Existing codes: {len(state.codebook.codes)}")
    print(f"  Total documents: {state.corpus.num_documents}")
    print(f"  Uncoded documents: {len(uncoded)}")
    print(f"  Model: {model_name}")
    if refresh_higher_order:
        if state.config.methodology == Methodology.GROUNDED_THEORY:
            scope = "GT axial/selective/theory"
        else:
            scope = "thematic perspective/relationship/synthesis"
        print(f"  Refresh higher-order: enabled ({scope}; {refresh_source})")
    print()

    # Reset pipeline status for the incremental run
    state.pipeline_status = PipelineStatus.PENDING

    try:
        state = asyncio.run(pipeline.run(state, ctx))
    except Exception as e:
        store.save(state)
        print(f"\nIncremental coding failed: {e}", file=sys.stderr)
        return 1

    store.save(state)

    print("\nIncremental coding complete.")
    print(f"  Codes: {len(state.codebook.codes)}")
    print(f"  Applications: {len(state.code_applications)}")
    print(f"  Iteration: {state.iteration}")

    return 0


def _resolve_recode_refresh_policy(state: ProjectState, args) -> tuple[bool, str]:
    """Resolve one-run recode overrides against the project-level refresh policy."""
    if getattr(args, "refresh_higher_order", False):
        return True, "command override"
    if getattr(args, "no_refresh_higher_order", False):
        return False, "command override"
    if state.config.auto_refresh_higher_order_on_recode:
        return True, "project policy"
    return False, "default policy"
