# Governed Sanitization Workflow Design

**Status:** Bounded substrate, public-source local-only exercise, and synthetic-only public walkthrough implemented; restricted real-run validation pending
**Authority:** Plan #239
**Last updated:** 2026-07-22

## Purpose And Boundary

This document defines the future agent-drivable workflow for converting an
authorized restricted corpus into a human-reviewed sanitized package. The
workflow inventories source files, proposes identifier candidates, records
human decisions, applies only approved transformations, verifies raw-to-
sanitized lineage, and emits release-class-specific artifacts with residual-
risk caveats.

Sanitization is a governed transformation, not a publication permission. It
does not establish consent, copyright or license, research-ethics approval,
anonymity, freedom from re-identification risk, methodological validity,
representativeness, endorsement, or SOTA status. Those decisions remain
separate gates.

Plans #243-#246 implement the first bounded substrate through `sanitize-run`,
`validate-sanitization-package`, `sanitize-prepare-review`, and
`sanitize-finalize-review`: strict
contracts, explicit sources, TXT/PDF normalization for review, bounded
deterministic candidates, all-null human decision templates, deterministic
approved transformations, hash-bound complete human responses, restricted
workspace records, and self-hashed `local_only` packages. The full path was
exercised on one official public NASA transcript under explicit human local-test
authorization: six title/name/date candidates were retained, zero content
transformations occurred, and four package artifacts verified. Broader automatic
detection, DOCX support,
Plan #246 adds one narrow public exception: hand-authored sources explicitly
declared `synthetic_fixture` may be packaged publicly only with an explicit
named human public-release approval. The committed two-transcript walkthrough
exercises 14 decisions, 10 transformations, exact sanitized-to-analysis byte
lineage, coding, claims, review, export, and nested/outer hash verification.
Controlled review, public non-synthetic release, broader automatic detection,
DOCX support, and restricted-corpus operational validation remain future work.
No local
restricted file is cleared by this implementation, and the Plan #234 Africa
materials remain local-only and publication-unsafe.

## Trust Zones And Invariants

The implementation must keep three zones distinct:

1. **Raw zone:** immutable restricted source files and source authorization.
   An agent may read them only after a human authorizes the named purpose and
   execution environment. Raw files are never overwritten.
2. **Restricted review workspace:** raw inventory, identifier candidates,
   transformation decisions, local previews, and verification evidence. This
   workspace remains ignored or access-controlled and is not a release
   artifact.
3. **Release package:** sanitized documents plus a disclosure-safe manifest,
   decision summary, residual-risk statement, scope/license material, and
   verification report. It contains no raw paths, raw values, reversible
   mapping secret, or unreviewed candidate details.

Required invariants:

- Every input and output is addressed by SHA-256; silent source drift fails.
- Stable document and candidate IDs survive rescans and review round trips.
- Candidate detection never authorizes a transformation or release.
- Only explicit human-approved decisions may change content.
- Applying a decision set is deterministic and idempotent.
- Every changed span maps to one approved decision; every approved content
  change appears in the transformation log.
- Unresolved candidates, unlogged differences, overlapping transformations,
  invalid offsets, or hash mismatches block packaging.
- Raw and sanitized files are written to different explicit directories.
- Network or hosted-model transmission is off by default. An optional model-
  assisted detector requires an explicit provider, data-handling approval, and
  recorded model/prompt/config provenance. No `.env` or credential is assumed.
- Logs and release artifacts must not leak the raw identifier value. The
  restricted decision log records source locators and hashes; plaintext source
  remains in the raw file and local review view.

## Release Classes

| Class | Intended audience | Minimum disposition |
|---|---|---|
| `local_only` | Authorized local analysts | Sanitization may be incomplete; package cannot be represented as shareable. |
| `controlled_review` | Named reviewers under stated access terms | All candidates resolved, transformations verified, residual risk accepted, and access terms recorded. |
| `public` | Unrestricted | Controlled-review gates plus explicit human approval of rights/license, consent or other publication authority, disclosure risk, and public release. |

An implementation must default to `local_only`. Promotion is explicit and
monotonic for one package revision; changing source, decisions, or outputs
creates a new revision and invalidates prior approval.

