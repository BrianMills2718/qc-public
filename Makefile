.PHONY: help test test-quick test-e2e test-all bench bench-package verify-phase0-benchmark-artifact write-phase0-adjudication-package validate-d3-gold validate-d7-gold validate-d3-baseline-package validate-d7-baseline-package validate-inv7-package validate-inv7-live-protocol inv7-live-preflight compare-inv7-packages export-process-tracing-handoff validate-process-tracing-handoff sanitize-run validate-sanitization-package sanitize-prepare-review sanitize-finalize-review sanitized-reviewer-walkthrough verify-sanitized-reviewer-walkthrough validate-d6-bias-protocol d6-bias-preflight validate-d4-codebook-quality-protocol d4-codebook-quality-preflight validate-d8-gt-fidelity-protocol d8-gt-fidelity-preflight validate-sampling-frame-adequacy-protocol sampling-frame-adequacy-preflight validate-d9-interpretive-preference-protocol d9-interpretive-preference-preflight validate-confidence-calibration-protocol confidence-calibration-preflight validate-theoretical-sampling-protocol theoretical-sampling-preflight export-theoretical-sampling-candidates export-theoretical-sampling-results validate-d3-comparison-protocol d3-comparison-preflight validate-d7-comparison-protocol d7-comparison-preflight validate-adjudication-responses validate-adjudication-protocol adjudication-protocol-preflight adjudication-response-preflight import-adjudication-responses lint-scope-phrasing lint-prompt-overrides export-audit-manifest verify-export-audit-manifest export-publish-preflight verify-export-audit-log mirror-export-audit-db verify-export-audit-db write-product-gate-package verify-product-gate-package build-open-science-interview-comparator verify-open-science-interview-comparator build-xai-fungi-transfer-adapter verify-xai-fungi-transfer-adapter preflight-xai-fungi-transfer verify-xai-fungi-transfer-preflight run-xai-fungi-transfer verify-xai-fungi-transfer compare-xai-fungi-transfer verify-xai-fungi-transfer-comparison build-xai-fungi-failure-localization verify-xai-fungi-failure-localization run-open-science-sparse-selection run-open-science-character-budget run-open-science-quote-cap build-scifact-d7-public-comparator build-fever-d7-public-comparator localize-d7-errors diagnose-d7-allocation diagnose-d7-title-signal run-fixed-codebook-d3 run-d7-retrieval run-d7-live-baseline compare-d7-retrieval write-d7-comparison-package compare-d7-package verify-d7-comparison-artifact run-inv7-fixtures run-inv7-live-fixtures adjudication-sample reviewer-demo check lint docs-check reachability reachability-check reachability-baseline repo-stats clean status cost errors
.PHONY: build-xai-fungi-component-commensurability verify-xai-fungi-component-commensurability build-xai-fungi-token-cost-attribution verify-xai-fungi-token-cost-attribution run-xai-fungi-application-route-comparison verify-xai-fungi-application-route-comparison run-xai-fungi-luna-batch32-control verify-xai-fungi-luna-batch32-control

DAYS ?= 7
PROJECT ?= qualitative_coding
LIMIT ?= 20
CONTEXT_CHARS ?= 120
# Prefer the repository environment when present, while retaining an explicit
# override for callers that manage Python elsewhere.
PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

help:  ## Show this help
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'

test:  ## Run deterministic test suite (excludes live LLM E2E)
	$(PYTHON) -m pytest tests/ -m "not live_llm" -v

test-quick:  ## Run tests, minimal output
	$(PYTHON) -m pytest tests/ -m "not live_llm" -x -q

test-e2e:  ## Run live LLM E2E tests
	$(PYTHON) -m pytest tests/test_e2e.py -v

test-all:  ## Run deterministic tests and live LLM E2E tests
	$(PYTHON) -m pytest tests/ -v

bench:  ## Evaluation-harness Phase 0 scorecard (ID=<project_id> [PROJECTS_DIR=path] [D3_GOLD=d3_gold.json] [D3_BASELINES=d3_baselines.json] [D3_PROTOCOL=protocol.json] [GOLD=gold.json] [BASELINES=baselines.json] [PROMPT_INJECTION=inv7.json] [INV7_PROTOCOL=protocol.json] [D6_PROTOCOL=protocol.json] [D4_PROTOCOL=protocol.json] [D8_PROTOCOL=protocol.json] [D9_PROTOCOL=protocol.json] [CONFIDENCE_PROTOCOL=protocol.json] [BIAS_COUNTERFACTUAL=bias.json] [BIAS_STRATIFIED=bias_stratified.json] [CODEBOOK_QUALITY=quality.json] [GT_FIDELITY=gt_fidelity.json] [PREFERENCE=preference.json] [CALIBRATION=calibration.json] [OBS_DB=path] [TRACE_ID=id] [ARTIFACT_DIR=benchmark_results])
	$(PYTHON) scripts/bench_phase0.py $(ID) $(if $(PROJECTS_DIR),--projects-dir $(PROJECTS_DIR),) $(if $(D3_GOLD),--d3-gold-file $(D3_GOLD),) $(if $(D3_BASELINES),--d3-baselines-file $(D3_BASELINES),) $(if $(D3_PROTOCOL),--d3-comparison-protocol-file $(D3_PROTOCOL),) $(if $(GOLD),--gold-file $(GOLD),) $(if $(BASELINES),--d7-baselines-file $(BASELINES),) $(if $(PROMPT_INJECTION),--prompt-injection-file $(PROMPT_INJECTION),) $(if $(INV7_PROTOCOL),--inv7-live-protocol-file $(INV7_PROTOCOL),) $(if $(D6_PROTOCOL),--d6-bias-protocol-file $(D6_PROTOCOL),) $(if $(D4_PROTOCOL),--d4-codebook-quality-protocol-file $(D4_PROTOCOL),) $(if $(D8_PROTOCOL),--d8-gt-fidelity-protocol-file $(D8_PROTOCOL),) $(if $(D9_PROTOCOL),--d9-interpretive-preference-protocol-file $(D9_PROTOCOL),) $(if $(CONFIDENCE_PROTOCOL),--confidence-calibration-protocol-file $(CONFIDENCE_PROTOCOL),) $(if $(BIAS_COUNTERFACTUAL),--bias-counterfactual-file $(BIAS_COUNTERFACTUAL),) $(if $(BIAS_STRATIFIED),--bias-stratified-file $(BIAS_STRATIFIED),) $(if $(CODEBOOK_QUALITY),--codebook-quality-file $(CODEBOOK_QUALITY),) $(if $(GT_FIDELITY),--gt-fidelity-file $(GT_FIDELITY),) $(if $(PREFERENCE),--interpretive-preference-file $(PREFERENCE),) $(if $(CALIBRATION),--confidence-calibration-file $(CALIBRATION),) $(if $(OBS_DB),--observability-db $(OBS_DB),) $(if $(TRACE_ID),--trace-id $(TRACE_ID),) $(if $(ARTIFACT_DIR),--artifact-dir $(ARTIFACT_DIR),)

bench-package:  ## Run Phase 0 from a versioned package manifest (PACKAGE=phase0_package.json)
ifndef PACKAGE
	$(error PACKAGE is required. Usage: make bench-package PACKAGE=phase0_package.json)
endif
	$(PYTHON) scripts/run_phase0_benchmark_package.py $(PACKAGE)

verify-phase0-benchmark-artifact:  ## Verify a Phase 0 benchmark artifact package (ARTIFACT=run-dir-or-manifest.json)
ifndef ARTIFACT
	$(error ARTIFACT is required. Usage: make verify-phase0-benchmark-artifact ARTIFACT=benchmark_results/run-dir)
endif
	$(PYTHON) scripts/verify_phase0_benchmark_artifact.py $(ARTIFACT)

write-phase0-adjudication-package:  ## Write Phase 0 package manifest from D3/D7 adjudication gold (ID=<project_id> OUTPUT=phase0_package.json [D3_GOLD=d3.json] [GOLD=d7.json])
ifndef ID
	$(error ID is required. Usage: make write-phase0-adjudication-package ID=<project_id> OUTPUT=phase0_package.json D3_GOLD=d3.json)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make write-phase0-adjudication-package ID=<project_id> OUTPUT=phase0_package.json D3_GOLD=d3.json)
endif
ifeq ($(strip $(D3_GOLD)$(GOLD)),)
	$(error D3_GOLD or GOLD is required)
endif
	$(PYTHON) scripts/write_phase0_adjudication_package.py $(ID) --output $(OUTPUT) $(if $(D3_GOLD),--d3-gold-file $(D3_GOLD),) $(if $(GOLD),--d7-gold-file $(GOLD),) $(if $(SCORECARD_OUTPUT),--scorecard-output $(SCORECARD_OUTPUT),) $(if $(ARTIFACT_DIR),--artifact-dir $(ARTIFACT_DIR),) $(if $(OBS_DB),--observability-db $(OBS_DB),) $(if $(TRACE_ID),--trace-id $(TRACE_ID),)

validate-d3-gold:  ## Validate a versioned D3 application gold-set package (GOLD=gold_set.json)
ifndef GOLD
	$(error GOLD is required. Usage: make validate-d3-gold GOLD=gold_set.json)
endif
	$(PYTHON) scripts/validate_d3_gold_set.py $(GOLD)

validate-d7-gold:  ## Validate a versioned D7 gold-set package (GOLD=gold_set.json)
ifndef GOLD
	$(error GOLD is required. Usage: make validate-d7-gold GOLD=gold_set.json)
endif
	$(PYTHON) scripts/validate_d7_gold_set.py $(GOLD)

validate-d3-baseline-package:  ## Validate a versioned D3 baseline prediction package (PACKAGE=baseline.json)
ifndef PACKAGE
	$(error PACKAGE is required. Usage: make validate-d3-baseline-package PACKAGE=baseline.json)
endif
	$(PYTHON) scripts/validate_d3_baseline_package.py $(PACKAGE)

validate-d7-baseline-package:  ## Validate a versioned D7 baseline prediction package (PACKAGE=baseline.json)
ifndef PACKAGE
	$(error PACKAGE is required. Usage: make validate-d7-baseline-package PACKAGE=baseline.json)
endif
	$(PYTHON) scripts/validate_d7_baseline_package.py $(PACKAGE)

validate-inv7-package:  ## Validate a versioned INV-7 prompt-injection package (PACKAGE=inv7_package.json)
ifndef PACKAGE
	$(error PACKAGE is required. Usage: make validate-inv7-package PACKAGE=inv7_package.json)
endif
	$(PYTHON) scripts/validate_inv7_prompt_injection_package.py $(PACKAGE)

validate-inv7-live-protocol:  ## Validate a pre-run INV-7 live benchmark protocol (PROTOCOL=protocol.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make validate-inv7-live-protocol PROTOCOL=protocol.json)
endif
	$(PYTHON) scripts/validate_inv7_live_protocol.py $(PROTOCOL)

inv7-live-preflight:  ## Preflight INV-7 live result package against protocol (PROTOCOL=protocol.json PACKAGE=inv7.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make inv7-live-preflight PROTOCOL=protocol.json PACKAGE=inv7.json)
endif
ifndef PACKAGE
	$(error PACKAGE is required. Usage: make inv7-live-preflight PROTOCOL=protocol.json PACKAGE=inv7.json)
endif
	$(PYTHON) scripts/preflight_inv7_live_package.py $(PROTOCOL) $(PACKAGE)

compare-inv7-packages:  ## Compare INV-7 package outcomes (PACKAGES="a.json b.json" [OUTPUT=report.json])
ifndef PACKAGES
	$(error PACKAGES is required. Usage: make compare-inv7-packages PACKAGES="a.json b.json" [OUTPUT=report.json])
endif
	$(PYTHON) scripts/compare_inv7_packages.py $(PACKAGES) $(if $(OUTPUT),--output $(OUTPUT),)

export-process-tracing-handoff:  ## Export QC-to-process-tracing handoff package (ID=<project_id> OUTPUT=handoff.json [PROJECTS_DIR=path] [GENERATED_AT=timestamp])
ifndef ID
	$(error ID is required. Usage: make export-process-tracing-handoff ID=<project_id> OUTPUT=handoff.json)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make export-process-tracing-handoff ID=<project_id> OUTPUT=handoff.json)
endif
	$(PYTHON) scripts/export_process_tracing_handoff.py $(ID) --output $(OUTPUT) $(if $(PROJECTS_DIR),--projects-dir $(PROJECTS_DIR),) $(if $(GENERATED_AT),--generated-at $(GENERATED_AT),)

validate-process-tracing-handoff:  ## Validate QC-to-process-tracing handoff package (PACKAGE=handoff.json)
ifndef PACKAGE
	$(error PACKAGE is required. Usage: make validate-process-tracing-handoff PACKAGE=handoff.json)
endif
	$(PYTHON) scripts/validate_process_tracing_handoff.py $(PACKAGE)

sanitize-run:  ## Run governed plain-text sanitizer request (REQUEST=file WORKSPACE=restricted-dir OUTPUT=package-dir)
ifndef REQUEST
	$(error REQUEST is required. Usage: make sanitize-run REQUEST=request.json WORKSPACE=restricted-dir OUTPUT=package-dir)
endif
ifndef WORKSPACE
	$(error WORKSPACE is required. Usage: make sanitize-run REQUEST=request.json WORKSPACE=restricted-dir OUTPUT=package-dir)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make sanitize-run REQUEST=request.json WORKSPACE=restricted-dir OUTPUT=package-dir)
