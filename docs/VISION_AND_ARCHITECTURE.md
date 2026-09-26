# Evidence to Action: Product Vision and Architecture

**Status:** Canonical product direction and repository boundary
**Updated:** 2026-08-12

## Vision

Much of knowledge work changes what is known. Researchers gather evidence,
represent it, apply methods, make judgments, and decide what to do next. The
product vision is a general system that makes this work composable, traceable,
mixed-method, and reusable.

The system should support four recurring analytical aims:

1. **Describe:** What is happening? What entities, relationships, patterns,
   positions, and changes are present?
2. **Explain:** Why is it happening? What processes, mechanisms, conditions,
   and competing accounts might explain it?
3. **Predict:** What future or unobserved states are plausible, and with what
   uncertainty?
4. **Evaluate interventions:** What might change under a specified action or
   condition?

These aims overlap and can change as an investigation develops. Each step asks
more of the representation. Description needs identifiable observations;
explanation needs scoped relationships and alternatives; prediction needs
states and time; intervention analysis needs an explicit causal or
decision-relevant structure.

Across every aim, the system must preserve provenance, uncertainty, method,
alternatives, and review state.

## Why Super Qualitative Analysis exists

Qualitative analysis is constrained by scarce researcher time. Important work
such as coding every relevant passage, comparing cases, developing categories,
writing memos, searching for contradictions, revising explanations, and
retaining exact evidence is often reduced or omitted because it is too labor
intensive.

Super Qualitative Analysis (SQA) scales that labor. It combines language-model
semantic judgment with deterministic identity, validation, accounting, and
source step-down. Its goal is not merely faster coding. It is to make
corpus-wide, in-depth analysis practical while keeping every conclusion open
to human inspection and revision.

## Researcher experience contract

SQA should first make sense to an academic or applied qualitative researcher
who understands coding and evidence but does not know this product, its internal
identifiers, or its cross-project architecture.

The primary mental model is:

```text
source documents
  -> corpus-wide coding, comparison, and interpretation
  -> findings that remain linked to exact evidence
```

An introductory surface should let that researcher determine what SQA analyzes,
what disciplined work it adds beyond generic summarization, what result it
produces, and how to inspect the evidence behind that result. Lead with one
complete qualitative analysis as the primary proof. Present theory transfer,
new-case testing, process tracing, and other method integrations as advanced or
downstream workflows unless one of them is the explicit task.

Preserve established research terms when they are useful, but explain
product-specific vocabulary before relying on it. Keep proposition IDs,
repository revisions, hashes, contract names, and architecture labels in
provenance details rather than the newcomer path. Never present unavailable
analysis creation, retrieval, or inference as an active action.

Technical execution and researcher comprehension are separate results. Browser
checks can establish that a page renders and its actions work; they cannot
establish that an unfamiliar researcher understood it. Agent reviews identify
likely comprehension failures, not observed user behavior.

## Question-shaped representation

There is no single best representation for every analytical question.

- Text preserves meaning and context.
- Graphs foreground relationships, roles, and paths.
- Tables support comparison, aggregation, and modeling.
- Vectors support similarity, retrieval, and clustering while discarding some
  explicit structure.
- Statistical and computational models support estimation, forecasting, and
  intervention analysis under additional assumptions.

The question, analytical aim, domain, and intended method determine which
representations are useful. A shared semantic core keeps those views connected
to the same evidence.

## Shared semantic core

The long-term architecture is an ontology plus intermediate representation
that preserves:

- stable identity;
- typed entities, concepts, propositions, and roles;
- scope, level, time, polarity, and modality;
- source provenance and derivation;
- uncertainty and alternative interpretations;
- methodological status;
- review and revision state.

The semantic core is not one giant graph and does not replace source text.
Graphs, tables, prose, vectors, process models, and candidate quantitative
models are projections of the core. Every material projection must retain a
path back to the relevant semantic object and source evidence.

## One investigation, end to end

A useful investigation can move through the following transformations:

```text
goal and evidence
  -> source records and passages
  -> typed observations, entities, codes, and claims
  -> patterns, comparisons, categories, and candidate explanations
  -> propositions and a scoped theory
  -> appraisal against supporting, qualifying, and challenging evidence
  -> method-appropriate research design
  -> prediction, process test, quantitative model, or intervention analysis
  -> reviewed finding and reusable knowledge
```

Results can send the investigation backward. An anomaly may require a new
source search, a revised code, a split category, a rival explanation, a new
measurement, or a different method. The evolving information state—not a
static report—is the center of the workflow.

## What this repository owns

The `qualitative_coding` repository owns the qualitative evidence and
interpretation engine:

- document ingestion and stable source anchors;
- configurable thematic, qualitative-content-analysis, open, mixed, and closed
  coding workflows;
- code hierarchies, applications, entities, relationships, and cases;
- findings, claims, patterns, participant positions, negative cases, and
  evidence audits;
- grounded-theory development objects such as incidents, comparisons,
  categories, memos, propositions, and fixed-corpus adequacy assessments;
- researcher review, revision, reports, and auditable exports;
- candidate theory representation and method-specific projections.

This repository may produce hypotheses and research-design inputs. It does not
own every downstream method. For example, process-tracing likelihood appraisal
belongs in the process-tracing engine, and fitted SEM requires a separate
measurement, sampling, identification, and estimation design.

## Capability SOTA/SOTA+

Within this project, **SOTA/SOTA+ is a capability and methodological-coverage
target**. It asks whether the system covers the important research jobs and
failure modes identified through first principles, current tools and services,
and relevant academic or think-tank methodology.

It does not, by itself, mean empirically demonstrated superiority. A claim
that the system is more accurate, valid, usable, or effective than a named
alternative would require separate comparative evidence. That different claim
is not the current product gate.

## Product principles

1. **Evidence remains inspectable.** Material claims step down to exact source
   context and preserve source identity.
2. **Models judge meaning; software preserves structure.** Language models make
   semantic judgments. Deterministic software validates contracts, identities,
   lineage, and accounting.
3. **Representation follows the question.** Do not force every investigation
   into a graph, table, vector space, causal model, or SEM.
4. **Methods remain distinct but composable.** Coding, grounded theory, process
   tracing, configurational analysis, forecasting, and SEM can exchange typed
   outputs without being collapsed into one method.
5. **Counts are not importance or truth.** Occurrence counts orient the reader;
   they do not establish theoretical importance or causal strength.
6. **Reviewed prose remains authoritative for qualitative theory.** Structured
   representations expose meaning and support controlled projections without
   silently replacing the researcher-reviewed statement.
7. **Every analysis should make the next one easier.** Preserve reusable
   evidence, semantic objects, methods, findings, uncertainties, revisions, and
   open questions—not only a final report.
8. **Optimize for visible analytical value.** At the prototype stage, prefer
   the smallest reversible slice that produces a useful researcher-visible
   capability or decisive architectural learning.

## Current architectural trajectory

The implemented system already spans descriptive qualitative coding, evidence
audits, grounded-theory development and appraisal, and candidate theory
representation. The next trajectory is not more abstract schema work. It is a
visible, evidence-steppable vertical from an accepted qualitative theory to a
method-appropriate theory-testing design, while preserving alternatives,
scope, and the exact evidence that motivated the theory.

Current implementation status and the next outcome are maintained in
[Current State and Roadmap](CURRENT_STATE_AND_ROADMAP.md). The current theory
contract and method boundaries are maintained in
[Methods and Theory](METHODS_AND_THEORY.md).