The implemented `public` path is deliberately narrower than the general design:
it accepts only `source_kind=synthetic_fixture` with explicit named human public-
release approval. `public_source` and `restricted` inputs cannot use that path,
and `controlled_review` remains unimplemented.

## State Machine And Human Gates

```text
draft
  -> inventoried
  -> candidates_ready
  -> decisions_in_review
  -> transformations_approved
  -> sanitized_built
  -> verification_passed
  -> release_approved
```

`blocked`, `rejected`, and `verification_failed` are terminal for that revision
until a new revision is created. Commands must reject out-of-order transitions.

| Gate | Required before | Human-only decision |
|---|---|---|
| G0 source authority | raw inventory/read | Confirm purpose, source authority, environment, and permitted detector types. |
| G1 protocol approval | candidate review | Approve identifier taxonomy, allowed actions, consistency rules, release class, and reviewer roles. |
| G2 transformation approval | sanitized build | Resolve every candidate as `redact`, `generalize`, `pseudonymize`, `retain`, or `not_identifier`, with rationale; approve any global consistency mapping. |
| G3 content-diff approval | verification pass | Review all changed spans, unexpected differences, document completeness, and semantic damage warnings. |
| G4 residual-risk acceptance | packaging | Accept named residual risks, unresolved contextual disclosure limits, and intended audience restrictions. |
| G5 release approval | controlled/public release | Confirm rights/license, consent or other authority, access terms, and final release classification. |

Agents may inventory, hash, extract, detect, propose, assemble review packets,
apply approved decisions, compare outputs, validate contracts, and package
already-approved artifacts. Agents may not satisfy G0-G5, infer approval from
silence, lower the release class, or mark a corpus publication-cleared.

For a public package, G5 should be performed by a human release approver other
than the agent that produced the package. If the same human serves as reviewer
and approver, that role overlap and rationale must be recorded.

## Workflow

1. **Initialize protocol.** A human names purpose, release class, audience,
   source authority, document boundaries, detector policy, identifier taxonomy,
   allowed transformations, consistency rules, and reviewer roles.
2. **Inventory raw inputs.** Hash original bytes, record media type and size,
   extract normalized review text without altering the original, hash that
   extraction, and reject unsupported or unreadable files.
3. **Generate candidates.** Run deterministic detectors first. Optional NER or
   LLM-assisted detectors add proposals only and record complete provenance.
   Candidates include direct identifiers, contact/account identifiers, dates,
   precise locations, organizations, rare roles/events, demographic or health
   combinations, filenames/metadata, and free-text contextual disclosure.
4. **Export review packet.** Present candidates in local context with stable
   IDs, source locators, detector reasons, cross-document consistency groups,
   and proposed actions. A detector score is triage metadata, not clearance.
5. **Import human decisions.** Validate reviewer identity, protocol and source
   hashes, allowed actions, replacement policy, rationale, and completeness.
   Conflicts or stale decisions fail closed.
6. **Apply transformations.** Work from the immutable normalized extraction,
   apply approved changes in a deterministic offset order, and write only to a
   new sanitized workspace. Pseudonym mappings stay in the restricted zone.
7. **Verify.** Re-hash outputs; rescan sanitized text; compare structural
   completeness; prove every diff is decision-backed; flag semantic damage and
   residual candidates; and require G3 review.
8. **Assess residual risk.** Record remaining quasi-identifier combinations,
   contextual disclosure, detector limitations, excluded media/metadata,
   intended audience, and mitigation. Require G4 acceptance.
9. **Package.** Emit only release-safe artifacts for the approved class, bind
   them in a self-hashed manifest, and include exact verification and approval
   references. Never copy the restricted decision log or raw mapping secrets.
10. **Revoke or supersede.** A later correction produces a new revision and a
    machine-readable supersession record. The tool can record revocation but
    cannot delete copies already distributed.

## Versioned Contract Set

All contracts use strict producer models (`extra="forbid"`), explicit
`schema_version`, package type, stable IDs, UTC timestamps, and structured
failure codes. Human identities may be named or stable redacted labels, but
must be attributable within the authorized review system.

### Restricted control-plane contracts