endif
	$(PYTHON) scripts/run_sanitization.py $(REQUEST) --workspace $(WORKSPACE) --output $(OUTPUT)

validate-sanitization-package:  ## Verify sanitized package (PACKAGE=package-dir)
ifndef PACKAGE
	$(error PACKAGE is required. Usage: make validate-sanitization-package PACKAGE=package-dir)
endif
	$(PYTHON) scripts/validate_sanitization_package.py $(PACKAGE)

sanitize-prepare-review:  ## Prepare restricted sanitizer review packet (REQUEST=file WORKSPACE=restricted-dir)
ifndef REQUEST
	$(error REQUEST is required. Usage: make sanitize-prepare-review REQUEST=request.json WORKSPACE=restricted-dir)
endif
ifndef WORKSPACE
	$(error WORKSPACE is required. Usage: make sanitize-prepare-review REQUEST=request.json WORKSPACE=restricted-dir)
endif
	$(PYTHON) scripts/prepare_sanitization_review.py $(REQUEST) --workspace $(WORKSPACE)

sanitize-finalize-review:  ## Finalize human review (WORKSPACE=dir RESPONSE=file OUTPUT=request.json PRODUCER_COMMIT=ref GENERATION_COMMAND='command')
ifndef WORKSPACE
	$(error WORKSPACE is required)
endif
ifndef RESPONSE
	$(error RESPONSE is required)
endif
ifndef OUTPUT
	$(error OUTPUT is required)
endif
ifndef PRODUCER_COMMIT
	$(error PRODUCER_COMMIT is required)
endif
ifndef GENERATION_COMMAND
	$(error GENERATION_COMMAND is required)
endif
	$(PYTHON) scripts/finalize_sanitization_review.py $(WORKSPACE) $(RESPONSE) --output $(OUTPUT) --producer-commit $(PRODUCER_COMMIT) --generation-command "$(GENERATION_COMMAND)"

sanitized-reviewer-walkthrough:  ## Build public synthetic sanitizer-to-reviewer artifact (OUTPUT=dir PRODUCER_COMMIT=ref)
ifndef OUTPUT
	$(error OUTPUT is required)
endif
ifndef PRODUCER_COMMIT
	$(error PRODUCER_COMMIT is required)
endif
	$(PYTHON) scripts/build_sanitized_reviewer_walkthrough.py --output $(OUTPUT) --producer-commit $(PRODUCER_COMMIT)

verify-sanitized-reviewer-walkthrough:  ## Verify public synthetic walkthrough (ARTIFACT=dir)
ifndef ARTIFACT
	$(error ARTIFACT is required)
endif
	$(PYTHON) scripts/build_sanitized_reviewer_walkthrough.py --output $(ARTIFACT) --verify

validate-d6-bias-protocol:  ## Validate a pre-run D6 bias-audit protocol (PROTOCOL=protocol.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make validate-d6-bias-protocol PROTOCOL=protocol.json)
endif
	$(PYTHON) scripts/validate_d6_bias_protocol.py $(PROTOCOL)

d6-bias-preflight:  ## Preflight D6 bias results against protocol (PROTOCOL=protocol.json [STRATIFIED=bias_stratified.json] [COUNTERFACTUAL=bias_counterfactual.json])
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make d6-bias-preflight PROTOCOL=protocol.json STRATIFIED=bias_stratified.json COUNTERFACTUAL=bias_counterfactual.json)
endif
	$(PYTHON) scripts/preflight_d6_bias_protocol.py $(PROTOCOL) $(if $(STRATIFIED),--stratified-file $(STRATIFIED),) $(if $(COUNTERFACTUAL),--counterfactual-file $(COUNTERFACTUAL),)

validate-d4-codebook-quality-protocol:  ## Validate a pre-evaluation D4 codebook-quality protocol (PROTOCOL=protocol.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make validate-d4-codebook-quality-protocol PROTOCOL=protocol.json)
endif
	$(PYTHON) scripts/validate_d4_codebook_quality_protocol.py $(PROTOCOL)

d4-codebook-quality-preflight:  ## Preflight a D4 result file against a protocol (PROTOCOL=protocol.json QUALITY=quality.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make d4-codebook-quality-preflight PROTOCOL=protocol.json QUALITY=quality.json)
endif
ifndef QUALITY
	$(error QUALITY is required. Usage: make d4-codebook-quality-preflight PROTOCOL=protocol.json QUALITY=quality.json)
endif
	$(PYTHON) scripts/preflight_d4_codebook_quality_protocol.py $(PROTOCOL) --quality-file $(QUALITY)

validate-d8-gt-fidelity-protocol:  ## Validate a pre-evaluation D8 GT-fidelity protocol (PROTOCOL=protocol.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make validate-d8-gt-fidelity-protocol PROTOCOL=protocol.json)
endif
	$(PYTHON) scripts/validate_d8_gt_fidelity_protocol.py $(PROTOCOL)

d8-gt-fidelity-preflight:  ## Preflight D8 GT-fidelity results against a protocol (PROTOCOL=protocol.json GT_FIDELITY=gt_fidelity.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make d8-gt-fidelity-preflight PROTOCOL=protocol.json GT_FIDELITY=gt_fidelity.json)
endif
ifndef GT_FIDELITY
	$(error GT_FIDELITY is required. Usage: make d8-gt-fidelity-preflight PROTOCOL=protocol.json GT_FIDELITY=gt_fidelity.json)
endif
	$(PYTHON) scripts/preflight_d8_gt_fidelity_protocol.py $(PROTOCOL) --gt-fidelity-file $(GT_FIDELITY)

validate-sampling-frame-adequacy-protocol:  ## Validate a sampling-frame adequacy protocol (PROTOCOL=protocol.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make validate-sampling-frame-adequacy-protocol PROTOCOL=protocol.json)
endif
	$(PYTHON) scripts/validate_sampling_frame_adequacy_protocol.py $(PROTOCOL)

sampling-frame-adequacy-preflight:  ## Preflight sampling-frame adequacy results against a protocol (PROTOCOL=protocol.json ADEQUACY=adequacy.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make sampling-frame-adequacy-preflight PROTOCOL=protocol.json ADEQUACY=adequacy.json)
endif
ifndef ADEQUACY
	$(error ADEQUACY is required. Usage: make sampling-frame-adequacy-preflight PROTOCOL=protocol.json ADEQUACY=adequacy.json)
endif
	$(PYTHON) scripts/preflight_sampling_frame_adequacy_protocol.py $(PROTOCOL) --adequacy-file $(ADEQUACY)

validate-d9-interpretive-preference-protocol:  ## Validate a pre-evaluation D9 interpretive-preference protocol (PROTOCOL=protocol.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make validate-d9-interpretive-preference-protocol PROTOCOL=protocol.json)
endif
	$(PYTHON) scripts/validate_d9_interpretive_preference_protocol.py $(PROTOCOL)

d9-interpretive-preference-preflight:  ## Preflight D9 preference results against a protocol (PROTOCOL=protocol.json PREFERENCE=preference.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make d9-interpretive-preference-preflight PROTOCOL=protocol.json PREFERENCE=preference.json)
endif
ifndef PREFERENCE
	$(error PREFERENCE is required. Usage: make d9-interpretive-preference-preflight PROTOCOL=protocol.json PREFERENCE=preference.json)
endif
	$(PYTHON) scripts/preflight_d9_interpretive_preference_protocol.py $(PROTOCOL) --preference-file $(PREFERENCE)

validate-confidence-calibration-protocol:  ## Validate a pre-evaluation confidence-calibration protocol (PROTOCOL=protocol.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make validate-confidence-calibration-protocol PROTOCOL=protocol.json)
endif
	$(PYTHON) scripts/validate_confidence_calibration_protocol.py $(PROTOCOL)

confidence-calibration-preflight:  ## Preflight confidence-calibration results against a protocol (PROTOCOL=protocol.json CALIBRATION=calibration.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make confidence-calibration-preflight PROTOCOL=protocol.json CALIBRATION=calibration.json)
endif
ifndef CALIBRATION
	$(error CALIBRATION is required. Usage: make confidence-calibration-preflight PROTOCOL=protocol.json CALIBRATION=calibration.json)
endif
	$(PYTHON) scripts/preflight_confidence_calibration_protocol.py $(PROTOCOL) --calibration-file $(CALIBRATION)

validate-theoretical-sampling-protocol:  ## Validate a pre-run theoretical-sampling protocol (PROTOCOL=protocol.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make validate-theoretical-sampling-protocol PROTOCOL=protocol.json)
endif
	$(PYTHON) scripts/validate_theoretical_sampling_protocol.py $(PROTOCOL)

theoretical-sampling-preflight:  ## Preflight theoretical-sampling candidates/results against a protocol (PROTOCOL=protocol.json CANDIDATES=candidates.json [RESULTS=results.json])
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make theoretical-sampling-preflight PROTOCOL=protocol.json CANDIDATES=candidates.json [RESULTS=results.json])
endif
ifndef CANDIDATES
	$(error CANDIDATES is required. Usage: make theoretical-sampling-preflight PROTOCOL=protocol.json CANDIDATES=candidates.json [RESULTS=results.json])
endif
	$(PYTHON) scripts/preflight_theoretical_sampling_protocol.py $(PROTOCOL) --candidates-file $(CANDIDATES) $(if $(RESULTS),--results-file $(RESULTS),)

export-theoretical-sampling-candidates:  ## Export loaded-document theoretical-sampling candidates (ID=project_id PROTOCOL=protocol.json OUTPUT=candidates.json [PROJECTS_DIR=path] [MAX=5])
ifndef ID
	$(error ID is required. Usage: make export-theoretical-sampling-candidates ID=project_id PROTOCOL=protocol.json OUTPUT=candidates.json [PROJECTS_DIR=path] [MAX=5])
endif
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make export-theoretical-sampling-candidates ID=project_id PROTOCOL=protocol.json OUTPUT=candidates.json [PROJECTS_DIR=path] [MAX=5])
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make export-theoretical-sampling-candidates ID=project_id PROTOCOL=protocol.json OUTPUT=candidates.json [PROJECTS_DIR=path] [MAX=5])
endif
	$(PYTHON) scripts/export_theoretical_sampling_candidates.py $(ID) $(if $(PROJECTS_DIR),--projects-dir $(PROJECTS_DIR),) --protocol $(PROTOCOL) --output $(OUTPUT) $(if $(MAX),--max-suggestions $(MAX),)

export-theoretical-sampling-results:  ## Export selected theoretical-sampling candidates as a result package (PROTOCOL=protocol.json CANDIDATES=candidates.json SELECTED=candidate_id SUCCESS_CRITERION="..." OUTPUT=results.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make export-theoretical-sampling-results PROTOCOL=protocol.json CANDIDATES=candidates.json SELECTED=candidate_id SUCCESS_CRITERION="..." OUTPUT=results.json)
endif
ifndef CANDIDATES
	$(error CANDIDATES is required. Usage: make export-theoretical-sampling-results PROTOCOL=protocol.json CANDIDATES=candidates.json SELECTED=candidate_id SUCCESS_CRITERION="..." OUTPUT=results.json)
endif
ifndef SELECTED
	$(error SELECTED is required. Usage: make export-theoretical-sampling-results PROTOCOL=protocol.json CANDIDATES=candidates.json SELECTED=candidate_id SUCCESS_CRITERION="..." OUTPUT=results.json)
endif
ifndef SUCCESS_CRITERION
	$(error SUCCESS_CRITERION is required. Usage: make export-theoretical-sampling-results PROTOCOL=protocol.json CANDIDATES=candidates.json SELECTED=candidate_id SUCCESS_CRITERION="..." OUTPUT=results.json)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make export-theoretical-sampling-results PROTOCOL=protocol.json CANDIDATES=candidates.json SELECTED=candidate_id SUCCESS_CRITERION="..." OUTPUT=results.json)
endif
	$(PYTHON) scripts/export_theoretical_sampling_results.py $(PROTOCOL) --candidates-file $(CANDIDATES) --selected-candidate-id $(SELECTED) --success-criterion-met "$(SUCCESS_CRITERION)" --output $(OUTPUT) $(if $(STOPPED),--stopped-by-rule,)

validate-adjudication-responses:  ## Validate completed adjudication sample responses (PACKAGE=sample.json)
ifndef PACKAGE
	$(error PACKAGE is required. Usage: make validate-adjudication-responses PACKAGE=sample.json)
endif
	$(PYTHON) scripts/validate_adjudication_responses.py $(PACKAGE)

validate-adjudication-protocol:  ## Validate pre-registered adjudication protocol package (PROTOCOL=protocol.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make validate-adjudication-protocol PROTOCOL=protocol.json)
endif
	$(PYTHON) scripts/validate_adjudication_protocol.py $(PROTOCOL)

adjudication-protocol-preflight:  ## Preflight protocol against sample package (PROTOCOL=protocol.json SAMPLE=sample.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make adjudication-protocol-preflight PROTOCOL=protocol.json SAMPLE=sample.json)
endif
ifndef SAMPLE
	$(error SAMPLE is required. Usage: make adjudication-protocol-preflight PROTOCOL=protocol.json SAMPLE=sample.json)
endif
	$(PYTHON) scripts/preflight_adjudication_protocol_sample.py $(PROTOCOL) $(SAMPLE)

adjudication-response-preflight:  ## Preflight completed responses against protocol/sample packages (PROTOCOL=protocol.json SAMPLE=sample.json RESPONSES=responses.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make adjudication-response-preflight PROTOCOL=protocol.json SAMPLE=sample.json RESPONSES=responses.json)
endif
ifndef SAMPLE
	$(error SAMPLE is required. Usage: make adjudication-response-preflight PROTOCOL=protocol.json SAMPLE=sample.json RESPONSES=responses.json)
