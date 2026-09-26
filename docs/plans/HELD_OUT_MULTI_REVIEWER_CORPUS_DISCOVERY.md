# Plan #331: Held-Out Multi-Reviewer Corpus Discovery

**Status:** Deferred supporting evidence lane
**Type:** public-source discovery and evaluation qualification
**Priority:** Future claim gate
**Blocked By:** #330

**Superseded for active execution by:** Plan #332. This plan remains the
comparative-evidence route if a future parity, superiority, or SOTA claim is
pursued; it is not required for the project-specific human calibration
workbench.

## Operational Validation

**Classification:** internal_only
**Surface IDs:** `benchmark.d3`, `pipeline.default_path`
**Real-Run Requirement:** not_required

## Gap

**Current:** The demo is ready as a research-prototype demonstration, but no
held-out, multi-reviewer, interview-domain qualitative-coding package is
qualified for a stronger validity or parity claim. Open Science is closest to
the target workflow but single-author; AnnoMI has multi-rater labels but is a
fixed-label motivational-interviewing task.

**Target:** Select, or explicitly reject, a public corpus that can support a
future source/gold-separated held-out evaluation without new user annotation.

## Research

Initial public-source landscape, accessed 2026-07-24:

- AnnoMI releases transcript-level expert annotations and individual annotator
  IDs; seven transcripts were independently annotated by ten experts. It is the
  current multi-rater auxiliary comparator, not thematic-coding gold.
  <https://github.com/uccollab/AnnoMI>
- Bologna's open interview dataset includes anonymized interview transcripts
  and QualCoder grounded-theory analysis, but multi-reviewer rows and exact
  span recoverability remain unverified.
  <https://zenodo.org/records/6123290>
- The ACL 2025 mental-health-stigma interview corpus reports expert annotations
  over 4,141 snippets; multi-reviewer provenance, raw transcript access, and
  license must be qualified before use.
  <https://aclanthology.org/2025.acl-long.272/>
- A recent humanitarian benchmark reports human gold over synthetic
  transcripts; it may help contract testing but cannot become the real
  interview-domain evaluation anchor.
  <https://arxiv.org/abs/2606.26541>

## Qualification Contract

A candidate must supply all of the following before adapter work:

1. rights-compatible released source text and stable provenance;
2. exact recoverable code-to-source-unit or span annotations;
3. at least two independent human coders for a declared held-out subset, with
   individual or adjudication/IAA evidence;
4. a codebook/rubric and enough metadata to preserve annotation meaning;
5. a source/gold separation path so QC never receives human labels before its
   output freezes; and
6. a realistic analytic fit: interview/conversation evidence, not merely a
   generic text classification benchmark.

## Plan

1. Verify the primary source, license, schema, annotation provenance, and
   exact-text recoverability for each candidate.
2. Score each candidate against the qualification contract and retain public
   evidence links plus a local-only artifact policy.
3. Select one candidate only if it passes all hard gates; otherwise publish the
   constrained null result and retain AnnoMI/Open Science as bounded comparators.
4. If selected, create a separate adapter/evaluation design with held-out split,
   leakage controls, blinded human comparison, IAA reporting, and claim gate.

## Boundaries

- No human annotation is requested from the user.
- No model run, corpus download, credential use, or new validity claim occurs
  in this discovery plan.
- An LLM judge may be a secondary analytic aid, never the human gold source.

## Acceptance Criteria

- [ ] Each candidate has primary-source, rights, schema, and annotation
  provenance evidence.
- [ ] Multi-reviewer and exact-span/source-unit gates are verified or rejected.
- [ ] One candidate is selected with a source/gold-separation design, or the
  documented null result stops adapter work.
- [ ] The successor evaluation design has a held-out split, human-judgment/IAA,
  leakage controls, and explicit non-claims.
- [ ] Documentation and concern register reflect the selected or null outcome.