| Contract | Required content |
|---|---|
| `SanitizationProtocolV1` | Purpose; release class; audience; source authority; document policy; identifier taxonomy; allowed actions; replacement and cross-document consistency rules; detector/network policy; reviewer roles; approval status and protocol hash. |
| `RawInventoryV1` | Corpus/revision IDs; document IDs; restricted source references; original byte SHA-256/size/media type; extracted-text SHA-256/length/tool provenance; inventory warnings. No source bytes. |
| `IdentifierCandidateSetV1` | Protocol and inventory hashes; candidate ID; document ID; extraction offsets; source-span hash; category; detector/reason; optional triage score; consistency-group ID; proposal only status. |
| `DeidentificationDecisionLogV1` | Candidate/source/protocol bindings; human action; replacement or generalization rule; rationale; reviewer; decision timestamp; consistency group; status. It stores no plaintext original value. |
| `TransformationLogV1` | Approved decision ID; input/output locator; before-span hash; after-span hash; action; deterministic application order; sanitized document hash. |

### Release-safe contracts

| Contract | Required content |
|---|---|
| `SanitizedCorpusManifestV1` | Corpus/revision/package IDs; release class; sanitized document IDs/names/hashes/sizes; aggregate transformation counts by category/action; protocol, inventory, restricted-decision-log, transformation-log, and validation hashes; source authority/license/consent disposition; residual-risk record ID; human gate attestations; producer commit and command; package self-hash; caveats. Raw paths and reversible mappings are forbidden. |
| `ReleaseDecisionSummaryV1` | Aggregate reviewed/changed/retained counts; reviewer/approver labels; gate timestamps/statuses; role overlap; release decision and limitations. No raw locators or values. |
| `ResidualRiskRecordV1` | Release class; intended audience; detector and format limits; remaining contextual/quasi-identifier risks; excluded artifacts/metadata; mitigations; human acceptance; expiry/re-review trigger. |
| `SanitizationValidationReportV1` | Hash/reference checks; candidate-resolution coverage; diff coverage; post-scan findings; structure checks; failure list; overall pass/fail; explicit statement that pass is software/workflow evidence, not anonymity or publication authority. |

The existing export-audit implementation supplies useful SHA-256, relative-
path, and fail-loud verification patterns. It must not be overloaded as the
sanitization manifest because its schema does not represent human decisions,
release class, residual risk, or raw/sanitized lineage.

## Future Agent Surface

The implementation slice should expose non-interactive JSON-in/JSON-out CLI
commands, with Make wrappers only as convenience:

```text
qc_cli.py sanitize init
qc_cli.py sanitize inventory
qc_cli.py sanitize scan
qc_cli.py sanitize review-packet
qc_cli.py sanitize import-decisions
qc_cli.py sanitize build
qc_cli.py sanitize verify
qc_cli.py sanitize package
qc_cli.py sanitize status
```

Every mutating command requires explicit input/output paths, expected revision
and input hashes, and an idempotency key. Success returns artifact paths,
hashes, state transition, warning counts, and the next required human gate.
Failure returns a nonzero exit and structured diagnostics. Commands must never
discover secrets, raw directories, providers, or approval state implicitly.

Minimum stable failure codes include:

- `source_authority_missing`
- `source_hash_mismatch`
- `unsupported_document`
- `protocol_unapproved`
- `candidate_unresolved`
- `decision_source_mismatch`
- `decision_conflict`
- `invalid_or_overlapping_span`
- `unapproved_content_change`
- `sanitized_hash_mismatch`
- `post_scan_candidate_unresolved`
- `residual_risk_unaccepted`
- `release_authority_missing`
- `release_class_mismatch`

## Implementation And Validation Order

The later implementation plan should proceed in this order:

1. Strict schemas, state-transition validator, hashing, and negative tests.
2. Deterministic plain-text inventory, candidate, decision, apply, verify, and
   package path on hand-authored synthetic fixtures containing direct and
   contextual identifiers.
3. Adversarial controls for stale hashes, missed candidates, conflicting and
   overlapping decisions, unlogged edits, metadata leakage, path traversal,
   release-class escalation, and accidental raw-value inclusion.
4. Optional DOCX/PDF extraction only after plain-text lineage is stable.
5. Optional local-model detector before any hosted model path.
6. A reviewed restricted-corpus real run only after G0 authority and a named
   human reviewer are available. No public release is required for that run.

The first operational claim may be only that the software preserves declared
hash lineage and enforces the reviewed workflow on the tested corpus. Stronger
privacy, publication, or methodological claims require separate evidence.