endif
ifndef RESPONSES
	$(error RESPONSES is required. Usage: make adjudication-response-preflight PROTOCOL=protocol.json SAMPLE=sample.json RESPONSES=responses.json)
endif
	$(PYTHON) scripts/preflight_adjudication_responses.py $(PROTOCOL) $(SAMPLE) $(RESPONSES)

import-adjudication-responses:  ## Import completed adjudication responses to D3/D7 gold packages (PACKAGE=responses.json GOLD_SET_ID=id DATASET_NAME=name CODER_COUNT=1 ADJUDICATOR=id PROTOCOL=summary [PREFLIGHT_PROTOCOL=protocol.json PREFLIGHT_SAMPLE=sample.json] [D3_OUTPUT=d3.json] [D7_OUTPUT=d7.json])
ifndef PACKAGE
	$(error PACKAGE is required. Usage: make import-adjudication-responses PACKAGE=responses.json GOLD_SET_ID=id DATASET_NAME=name CODER_COUNT=1 ADJUDICATOR=id PROTOCOL=summary D3_OUTPUT=d3.json)
endif
ifndef GOLD_SET_ID
	$(error GOLD_SET_ID is required)
endif
ifndef DATASET_NAME
	$(error DATASET_NAME is required)
endif
ifndef CODER_COUNT
	$(error CODER_COUNT is required)
endif
ifndef ADJUDICATOR
	$(error ADJUDICATOR is required)
endif
ifndef PROTOCOL
	$(error PROTOCOL is required)
endif
ifeq ($(strip $(D3_OUTPUT)$(D7_OUTPUT)),)
	$(error D3_OUTPUT or D7_OUTPUT is required)
endif
	$(PYTHON) scripts/import_adjudication_responses.py $(PACKAGE) $(if $(D3_OUTPUT),--output-d3 $(D3_OUTPUT),) $(if $(D7_OUTPUT),--output-d7 $(D7_OUTPUT),) --gold-set-id "$(GOLD_SET_ID)" --dataset-name "$(DATASET_NAME)" --split "$(or $(SPLIT),dev)" --coder-count "$(CODER_COUNT)" --adjudicator "$(ADJUDICATOR)" --protocol "$(PROTOCOL)" $(if $(PREFLIGHT_PROTOCOL),--protocol-package $(PREFLIGHT_PROTOCOL),) $(if $(PREFLIGHT_SAMPLE),--sample-package $(PREFLIGHT_SAMPLE),) $(if $(PROMPT_FROZEN),--prompt-frozen,) $(if $(CONTAMINATION_CHECKED),--contamination-checked,) $(if $(NOTES),--notes "$(NOTES)",)

lint-scope-phrasing:  ## Lint report text for unsafe scope phrasing (ID=<project_id> INPUT=report.md)
ifndef ID
	$(error ID is required. Usage: make lint-scope-phrasing ID=<project_id> INPUT=report.md)
endif
ifndef INPUT
	$(error INPUT is required. Usage: make lint-scope-phrasing ID=<project_id> INPUT=report.md)
endif
	$(PYTHON) scripts/lint_scope_phrasing.py $(ID) --input-file $(INPUT) $(if $(PROJECTS_DIR),--projects-dir $(PROJECTS_DIR),)

lint-prompt-overrides:  ## Check prompt override source uses against registry declarations
	$(PYTHON) scripts/check_prompt_override_registry.py

export-audit-manifest:  ## Write export hash manifest (ID=<project_id> FORMAT=json|csv|markdown|qdpx ARTIFACTS="file..." OUTPUT=manifest.json [AUDIT_LOG=events.jsonl] [AUDIT_DB=events.sqlite])
ifndef ID
	$(error ID is required. Usage: make export-audit-manifest ID=<project_id> FORMAT=markdown ARTIFACTS="report.md" OUTPUT=manifest.json)
endif
ifndef FORMAT
	$(error FORMAT is required. Usage: make export-audit-manifest ID=<project_id> FORMAT=markdown ARTIFACTS="report.md" OUTPUT=manifest.json)
endif
ifndef ARTIFACTS
	$(error ARTIFACTS is required. Usage: make export-audit-manifest ID=<project_id> FORMAT=markdown ARTIFACTS="report.md" OUTPUT=manifest.json)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make export-audit-manifest ID=<project_id> FORMAT=markdown ARTIFACTS="report.md" OUTPUT=manifest.json)
endif
	$(PYTHON) scripts/write_export_audit_manifest.py $(ID) --format $(FORMAT) $(foreach file,$(ARTIFACTS),--artifact $(file)) --output $(OUTPUT) $(if $(BASE_DIR),--base-dir $(BASE_DIR),) $(if $(PROJECTS_DIR),--projects-dir $(PROJECTS_DIR),) $(if $(AUDIT_LOG),--audit-log $(AUDIT_LOG),) $(if $(AUDIT_DB),--audit-db $(AUDIT_DB),)

verify-export-audit-manifest:  ## Verify export hash manifest (MANIFEST=manifest.json [BASE_DIR=exports] [ID=<project_id>] [AUDIT_LOG=events.jsonl] [AUDIT_DB=events.sqlite])
ifndef MANIFEST
	$(error MANIFEST is required. Usage: make verify-export-audit-manifest MANIFEST=manifest.json)
endif
	$(PYTHON) scripts/verify_export_audit_manifest.py $(MANIFEST) $(if $(BASE_DIR),--base-dir $(BASE_DIR),) $(if $(ID),--project-id $(ID),) $(if $(PROJECTS_DIR),--projects-dir $(PROJECTS_DIR),) $(if $(AUDIT_LOG),--audit-log $(AUDIT_LOG),) $(if $(AUDIT_DB),--audit-db $(AUDIT_DB),)

export-publish-preflight:  ## Strict publish preflight requiring a valid export manifest (MANIFEST=manifest.json [BASE_DIR=exports] [ID=<project_id>] [OUTPUT=preflight.json] [AUDIT_LOG=events.jsonl] [AUDIT_DB=events.sqlite] [SCOPE_LINT=1])
ifndef MANIFEST
	$(error MANIFEST is required. Usage: make export-publish-preflight MANIFEST=manifest.json)
endif
	$(PYTHON) scripts/export_publish_preflight.py --manifest $(MANIFEST) $(if $(BASE_DIR),--base-dir $(BASE_DIR),) $(if $(ID),--project-id $(ID),) $(if $(PROJECTS_DIR),--projects-dir $(PROJECTS_DIR),) $(if $(OUTPUT),--output $(OUTPUT),) $(if $(AUDIT_LOG),--audit-log $(AUDIT_LOG),) $(if $(AUDIT_DB),--audit-db $(AUDIT_DB),) $(if $(SCOPE_LINT),--scope-lint,)

verify-export-audit-log:  ## Verify local export audit event log (LOG=events.jsonl)
ifndef LOG
	$(error LOG is required. Usage: make verify-export-audit-log LOG=events.jsonl)
endif
	$(PYTHON) scripts/verify_export_audit_event_log.py $(LOG)

mirror-export-audit-db:  ## Mirror verified export audit JSONL into SQLite (LOG=events.jsonl DB=events.sqlite)
ifndef LOG
	$(error LOG is required. Usage: make mirror-export-audit-db LOG=events.jsonl DB=events.sqlite)
endif
ifndef DB
	$(error DB is required. Usage: make mirror-export-audit-db LOG=events.jsonl DB=events.sqlite)
endif
	$(PYTHON) scripts/mirror_export_audit_event_log_db.py $(LOG) --db $(DB)

verify-export-audit-db:  ## Verify local SQLite export audit event mirror (DB=events.sqlite)
ifndef DB
	$(error DB is required. Usage: make verify-export-audit-db DB=events.sqlite)
endif
	$(PYTHON) scripts/verify_export_audit_event_db.py $(DB)

write-product-gate-package:  ## Write product-gate evidence package (ID=<project_id> REVIEWER=reviewer_report.md OUTPUT=product_gate_package.json [AUDIT=report.md] [BASELINES=report_baselines.json] [COMPARISON=report_baseline_comparison.json] [PACKET=report_review_packet.json] [RESPONSE=report_review_response.json] [MANIFEST=manifest.json] [PREFLIGHT=preflight.json])
ifndef ID
	$(error ID is required. Usage: make write-product-gate-package ID=<project_id> REVIEWER=reviewer_report.md OUTPUT=product_gate_package.json)
endif
ifndef REVIEWER
	$(error REVIEWER is required. Usage: make write-product-gate-package ID=<project_id> REVIEWER=reviewer_report.md OUTPUT=product_gate_package.json)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make write-product-gate-package ID=<project_id> REVIEWER=reviewer_report.md OUTPUT=product_gate_package.json)
endif
	$(PYTHON) scripts/write_product_gate_package.py $(ID) --reviewer-report $(REVIEWER) --output $(OUTPUT) $(if $(AUDIT),--audit-report $(AUDIT),) $(if $(BASELINES),--baseline-package $(BASELINES),) $(if $(COMPARISON),--baseline-comparison $(COMPARISON),) $(if $(PACKET),--review-packet $(PACKET),) $(if $(RESPONSE),--review-response $(RESPONSE),) $(if $(MANIFEST),--export-manifest $(MANIFEST),) $(if $(PREFLIGHT),--publish-preflight $(PREFLIGHT),)

verify-product-gate-package:  ## Verify product-gate evidence package (PACKAGE=product_gate_package.json [BASE_DIR=.] [OUTPUT=verification.json])
ifndef PACKAGE
	$(error PACKAGE is required. Usage: make verify-product-gate-package PACKAGE=product_gate_package.json)
endif
	$(PYTHON) scripts/verify_product_gate_package.py $(PACKAGE) $(if $(BASE_DIR),--base-dir $(BASE_DIR),) $(if $(OUTPUT),--output $(OUTPUT),)

MODE ?= lexical_bm25

build-open-science-interview-comparator:  ## Build pinned Open Science bundle (SOURCE_DIR=dir METADATA=record.json OUTPUT=dir)
ifndef SOURCE_DIR
	$(error SOURCE_DIR is required. Usage: make build-open-science-interview-comparator SOURCE_DIR=dir METADATA=record.json OUTPUT=dir)
endif
ifndef METADATA
	$(error METADATA is required. Usage: make build-open-science-interview-comparator SOURCE_DIR=dir METADATA=record.json OUTPUT=dir)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make build-open-science-interview-comparator SOURCE_DIR=dir METADATA=record.json OUTPUT=dir)
endif
	$(PYTHON) scripts/build_open_science_interview_comparator.py $(SOURCE_DIR) $(METADATA) $(OUTPUT)

verify-open-science-interview-comparator:  ## Verify Open Science bundle (BUNDLE=dir)
ifndef BUNDLE
	$(error BUNDLE is required. Usage: make verify-open-science-interview-comparator BUNDLE=dir)
endif
	$(PYTHON) scripts/verify_open_science_interview_comparator.py $(BUNDLE)

build-xai-fungi-transfer-adapter:  ## Build pinned XAI-FUNGI bundle (SOURCE_DIR=dir OUTPUT=dir)
ifndef SOURCE_DIR
	$(error SOURCE_DIR is required. Usage: make build-xai-fungi-transfer-adapter SOURCE_DIR=dir OUTPUT=dir)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make build-xai-fungi-transfer-adapter SOURCE_DIR=dir OUTPUT=dir)
endif
	$(PYTHON) scripts/build_xai_fungi_transfer_adapter.py $(SOURCE_DIR) $(OUTPUT)

verify-xai-fungi-transfer-adapter:  ## Verify XAI-FUNGI bundle (BUNDLE=dir)
ifndef BUNDLE
	$(error BUNDLE is required. Usage: make verify-xai-fungi-transfer-adapter BUNDLE=dir)
endif
	$(PYTHON) scripts/verify_xai_fungi_transfer_adapter.py $(BUNDLE)

preflight-xai-fungi-transfer:  ## Build zero-call XAI-FUNGI unit preflight (SOURCE_BUNDLE=dir OUTPUT=dir)
ifndef SOURCE_BUNDLE
	$(error SOURCE_BUNDLE is required. Usage: make preflight-xai-fungi-transfer SOURCE_BUNDLE=dir OUTPUT=dir)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make preflight-xai-fungi-transfer SOURCE_BUNDLE=dir OUTPUT=dir)
endif
	$(PYTHON) scripts/preflight_xai_fungi_transfer.py $(SOURCE_BUNDLE) $(OUTPUT)

verify-xai-fungi-transfer-preflight:  ## Verify XAI-FUNGI unit preflight (PREFLIGHT=dir SOURCE_BUNDLE=dir)
ifndef PREFLIGHT
	$(error PREFLIGHT is required. Usage: make verify-xai-fungi-transfer-preflight PREFLIGHT=dir SOURCE_BUNDLE=dir)
endif
ifndef SOURCE_BUNDLE
	$(error SOURCE_BUNDLE is required. Usage: make verify-xai-fungi-transfer-preflight PREFLIGHT=dir SOURCE_BUNDLE=dir)
endif
	$(PYTHON) scripts/verify_xai_fungi_transfer_preflight.py $(PREFLIGHT) $(SOURCE_BUNDLE)

run-xai-fungi-transfer:  ## Run/resume Plan #289 (SOURCE_BUNDLE=dir PREFLIGHT=dir CHECKPOINT=file OUTPUT=dir)
	@test -n "$(SOURCE_BUNDLE)" || (echo "SOURCE_BUNDLE is required" >&2; exit 2)
	@test -n "$(PREFLIGHT)" || (echo "PREFLIGHT is required" >&2; exit 2)
	@test -n "$(CHECKPOINT)" || (echo "CHECKPOINT is required" >&2; exit 2)
	@test -n "$(OUTPUT)" || (echo "OUTPUT is required" >&2; exit 2)
	$(PYTHON) scripts/run_xai_fungi_transfer.py $(SOURCE_BUNDLE) $(PREFLIGHT) $(CHECKPOINT) $(OUTPUT) $(if $(OBSERVABILITY_DB),--observability-db $(OBSERVABILITY_DB),)

verify-xai-fungi-transfer:  ## Verify Plan #289 system bundle (SYSTEM=dir SOURCE_BUNDLE=dir PREFLIGHT=dir [CHECKPOINT=file])
	@test -n "$(SYSTEM)" || (echo "SYSTEM is required" >&2; exit 2)
	@test -n "$(SOURCE_BUNDLE)" || (echo "SOURCE_BUNDLE is required" >&2; exit 2)
	@test -n "$(PREFLIGHT)" || (echo "PREFLIGHT is required" >&2; exit 2)
	$(PYTHON) scripts/verify_xai_fungi_transfer.py $(SYSTEM) $(SOURCE_BUNDLE) $(PREFLIGHT) $(if $(CHECKPOINT),--checkpoint $(CHECKPOINT),)

compare-xai-fungi-transfer:  ## Compare Plan #289 (SYSTEM=dir SOURCE_BUNDLE=dir PREFLIGHT=dir SEMANTIC_CHECKPOINT=file OUTPUT=dir)
	@test -n "$(SYSTEM)" || (echo "SYSTEM is required" >&2; exit 2)
	@test -n "$(SOURCE_BUNDLE)" || (echo "SOURCE_BUNDLE is required" >&2; exit 2)
	@test -n "$(PREFLIGHT)" || (echo "PREFLIGHT is required" >&2; exit 2)
	@test -n "$(SEMANTIC_CHECKPOINT)" || (echo "SEMANTIC_CHECKPOINT is required" >&2; exit 2)
	@test -n "$(OUTPUT)" || (echo "OUTPUT is required" >&2; exit 2)
	$(PYTHON) scripts/compare_xai_fungi_transfer.py $(SYSTEM) $(SOURCE_BUNDLE) $(PREFLIGHT) $(SEMANTIC_CHECKPOINT) $(OUTPUT) $(if $(OBSERVABILITY_DB),--observability-db $(OBSERVABILITY_DB),)

verify-xai-fungi-transfer-comparison:  ## Verify Plan #289 comparison bundle (COMPARISON=dir [SEMANTIC_CHECKPOINT=file])
	@test -n "$(COMPARISON)" || (echo "COMPARISON is required" >&2; exit 2)
	$(PYTHON) scripts/verify_xai_fungi_transfer_comparison.py $(COMPARISON) $(if $(SEMANTIC_CHECKPOINT),--checkpoint $(SEMANTIC_CHECKPOINT),)

build-xai-fungi-thematic-prompt-compaction:  ## Build zero-call Plan #295 bundle
	@test -n "$(SOURCE_BUNDLE)" || (echo "SOURCE_BUNDLE is required" >&2; exit 2)
	@test -n "$(PREFLIGHT)" || (echo "PREFLIGHT is required" >&2; exit 2)
	@test -n "$(SYSTEM)" || (echo "SYSTEM is required" >&2; exit 2)
	@test -n "$(OUTPUT)" || (echo "OUTPUT is required" >&2; exit 2)
	$(PYTHON) scripts/build_xai_fungi_thematic_prompt_compaction.py $(SOURCE_BUNDLE) $(PREFLIGHT) $(SYSTEM) $(OUTPUT)

verify-xai-fungi-thematic-prompt-compaction:  ## Verify Plan #295 bundle
	@test -n "$(BUNDLE)" || (echo "BUNDLE is required" >&2; exit 2)
	$(PYTHON) scripts/verify_xai_fungi_thematic_prompt_compaction.py $(BUNDLE)

run-xai-fungi-application-route-comparison:  ## Run/resume Plan #293 frozen-subset route comparison
	@test -n "$(SOURCE_BUNDLE)" || (echo "SOURCE_BUNDLE is required" >&2; exit 2)
	@test -n "$(PREFLIGHT)" || (echo "PREFLIGHT is required" >&2; exit 2)
	@test -n "$(SYSTEM)" || (echo "SYSTEM is required" >&2; exit 2)
	@test -n "$(CHECKPOINT)" || (echo "CHECKPOINT is required" >&2; exit 2)
	@test -n "$(OUTPUT)" || (echo "OUTPUT is required" >&2; exit 2)
	$(PYTHON) scripts/run_xai_fungi_application_route_comparison.py $(SOURCE_BUNDLE) $(PREFLIGHT) $(SYSTEM) $(CHECKPOINT) $(OUTPUT) $(if $(OBSERVABILITY_DB),--observability-db $(OBSERVABILITY_DB),)

verify-xai-fungi-application-route-comparison:  ## Verify Plan #293 local comparison bundle
	@test -n "$(BUNDLE)" || (echo "BUNDLE is required" >&2; exit 2)
	$(PYTHON) scripts/verify_xai_fungi_application_route_comparison.py $(BUNDLE)

run-xai-fungi-luna-batch32-control:  ## Run/resume Plan #294 same-model batching control
	@test -n "$(SOURCE_BUNDLE)" || (echo "SOURCE_BUNDLE is required" >&2; exit 2)
	@test -n "$(PREFLIGHT)" || (echo "PREFLIGHT is required" >&2; exit 2)
	@test -n "$(SYSTEM)" || (echo "SYSTEM is required" >&2; exit 2)
	@test -n "$(CHECKPOINT)" || (echo "CHECKPOINT is required" >&2; exit 2)
	@test -n "$(OUTPUT)" || (echo "OUTPUT is required" >&2; exit 2)
	$(PYTHON) scripts/run_xai_fungi_luna_batch32_control.py $(SOURCE_BUNDLE) $(PREFLIGHT) $(SYSTEM) $(CHECKPOINT) $(OUTPUT) $(if $(OBSERVABILITY_DB),--observability-db $(OBSERVABILITY_DB),)

verify-xai-fungi-luna-batch32-control:  ## Verify Plan #294 local control bundle
	@test -n "$(BUNDLE)" || (echo "BUNDLE is required" >&2; exit 2)
	$(PYTHON) scripts/verify_xai_fungi_luna_batch32_control.py $(BUNDLE)

build-xai-fungi-failure-localization:  ## Build Plan #290 zero-call diagnostic
	@test -n "$(SYSTEM)" || (echo "SYSTEM is required" >&2; exit 2)
	@test -n "$(COMPARISON)" || (echo "COMPARISON is required" >&2; exit 2)
	@test -n "$(SEMANTIC_CHECKPOINT)" || (echo "SEMANTIC_CHECKPOINT is required" >&2; exit 2)
	@test -n "$(SOURCE_BUNDLE)" || (echo "SOURCE_BUNDLE is required" >&2; exit 2)
	@test -n "$(PREFLIGHT)" || (echo "PREFLIGHT is required" >&2; exit 2)
	@test -n "$(OUTPUT)" || (echo "OUTPUT is required" >&2; exit 2)
	$(PYTHON) scripts/build_xai_fungi_failure_localization.py $(SYSTEM) $(COMPARISON) $(SEMANTIC_CHECKPOINT) $(SOURCE_BUNDLE) $(PREFLIGHT) $(OUTPUT)

verify-xai-fungi-failure-localization:  ## Verify/reproduce Plan #290 diagnostic
	@test -n "$(BUNDLE)" || (echo "BUNDLE is required" >&2; exit 2)
	@test -n "$(SYSTEM)" || (echo "SYSTEM is required" >&2; exit 2)
	@test -n "$(COMPARISON)" || (echo "COMPARISON is required" >&2; exit 2)
	@test -n "$(SEMANTIC_CHECKPOINT)" || (echo "SEMANTIC_CHECKPOINT is required" >&2; exit 2)
	@test -n "$(SOURCE_BUNDLE)" || (echo "SOURCE_BUNDLE is required" >&2; exit 2)
	@test -n "$(PREFLIGHT)" || (echo "PREFLIGHT is required" >&2; exit 2)
	$(PYTHON) scripts/verify_xai_fungi_failure_localization.py $(BUNDLE) $(SYSTEM) $(COMPARISON) $(SEMANTIC_CHECKPOINT) $(SOURCE_BUNDLE) $(PREFLIGHT)

build-xai-fungi-component-commensurability:  ## Build Plan #291 zero-call component diagnostic
	@test -n "$(LOCALIZATION)" || (echo "LOCALIZATION is required" >&2; exit 2)
	@test -n "$(OUTPUT)" || (echo "OUTPUT is required" >&2; exit 2)
	$(PYTHON) scripts/build_xai_fungi_component_commensurability.py $(LOCALIZATION) $(OUTPUT)

verify-xai-fungi-component-commensurability:  ## Verify/reproduce Plan #291 diagnostic
	@test -n "$(BUNDLE)" || (echo "BUNDLE is required" >&2; exit 2)
	@test -n "$(LOCALIZATION)" || (echo "LOCALIZATION is required" >&2; exit 2)
	$(PYTHON) scripts/verify_xai_fungi_component_commensurability.py $(BUNDLE) $(LOCALIZATION)

build-xai-fungi-token-cost-attribution:  ## Build Plan #292 zero-call cost diagnostic
	@test -n "$(SOURCE_BUNDLE)" || (echo "SOURCE_BUNDLE is required" >&2; exit 2)
	@test -n "$(PREFLIGHT)" || (echo "PREFLIGHT is required" >&2; exit 2)
	@test -n "$(SYSTEM)" || (echo "SYSTEM is required" >&2; exit 2)
	@test -n "$(COMPARISON)" || (echo "COMPARISON is required" >&2; exit 2)
	@test -n "$(CHECKPOINT)" || (echo "CHECKPOINT is required" >&2; exit 2)
	@test -n "$(SEMANTIC_CHECKPOINT)" || (echo "SEMANTIC_CHECKPOINT is required" >&2; exit 2)
	@test -n "$(OBSERVABILITY_DB)" || (echo "OBSERVABILITY_DB is required" >&2; exit 2)
	@test -n "$(OUTPUT)" || (echo "OUTPUT is required" >&2; exit 2)
	$(PYTHON) scripts/build_xai_fungi_token_cost_attribution.py $(SOURCE_BUNDLE) $(PREFLIGHT) $(SYSTEM) $(COMPARISON) $(CHECKPOINT) $(SEMANTIC_CHECKPOINT) $(OBSERVABILITY_DB) $(OUTPUT)

verify-xai-fungi-token-cost-attribution:  ## Verify/reproduce Plan #292 diagnostic
	@test -n "$(BUNDLE)" || (echo "BUNDLE is required" >&2; exit 2)
	@test -n "$(SOURCE_BUNDLE)" || (echo "SOURCE_BUNDLE is required" >&2; exit 2)
	@test -n "$(PREFLIGHT)" || (echo "PREFLIGHT is required" >&2; exit 2)
	@test -n "$(SYSTEM)" || (echo "SYSTEM is required" >&2; exit 2)
	@test -n "$(COMPARISON)" || (echo "COMPARISON is required" >&2; exit 2)
	@test -n "$(CHECKPOINT)" || (echo "CHECKPOINT is required" >&2; exit 2)
	@test -n "$(SEMANTIC_CHECKPOINT)" || (echo "SEMANTIC_CHECKPOINT is required" >&2; exit 2)
	@test -n "$(OBSERVABILITY_DB)" || (echo "OBSERVABILITY_DB is required" >&2; exit 2)
	$(PYTHON) scripts/verify_xai_fungi_token_cost_attribution.py $(BUNDLE) $(SOURCE_BUNDLE) $(PREFLIGHT) $(SYSTEM) $(COMPARISON) $(CHECKPOINT) $(SEMANTIC_CHECKPOINT) $(OBSERVABILITY_DB)

run-open-science-sparse-selection:  ## Run zero-call Plan #278 diagnostic (STATE=... HUMAN=... OUTPUT=...)
	@test -n "$(STATE)" || (echo "STATE is required" >&2; exit 2)
	@test -n "$(HUMAN)" || (echo "HUMAN is required" >&2; exit 2)
	@test -n "$(OUTPUT)" || (echo "OUTPUT is required" >&2; exit 2)
	PYTHONPATH=. $(PYTHON) scripts/run_open_science_sparse_selection.py $(STATE) $(HUMAN) $(OUTPUT) --budget $(or $(BUDGET),20)

run-open-science-character-budget:  ## Run zero-call Plan #279 exact-length control
	@test -n "$(STATE)" || (echo "STATE is required" >&2; exit 2)
	@test -n "$(HUMAN)" || (echo "HUMAN is required" >&2; exit 2)
	@test -n "$(OUTPUT)" || (echo "OUTPUT is required" >&2; exit 2)
	PYTHONPATH=. $(PYTHON) scripts/run_open_science_sparse_selection.py $(STATE) $(HUMAN) $(OUTPUT) --budget $(or $(BUDGET),20) --preserve-baseline-lengths

run-open-science-quote-cap:  ## Run paired live Plan #280 quote-cap experiment
	@test -n "$(STATE)" || (echo "STATE is required" >&2; exit 2)
	@test -n "$(HUMAN)" || (echo "HUMAN is required" >&2; exit 2)
	@test -n "$(OUTPUT)" || (echo "OUTPUT is required" >&2; exit 2)
	PYTHONPATH=. $(PYTHON) scripts/run_open_science_quote_cap.py $(STATE) $(HUMAN) $(OUTPUT) --model $(or $(MODEL),openrouter/deepseek/deepseek-v4-flash) --max-budget $(or $(MAX_BUDGET),1.0)

build-scifact-d7-public-comparator:  ## Build pinned SciFact D7 bundle (CORPUS=corpus.jsonl CLAIMS=claims_dev.jsonl OUTPUT=dir)
ifndef CORPUS
	$(error CORPUS is required. Usage: make build-scifact-d7-public-comparator CORPUS=corpus.jsonl CLAIMS=claims_dev.jsonl OUTPUT=dir)
endif
ifndef CLAIMS
	$(error CLAIMS is required. Usage: make build-scifact-d7-public-comparator CORPUS=corpus.jsonl CLAIMS=claims_dev.jsonl OUTPUT=dir)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make build-scifact-d7-public-comparator CORPUS=corpus.jsonl CLAIMS=claims_dev.jsonl OUTPUT=dir)
endif
	$(PYTHON) scripts/build_scifact_d7_public_comparator.py $(CORPUS) $(CLAIMS) $(OUTPUT)

build-fever-d7-public-comparator:  ## Build pinned FEVER D7 bundle (WIKI=fever_wiki_pages.zip CLAIMS=fever_dev.jsonl OUTPUT=dir)
ifndef WIKI
	$(error WIKI is required. Usage: make build-fever-d7-public-comparator WIKI=fever_wiki_pages.zip CLAIMS=fever_dev.jsonl OUTPUT=dir)
endif
ifndef CLAIMS
	$(error CLAIMS is required. Usage: make build-fever-d7-public-comparator WIKI=fever_wiki_pages.zip CLAIMS=fever_dev.jsonl OUTPUT=dir)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make build-fever-d7-public-comparator WIKI=fever_wiki_pages.zip CLAIMS=fever_dev.jsonl OUTPUT=dir)
endif
	$(PYTHON) scripts/build_fever_d7_public_comparator.py $(WIKI) $(CLAIMS) $(OUTPUT)

localize-d7-errors:  ## Write aggregate D7 error localization (GOLD=gold.json PREDICTIONS=predictions.json OUTPUT=report.json [BASELINE=name])
ifndef GOLD
	$(error GOLD is required. Usage: make localize-d7-errors GOLD=gold.json PREDICTIONS=predictions.json OUTPUT=report.json)
endif
ifndef PREDICTIONS
	$(error PREDICTIONS is required. Usage: make localize-d7-errors GOLD=gold.json PREDICTIONS=predictions.json OUTPUT=report.json)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make localize-d7-errors GOLD=gold.json PREDICTIONS=predictions.json OUTPUT=report.json)
endif
	$(PYTHON) scripts/localize_d7_retrieval_errors.py $(GOLD) $(PREDICTIONS) $(OUTPUT) $(if $(BASELINE),--baseline-name $(BASELINE),)

diagnose-d7-allocation:  ## Write gold-free D7 allocation diagnostic (PREDICTIONS=top50.json OUTPUT=report.json)
ifndef PREDICTIONS
	$(error PREDICTIONS is required. Usage: make diagnose-d7-allocation PREDICTIONS=top50.json OUTPUT=report.json)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make diagnose-d7-allocation PREDICTIONS=top50.json OUTPUT=report.json)
endif
	$(PYTHON) scripts/diagnose_d7_allocation.py $(PREDICTIONS) $(OUTPUT)

diagnose-d7-title-signal:  ## Write gold-free SciFact/FEVER title diagnostic (SCIFACT_STATE=state.json FEVER_STATE=state.json OUTPUT=report.json)
ifndef SCIFACT_STATE
	$(error SCIFACT_STATE is required. Usage: make diagnose-d7-title-signal SCIFACT_STATE=state.json FEVER_STATE=state.json OUTPUT=report.json)
endif
ifndef FEVER_STATE
	$(error FEVER_STATE is required. Usage: make diagnose-d7-title-signal SCIFACT_STATE=state.json FEVER_STATE=state.json OUTPUT=report.json)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make diagnose-d7-title-signal SCIFACT_STATE=state.json FEVER_STATE=state.json OUTPUT=report.json)
endif
	$(PYTHON) scripts/diagnose_d7_title_signal.py $(SCIFACT_STATE) $(FEVER_STATE) $(OUTPUT)

run-fixed-codebook-d3:  ## Run fixed-codebook D3 comparator (COMPARATOR=dir OUTPUT=dir [MODEL=deepseek/deepseek-chat] [PROMPT_PROFILE=annomi_v1])
ifndef COMPARATOR
	$(error COMPARATOR is required. Usage: make run-fixed-codebook-d3 COMPARATOR=dir OUTPUT=dir MODEL=<model>)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make run-fixed-codebook-d3 COMPARATOR=dir OUTPUT=dir MODEL=<model>)
endif
	$(PYTHON) scripts/run_fixed_codebook_d3.py $(COMPARATOR) --output-dir $(OUTPUT) $(if $(MODEL),--model $(MODEL),) $(if $(BATCH_SIZE),--batch-size $(BATCH_SIZE),) $(if $(MAX_SEGMENTS),--max-segments $(MAX_SEGMENTS),) $(if $(TRACE_ID),--trace-id $(TRACE_ID),) $(if $(MAX_BUDGET),--max-budget $(MAX_BUDGET),) $(if $(PROMPT_PROFILE),--prompt-profile $(PROMPT_PROFILE),) $(if $(MAX_CONCURRENCY),--max-concurrency $(MAX_CONCURRENCY),) $(if $(REQUIRE_PROVIDER_PARAMETERS),--require-provider-parameters,) $(if $(CHECKPOINT_FILE),--checkpoint-file $(CHECKPOINT_FILE),) $(foreach provider,$(PROVIDER_ONLY),--provider-only $(provider))

run-d7-retrieval:  ## Export D7 retrieval baseline predictions (ID=<project_id> OUTPUT=predictions.json [PROJECTS_DIR=path] [MODE=lexical_bm25] [MODEL=embedding-model] [CANDIDATES=5])
ifndef ID
	$(error ID is required. Usage: make run-d7-retrieval ID=<project_id> OUTPUT=predictions.json)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make run-d7-retrieval ID=<project_id> OUTPUT=predictions.json)
endif
	$(PYTHON) scripts/run_d7_retrieval.py $(ID) $(if $(PROJECTS_DIR),--projects-dir $(PROJECTS_DIR),) --output $(OUTPUT) --retrieval-mode $(MODE) $(if $(MODEL),--embedding-model $(MODEL),) $(if $(CANDIDATES),--candidates-per-claim $(CANDIDATES),)

run-d7-live-baseline:  ## Export opt-in live D7 baseline predictions (ID=<project_id> OUTPUT=live_baseline.json [PROJECTS_DIR=path] [MODEL=openrouter/deepseek/deepseek-v4-flash] [MODE=lexical_bm25] [CANDIDATES=5])
ifndef ID
	$(error ID is required. Usage: make run-d7-live-baseline ID=<project_id> OUTPUT=live_baseline.json MODEL=<model>)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make run-d7-live-baseline ID=<project_id> OUTPUT=live_baseline.json MODEL=<model>)
endif
	$(PYTHON) scripts/run_d7_live_baseline.py $(ID) $(if $(PROJECTS_DIR),--projects-dir $(PROJECTS_DIR),) --output $(OUTPUT) $(if $(MODEL),--model $(MODEL),) --retrieval-mode $(MODE) $(if $(CANDIDATES),--candidates-per-claim $(CANDIDATES),) $(if $(TRACE_ID),--trace-id $(TRACE_ID),) $(if $(MAX_BUDGET),--max-budget $(MAX_BUDGET),)

compare-d7-retrieval:  ## Compare D7 retrieval predictions (ID=<project_id> GOLD=gold.json PREDICTIONS="a.json b.json" [PROJECTS_DIR=path] [PROTOCOL=protocol.json] [OUTPUT=report.json] [ARTIFACT_DIR=benchmark_results])
ifndef ID
	$(error ID is required. Usage: make compare-d7-retrieval ID=<project_id> GOLD=gold.json PREDICTIONS="a.json b.json")
endif
ifndef GOLD
	$(error GOLD is required. Usage: make compare-d7-retrieval ID=<project_id> GOLD=gold.json PREDICTIONS="a.json b.json")
endif
ifndef PREDICTIONS
	$(error PREDICTIONS is required. Usage: make compare-d7-retrieval ID=<project_id> GOLD=gold.json PREDICTIONS="a.json b.json")
endif
	$(PYTHON) scripts/compare_d7_retrieval.py $(ID) $(if $(PROJECTS_DIR),--projects-dir $(PROJECTS_DIR),) --gold-file $(GOLD) $(foreach file,$(PREDICTIONS),--predictions-file $(file)) $(if $(PROTOCOL),--protocol-package $(PROTOCOL),) $(if $(OUTPUT),--output $(OUTPUT),) $(if $(ARTIFACT_DIR),--artifact-dir $(ARTIFACT_DIR),)

write-d7-comparison-package:  ## Write D7 comparison package manifest (ID=<project_id> GOLD=gold.json PREDICTIONS="a.json b.json" OUTPUT=d7_package.json [PROJECTS_DIR=path])
ifndef ID
	$(error ID is required. Usage: make write-d7-comparison-package ID=<project_id> GOLD=gold.json PREDICTIONS="a.json b.json" OUTPUT=d7_package.json)
endif
ifndef GOLD
	$(error GOLD is required. Usage: make write-d7-comparison-package ID=<project_id> GOLD=gold.json PREDICTIONS="a.json b.json" OUTPUT=d7_package.json)
endif
ifndef PREDICTIONS
	$(error PREDICTIONS is required. Usage: make write-d7-comparison-package ID=<project_id> GOLD=gold.json PREDICTIONS="a.json b.json" OUTPUT=d7_package.json)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make write-d7-comparison-package ID=<project_id> GOLD=gold.json PREDICTIONS="a.json b.json" OUTPUT=d7_package.json)
endif
	$(PYTHON) scripts/write_d7_comparison_package.py $(ID) $(if $(PROJECTS_DIR),--projects-dir $(PROJECTS_DIR),) --output $(OUTPUT) --gold-file $(GOLD) $(foreach file,$(PREDICTIONS),--predictions-file $(file)) $(if $(PROTOCOL),--protocol-package $(PROTOCOL),) $(if $(COMPARISON_OUTPUT),--comparison-output $(COMPARISON_OUTPUT),) $(if $(ARTIFACT_DIR),--artifact-dir $(ARTIFACT_DIR),) $(if $(VERIFY_ARTIFACT),--verify-artifact,)

verify-d7-comparison-artifact:  ## Verify a D7 comparison artifact package (ARTIFACT=run-dir-or-manifest.json)
ifndef ARTIFACT
	$(error ARTIFACT is required. Usage: make verify-d7-comparison-artifact ARTIFACT=benchmark_results/run-dir)
endif
	$(PYTHON) scripts/verify_d7_comparison_artifact.py $(ARTIFACT)

compare-d7-package:  ## Run D7 comparison from a strict package manifest (PACKAGE=d7_comparison_package.json)
ifndef PACKAGE
	$(error PACKAGE is required. Usage: make compare-d7-package PACKAGE=d7_comparison_package.json)
endif
	$(PYTHON) scripts/run_d7_comparison_package.py $(PACKAGE)

validate-d3-comparison-protocol:  ## Validate a D3 baseline comparison protocol (PROTOCOL=protocol.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make validate-d3-comparison-protocol PROTOCOL=protocol.json)
endif
	$(PYTHON) scripts/validate_d3_comparison_protocol.py $(PROTOCOL)

d3-comparison-preflight:  ## Preflight D3 comparison inputs (PROTOCOL=protocol.json GOLD=d3_gold.json PREDICTIONS="a.json b.json")
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make d3-comparison-preflight PROTOCOL=protocol.json GOLD=d3_gold.json PREDICTIONS="a.json b.json")
endif
ifndef GOLD
	$(error GOLD is required. Usage: make d3-comparison-preflight PROTOCOL=protocol.json GOLD=d3_gold.json PREDICTIONS="a.json b.json")
endif
ifndef PREDICTIONS
	$(error PREDICTIONS is required. Usage: make d3-comparison-preflight PROTOCOL=protocol.json GOLD=d3_gold.json PREDICTIONS="a.json b.json")
endif
	$(PYTHON) scripts/preflight_d3_comparison.py $(PROTOCOL) $(GOLD) $(PREDICTIONS)

validate-d7-comparison-protocol:  ## Validate a D7 retrieval comparison protocol (PROTOCOL=protocol.json)
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make validate-d7-comparison-protocol PROTOCOL=protocol.json)
endif
	$(PYTHON) scripts/validate_d7_comparison_protocol.py $(PROTOCOL)

d7-comparison-preflight:  ## Preflight D7 comparison inputs (PROTOCOL=protocol.json GOLD=gold.json PREDICTIONS="a.json b.json")
ifndef PROTOCOL
	$(error PROTOCOL is required. Usage: make d7-comparison-preflight PROTOCOL=protocol.json GOLD=gold.json PREDICTIONS="a.json b.json")
endif
ifndef GOLD
	$(error GOLD is required. Usage: make d7-comparison-preflight PROTOCOL=protocol.json GOLD=gold.json PREDICTIONS="a.json b.json")
endif
ifndef PREDICTIONS
	$(error PREDICTIONS is required. Usage: make d7-comparison-preflight PROTOCOL=protocol.json GOLD=gold.json PREDICTIONS="a.json b.json")
endif
	$(PYTHON) scripts/preflight_d7_comparison.py $(PROTOCOL) $(GOLD) $(PREDICTIONS)

run-inv7-fixtures:  ## Run deterministic INV-7 structural fixtures (OUTPUT=inv7.json)
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make run-inv7-fixtures OUTPUT=inv7.json)
endif
	$(PYTHON) scripts/run_inv7_fixtures.py --output $(OUTPUT)

run-inv7-live-fixtures:  ## Run live INV-7 model fixtures (OUTPUT=inv7_live.json [MODEL=openrouter/deepseek/deepseek-v4-flash] [TRACE_ID=id] [MAX_BUDGET=1.0] [FIXTURES=manifest.json])
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make run-inv7-live-fixtures OUTPUT=inv7_live.json MODEL=<model>)
endif
	$(PYTHON) scripts/run_inv7_live_fixtures.py --output $(OUTPUT) $(if $(FIXTURES),--fixtures $(FIXTURES),) $(if $(MODEL),--model $(MODEL),) $(if $(TRACE_ID),--trace-id $(TRACE_ID),) $(if $(MAX_BUDGET),--max-budget $(MAX_BUDGET),)

adjudication-sample:  ## Export an unlabeled adjudication sample package (ID=<project_id> OUTPUT=sample.json [PROJECTS_DIR=path] [LIMIT=20] [CONTEXT_CHARS=120])
ifndef ID
	$(error ID is required. Usage: make adjudication-sample ID=<project_id> OUTPUT=sample.json)
endif
ifndef OUTPUT
	$(error OUTPUT is required. Usage: make adjudication-sample ID=<project_id> OUTPUT=sample.json)
endif
	$(PYTHON) qc_cli.py project $(if $(PROJECTS_DIR),--projects-dir $(PROJECTS_DIR),) adjudication-sample $(ID) --output-file $(OUTPUT) --limit-per-type $(LIMIT) --context-chars $(CONTEXT_CHARS)

reviewer-demo:  ## Build deterministic local reviewer packet (OUTPUT=test_output/reviewer_demo)
	$(PYTHON) scripts/build_reviewer_demo.py --output-dir $(or $(OUTPUT),test_output/reviewer_demo)

.PHONY: demo demo-reset demo-serve verify-demo-release
demo:  ## Reset and serve the credential-free demo (OUTPUT=test_output/demo_release PORT=8002)
	$(MAKE) demo-reset OUTPUT=$(or $(OUTPUT),test_output/demo_release)
	$(MAKE) demo-serve OUTPUT=$(or $(OUTPUT),test_output/demo_release) PORT=$(or $(PORT),8002)

demo-reset:  ## Rebuild and verify the credential-free canonical demo fixture
	$(PYTHON) scripts/prepare_demo_release.py --output $(or $(OUTPUT),test_output/demo_release)

demo-serve:  ## Validate and serve a prepared demo at /demo
	$(PYTHON) scripts/prepare_demo_release.py --check --output $(or $(OUTPUT),test_output/demo_release)
	QC_PROJECTS_DIR=$(abspath $(or $(OUTPUT),test_output/demo_release))/projects SERVER_HOST=127.0.0.1 SERVER_PORT=$(or $(PORT),8002) BACKGROUND_PROCESSING_ENABLED=false $(PYTHON) start_server.py

verify-demo-release:  ## Cold-start, browser-check, reset, restart, and verify the demo
	$(PYTHON) scripts/verify_demo_release.py --output $(or $(OUTPUT),test_output/demo_release_verification)

.PHONY: prepare-goal-aware-open-science-evaluation
prepare-goal-aware-open-science-evaluation:  ## Prepare frozen full-corpus Plan #339 inputs (zero model calls)
	$(PYTHON) scripts/prepare_goal_aware_open_science_evaluation.py --output $(or $(OUTPUT),test_output/plan339/open_science_goal_aware_v8)

.PHONY: run-goal-aware-open-science-system
run-goal-aware-open-science-system:  ## Run/resume the frozen source-only Plan #339 system condition
	$(PYTHON) scripts/run_goal_aware_open_science_system.py $(or $(EVALUATION_DIR),test_output/plan339/open_science_goal_aware_v8) $(if $(OBSERVABILITY_DB),--observability-db $(OBSERVABILITY_DB),)

.PHONY: build-goal-aware-open-science-comparison
build-goal-aware-open-science-comparison:  ## Freeze anonymous Plan #339 comparison packets (zero model calls)
	$(PYTHON) scripts/build_goal_aware_open_science_comparison.py --evaluation-dir $(or $(EVALUATION_DIR),test_output/plan339/open_science_goal_aware_v8)

.PHONY: run-goal-aware-open-science-common-renderer
run-goal-aware-open-science-common-renderer:  ## Render both anonymous Plan #339 packets
	$(PYTHON) scripts/run_goal_aware_open_science_common_renderer.py --evaluation-dir $(or $(EVALUATION_DIR),test_output/plan339/open_science_goal_aware_v8)

.PHONY: run-goal-aware-open-science-blind-judge
run-goal-aware-open-science-blind-judge:  ## Run Plan #339 controls, orientations, and readout
	$(PYTHON) scripts/run_goal_aware_open_science_blind_judge.py --evaluation-dir $(or $(EVALUATION_DIR),test_output/plan339/open_science_goal_aware_v28_gemini_blind_repair)

.PHONY: open-science-demo
open-science-demo:  ## Download and prepare the fixed real run-and-compare sample
	$(PYTHON) scripts/prepare_open_science_demo.py --output $(or $(OUTPUT),test_output/open_science_demo)

.PHONY: install-open-science-recovery-demo
install-open-science-recovery-demo:  ## Bind verified recovered system state to the rebuilt public human package
	@test -n "$(RECOVERY_DIR)" || (echo "RECOVERY_DIR is required" && exit 2)
	$(PYTHON) scripts/install_open_science_participant_focus_demo.py --recovery-dir $(RECOVERY_DIR) --projects-dir $(or $(PROJECTS_DIR),test_output/open_science_demo/projects) --demo-dir $(or $(DEMO_DIR),test_output/open_science_demo/comparison) $(if $(OBSERVABILITY_DB),--observability-db $(OBSERVABILITY_DB),)

.PHONY: verify-open-science-demo-ui
verify-open-science-demo-ui:  ## Verify real-demo and focused-review browser flows
	$(PYTHON) scripts/verify_open_science_demo_ui.py $(if $(URL),--base-url $(URL),) $(if $(ARTIFACT_DIR),--artifact-dir $(ARTIFACT_DIR),)

.PHONY: verify-analysis-workspace-ui
verify-analysis-workspace-ui:  ## Run reviewer-demo flow in Chromium (URL=http://127.0.0.1:8014/graph/reviewer-demo)
	$(PYTHON) scripts/verify_analysis_workspace_ui.py $(if $(URL),--url $(URL),) $(if $(ARTIFACT_DIR),--artifact-dir $(ARTIFACT_DIR),)

check:  ## Run deterministic tests + lint + docs checks
	$(PYTHON) -m pytest tests/ -m "not live_llm" -x -q
	$(MAKE) lint
	$(MAKE) docs-check
	@echo "Type check not yet configured"

lint:  ## Run the configured Ruff lint gate
	$(PYTHON) -m ruff check .

docs-check:  ## Run documentation and governance checks, including active plan validation
	$(PYTHON) scripts/check_markdown_links.py
	$(PYTHON) scripts/check_doc_coupling.py --validate-config
	$(PYTHON) scripts/check_default_path_surface_contracts.py --validate-config
	$(PYTHON) scripts/check_surface_operational_readiness.py
	$(PYTHON) scripts/sync_plan_status.py --check --validate-active
	$(PYTHON) scripts/meta/check_agents_sync.py --check

reachability:  ## Show current module-reachability report (no baseline comparison)
	$(PYTHON) scripts/meta/check_reachability.py --project-root .

reachability-check:  ## Fail if reachability has regressed since the baseline (the pre-commit gate)
	$(PYTHON) scripts/meta/check_reachability.py --project-root . --check

reachability-baseline:  ## Rewrite the reachability baseline to the current state
	$(PYTHON) scripts/meta/check_reachability.py --project-root . --write-baseline

repo-stats:  ## Print repo accretion counters (plan docs, orphaned modules, product reach)
	$(PYTHON) scripts/meta/repo_stats_block.py --project-root .

clean:  ## Remove local Python/test caches
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage

PROJECT_STATUS_PYTHON ?= $(if $(strip $(PYTHON)),$(PYTHON),$(if $(wildcard .venv/bin/python),.venv/bin/python,python3))
PROJECT_STATUS_SCRIPT ?= scripts/meta/project_status.py
status:  ## Verify repository authority freshness and show branch status
	@$(PROJECT_STATUS_PYTHON) $(PROJECT_STATUS_SCRIPT) --repo-root .

cost:  ## Show LLM spend
	@$(PYTHON) -m llm_client cost --days $(DAYS) --project $(PROJECT) 2>/dev/null || echo "llm_client cost not available"

errors:  ## Show error breakdown
	@$(PYTHON) scripts/recent_errors.py --days $(DAYS) --project $(PROJECT) --limit $(LIMIT)

# >>> META-PROCESS WORKTREE TARGETS >>>
PYTHON ?= python3
WORKTREE_CREATE_SCRIPT := scripts/meta/worktree-coordination/create_worktree.py
WORKTREE_REMOVE_SCRIPT := scripts/meta/worktree-coordination/safe_worktree_remove.py
WORKTREE_CLAIMS_SCRIPT := scripts/meta/worktree-coordination/../check_coordination_claims.py
WORKTREE_SESSION_START_SCRIPT := scripts/meta/worktree-coordination/../session_start.py
WORKTREE_SESSION_HEARTBEAT_SCRIPT := scripts/meta/worktree-coordination/../session_heartbeat.py
WORKTREE_SESSION_STATUS_SCRIPT := scripts/meta/worktree-coordination/../session_status.py
WORKTREE_SESSION_END_SCRIPT := scripts/meta/worktree-coordination/../session_end.py
WORKTREE_SESSION_FINISH_SCRIPT := scripts/meta/worktree-coordination/../session_finish.py
WORKTREE_SESSION_CLOSE_SCRIPT := scripts/meta/worktree-coordination/../session_close.py
WORKTREE_REVIEW_CLAIM_SCRIPT := scripts/meta/worktree-coordination/create_review_claim.py
WORKTREE_RAISE_CONCERN_SCRIPT := scripts/meta/worktree-coordination/raise_concern.py
WORKTREE_PLAN_READINESS_SCRIPT := scripts/meta/worktree-coordination/../check_plan_readiness.py
SURFACE_RUNTIME_SCRIPT := scripts/meta/worktree-coordination/../surface_runtime.py
WORKTREE_DIR ?= $(shell $(PYTHON) "$(WORKTREE_CREATE_SCRIPT)" --repo-root . --print-default-worktree-dir)
WORKTREE_REPO_ROOT ?= $(shell git rev-parse --path-format=absolute --git-common-dir 2>/dev/null | sed 's|/\.git$$||')
WORKTREE_START_POINT ?= HEAD
WORKTREE_START_REVISION := $(shell git -C "$(WORKTREE_REPO_ROOT)" rev-parse --verify "$(WORKTREE_START_POINT)^{commit}" 2>/dev/null)
WORKTREE_PROJECT ?= $(shell $(PYTHON) "$(WORKTREE_CREATE_SCRIPT)" --repo-root . --print-canonical-project)
WORKTREE_AGENT ?= $(shell if [ -n "$$CODEX_THREAD_ID" ]; then printf codex; elif [ -n "$$CLAUDE_CODE_SESSION_ID" ] || [ -n "$$CLAUDE_SESSION_ID" ] || [ -n "$$CLAUDE_CODE_SSE_PORT" ]; then printf claude-code; elif [ -n "$$OPENCLAW_SESSION_ID" ] || [ -n "$$OPENCLAW_RUN_ID" ]; then printf openclaw; fi)
SESSION_GOAL ?=
SESSION_PHASE ?=
SESSION_NEXT ?=
SESSION_DEPENDS ?=
SESSION_STOP_CONDITIONS ?=
SESSION_NOTE ?=
SESSION_ALLOW_PARALLEL ?=
ALLOW_UNPLANNED ?=
PLAN_RESUME ?=
WORKTREE_EXECUTION_PROFILE ?= coordinated
PLAN_PROJECT ?= $(WORKTREE_PROJECT)
PLAN_READINESS_COMMAND ?=
SESSION_CLAIM_TYPE ?= program
SESSION_PARENT_SCOPE ?=
SESSION_WRITE_PATHS ?=
SESSION_READ_PATHS ?=
SESSION_WORK_GRAPH ?=
SESSION_WORK_UNIT_ID ?=
WORKTREE_DISPOSITION ?= merged
WORKTREE_DISPOSITION_REASON ?=
WORKTREE_RECOVERY_REF ?=
WORKTREE_ALLOW_DISCARD_UNIQUE ?=
WORKTREE_MERGE_COMMIT ?=
REVIEW_SCOPE ?=
REVIEW_NOTES ?=
RECIPIENT ?=

.PHONY: worktree maintenance-worktree worktree-list worktree-remove session-start session-heartbeat session-status session-end session-finish session-close review-claim raise-concern verification-batch-freeze verification-batch-check verification-batch-thaw surface-up surface-preview surface-status surface-down surface-audit

verification-batch-freeze:  ## Freeze clean HEAD for DECISION="..." VERIFY_COMMAND="..."
	@test -n "$(DECISION)" || (echo "DECISION is required" && exit 1)
	@test -n "$(VERIFY_COMMAND)" || (echo "VERIFY_COMMAND is required" && exit 1)
	$(PYTHON) scripts/meta/verification_batch.py --repo-root . freeze --decision "$(DECISION)" --command "$(VERIFY_COMMAND)" $(if $(ALLOW_UNTRACKED),--allow-untracked "$(ALLOW_UNTRACKED)",)

verification-batch-check:  ## Require the active batch to match exact clean HEAD
	$(PYTHON) scripts/meta/verification_batch.py --repo-root . check --require-active

verification-batch-thaw:  ## Invalidate the batch with REASON="..." before a scoped fix
	@test -n "$(REASON)" || (echo "REASON is required" && exit 1)
	$(PYTHON) scripts/meta/verification_batch.py --repo-root . thaw --reason "$(REASON)"

worktree:  ## Create claimed worktree (BRANCH=name TASK="..." [PLAN=N] [AGENT=name])
ifndef BRANCH
	$(error BRANCH is required. Usage: make worktree BRANCH=plan-42-feature TASK="Describe the task")
endif
ifndef TASK
	$(error TASK is required. Usage: make worktree BRANCH=plan-42-feature TASK="Describe the task")
endif
ifndef SESSION_GOAL
	$(error SESSION_GOAL is required. Name the broader objective, not the local branch)
endif
ifndef SESSION_PHASE
	$(error SESSION_PHASE is required. Describe the current execution phase)
endif
ifndef WORKTREE_AGENT
	$(error Unable to infer agent runtime. Set AGENT via WORKTREE_AGENT=codex|claude-code|openclaw)
endif
	@if [ ! -f "$(WORKTREE_CREATE_SCRIPT)" ]; then \
		echo "Missing worktree coordination module: $(WORKTREE_CREATE_SCRIPT)"; \
		echo "Install or sync the sanctioned worktree-coordination module before using make worktree."; \
		exit 1; \
	fi
	@if [ ! -f "$(WORKTREE_CLAIMS_SCRIPT)" ]; then \
		echo "Missing worktree coordination module: $(WORKTREE_CLAIMS_SCRIPT)"; \
		echo "Install or sync the sanctioned worktree-coordination module before using make worktree."; \
		exit 1; \
	fi
	@if [ ! -f "$(WORKTREE_SESSION_START_SCRIPT)" ]; then \
		echo "Missing session lifecycle module: $(WORKTREE_SESSION_START_SCRIPT)"; \
		echo "Install or sync the sanctioned session lifecycle module before using make worktree."; \
		exit 1; \
	fi
	@test -n "$(WORKTREE_START_REVISION)" || { \
		echo "Unable to resolve one full Git start revision from $(WORKTREE_START_POINT)"; \
		exit 1; \
	}
	@$(PYTHON) "$(WORKTREE_PLAN_READINESS_SCRIPT)" \
		$(if $(PLAN),--qualified-plan-id "$(PLAN_PROJECT)#$(PLAN)",) \
		--execution-profile "$(WORKTREE_EXECUTION_PROFILE)" \
		--repo-root "$(WORKTREE_REPO_ROOT)" \
		--start-point "$(WORKTREE_START_REVISION)" \
		$(if $(PLAN_READINESS_COMMAND),--query-command "$(PLAN_READINESS_COMMAND)",) \
		--repository "$(WORKTREE_PROJECT)" \
		--lane-id "$(BRANCH)" \
		$(if $(SESSION_PARENT_SCOPE),--parent-lane-id "$(SESSION_PARENT_SCOPE)",) \
		--branch "$(BRANCH)" \
		--worktree-path "$(WORKTREE_DIR)/$(BRANCH)" \
		--agent "$(WORKTREE_AGENT)" \
		--scope "$(BRANCH)" \
		$(if $(ALLOW_UNPLANNED),--allow-unplanned,) \
		$(if $(PLAN_RESUME),--resume,)
	@$(PYTHON) "$(WORKTREE_CLAIMS_SCRIPT)" --claim \
		--agent "$(WORKTREE_AGENT)" \
		--project "$(WORKTREE_PROJECT)" \
		--scope "$(BRANCH)" \
		--intent "$(TASK)" \
		--claim-type "$(SESSION_CLAIM_TYPE)" \
		--repo-root "$(WORKTREE_REPO_ROOT)" \
		--branch "$(BRANCH)" \
		--worktree-path "$(WORKTREE_DIR)/$(BRANCH)" \
		--start-point "$(WORKTREE_START_REVISION)" \
		--require-new \
		$(if $(PLAN_RESUME),--resume,) \
		--session-name "$(SESSION_GOAL)" \
		--broader-goal "$(SESSION_GOAL)" \
		$(if $(SESSION_PARENT_SCOPE),--parent-scope "$(SESSION_PARENT_SCOPE)",) \
		$(if $(filter 1 true yes,$(SESSION_ALLOW_PARALLEL)),--allow-parallel,) \
		$(foreach path,$(SESSION_WRITE_PATHS),--write-path "$(path)") \
		$(foreach path,$(SESSION_READ_PATHS),--read-path "$(path)") \
		$(if $(SESSION_WORK_GRAPH),--work-graph "$(SESSION_WORK_GRAPH)",) \
		$(if $(SESSION_WORK_UNIT_ID),--work-unit-id "$(SESSION_WORK_UNIT_ID)",) \
		$(if $(PLAN),--plan "$(PLAN_PROJECT)#$(PLAN)",$(if $(ALLOW_UNPLANNED),--plan UNPLANNED,))
	@mkdir -p "$(WORKTREE_DIR)"
	@creation_receipt=$$(mktemp "$(WORKTREE_DIR)/.worktree-create.XXXXXX.json"); \
	trap 'rm -f "$$creation_receipt"' EXIT HUP INT TERM; \
	if ! $(PYTHON) "$(WORKTREE_CREATE_SCRIPT)" \
		--repo-root "$(WORKTREE_REPO_ROOT)" \
		--path "$(WORKTREE_DIR)/$(BRANCH)" \
		--branch "$(BRANCH)" \
		--start-point "$(WORKTREE_START_REVISION)" \
		--require-write-claim \
		--claim-agent "$(WORKTREE_AGENT)" \
		--claim-project "$(WORKTREE_PROJECT)" \
		$(foreach path,$(SESSION_WRITE_PATHS),--claim-write-path "$(path)") \
		$(if $(PLAN),--claim-start-revision "$(WORKTREE_START_REVISION)",) \
		--json > "$$creation_receipt"; then \
		if ! $(PYTHON) -c 'import json, sys; payload=json.load(open(sys.argv[1], encoding="utf-8")); print("Worktree creation failed: " + payload["message"], file=sys.stderr)' "$$creation_receipt"; then \
			echo "Worktree creation failed and its receipt was unreadable." >&2; \
		fi; \
		if ! created_branch=$$($(PYTHON) -c 'import json, sys; print(1 if json.load(open(sys.argv[1], encoding="utf-8"))["created_branch"] else 0)' "$$creation_receipt"); then \
			echo "Worktree creation failed without a readable ownership receipt; claim retained."; \
			exit 1; \
		fi; \
		unsafe_residue=0; \
		if [ -e "$(WORKTREE_DIR)/$(BRANCH)" ]; then unsafe_residue=1; fi; \
		if [ "$$created_branch" -eq 1 ] && git -C "$(WORKTREE_REPO_ROOT)" show-ref --verify --quiet "refs/heads/$(BRANCH)"; then unsafe_residue=1; fi; \
		if [ "$$unsafe_residue" -eq 0 ]; then \
			$(PYTHON) "$(WORKTREE_CLAIMS_SCRIPT)" --release \
				--agent "$(WORKTREE_AGENT)" --project "$(WORKTREE_PROJECT)" --scope "$(BRANCH)" \
				--require-current-session \
				$(if $(PLAN),--expected-start-revision "$(WORKTREE_START_REVISION)",) || exit 1; \
		else \
			echo "Worktree creation failed with recoverable branch/worktree residue; claim retained."; \
		fi; \
		exit 1; \
	fi; \
	if ! created_branch=$$($(PYTHON) -c 'import json, sys; print(1 if json.load(open(sys.argv[1], encoding="utf-8"))["created_branch"] else 0)' "$$creation_receipt"); then \
		echo "Worktree was created without a readable ownership receipt; claim retained."; \
		exit 1; \
	fi; \
	if ! $(PYTHON) "$(WORKTREE_SESSION_START_SCRIPT)" \
		--agent "$(WORKTREE_AGENT)" \
		--project "$(WORKTREE_PROJECT)" \
		--scope "$(BRANCH)" \
		--intent "$(TASK)" \
		--repo-root "$(WORKTREE_REPO_ROOT)" \
		--worktree-path "$(WORKTREE_DIR)/$(BRANCH)" \
		--branch "$(BRANCH)" \
		--broader-goal "$(SESSION_GOAL)" \
		--current-phase "$(SESSION_PHASE)" \
		--claim-type "$(SESSION_CLAIM_TYPE)" \
		$(if $(SESSION_PARENT_SCOPE),--parent-scope "$(SESSION_PARENT_SCOPE)",) \
		$(if $(filter 1 true yes,$(SESSION_ALLOW_PARALLEL)),--allow-parallel,) \
		$(foreach path,$(SESSION_WRITE_PATHS),--write-path "$(path)") \
		$(foreach path,$(SESSION_READ_PATHS),--read-path "$(path)") \
		$(if $(SESSION_WORK_GRAPH),--work-graph "$(SESSION_WORK_GRAPH)",) \
		$(if $(SESSION_WORK_UNIT_ID),--work-unit-id "$(SESSION_WORK_UNIT_ID)",) \
		$(if $(PLAN),--plan "$(PLAN_PROJECT)#$(PLAN)",) \
		$(if $(PLAN),--start-revision "$(WORKTREE_START_REVISION)",) \
		$(if $(ALLOW_UNPLANNED),--allow-unplanned,) \
		$(if $(SESSION_NEXT),--next-phase "$(SESSION_NEXT)",) \
		$(if $(SESSION_DEPENDS),--depends-on "$(SESSION_DEPENDS)",) \
		$(if $(SESSION_STOP_CONDITIONS),--stop-condition "$(SESSION_STOP_CONDITIONS)",) \
		$(if $(SESSION_NOTE),--notes "$(SESSION_NOTE)",); then \
		cleanup_ok=1; \
		git -C "$(WORKTREE_REPO_ROOT)" worktree remove --force "$(WORKTREE_DIR)/$(BRANCH)" || cleanup_ok=0; \
		if [ "$$created_branch" -eq 1 ]; then \
			git -C "$(WORKTREE_REPO_ROOT)" branch -D "$(BRANCH)" || cleanup_ok=0; \
		fi; \
		if [ "$$cleanup_ok" -eq 1 ]; then \
			$(PYTHON) "$(WORKTREE_CLAIMS_SCRIPT)" --release \
				--agent "$(WORKTREE_AGENT)" --project "$(WORKTREE_PROJECT)" --scope "$(BRANCH)" \
				--require-current-session \
				$(if $(PLAN),--expected-start-revision "$(WORKTREE_START_REVISION)",) || exit 1; \
		else \
			echo "Session start failed and exact cleanup was incomplete; claim retained."; \
		fi; \
		exit 1; \
	fi; \
	rm -f "$$creation_receipt"; \
	trap - EXIT HUP INT TERM
	@echo ""
	@echo "Worktree created at $(WORKTREE_DIR)/$(BRANCH)"
	@echo "Claim created for branch $(BRANCH)"
	@echo "Session contract started for $(SESSION_GOAL)"


# Defaults that make `make maintenance-worktree BRANCH=<name>` sufficient.
# The escape hatch this competes with (ALLOW_CANONICAL_CHECKOUT_COMMIT=1) is one
# variable with zero blanks to fill. Requiring five blanks here is why one
# session on 2026-08-23 took the hatch six times across two repositories rather
# than create a single worktree. Every default below stays overridable, and
# `make worktree` (plan-owned lanes) still requires all of them explicitly --
# a numbered plan lane should not get its goal invented from a branch name.
MAINTENANCE_LABEL = $(subst -, ,$(BRANCH))
MAINTENANCE_TASK = $(if $(strip $(TASK)),$(TASK),Unplanned maintenance: $(MAINTENANCE_LABEL))
MAINTENANCE_SESSION_GOAL = $(if $(strip $(SESSION_GOAL)),$(SESSION_GOAL),Unplanned maintenance: $(MAINTENANCE_LABEL))
MAINTENANCE_SESSION_PHASE = $(if $(strip $(SESSION_PHASE)),$(SESSION_PHASE),maintenance)
MAINTENANCE_AGENT = $(if $(strip $(WORKTREE_AGENT)),$(WORKTREE_AGENT),claude-code)

maintenance-worktree:  ## Claimed light maintenance worktree; needs BRANCH, TASK, SESSION_GOAL, SESSION_PHASE, SESSION_WRITE_PATHS
	@if [ -n "$(PLAN)" ]; then \
		echo "maintenance-worktree is only for explicitly unplanned light maintenance; use make worktree PLAN=N for plan-owned work."; \
		exit 2; \
	fi
	@if [ -z "$(strip $(BRANCH))" ]; then \
		echo "BRANCH is required. Usage: make maintenance-worktree BRANCH=fix-hook-guard"; \
		echo "Everything else has a default: TASK, SESSION_GOAL, and SESSION_PHASE come"; \
		echo "from the branch name, and the agent from the runtime. Override any of them."; \
		exit 2; \
	fi
	@$(MAKE) worktree \
		BRANCH="$(BRANCH)" TASK="$(MAINTENANCE_TASK)" WORKTREE_AGENT="$(MAINTENANCE_AGENT)" \
		SESSION_GOAL="$(MAINTENANCE_SESSION_GOAL)" SESSION_PHASE="$(MAINTENANCE_SESSION_PHASE)" \
		SESSION_NEXT="$(SESSION_NEXT)" SESSION_DEPENDS="$(SESSION_DEPENDS)" \
		SESSION_STOP_CONDITIONS="$(SESSION_STOP_CONDITIONS)" SESSION_NOTE="$(SESSION_NOTE)" \
		SESSION_CLAIM_TYPE="$(SESSION_CLAIM_TYPE)" SESSION_PARENT_SCOPE="$(SESSION_PARENT_SCOPE)" \
		SESSION_ALLOW_PARALLEL="$(SESSION_ALLOW_PARALLEL)" \
		SESSION_WRITE_PATHS="$(SESSION_WRITE_PATHS)" SESSION_READ_PATHS="$(SESSION_READ_PATHS)" \
		WORKTREE_EXECUTION_PROFILE=light ALLOW_UNPLANNED=1

session-start:  ## Create or refresh the active session contract for BRANCH=name
ifndef BRANCH
	$(error BRANCH is required. Usage: make session-start BRANCH=plan-42-feature TASK="..." SESSION_GOAL="..." SESSION_PHASE="...")
endif
ifndef TASK
	$(error TASK is required. Usage: make session-start BRANCH=plan-42-feature TASK="...")
endif
ifndef SESSION_GOAL
	$(error SESSION_GOAL is required. Name the broader objective, not the local branch)
endif
ifndef SESSION_PHASE
	$(error SESSION_PHASE is required. Describe the current execution phase)
endif
ifndef WORKTREE_AGENT
	$(error Unable to infer agent runtime. Set AGENT via WORKTREE_AGENT=codex|claude-code|openclaw)
endif
	@$(PYTHON) "$(WORKTREE_SESSION_START_SCRIPT)" \
		--agent "$(WORKTREE_AGENT)" \
		--project "$(WORKTREE_PROJECT)" \
		--scope "$(BRANCH)" \
		--intent "$(TASK)" \
		--repo-root "$(WORKTREE_REPO_ROOT)" \
		--worktree-path "$(WORKTREE_DIR)/$(BRANCH)" \
		--branch "$(BRANCH)" \
		--broader-goal "$(SESSION_GOAL)" \
		--current-phase "$(SESSION_PHASE)" \
		--claim-type "$(SESSION_CLAIM_TYPE)" \
		$(if $(SESSION_PARENT_SCOPE),--parent-scope "$(SESSION_PARENT_SCOPE)",) \
		$(if $(filter 1 true yes,$(SESSION_ALLOW_PARALLEL)),--allow-parallel,) \
		$(foreach path,$(SESSION_WRITE_PATHS),--write-path "$(path)") \
		$(foreach path,$(SESSION_READ_PATHS),--read-path "$(path)") \
		$(if $(SESSION_WORK_GRAPH),--work-graph "$(SESSION_WORK_GRAPH)",) \
		$(if $(SESSION_WORK_UNIT_ID),--work-unit-id "$(SESSION_WORK_UNIT_ID)",) \
		$(if $(PLAN),--plan "$(PLAN_PROJECT)#$(PLAN)",) \
		$(if $(ALLOW_UNPLANNED),--allow-unplanned,) \
		$(if $(SESSION_NEXT),--next-phase "$(SESSION_NEXT)",) \
		$(if $(SESSION_DEPENDS),--depends-on "$(SESSION_DEPENDS)",) \
		$(if $(SESSION_STOP_CONDITIONS),--stop-condition "$(SESSION_STOP_CONDITIONS)",) \
		$(if $(SESSION_NOTE),--notes "$(SESSION_NOTE)",)

session-heartbeat:  ## Refresh heartbeat and optional phase for BRANCH=name
ifndef BRANCH
	$(error BRANCH is required. Usage: make session-heartbeat BRANCH=plan-42-feature)
endif
ifndef WORKTREE_AGENT
	$(error Unable to infer agent runtime. Set AGENT via WORKTREE_AGENT=codex|claude-code|openclaw)
endif
	@$(PYTHON) "$(WORKTREE_SESSION_HEARTBEAT_SCRIPT)" \
		--agent "$(WORKTREE_AGENT)" \
		--project "$(WORKTREE_PROJECT)" \
		--scope "$(BRANCH)" \
		--branch "$(BRANCH)" \
		$(if $(SESSION_PHASE),--current-phase "$(SESSION_PHASE)",)

session-status:  ## Show live session summaries for this repo
	@$(PYTHON) "$(WORKTREE_SESSION_STATUS_SCRIPT)" --project "$(WORKTREE_PROJECT)"

session-end:  ## Retire this runtime session's live claims without deleting Git work
ifndef WORKTREE_AGENT
	$(error Unable to infer agent runtime. Set AGENT via WORKTREE_AGENT=codex|claude-code|openclaw)
endif
	@$(PYTHON) "$(WORKTREE_SESSION_END_SCRIPT)" \
		--agent "$(WORKTREE_AGENT)" \
		$(if $(SESSION_NOTE),--reason "$(SESSION_NOTE)",)

session-finish:  ## Finish the session for BRANCH=name; blocks if the worktree is dirty
ifndef BRANCH
	$(error BRANCH is required. Usage: make session-finish BRANCH=plan-42-feature)
endif
ifndef WORKTREE_AGENT
	$(error Unable to infer agent runtime. Set AGENT via WORKTREE_AGENT=codex|claude-code|openclaw)
endif
	@$(PYTHON) "$(WORKTREE_SESSION_FINISH_SCRIPT)" \
		--agent "$(WORKTREE_AGENT)" \
		--project "$(WORKTREE_PROJECT)" \
		--scope "$(BRANCH)" \
		--worktree-path "$(WORKTREE_DIR)/$(BRANCH)" \
		$(if $(SESSION_NOTE),--note "$(SESSION_NOTE)",)

session-close:  ## Close the claimed lane for BRANCH=name: cleanup worktree + branch + claim together
ifndef BRANCH
	$(error BRANCH is required. Usage: make session-close BRANCH=plan-42-feature)
endif
ifndef WORKTREE_AGENT
	$(error Unable to infer agent runtime. Set AGENT via WORKTREE_AGENT=codex|claude-code|openclaw)
endif
	@$(PYTHON) "$(WORKTREE_SESSION_CLOSE_SCRIPT)" \
		--agent "$(WORKTREE_AGENT)" \
		--project "$(WORKTREE_PROJECT)" \
		--scope "$(BRANCH)" \
		--worktree-path "$(WORKTREE_DIR)/$(BRANCH)" \
		--branch "$(BRANCH)" \
		--disposition "$(WORKTREE_DISPOSITION)" \
		--disposition-reason "$(WORKTREE_DISPOSITION_REASON)" \
		--recovery-ref "$(WORKTREE_RECOVERY_REF)" \
		$(if $(filter 1 true yes,$(WORKTREE_ALLOW_DISCARD_UNIQUE)),--allow-discard-unique,) \
		$(if $(WORKTREE_MERGE_COMMIT),--merge-commit "$(WORKTREE_MERGE_COMMIT)",) \
		$(if $(SESSION_NOTE),--note "$(SESSION_NOTE)",)

worktree-list:  ## Show claimed worktree coordination status
	@if [ ! -f "$(WORKTREE_CLAIMS_SCRIPT)" ]; then \
		echo "Missing worktree coordination module: $(WORKTREE_CLAIMS_SCRIPT)"; \
		echo "Install or sync the sanctioned worktree-coordination module before using make worktree-list."; \
		exit 1; \
	fi
	@$(PYTHON) "$(WORKTREE_CLAIMS_SCRIPT)" --list

worktree-remove:  ## Safely remove worktree for BRANCH=name
ifndef BRANCH
	$(error BRANCH is required. Usage: make worktree-remove BRANCH=plan-42-feature)
endif
	@if [ ! -f "$(WORKTREE_SESSION_CLOSE_SCRIPT)" ]; then \
		echo "Missing session lifecycle module: $(WORKTREE_SESSION_CLOSE_SCRIPT)"; \
		echo "Install or sync the sanctioned session lifecycle module before using make worktree-remove."; \
		exit 1; \
	fi
	@$(MAKE) session-close BRANCH="$(BRANCH)" \
		$(if $(WORKTREE_MERGE_COMMIT),WORKTREE_MERGE_COMMIT="$(WORKTREE_MERGE_COMMIT)",) \
		$(if $(SESSION_NOTE),SESSION_NOTE="$(SESSION_NOTE)",)

review-claim:  ## Create a review claim for TARGET_BRANCH=name WRITE_PATHS="a|b" TASK="..."
ifndef TARGET_BRANCH
	$(error TARGET_BRANCH is required. Usage: make review-claim TARGET_BRANCH=plan-42-feature WRITE_PATHS="src/foo.py|tests/test_foo.py" TASK="Review concern")
endif
ifndef WRITE_PATHS
	$(error WRITE_PATHS is required. Provide one or more repo-relative paths separated by '|')
endif
ifndef TASK
	$(error TASK is required. Describe the review intent)
endif
ifndef SESSION_GOAL
	$(error SESSION_GOAL is required. Name the broader review objective)
endif
ifndef WORKTREE_AGENT
	$(error Unable to infer agent runtime. Set AGENT via WORKTREE_AGENT=codex|claude-code|openclaw)
endif
	@$(PYTHON) "$(WORKTREE_REVIEW_CLAIM_SCRIPT)" \
		--repo-root "$(CURDIR)" \
		--agent "$(WORKTREE_AGENT)" \
		--project "$(WORKTREE_PROJECT)" \
		--target-branch "$(TARGET_BRANCH)" \
		--intent "$(TASK)" \
		--session-name "$(SESSION_GOAL)" \
		--write-path "$(WRITE_PATHS)" \
		$(if $(PLAN),--plan "Plan #$(PLAN)",) \
		$(if $(REVIEW_SCOPE),--scope "$(REVIEW_SCOPE)",) \
		$(if $(REVIEW_NOTES),--notes "$(REVIEW_NOTES)",)

raise-concern:  ## Route concern to TARGET_BRANCH via PR comment or local inbox
ifndef TARGET_BRANCH
	$(error TARGET_BRANCH is required. Usage: make raise-concern TARGET_BRANCH=plan-42-feature SUBJECT="..." MESSAGE="...")
endif
ifndef SUBJECT
	$(error SUBJECT is required. Usage: make raise-concern TARGET_BRANCH=plan-42-feature SUBJECT="..." MESSAGE="...")
endif
ifndef WORKTREE_AGENT
	$(error Unable to infer agent runtime. Set AGENT via WORKTREE_AGENT=codex|claude-code|openclaw)
endif
ifndef MESSAGE
ifndef MESSAGE_FILE
	$(error MESSAGE or MESSAGE_FILE is required. Provide inline content or a path to a concern file)
endif
endif
	@$(PYTHON) "$(WORKTREE_RAISE_CONCERN_SCRIPT)" \
		--repo-root "$(CURDIR)" \
		--agent "$(WORKTREE_AGENT)" \
		--project "$(WORKTREE_PROJECT)" \
		--target-branch "$(TARGET_BRANCH)" \
		--subject "$(SUBJECT)" \
		$(if $(MESSAGE),--content "$(MESSAGE)",) \
		$(if $(MESSAGE_FILE),--content-file "$(MESSAGE_FILE)",) \
		$(if $(RECIPIENT),--recipient "$(RECIPIENT)",)

surface-up:  ## Start the registered canonical UI (SURFACE=id)
	@test -n "$(SURFACE)" || { echo "SURFACE is required" >&2; exit 2; }
	$(PYTHON) "$(SURFACE_RUNTIME_SCRIPT)" --repo-root . up "$(SURFACE)"

surface-preview:  ## Start a registered preview on noncanonical ports (SURFACE=id)
	@test -n "$(SURFACE)" || { echo "SURFACE is required" >&2; exit 2; }
	$(PYTHON) "$(SURFACE_RUNTIME_SCRIPT)" --repo-root . up "$(SURFACE)" --mode preview

surface-status:  ## Show exact surface leases
	$(PYTHON) "$(SURFACE_RUNTIME_SCRIPT)" --repo-root . status

surface-down:  ## Stop the exact selected surface lease (SURFACE=id [LEASE=id])
	@test -n "$(SURFACE)" || { echo "SURFACE is required" >&2; exit 2; }
	$(PYTHON) "$(SURFACE_RUNTIME_SCRIPT)" --repo-root . down "$(SURFACE)" $(if $(LEASE),--lease-id "$(LEASE)",)

surface-audit:  ## Compare registry, lease, process, and served identity (SURFACE=id)
	@test -n "$(SURFACE)" || { echo "SURFACE is required" >&2; exit 2; }
	$(PYTHON) "$(SURFACE_RUNTIME_SCRIPT)" --repo-root . audit "$(SURFACE)" $(if $(REQUIRE_RUNNING),--require-running,)
# <<< META-PROCESS WORKTREE TARGETS <<<
