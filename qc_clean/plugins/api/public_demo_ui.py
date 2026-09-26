"""Public Super Qualitative Analysis pages; actions remain server-owned."""

from __future__ import annotations

from html import escape
from urllib.parse import quote

from qc_clean.core.analysis_manuscript import (
    AnalysisManuscriptRead,
    ManuscriptParagraphRead,
    ManuscriptSectionRead,
)
from qc_clean.core.manuscript_comparison import (
    NormalizedQualitativeAnalysis,
    QualitativeManuscriptComparison,
)
from qc_clean.core.public_demo import (
    GuestAnalysisRead,
    P5SecondModelReview,
    PublicAnalysisFeaturesRead,
    PublicOpenScienceComparisonRead,
)
from qc_clean.core.proposition_evidence_audit import (
    EvidenceAuditRead,
    EvidenceCandidate,
    PropositionEvidenceAuditRead,
)
from qc_clean.core.case_profiles import CaseProfileRead, CaseProfilesRead
from qc_clean.core.cross_case_knowledge import CrossCaseKnowledgeRead
from qc_clean.core.analytic_depth import AnalyticDepthEvidenceRead, AnalyticDepthRead
from qc_clean.core.corpus_question import CorpusAnswerRead
from qc_clean.core.candidate_grounded_theory import (
    CandidateGroundedTheoryRead,
    TheoryEvidenceRead,
)
from qc_clean.core.grounded_theory_development import (
    GroundedTheoryDevelopmentRead,
    GroundedTheoryEffectiveEvidenceRead,
    GroundedTheoryEffectivePropositionRead,
    GroundedTheoryIterationRead,
    GroundedTheoryPropositionAppraisalRead,
    GroundedTheorySourceUnitRead,
    GroundedTheoryGroupComponentRead,
    GroundedTheoryQualifierComponentRead,
    GroundedTheoryPredicateSignatureRead,
    GroundedTheoryReferenceComponentRead,
    GroundedTheoryRelationComponentRead,
    GroundedTheoryProcessTracingSourceFitnessRead,
    GroundedTheoryTheoryModelRead,
    GroundedTheoryTheoryModelPropositionRead,
    GroundedTheoryTestingComparisonRead,
    GroundedTheoryTheoryViewRead,
    theory_inferential_label,
)
from qc_clean.core.theory_quality_audit import TheoryQualityAuditRead
from qc_clean.core.theory_entman_deductive import EntmanDeductiveExampleRead
from qc_clean.core.theory_entman_seam import EntmanSeamRead
from qc_clean.core.theory_brumaire_roundtrip import BrumaireRoundtripRead
from qc_clean.core.theory_model_prototype import CollectionComponent, RelationComponent
from qc_clean.core.participant_typology import ParticipantTypologyRead
from qc_clean.core.process_tracing_theory_test_return import (
    ProcessTracingTheoryTestReturnRead,
)
from qc_clean.core.relationship_evidence_audit import (
    RelationshipEvidenceAuditPackageRead,
    RelationshipEvidenceAuditRead,
)
from qc_clean.core.research_report import ResearchReportRead
from qc_clean.schemas.domain import CodeApplication, ProjectState
from qc_clean.schemas.sourced_writeup import SourcedWriteupRead
from qc_clean.schemas.visual_analysis import AnalysisMatrixRead


BRAND = "Super Qualitative Analysis"
P5_PUBLIC_NAME = "the disclosure-burden explanation"


def _p5_public_text(value: str) -> str:
    """Use the public explanation name without changing the stored method result."""
    return value.replace("P5", P5_PUBLIC_NAME)

_COMMON_CSS = """
*{box-sizing:border-box}body{margin:0;background:#f6f7fb;color:#172033;font:16px/1.58 system-ui,sans-serif}main{max-width:980px;margin:auto;padding:38px 22px 60px}h1{line-height:1.12}h2{line-height:1.2}a{color:#4338ca;font-weight:750}.page-nav{display:flex;gap:9px;flex-wrap:wrap;margin-bottom:28px}.page-nav a,.flow-nav a,.primary{display:inline-block;border-radius:9px;padding:9px 13px;background:#fff;border:1px solid #cbd3df;text-decoration:none}.page-nav a:hover,.flow-nav a:hover{border-color:#6366f1;background:#eef2ff}.flow-nav{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:24px 0}.flow-nav .next{margin-left:auto;background:#4f46e5;color:#fff;border-color:#4f46e5}.card,section{background:#fff;border:1px solid #dce2ec;border-radius:14px;padding:22px;margin:16px 0}.muted{color:#536078}.help{position:relative;display:inline-grid;place-items:center;width:19px;height:19px;margin-left:5px;border:0;border-radius:50%;background:#e0e7ff;color:#3730a3;font:800 12px/1 system-ui;cursor:help;vertical-align:middle}.help::after{content:attr(data-tip);position:absolute;z-index:20;left:50%;bottom:calc(100% + 8px);width:min(310px,75vw);padding:9px 11px;border-radius:8px;background:#172033;color:#fff;font:500 12px/1.4 system-ui;box-shadow:0 6px 20px #0003;opacity:0;pointer-events:none;transform:translate(-50%,5px);transition:.12s}.help:hover::after,.help:focus::after{opacity:1;transform:translate(-50%,0)}.help:focus-visible,a:focus-visible,button:focus-visible,input:focus-visible{outline:3px solid #a5b4fc;outline-offset:2px}.tags{display:flex;flex-wrap:wrap;gap:8px;padding:0;list-style:none}.tags li,.badge{display:inline-block;background:#eef2ff;color:#3730a3;border-radius:999px;padding:4px 10px;font-size:.9rem}.stats{display:flex;gap:28px;flex-wrap:wrap}.stats strong{font-size:1.2rem}.source{color:#536078;font-size:.92rem}.takeaway{font-size:1.02rem}.takeaway strong{color:#172554}.supporting{border-left:4px solid #4f46e5;background:#f7f7ff;padding:10px 14px;margin:10px 0}.supporting summary{cursor:pointer;font-weight:780}.supporting blockquote{margin:12px 0;white-space:pre-wrap}.definition-list{display:grid;grid-template-columns:minmax(150px,210px) 1fr;gap:10px 18px}.definition-list dt{font-weight:800}.definition-list dd{margin:0}.eyebrow{color:#4f46e5;font-weight:800;text-transform:uppercase;letter-spacing:.1em;font-size:.75rem}@media(max-width:600px){main{padding:26px 16px 48px}.definition-list{grid-template-columns:1fr;gap:2px}.definition-list dd{margin-bottom:11px}.flow-nav a{flex:1 1 180px;text-align:center}.flow-nav .next{margin-left:0}.help::after{left:auto;right:-8px;transform:translateY(5px)}.help:hover::after,.help:focus::after{transform:translateY(0)}}
"""


def _render_emphasized_quote(
    quote_text: str, start_char: int, emphasis
) -> str:
    """Render only already-validated semantic emphasis; never infer meaning here."""
    if not emphasis:
        return escape(quote_text)
    cursor = 0
    parts: list[str] = []
    for item in emphasis:
        relative_start = item.start_char - start_char
        relative_end = item.end_char - start_char
        parts.append(escape(quote_text[cursor:relative_start]))
        parts.append(
            f'<strong class="evidence-emphasis">{escape(quote_text[relative_start:relative_end])}</strong>'
        )
        cursor = relative_end
    parts.append(escape(quote_text[cursor:]))
    return "".join(parts)


def _render_application_quote(application: CodeApplication) -> str:
    if application.start_char is None:
        if application.emphasis:
            raise ValueError("Emphasized code application lacks an exact source start")
        return escape(application.quote_text)
    return _render_emphasized_quote(
        application.quote_text, application.start_char, application.emphasis
    )


def _render_preceding_speaker_context(
    state: ProjectState, application: CodeApplication
) -> str:
    """Render an adjacent non-target turn as context, never as code evidence."""
    if application.start_char is None:
        return ""
    ordered = sorted(
        (
            segment
            for segment in state.segments
            if segment.doc_id == application.doc_id
        ),
        key=lambda segment: segment.index,
    )
    target_index = next(
        (
            index
            for index, segment in enumerate(ordered)
            if segment.start_char == application.start_char
            and segment.end_char == application.end_char
        ),
        None,
    )
    if target_index is None or target_index == 0:
        return ""
    context = ordered[target_index - 1]
    if context.speaker == application.speaker:
        return ""
    label = context.speaker or "Preceding source context"
    return (
        '<aside class="speaker-context"><p class="source">'
        f'{escape(label)} · context only</p><p>{escape(context.text)}</p></aside>'
    )


def _render_audit_passage(
    passage: EvidenceCandidate, *, anchor_id: str | None = None
) -> str:
    speaker = f" · {escape(passage.speaker)}" if passage.speaker else ""
    origin = {
        "coded_evidence": "Related coded evidence",
        "negative_case": "Negative-case evidence",
        "coded_and_negative_case": "Coded and negative-case evidence",
        "counterevidence_candidate": "Counterevidence candidate",
    }[passage.source_kind]
    return (
        '<blockquote class="audit-quote"'
        + (f' id="{escape(anchor_id, quote=True)}"' if anchor_id else "")
        + '><p>“'
        + _render_emphasized_quote(
            passage.quote_text, passage.start_char, passage.emphasis
        )
        + f'”</p><footer>{escape(passage.document_name)}{speaker} · {origin}</footer></blockquote>'
    )


def _audit_passage_dom_id(claim_id: str, disposition: str, passage_id: str) -> str:
    """Return a stable fragment target without changing evidence identity."""
    safe_parts = (claim_id, disposition, passage_id)
    return "evidence-" + "-".join(
        part.replace(":", "-").replace("/", "-") for part in safe_parts
    )


def _document(
    title: str,
    body: str,
    *,
    extra_css: str = "",
    head: str = "",
    script: str = "",
) -> str:
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(title)}</title>{head}<style>{_COMMON_CSS}{extra_css}</style>"
        f"</head><body><main>{body}</main>{script}</body></html>"
    )


def _tip(label: str, explanation: str) -> str:
    safe = escape(explanation, quote=True)
    return (
        f'<span class="help" tabindex="0" role="note" aria-label="About '
        f'{escape(label, quote=True)}: {safe}" data-tip="{safe}">?</span>'
    )


def _nav(
    *,
    previous: tuple[str, str] | None = None,
    include_overview: bool = True,
    overview_path: str = "/public/example",
) -> str:
    links = ['<a href="/">Home</a>']
    if include_overview:
        links.append(
            f'<a href="{escape(overview_path, quote=True)}">Analysis overview</a>'
        )
    if previous:
        links.append(f'<a href="{escape(previous[0], quote=True)}">← {escape(previous[1])}</a>')
    return f'<nav class="page-nav" aria-label="Page navigation">{"".join(links)}</nav>'


def _flow(
    previous: tuple[str, str] | None,
    following: tuple[str, str] | None,
) -> str:
    backward = (
        f'<a href="{escape(previous[0], quote=True)}">← {escape(previous[1])}</a>'
        if previous
        else "<span></span>"
    )
    forward = (
        f'<a class="next" href="{escape(following[0], quote=True)}">Next: {escape(following[1])} →</a>'
        if following
        else ""
    )
    return f'<nav class="flow-nav" aria-label="Walkthrough sequence">{backward}{forward}</nav>'


def render_public_demo_home(
    *,
    example_available: bool,
    guest_analysis_available: bool,
    example_comparison_available: bool = False,
) -> str:
    examine = (
        '<a class="primary" href="/public/example">'
        'Inspect the codes, findings, and source evidence</a>'
        if example_available
        else '<p class="availability">The completed example is being prepared.</p>'
    )
    own_analysis = (
        '<section class="access"><div><p class="eyebrow">Use your own material</p>'
        '<h2>Analyze your documents</h2><p>Upload up to three plain-text files, '
        'define the research questions and limits, and inspect the resulting analysis.'
        '</p></div><a class="secondary-cta" href="/public/start">'
        'Start an analysis</a></section>'
        if guest_analysis_available
        else '<section class="access unavailable"><div><p class="eyebrow">Public demo access</p>'
        '<h2>Explore the examples; uploads are not enabled here</h2>'
        '<p>This server is currently read-only. You can inspect the complete analysis '
        'and advanced examples, but you cannot upload documents from this page.</p>'
        '</div><span class="status-badge">Read-only demo</span></section>'
    )
    comparison_phrase = (
        "inspect its exact evidence, and compare it with the study author's coding"
        if example_comparison_available
        else "inspect its exact evidence, case profiles, findings, and research report"
    )
    theory_test = (
        '<a href="/public/example/theory/report#p5-semantic-thread">'
        'See what the new case found</a>'
        if example_available
        else '<span class="availability">The new-case result is being prepared.</span>'
    )
    body = f"""
<header class="hero">
  <p class="eyebrow">{BRAND}</p>
  <h1>Do deeper qualitative analysis without losing the evidence.</h1>
  <p class="lead">Turn interview transcripts into codes, cross-case patterns, and defensible findings—then trace every conclusion back to the exact source passages.</p>
  <div class="analysis-flow" aria-label="How Super Qualitative Analysis works">
    <div><strong>Interview transcripts</strong><span>Original qualitative evidence</span></div>
    <span class="flow-arrow" aria-hidden="true">→</span>
    <div><strong>Coding and comparison</strong><span>Patterns, relationships, contradictions, and negative cases</span></div>
    <span class="flow-arrow" aria-hidden="true">→</span>
    <div><strong>Inspectable findings</strong><span>Conclusions linked to exact evidence</span></div>
  </div>
  {examine}
</header>
<section class="value-section" aria-labelledby="why-it-matters">
  <p class="eyebrow">Why it matters</p>
  <h2 id="why-it-matters">Systematic depth without a black box</h2>
  <div class="value-grid">
    <div><h3>Analyze the whole corpus</h3><p>Apply one explicit research frame consistently across every document.</p></div>
    <div><h3>Test interpretations</h3><p>Look for patterns and relationships, then test interpretations against contradictions and negative cases—not just summaries.</p></div>
    <div><h3>Inspect and revise</h3><p>Open the source behind each conclusion and keep the interpretation under researcher control.</p></div>
  </div>
</section>
<section class="primary-example" aria-labelledby="completed-example">
  <div>
    <p class="eyebrow">Primary demonstration</p>
    <h2 id="completed-example">Explore a complete 25-interview analysis</h2>
    <p>Follow an Open Science study from its research questions through coding, cross-case findings, and a source-cited report. You can {comparison_phrase}.</p>
  </div>
</section>
<section class="advanced" aria-labelledby="advanced-workflows">
  <p class="eyebrow">Advanced workflows</p>
  <h2 id="advanced-workflows">Go beyond description when the evidence supports it</h2>
  <p class="section-intro">These are separate examples, not required stages of the completed analysis.</p>
  <div class="advanced-grid">
    <article><h3>Test an explanation against a new case</h3><p>See what independent case evidence established, what remains unresolved, and which records would discriminate the alternatives.</p>{theory_test}</article>
    <article><h3>Compare rival explanations</h3><p>Inspect an advanced process-tracing example that preserves three competing explanations when the evidence cannot rank them.</p><a href="/public/theory/brumaire-roundtrip">Compare the three rivals</a></article>
    <article><h3>Bring published theory into an analysis</h3><p>See how Entman’s Framing Theory becomes a structured, source-bound model while preserving the theory’s original meaning and limits.</p><a href="/public/theory/entman">Inspect the published-theory example</a></article>
  </div>
</section>
{own_analysis}
"""
    css = """
.hero{padding:30px clamp(22px,5vw,52px);background:linear-gradient(145deg,#fff 45%,#eef2ff);border-color:#c7d2fe}
.hero h1{max-width:820px;font-size:clamp(2.35rem,6.5vw,4.7rem);margin:.18em 0;letter-spacing:-.035em}
.lead{max-width:790px;font-size:clamp(1.08rem,2.2vw,1.32rem);color:#3d4a63}
.analysis-flow{display:grid;grid-template-columns:1fr auto 1fr auto 1fr;align-items:stretch;gap:12px;margin:28px 0}
.analysis-flow div{display:flex;flex-direction:column;gap:3px;padding:14px;border-radius:11px;background:#fff;border:1px solid #d8deea}
.analysis-flow span{color:#5b6880;font-size:.9rem}.analysis-flow .flow-arrow{align-self:center;color:#4f46e5;font-size:1.45rem;font-weight:800}
.primary{margin-top:4px;background:#4f46e5;color:#fff;border-color:#4f46e5;padding:12px 17px}
.value-section,.advanced{background:transparent;border:0;padding:14px 0;margin:32px 0}.value-section>h2,.advanced>h2{font-size:clamp(1.7rem,3.5vw,2.35rem);margin:.25em 0}
.value-grid,.advanced-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}.value-grid div,.advanced-grid article{background:#fff;border:1px solid #dce2ec;border-radius:13px;padding:19px}.value-grid h3,.advanced-grid h3{margin:0 0 7px;font-size:1.08rem}.value-grid p,.advanced-grid p{margin:0 0 12px;color:#4c5970}
.primary-example,.access{display:flex;align-items:center;justify-content:space-between;gap:24px;padding:27px;border-color:#99f6e4;background:#f0fdfa}.primary-example>div,.access>div{max-width:680px}.primary-example h2,.access h2{margin:.2em 0}.primary-example .primary,.access .secondary-cta{flex:0 0 auto;margin:0}
.section-intro{max-width:700px;color:#536078}.advanced-grid a{display:inline-block;margin-top:3px}
.access{margin-top:34px;border-color:#cbd5e1;background:#fff}.access.unavailable{background:#f8fafc}.secondary-cta{display:inline-block;border-radius:9px;padding:10px 14px;background:#fff;border:1px solid #6366f1;text-decoration:none}.status-badge{flex:0 0 auto;border-radius:999px;padding:7px 11px;background:#e2e8f0;color:#475569;font-weight:750}.availability{color:#64748b;font-weight:700}
@media(max-width:760px){.analysis-flow{grid-template-columns:1fr}.analysis-flow .flow-arrow{transform:rotate(90deg)}.value-grid,.advanced-grid{grid-template-columns:1fr}.primary-example,.access{align-items:flex-start;flex-direction:column}.primary-example .primary,.access .secondary-cta{align-self:stretch;text-align:center}}
"""
    return _document(BRAND, body, extra_css=css)


def render_public_entman_theory_seam(seam: EntmanSeamRead) -> str:
    """Render the bounded published-theory seam without source-passage leakage."""

    version = seam.theory_version
    inspection = seam.source_binding.inspection
    concept_labels = {concept.id: concept.label for concept in version.concepts}
    binding_by_id = {
        binding.theory_claim_id: binding for binding in seam.source_binding.bindings
    }
    passage_by_id = {passage.theory_claim_id: passage for passage in seam.passages}
    proposition_cards: list[str] = []
    graph_rows: list[str] = []
    for proposition in version.propositions:
        claim_id = proposition.provenance_refs[0].split(":", 1)[1]
        binding = binding_by_id[claim_id]
        passage = passage_by_id[claim_id]
        components = {component.id: component for component in proposition.components}
        root = components[proposition.root_component_ref]
        if isinstance(root, RelationComponent):
            role_rows = [
                (
                    link.role.term.replace("_", " "),
                    concept_labels[
                        components[link.component_ref].referent_ref
                    ],
                )
                for link in root.participants
            ]
            semantic_note = (
                "Constitutive definition—not a causal-effect claim."
            )
        elif isinstance(root, CollectionComponent):
            role_rows = [
                (
                    "possible function",
                    concept_labels[
                        components[member.component_ref].referent_ref
                    ],
                )
                for member in root.members
            ]
            semantic_note = (
                "Possibility set; no minimum cardinality is asserted. This does not "
                "claim that an identified frame performs no functions."
            )
        else:
            raise ValueError("Entman seam has an unsupported root component")
        rendered_roles = "".join(
            f'<li><strong>{escape(role.title())}:</strong> {escape(label)}</li>'
            for role, label in role_rows
        )
        locator = binding.locator
        proposition_cards.append(
            '<article class="entman-proposition">'
            f'<p class="eyebrow">{escape(binding.claim_type.replace("_", " "))}</p>'
            f'<h3>{escape(proposition.authoritative_statement)}</h3>'
            f'<p class="semantic-note">{escape(semantic_note)}</p>'
            f'<ul class="role-list">{rendered_roles}</ul>'
            '<div class="source-state">'
            f'<strong>{escape(passage.status)}</strong> · PDF page {locator.pdf_page}, '
            f'printed page {locator.printed_page} · normalized characters '
            f'{locator.normalized_char_start}–{locator.normalized_char_end}'
            '</div></article>'
        )
        graph_roles = "".join(
            '<span class="graph-role">'
            f'<small>{escape(role)}</small>{escape(label)}</span>'
            for role, label in role_rows
        )
        graph_rows.append(
            '<article class="entman-graph-row">'
            f'<div class="proposition-node">{escape(proposition.id.replace("_", " ").title())}</div>'
            '<div class="graph-arrow" aria-hidden="true">→</div>'
            f'<div class="graph-roles">{graph_roles}</div></article>'
        )

    provenance = (
        '<details class="provenance"><summary>Inspect the separate provenance identities</summary>'
        '<dl class="definition-list">'
        f'<dt>Inspected GitHub revision</dt><dd><code>{inspection.inspected_repository_revision}</code></dd>'
        f'<dt>Operationalization SHA-256</dt><dd><code>{inspection.operationalization_artifact_sha256}</code></dd>'
        f'<dt>Embedded producer commit</dt><dd><code>{inspection.embedded_producer_commit}</code></dd>'
        f'<dt>Embedded theory-schema SHA-256</dt><dd><code>{inspection.embedded_theory_schema_sha256}</code></dd>'
        f'<dt>Source-artifact SHA-256</dt><dd><code>{inspection.source_artifact_sha256}</code></dd>'
        '</dl></details>'
    )
    body = (
        f'{_nav(previous=None, include_overview=False)}'
        '<p class="eyebrow">Published-theory representation seam</p>'
        '<h1>Framing Theory — Entman (1993)</h1>'
        '<p class="lead">Two exact source-bound Theory Forge claims are projected into '
        'QC’s isolated neutral candidate. Source locations stay in a separate envelope; '
        'the neutral theory carries only semantic structure and opaque provenance references.</p>'
        '<div class="boundary card"><strong>Source-passage state: passage_unavailable</strong>'
        '<p>The restricted source bytes are not bundled. A passage can appear only when '
        'separately supplied source and normalized-page bytes satisfy the artifact, page, '
        'window, and extracted-text hashes.</p></div>'
        '<section><h2>Two source-bound propositions</h2>'
        + "".join(proposition_cards)
        + '</section><section><h2>Reified semantic graph</h2>'
        '<p>The proposition is the inspectable graph object. Role-labeled links expose its '
        'participants; administrative theory membership is not presented as a substantive relation.</p>'
        + "".join(graph_rows)
        + '</section><section><h2>What crossed the seam</h2>'
        '<ul><li>A constitutive selection-and-salience definition, without causalizing it.</li>'
        '<li>Four possible framing functions, without a jointly-required or minimum-one rule.</li>'
        '<li>Two independent source bindings, locators, hashes, permissions, and exclusions.</li>'
        '<li>No source passage, QC evidence judgment, migration, or executable profile.</li></ul>'
        '<p><a class="primary" href="/public/theory/entman/deductive-example">'
        'See this theory used as a deductive codebook →</a></p>'
        f'<p><a href="/public/theory/entman/data">Inspect the typed JSON projection →</a></p>{provenance}'
        '</section>'
    )
    css = """
.lead{font-size:1.12rem}.boundary{border-left:6px solid #d97706;background:#fffbeb}.boundary p{margin-bottom:0}
.entman-proposition{border-top:1px solid #dce2ec;padding:22px 0}.entman-proposition:first-of-type{border-top:0}.entman-proposition h3{font-size:1.15rem;line-height:1.5}.semantic-note{border-left:4px solid #4f46e5;background:#f5f3ff;padding:9px 12px}.role-list{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px;list-style:none;padding:0}.role-list li{border:1px solid #dce2ec;border-radius:9px;padding:10px;background:#f8fafc}.source-state{color:#536078;font-size:.91rem}
.entman-graph-row{display:grid;grid-template-columns:minmax(180px,.7fr) auto minmax(0,2fr);gap:14px;align-items:center;margin:15px 0}.proposition-node{background:#312e81;color:#fff;border-radius:12px;padding:15px;font-weight:800;overflow-wrap:anywhere}.graph-arrow{color:#6366f1;font-size:1.7rem}.graph-roles{display:flex;gap:8px;flex-wrap:wrap}.graph-role{display:flex;flex-direction:column;border:1px solid #a5b4fc;border-radius:10px;padding:8px 10px;background:#eef2ff}.graph-role small{color:#536078;text-transform:uppercase;letter-spacing:.06em}.provenance{margin-top:18px}.provenance summary{cursor:pointer;font-weight:800}.provenance code{overflow-wrap:anywhere}@media(max-width:650px){.entman-graph-row{grid-template-columns:1fr}.graph-arrow{transform:rotate(90deg);justify-self:center}}
"""
    return _document(
        f"Framing Theory representation seam — {BRAND}", body, extra_css=css
    )


def render_public_brumaire_roundtrip(roundtrip: BrumaireRoundtripRead) -> str:
    """Render one real theory-before-analysis-to-honest-no-verdict return path."""

    before_cards: list[str] = []
    for proposition in roundtrip.pre_test_theory.propositions:
        components = {component.id: component for component in proposition.components}
        root = components[proposition.root_component_ref]
        if not isinstance(root, RelationComponent):
            raise ValueError("Brumaire rival requires a reified relation root")
        role_items: list[tuple[str, str]] = []
        for participant in root.participants:
            reference = components[participant.component_ref]
            role_items.append(
                (participant.role.term, reference.label or reference.referent_ref)
            )
        roles = "".join(
            '<div class="roundtrip-role">'
            f'<small>{escape(role)}</small><span>{escape(label)}</span></div>'
            for role, label in role_items
        )
        before_cards.append(
            '<article class="roundtrip-rival">'
            f'<p class="eyebrow">{escape(proposition.id)} · theory lens supplied before analysis</p>'
            f'<h3>{escape(proposition.authoritative_statement)}</h3>'
            '<div class="reified-row">'
            f'<div class="relation-node">{escape(proposition.id.upper())}<small>explanatory proposition</small></div>'
            f'<div class="roundtrip-roles">{roles}</div></div></article>'
        )

    result = roundtrip.method_result
    next_evidence = "".join(
        f"<li>{escape(item)}</li>" for item in result.next_evidence
    )
    non_claims = "".join(f"<li>{escape(item)}</li>" for item in roundtrip.non_claims)
    identity = roundtrip.source_identity
    body = (
        '<nav class="page-nav" aria-label="Theory test navigation"><a href="/">← Home</a></nav>'
        '<p class="eyebrow">One honest theory-to-method replay</p>'
        '<h1>See what happens when evidence cannot independently rank a theory.</h1>'
        '<p class="lead">Three theory lenses shaped a Process Tracing analysis of '
        'Napoleon’s 18 Brumaire coup. The run reconstructed a useful mechanism, but '
        'the final rivals were refined after the corpus was exposed. The correct '
        'result is therefore no comparative verdict—not a numerical winner.</p>'
        '<div class="roundtrip-flow" aria-label="Theory testing flow">'
        '<span>1 · Theory lenses</span><b>→</b><span>2 · Rival hypotheses</span><b>→</b>'
        '<span>3 · Historical evidence</span><b>→</b><span>4 · Honest return</span></div>'
        '<section><p class="eyebrow">Step 1</p><h2>Theory supplied before analysis '
        + _tip(
            "theory lens",
            "A prior conceptual account used to formulate explanations. It is not itself evidence about this historical case.",
        )
        + '</h2><p>Each purple node is a reified proposition: the relationship is an '
        'inspectable object, with condition, mechanism, and outcome attached through '
        'named roles.</p>'
        + "".join(before_cards)
        + '</section><section><p class="eyebrow">Steps 2–3</p><h2>What the method actually tested '
        + _tip(
            "Process Tracing",
            "A within-case method that compares rival explanations using predicted observations, sequence, mechanisms, and evidence that can discriminate among them.",
        )
        + '</h2><div class="method-stats">'
        f'<div><strong>{result.source_group_count}</strong><span>source groups</span></div>'
        f'<div><strong>{result.evidence_item_count}</strong><span>evidence items</span></div>'
        f'<div><strong>{result.mechanism_stage_count}</strong><span>mechanism stages</span></div>'
        f'<div><strong>{result.reviewed_claim_count}</strong><span>reviewed claims</span></div></div>'
        f'<p>The accepted mechanism trace contains <strong>{result.observed_sequence_count} observed links</strong>, '
        f'<strong>{result.unresolved_link_count} unresolved links</strong>, and '
        f'<strong>{result.contested_causal_link_count} contested causal link</strong>. '
        'Those findings remain useful for understanding the case even though they cannot independently rank the final rivals.</p>'
        '<div class="warning"><strong>Why the comparison stops here</strong>'
        f'<p>{escape(result.result_explanation)}</p></div></section>'
        '<section><p class="eyebrow">Step 4</p><h2>What the method was allowed to conclude</h2>'
        '<div class="no-verdict"><p class="eyebrow">Method-owned result</p>'
        '<h3>No independent comparative verdict</h3>'
        f'<p><strong>{result.post_selection_evidence_count} of {result.evidence_item_count}</strong> final evidence items were post-selection. '
        f'The stable export contains <strong>{result.comparative_support_count}</strong> comparative-support rows and '
        f'<strong>{result.verdict_count}</strong> verdicts.</p>'
        '<p>This is a useful result: it prevents the interface from turning exploratory mechanism work into false confirmation.</p></div>'
        '<div class="candidate-revision"><p class="eyebrow">Theory after this analysis</p>'
        '<h3>Retain the rivals; do not adopt a revision yet.</h3>'
        f'<p>{escape(result.researcher_action)}</p><strong>New evidence is required for an independent test</strong></div>'
        '</section><section><h2>What evidence would move the theory next?</h2>'
        f'<ol class="next-evidence">{next_evidence}</ol></section>'
        '<section><h2>What this example does not claim</h2>'
        f'<ul>{non_claims}</ul><details><summary>Inspect immutable handoff identities</summary>'
        '<dl class="definition-list">'
        f'<dt>Frozen theory material</dt><dd><code>{identity.theory_material_sha256}</code></dd>'
        f'<dt>Process Tracing result</dt><dd><code>{identity.process_tracing_result_sha256}</code></dd>'
        f'<dt>Stable PT export</dt><dd><code>{identity.process_tracing_export_sha256}</code></dd>'
        f'<dt>Rendered PT report</dt><dd><code>{identity.process_tracing_report_sha256}</code></dd>'
        f'<dt>Inference design</dt><dd>{escape(identity.inference_mode)} · {escape(identity.inference_status)}</dd>'
        '</dl></details><p><a href="/public/theory/brumaire-roundtrip/data">'
        'Inspect the typed JSON return →</a></p></section>'
    )
    css = """
.lead{max-width:820px;font-size:1.14rem}.roundtrip-flow{display:flex;gap:9px;align-items:center;flex-wrap:wrap;margin:24px 0}.roundtrip-flow span{background:#eef2ff;border:1px solid #a5b4fc;border-radius:10px;padding:9px 11px;font-weight:800}.roundtrip-flow b{color:#6366f1}.roundtrip-rival{border-top:1px solid #dce2ec;padding:20px 0}.roundtrip-rival:first-of-type{border-top:0}.roundtrip-rival h3{font-size:1.05rem;line-height:1.5}.reified-row{display:grid;grid-template-columns:170px 1fr;gap:13px;align-items:stretch}.relation-node{display:flex;flex-direction:column;justify-content:center;background:#312e81;color:white;border-radius:12px;padding:15px;font-weight:900;text-align:center}.relation-node small{font-weight:600;color:#c7d2fe}.roundtrip-roles{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.roundtrip-role{display:flex;flex-direction:column;border:1px solid #cbd5e1;border-radius:10px;padding:10px;background:#f8fafc}.roundtrip-role small{text-transform:uppercase;letter-spacing:.07em;color:#536078}.roundtrip-role span{font-size:.92rem}.method-stats{display:grid;grid-template-columns:repeat(4,1fr);gap:11px;margin:18px 0}.method-stats div{display:flex;flex-direction:column;border:1px solid #dce2ec;border-radius:11px;padding:14px}.method-stats strong{font-size:1.65rem;color:#312e81}.method-stats span{color:#536078}.warning{border-left:5px solid #d97706;background:#fffbeb;padding:13px 16px}.warning p{margin-bottom:0}.no-verdict{border:2px solid #b45309;border-radius:13px;background:#fffbeb;padding:18px}.no-verdict h3{font-size:1.35rem}.candidate-revision{border:2px solid #6366f1;border-radius:13px;background:#eef2ff;padding:18px;margin-top:22px}.candidate-revision>p:not(.eyebrow){font-size:1.12rem}.next-evidence li{padding:7px 0}details summary{cursor:pointer;font-weight:800}@media(max-width:720px){.reified-row{grid-template-columns:1fr}.roundtrip-roles,.method-stats{grid-template-columns:1fr}}
"""
    return _document(
        f"Theory test and revision — 18 Brumaire — {BRAND}",
        body,
        extra_css=css,
    )


def render_public_entman_deductive_example(
    example: EntmanDeductiveExampleRead,
) -> str:
    """Render one real theory-to-code-to-source-evidence walkthrough."""

    code_cards: list[str] = []
    for index, code in enumerate(example.codes, start=1):
        passages = "".join(
            '<article class="deductive-passage">'
            f'<p class="source"><strong>{escape(passage.window_id)}</strong> · '
            f'verified source text · SHA-256 <code>{escape(passage.extracted_text_sha256[:12])}…</code></p>'
            f'<blockquote>{escape(passage.text)}</blockquote>'
            '</article>'
            for passage in code.passages
        )
        code_cards.append(
            f'<article class="deductive-code" id="code-{escape(code.function_id)}">'
            '<header class="code-heading">'
            f'<div><p class="eyebrow">Code {index} of 4</p><h2>{escape(code.label)}</h2></div>'
            f'<span class="status-present">{escape(code.status)}</span>'
            '</header>'
            f'<p class="code-definition">{escape(code.definition)}</p>'
            '<div class="reviewed-judgment">'
            '<h3>Reviewed coding judgment</h3>'
            f'<p>{escape(code.rationale)}</p>'
            f'<p class="source">Review: {escape(code.review_decision)} — '
            f'{escape(code.review_rationale)}</p></div>'
            f'<h3>Exact supporting passage{"s" if len(code.passages) != 1 else ""}</h3>'
            f'{passages}</article>'
        )

    code_links = "".join(
        f'<a href="#code-{escape(code.function_id)}">{escape(code.label)}</a>'
        for code in example.codes
    )
    body = (
        '<nav class="page-nav" aria-label="Theory example navigation">'
        '<a href="/public/theory/entman">← Entman theory</a>'
        '<a href="/">Home</a></nav>'
        '<p class="eyebrow">Real deductive-coding walkthrough</p>'
        '<h1>See a published theory become a deductive codebook.</h1>'
        '<p class="lead">Entman’s four framing functions become four closed codes. '
        'Below, an existing completed analysis applies them to one official 2024 '
        'ODNI, FBI, and CISA statement and steps each judgment down to the full '
        'verified source passage.</p>'
        '<section class="example-boundary"><strong>What this example establishes</strong>'
        '<p>It demonstrates an inspectable theory → code → reviewed judgment → source '
        'chain. It does not claim that every frame must perform all four functions; '
        'the neutral theory represents them as possibilities with no minimum.</p></section>'
        '<div class="deductive-stats" aria-label="Example summary">'
        '<div><strong>1</strong><span>real document</span></div>'
        '<div><strong>4</strong><span>theory-derived codes</span></div>'
        '<div><strong>4</strong><span>reviewed observations</span></div>'
        '<div><strong>4</strong><span>exact source windows</span></div></div>'
        '<section><h2>The analytic chain</h2><div class="deductive-flow">'
        '<span>Published theory</span><b>→</b><span>Closed codebook</span><b>→</b>'
        '<span>Reviewed coding</span><b>→</b><span>Full source evidence</span>'
        '</div></section>'
        '<section><h2>Document analyzed</h2>'
        f'<h3>{escape(example.title)}</h3>'
        f'<p>{escape(example.publisher)} · {escape(example.issued_at)}</p>'
        f'<p><a href="{escape(example.canonical_url)}">Open the official source →</a></p>'
        '<p class="source">Some source windows support more than one code. The page '
        'shows that overlap directly; it does not inflate it into distinct passages.</p>'
        f'<nav class="code-index" aria-label="Codes on this page">{code_links}</nav></section>'
        + "".join(code_cards)
        + '<section><h2>Inspect the machine-readable chain</h2>'
        '<p><a href="/public/theory/entman/deductive-example/data">Open the typed JSON →</a></p>'
        '<details><summary>Run and custody details</summary><dl class="definition-list">'
        f'<dt>Theory version</dt><dd><code>{escape(example.theory_version_id)}</code></dd>'
        f'<dt>Theory artifact</dt><dd><code>{escape(example.theory_artifact_sha256)}</code></dd>'
        f'<dt>Observation bundle</dt><dd><code>{escape(example.observation_bundle_sha256)}</code></dd>'
        f'<dt>Source view</dt><dd><code>{escape(example.source_view_sha256)}</code></dd>'
        f'<dt>Completed run</dt><dd><code>{escape(example.run_trace_id)}</code></dd>'
        f'<dt>Execution model</dt><dd>{escape(", ".join(example.execution_models))}</dd>'
        '</dl></details></section>'
    )
    css = """
.lead{max-width:760px;font-size:1.14rem}.example-boundary{border-left:6px solid #4f46e5;background:#eef2ff}.example-boundary p{margin-bottom:0}.deductive-stats{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:22px 0}.deductive-stats div{display:flex;flex-direction:column;background:#fff;border:1px solid #dce2ec;border-radius:12px;padding:15px}.deductive-stats strong{font-size:1.7rem;color:#312e81}.deductive-stats span{color:#536078}.deductive-flow{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.deductive-flow span{background:#eef2ff;border:1px solid #a5b4fc;border-radius:10px;padding:10px 12px;font-weight:750}.deductive-flow b{color:#6366f1}.code-index{display:flex;gap:8px;flex-wrap:wrap}.code-index a{background:#f1f5f9;border-radius:999px;padding:6px 10px;text-decoration:none;font-size:.92rem}.deductive-code{background:#fff;border:1px solid #dce2ec;border-radius:14px;padding:24px;margin:20px 0}.code-heading{display:flex;align-items:flex-start;justify-content:space-between;gap:20px}.code-heading h2{font-size:1.55rem;margin:.2rem 0}.status-present{background:#dcfce7;color:#166534;border-radius:999px;padding:5px 11px;font-weight:800}.code-definition{font-size:1.07rem;color:#334155}.reviewed-judgment{border-left:4px solid #6366f1;padding:2px 14px;margin:20px 0}.reviewed-judgment h3{margin-bottom:.25rem}.deductive-passage{border-top:1px solid #dce2ec;padding:16px 0}.deductive-passage blockquote{margin:8px 0;font-size:1rem;line-height:1.72;white-space:pre-wrap}.deductive-passage code{font-size:.82rem}details summary{cursor:pointer;font-weight:800}@media(max-width:700px){.deductive-stats{grid-template-columns:repeat(2,1fr)}}
"""
    return _document(
        f"Entman deductive-coding walkthrough — {BRAND}", body, extra_css=css
    )


def render_guest_start() -> str:
    outputs = "".join(
        f'<label class="check"><input type="checkbox" name="requested-output" value="{value}" checked> {label}</label>'
        for value, label in (
            ("codebook", "Codebook"),
            ("themes", "Themes"),
            ("claims", "Findings and claims"),
            ("negative_cases", "Negative cases"),
            ("case_comparison", "Case comparison"),
            ("sourced_writeup", "Sourced write-up"),
        )
    )
    body = f"""{_nav(previous=None)}<h1>Analyze your documents</h1><p>Upload one to three supported document files and define the research contract that will govern the analysis.</p><form id="analysis-form"><section><h2>Documents and research questions</h2><label for="documents">Documents {_tip('documents', 'The source documents to analyze. Supported formats: TXT, Markdown, DOCX, text-based PDF, and RTF.')}</label><input id="documents" type="file" accept=".txt,.md,.docx,.pdf,.rtf,text/plain,text/markdown,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/pdf,application/rtf" multiple required><label for="questions">Research questions {_tip('research questions', 'Enter one question per line. These questions determine what is relevant throughout coding, synthesis, relationships, and negative-case analysis.')}</label><textarea id="questions" maxlength="2504" required placeholder="For example: What barriers and motivations do participants describe when adopting open research practices?"></textarea></section><section><h2>Analysis design</h2><div class="field-grid"><div><label for="approach">Approach {_tip('approach', 'The qualitative tradition used to organize and interpret the material.')}</label><select id="approach"><option value="qualitative_content_analysis" selected>Qualitative content analysis</option><option value="thematic_framework">Thematic framework</option><option value="grounded_theory_inspired">Grounded theory inspired</option></select></div><div><label for="category-development">Category development {_tip('category development', 'Inductive develops categories from the material; deductive uses the questions as a declared frame; hybrid permits both.')}</label><select id="category-development"><option value="inductive">Inductive</option><option value="deductive">Deductive</option><option value="hybrid" selected>Hybrid</option></select></div><div><label for="intended-use">Intended use {_tip('intended use', 'The kind of conclusion or decision the analysis is meant to support.')}</label><select id="intended-use"><option value="descriptive_mapping" selected>Descriptive mapping</option><option value="explanatory_interpretation">Explanatory interpretation</option><option value="comparative_framework">Comparative framework</option><option value="decision_support">Decision support</option><option value="theory_generation">Theory generation</option></select></div></div><label>Requested outputs {_tip('requested outputs', 'The analytic products the run should prioritize and produce.')}</label><div class="checks">{outputs}</div><label for="focus">Interpretive focus {_tip('interpretive focus', 'Optional emphasis that narrows interpretation without changing which documents are in scope.')}</label><textarea id="focus" maxlength="1000" placeholder="For example: Preserve variation by participant role and distinguish stated values from reported practices."></textarea><label for="limits">Explicit limits {_tip('explicit limits', 'Enter one claim per line that this analysis must not make.')}</label><textarea id="limits" maxlength="5009" placeholder="For example: Do not infer population prevalence from this sample."></textarea></section><section><h2>Corpus scope</h2><p class="muted">Describe what the uploaded material represents so corpus-wide conclusions stay inside the intended boundary.</p><label for="phenomenon">Phenomenon or topic</label><input id="phenomenon" type="text" maxlength="1000" placeholder="Experiences and perceptions of…"><label for="population">Participants or population</label><input id="population" type="text" maxlength="1000" placeholder="For example: Staff interviewed for this project"><label for="sampling-frame">Sampling frame {_tip('sampling frame', 'How these documents or participants were selected.')}</label><input id="sampling-frame" type="text" maxlength="1000" placeholder="For example: All interviews released by the study"><div class="field-grid"><div><label for="included">Included {_tip('included', 'Enter one inclusion criterion per line.')}</label><textarea id="included" maxlength="5009"></textarea></div><div><label for="excluded">Excluded {_tip('excluded', 'Enter one exclusion criterion per line.')}</label><textarea id="excluded" maxlength="5009"></textarea></div></div><label for="scope-notes">Additional scope notes</label><textarea id="scope-notes" maxlength="1000"></textarea></section><button id="submit" type="submit">Analyze with these settings</button><p id="error" class="error" role="alert"></p></form>"""
    css = "form>section{margin:18px 0}form>button{width:100%}label{display:block;font-weight:750;margin:18px 0 7px}input,textarea,select,form>button{font:inherit}input[type=file],input[type=text],textarea,select{width:100%;border:1px solid #aab5c5;border-radius:9px;padding:11px;background:#fff}textarea{min-height:94px}.field-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 18px}.checks{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px}.check{display:flex;align-items:center;gap:7px;margin:0;padding:10px;border:1px solid #dce2ec;border-radius:9px;font-weight:600}.check:has(input:disabled){color:#718096;background:#f1f3f7}.check input{width:auto}form>button{margin-top:24px;border:0;border-radius:9px;padding:13px;background:#4f46e5;color:#fff;font-weight:800;cursor:pointer}form>button:disabled{background:#718096;cursor:wait}.error{color:#b42318;font-weight:700;min-height:1.5em}@media(max-width:700px){.field-grid,.checks{grid-template-columns:1fr}}"
    script = """<script>
const form=document.getElementById('analysis-form');const input=document.getElementById('documents');const button=document.getElementById('submit');const error=document.getElementById('error');const caseComparison=document.querySelector('[name="requested-output"][value="case_comparison"]');
const value=id=>document.getElementById(id).value.trim();const lines=id=>value(id).split(/\\n+/).map(item=>item.trim()).filter(Boolean);
function syncCaseComparison(){const available=input.files.length>=2;caseComparison.disabled=!available;if(!available)caseComparison.checked=false;caseComparison.closest('label').title=available?'Compare patterns and differences across uploaded cases.':'Upload at least two documents to request case comparison.'}input.addEventListener('change',syncCaseComparison);syncCaseComparison();
form.addEventListener('submit',async(event)=>{event.preventDefault();error.textContent='';const files=[...input.files];const questions=lines('questions');const requestedOutputs=[...document.querySelectorAll('[name="requested-output"]:checked')].map(item=>item.value);if(files.length<1||files.length>3){error.textContent='Choose one to three supported document files.';return}if(!questions.length){error.textContent='Enter at least one research question.';return}if(!requestedOutputs.length){error.textContent='Choose at least one requested output.';return}button.disabled=true;button.textContent='Preparing…';try{const configuration={analytic_goal:{analytic_profile:value('approach'),category_development:value('category-development'),research_questions:questions,intended_use:value('intended-use'),requested_outputs:requestedOutputs,interpretive_focus:value('focus'),non_claims:lines('limits')},corpus_scope:{phenomenon:value('phenomenon'),population:value('population'),sampling_frame:value('sampling-frame'),inclusion_criteria:lines('included'),exclusion_criteria:lines('excluded'),notes:value('scope-notes')}};const payload=new FormData();payload.append('configuration',JSON.stringify(configuration));files.forEach(file=>payload.append('documents',file,file.name));const response=await fetch('/public/analyses/upload',{method:'POST',body:payload});const body=await response.json();if(!response.ok)throw new Error(body.detail||'Analysis could not be prepared.');window.location.assign(`/public/analyses/${encodeURIComponent(body.project_id)}/view`)}catch(problem){error.textContent=problem.message;button.disabled=false;button.textContent='Analyze with these settings'}});
</script>"""
    return _document(f"Start an analysis — {BRAND}", body, extra_css=css, script=script)


def render_guest_analysis(analysis: GuestAnalysisRead) -> str:
    refresh = ""
    if analysis.status in {"pending", "running"}:
        detail = f"<p>{BRAND} is coding the documents and building evidence-linked results.</p>"
        refresh = '<meta http-equiv="refresh" content="3">'
    elif analysis.status == "completed":
        detail = f"""<p><strong>{analysis.code_count}</strong> codes and <strong>{analysis.application_count}</strong> evidence-linked applications are ready.</p><p><a href="/public/analyses/{analysis.project_id}/matrix">Open evidence matrix</a> · <a href="/public/analyses/{analysis.project_id}/writeup">Open sourced write-up</a></p>"""
    else:
        detail = "<p>The analysis could not be completed. Return home and try a smaller plain-text sample.</p>"
    goal = analysis.analytic_goal
    scope = analysis.corpus_scope
    questions = "".join(f"<li>{escape(item)}</li>" for item in goal.research_questions)
    outputs = "".join(f"<li>{escape(_humanize(item))}</li>" for item in goal.requested_outputs)
    limits = (
        "<h3>Explicit limits</h3><ul>"
        + "".join(f"<li>{escape(item)}</li>" for item in goal.non_claims)
        + "</ul>"
        if goal.non_claims
        else ""
    )
    focus = f"<dt>Interpretive focus</dt><dd>{escape(goal.interpretive_focus)}</dd>" if goal.interpretive_focus else ""
    scope_rows = "".join(
        f"<dt>{label}</dt><dd>{escape(value)}</dd>"
        for label, value in (
            ("Phenomenon", scope.phenomenon),
            ("Participants or population", scope.population),
            ("Sampling frame", scope.sampling_frame),
            ("Additional notes", scope.notes),
        )
        if value
    )
    criteria = "".join(
        f'<h3>{label}</h3><ul>{"".join(f"<li>{escape(item)}</li>" for item in values)}</ul>'
        for label, values in (
            ("Included", scope.inclusion_criteria),
            ("Excluded", scope.exclusion_criteria),
        )
        if values
    )
    configuration = f"""<section><h2>Analysis configuration</h2><h3>Research questions</h3><ol>{questions}</ol><dl class="definition-list"><dt>Approach</dt><dd>{escape(_humanize(goal.analytic_profile))}</dd><dt>Category development</dt><dd>{escape(_humanize(goal.category_development))}</dd><dt>Intended use</dt><dd>{escape(_humanize(goal.intended_use))}</dd>{focus}</dl><h3>Requested outputs</h3><ul class="tags">{outputs}</ul>{limits}<h3>Corpus scope</h3><dl class="definition-list">{scope_rows or '<dt>Boundary</dt><dd>Limited to the uploaded documents.</dd>'}</dl>{criteria}</section>"""
    body = f"""{_nav(previous=None, include_overview=False)}<h1>Your guest analysis</h1><div class="card"><span class="badge">{analysis.status.title()}</span><p><strong>{analysis.document_count}</strong> documents · <strong>{analysis.total_characters:,}</strong> characters</p><p>Your source material and project are isolated to this temporary browser session.</p></div>{configuration}<div class="card"><h2>Analysis results</h2>{detail}</div>"""
    return _document(f"Guest analysis — {BRAND}", body, head=refresh)


def render_public_example(
    *,
    title: str,
    documents: int,
    codes: int,
    applications: int,
    coding_decisions: int | None = None,
    comparison_available: bool,
    case_profiles_available: bool = False,
    report_available: bool = False,
    report_coverage: str | None = None,
    knowledge_available: bool = False,
    manuscript_available: bool = False,
    candidate_theory_available: bool = False,
    grounded_theory_report_available: bool = False,
) -> str:
    report_in_walkthrough = report_available and report_coverage == "complete"
    steps = [
        ("Review the study questions and analysis setup.", "/public/example/research", "Open research goal and corpus"),
        ("Read the code hierarchy, browse the codebook, and inspect exact interview evidence.", "/public/example/matrix", "Open code hierarchy and evidence"),
        ("Read the evidence-cited findings and supporting excerpts.", "/public/example/findings", "Read sourced findings"),
        ("Inspect patterns, negative cases, and automatically generated analytic claims.", "/public/example/insights", "Explore advanced insights"),
        ("Trace analytic relationships and the concept-and-mechanism map, then inspect counterexamples and limits on broad interpretations.", "/public/example/graphs", "Explore relationships and mechanisms"),
    ]
    if report_in_walkthrough:
        steps.insert(
            1,
            (
                "Read the complete RQ-organized analysis, then open any basis item to inspect its source evidence.",
                "/public/example/report",
                "Open the research report",
            ),
        )
    if manuscript_available:
        report_position = next(
            (
                index
                for index, (_description, path, _label) in enumerate(steps)
                if path == "/public/example/report"
            ),
            0,
        )
        steps.insert(
            report_position + 1,
            (
                "Read the complete paper produced from the frozen analysis, then follow its analytic citations back to the report and interview evidence.",
                "/public/example/paper",
                "Read the analysis paper",
            ),
        )
    if case_profiles_available:
        matrix_position = next(
            index
            for index, (_description, path, _label) in enumerate(steps)
            if path == "/public/example/matrix"
        )
        steps.insert(
            matrix_position + 1,
            ("Understand each interview as a coherent case and inspect the evidence for its positions and tensions.", "/public/example/cases", "Explore interviewee profiles"),
        )
    if knowledge_available:
        preceding_path = (
            "/public/example/cases"
            if case_profiles_available
            else "/public/example/matrix"
        )
        insert_at = next(
            index + 1
            for index, (_description, path, _label) in enumerate(steps)
            if path == preceding_path
        )
        steps.insert(
            insert_at,
            (
                "Compare concept boundaries, trajectories, mechanisms, and interviewee positions, then ask a source-audited question across the accepted analysis.",
                "/public/example/knowledge",
                "Explore cross-case analysis",
            ),
        )
    if candidate_theory_available:
        knowledge_position = next(
            (
                index
                for index, (_description, path, _label) in enumerate(steps)
                if path == "/public/example/knowledge"
            ),
            len(steps) - 1,
        )
        steps.insert(
            knowledge_position + 1,
            (
                "See how categories, conditions, responses, consequences, and counterexamples integrate into one source-linked explanatory theory.",
                "/public/example/theory",
                "Explore the candidate grounded theory",
            ),
        )
    if grounded_theory_report_available:
        theory_position = next(
            index
            for index, (_description, path, _label) in enumerate(steps)
            if path == "/public/example/theory"
        )
        steps.insert(
            theory_position + 1,
            (
                "Read the accepted grounded-theory result as one coherent, source-linked explanatory report.",
                "/public/example/theory/report",
                "Read the grounded-theory report",
            ),
        )
    if comparison_available:
        steps.append(
            (
                "Compare the original researcher coding with Super Qualitative Analysis.",
                "/public/example/comparison",
                "Compare both analyses",
            )
        )
    rendered_steps = "".join(
        f'<li><span>{escape(description)}</span><br><a class="step-link" href="{path}">{escape(label)} →</a></li>'
        for description, path, label in steps
    )
    coding_decisions = coding_decisions or applications
    evidence_stats = f"<span><strong>{coding_decisions:,}</strong> evidence-linked code decisions{_tip('evidence-linked code decisions', 'Frozen judgments that a code applies to a complete source unit. The decisive phrase is emphasized inside its surrounding context.')}</span>"
    report_preview = ""
    if report_available and not report_in_walkthrough:
        label = "Complete research report" if report_coverage == "complete" else "RQ1 report review preview"
        report_preview = f'<div class="card report-preview"><p class="eyebrow">Review preview</p><h2>{escape(label)}</h2><p>The evidence-steppable research report is available for direct review. A partial report does not yet replace the established walkthrough.</p><a class="primary" href="/public/example/report">Open the research report</a></div>'
    comparison_note = (
        f" Because the study also includes the author's original coding, you can compare it with the independently generated {BRAND}."
        if comparison_available
        else " The original-researcher comparison is temporarily unavailable. A new comparison will be added after both complete outputs are available."
    )
    body = f"""{_nav(previous=None, include_overview=False)}<h1>{escape(title)}</h1><div class="dataset card"><h2>About the dataset</h2><p>This study interviewed linguists about how they understand Open Science, how they learned about it, and how the diversity of linguistic research affects its use. This English-language analysis contains the 25 anonymized interviews A02–A26; A01 is the released German-language interview and is not included.{comparison_note}</p><p class="source"><a href="https://zenodo.org/records/17630137" rel="external">Dataset and original coded passages</a> · Elen Le Foll · <a href="https://creativecommons.org/licenses/by-sa/4.0/" rel="license">CC BY-SA 4.0</a></p></div><div class="card stats"><span><strong>{documents:,}</strong> interviews{_tip('interviews', 'The released English-language interview transcripts A02 through A26. A01 is the released German-language interview and is outside this analysis.')}</span><span><strong>{codes:,}</strong> hierarchical codes{_tip('hierarchical codes', 'Analytic categories can contain narrower child categories, forming a code hierarchy.')}</span>{evidence_stats}</div>{report_preview}<div class="card"><h2>Review in order</h2><ol class="steps">{rendered_steps}</ol></div>{_flow(None, ('/public/example/research', 'Research goal and corpus'))}"""
    css = ".dataset{border-left:5px solid #4f46e5}.steps{padding-left:1.4rem}.steps li{padding:5px 0 18px 6px}.step-link{display:inline-block;margin-top:7px}"
    return _document(title, body, extra_css=css)


def render_analysis_matrix(
    matrix: AnalysisMatrixRead,
    *,
    code_path_prefix: str,
    home_path: str,
    features: PublicAnalysisFeaturesRead | None = None,
    case_profiles_available: bool = False,
    previous: tuple[str, str] = ("/public/example/research", "Research goal"),
    following: tuple[str, str] | None = None,
) -> str:
    safe_code_path_prefix = escape(code_path_prefix, quote=True)
    cards = []
    for row in matrix.rows:
        document_hits = sum(cell.count > 0 for cell in row.cells)
        cards.append(
            f"""<article class="code" data-search="{escape((row.name + ' ' + row.description).lower(), quote=True)}"><h2>{escape(row.name)}</h2><p>{escape(row.description)}</p><p><strong>{row.direct_count:,}</strong> evidence links across <strong>{document_hits:,}</strong> interviews</p><a href="{safe_code_path_prefix}/{quote(row.code_id, safe='')}">Inspect source evidence</a></article>"""
        )
    hierarchy = (
        _render_code_hierarchy(features, code_path_prefix=code_path_prefix)
        if features is not None
        else ""
    )
    next_page = following or (
        ("/public/example/cases", "Interviewee profiles")
        if case_profiles_available
        else ("/public/example/findings", "Sourced findings")
    )
    body = f"""{_nav(previous=previous, overview_path=home_path)}<h1>Code and evidence explorer</h1><p class="muted">{matrix.totals.codes_count:,} codes · {matrix.totals.records_count:,} evidence links · {matrix.totals.documents_count:,} interviews {_tip('evidence explorer', 'Search the codebook, then open a code to read the exact interview passages assigned to it.')}</p>{hierarchy}<section><h2>Search all codes</h2><label for="code-search"><strong>Find a code</strong></label><input id="code-search" type="search" placeholder="Search code names and descriptions"><div class="code-grid" id="codes">{''.join(cards)}</div></section>{_flow(previous, next_page)}"""
    css = "input{width:100%;padding:12px;border:1px solid #aab5c5;border-radius:9px;font:inherit}.code-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px;margin-top:20px}.code{margin:0}.code h2{font-size:1.15rem}.hierarchy-tree,.hierarchy-tree ul{list-style:none;padding-left:0}.hierarchy-tree ul{margin:7px 0 4px 22px;border-left:2px solid #c7d2fe;padding-left:16px}.hierarchy-tree li{margin:8px 0}.hierarchy-tree a{text-decoration:none}.hierarchy-tree .count{color:#536078;font-size:.9rem;font-weight:600}.hierarchy-note{margin-top:0}"
    script = """<script>const search=document.getElementById('code-search');const cards=[...document.querySelectorAll('.code')];search.addEventListener('input',()=>{const term=search.value.trim().toLowerCase();cards.forEach(card=>card.hidden=term&&!card.dataset.search.includes(term))});</script>"""
    return _document(
        f"Code and evidence explorer — {BRAND}",
        body,
        extra_css=css,
        script=script,
    )


def _render_code_hierarchy(
    features: PublicAnalysisFeaturesRead, *, code_path_prefix: str
) -> str:
    """Render recorded parent-child semantics as a readable outline, not a force graph."""
    nodes = {node.code_id: node for node in features.code_nodes}
    children: dict[str | None, list[str]] = {}
    for node in features.code_nodes:
        parent = node.parent_id if node.parent_id in nodes else None
        children.setdefault(parent, []).append(node.code_id)
    for values in children.values():
        values.sort(key=lambda code_id: nodes[code_id].name.casefold())

    visited: set[str] = set()

    def branch(code_id: str) -> str:
        if code_id in visited:
            return ""
        visited.add(code_id)
        node = nodes[code_id]
        descendants = "".join(branch(child) for child in children.get(code_id, []))
        nested = f"<ul>{descendants}</ul>" if descendants else ""
        href = f"{code_path_prefix}/{quote(code_id, safe='')}"
        return (
            f'<li><a href="{escape(href, quote=True)}">{escape(node.name)}</a> '
            f'<span class="count">{node.application_count:,} evidence links</span>{nested}</li>'
        )

    rendered = "".join(branch(code_id) for code_id in children.get(None, []))
    rendered += "".join(branch(code_id) for code_id in nodes if code_id not in visited)
    return (
        "<section><h2>Code hierarchy "
        + _tip(
            "code hierarchy",
            "Broad analytic categories contain narrower child categories. Select any code to inspect its exact source evidence.",
        )
        + '</h2><p class="hierarchy-note muted">Read the analytic structure from broad categories to specific subcodes.</p>'
        + f'<ul class="hierarchy-tree">{rendered}</ul></section>'
    )


def render_code_evidence(
    state: ProjectState,
    code_id: str,
    *,
    offset: int,
    page_size: int,
    matrix_path: str,
    evidence_path: str,
    following: tuple[str, str] = ("/public/example/findings", "Sourced findings"),
    overview_path: str = "/public/example",
) -> str:
    code = next((item for item in state.codebook.codes if item.id == code_id), None)
    if code is None:
        raise ValueError("Code was not found")
    safe_matrix_path = escape(matrix_path, quote=True)
    safe_evidence_path = escape(evidence_path, quote=True)
    names = {document.id: document.name for document in state.corpus.documents}
    applications = sorted(
        (item for item in state.code_applications if item.code_id == code_id),
        key=lambda item: (names.get(item.doc_id, item.doc_id), item.start_char),
    )
    page = applications[offset : offset + page_size]
    evidence = "".join(
        f"""<article class="quote">{_render_preceding_speaker_context(state, item)}<p class="primary-evidence">“{_render_application_quote(item)}”</p><footer>{escape(names.get(item.doc_id, item.doc_id))}{' · ' + escape(item.speaker) if item.speaker else ''} · primary evidence</footer></article>"""
        for item in page
    )
    previous_page = (
        f'<a href="{safe_evidence_path}?offset={max(0, offset - page_size)}">← Previous evidence</a>'
        if offset > 0
        else "<span></span>"
    )
    following_page = (
        f'<a href="{safe_evidence_path}?offset={offset + page_size}">More evidence →</a>'
        if offset + page_size < len(applications)
        else ""
    )
    body = f"""{_nav(previous=(matrix_path, 'All codes'), overview_path=overview_path)}<h1>{escape(code.name)}</h1><p>{escape(code.description)}</p><p><strong>{len(applications):,}</strong> participant evidence passages {_tip('participant evidence passages', 'Each primary passage preserves the complete participant turn. When available, the immediately preceding interviewer turn is shown separately as context and is not counted as evidence. Highlighted phrases are the model-selected semantic basis for this code.')} · showing {offset + 1:,}–{min(offset + page_size, len(applications)):,}</p>{evidence or '<p>No source evidence is attached to this code.</p>'}<nav class="evidence-pages">{previous_page}{following_page}</nav>{_flow((safe_matrix_path, 'Code explorer'), following)}"""
    css = ".quote{background:#fff;border:1px solid #dce2ec;border-left:5px solid #4f46e5;border-radius:10px;padding:18px 22px;margin:15px 0}.quote footer{color:#536078;font-weight:700}.speaker-context{background:#f8fafc;border-left:3px solid #94a3b8;margin:0 0 16px;padding:10px 14px}.speaker-context p{margin:.25rem 0}.primary-evidence{font-size:1.02rem}.evidence-emphasis{background:#fef3c7;color:#172033;padding:1px 2px;border-radius:3px}.evidence-pages{display:flex;justify-content:space-between;margin:24px 0}"
    return _document(f"{code.name} — {BRAND} evidence", body, extra_css=css)


def render_sourced_analysis(
    writeup: SourcedWriteupRead,
    *,
    home_path: str,
    matrix_path: str = "/public/example/matrix",
    following: tuple[str, str] | None = (
        "/public/example/insights",
        "Advanced insights",
    ),
) -> str:
    sections = _render_sourced_sections(writeup)
    goal_html = _render_goal(writeup)
    scope_html = _render_scope(writeup)
    matrix_link = (matrix_path, "Code and evidence explorer")
    body = f"""{_nav(previous=(home_path, 'Analysis overview'), overview_path=home_path)}<h1>{escape(writeup.title.replace('QC', BRAND))}</h1><div id="research-context">{goal_html}{scope_html}{_flow((home_path, 'Analysis overview'), matrix_link)}</div><h2 id="sourced-findings">Sourced findings {_tip('sourced findings', 'Synthesized findings linked to exact supporting interview excerpts.')}</h2>{sections}<p class="source-note">{escape(writeup.caution)}</p>{_flow(matrix_link, following)}"""
    css = ".context h3{margin-bottom:.35rem}.context ol,.context ul{margin-top:.35rem}.source-note{border-left:4px solid #0f766e;background:#f0fdfa;padding:13px 16px}"
    return _document(writeup.title.replace("QC", BRAND), body, extra_css=css)


def render_public_research_context(
    writeup: SourcedWriteupRead, *, report_in_walkthrough: bool = False
) -> str:
    following = (
        ("/public/example/report", "Research report")
        if report_in_walkthrough
        else ("/public/example/matrix", "Code and evidence explorer")
    )
    flow = _flow(
        ("/public/example", "Analysis overview"),
        following,
    )
    body = f"""{_nav(previous=None, include_overview=False)}<h1>Research goal and corpus</h1>{flow}{_render_goal(writeup)}{_render_scope(writeup)}{flow}"""
    css = ".context h3{margin-bottom:.35rem}.context ol,.context ul{margin-top:.35rem}"
    return _document(f"Research goal and corpus — {BRAND}", body, extra_css=css)


def render_public_sourced_findings(
    writeup: SourcedWriteupRead,
    audit: EvidenceAuditRead | None = None,
    *,
    knowledge_available: bool = False,
    candidate_theory_available: bool = False,
    grounded_theory_report_available: bool = False,
) -> str:
    flow = _flow(
        (
            ("/public/example/theory/report", "Grounded-theory report")
            if grounded_theory_report_available
            else ("/public/example/theory", "Candidate grounded theory")
            if candidate_theory_available
            else ("/public/example/knowledge", "Cross-case knowledge")
            if knowledge_available
            else ("/public/example/cases", "Interviewee profiles")
        ),
        ("/public/example/insights", "Advanced insights"),
    )
    sections = (
        _render_audit_contents(audit, kind="key_finding")
        + _render_audit_cards(audit, kind="key_finding")
        if audit is not None
        else _render_sourced_sections(writeup)
    )
    body = f"""{_nav(previous=None, include_overview=False)}<h1>Sourced findings {_tip('sourced findings', 'Atomic findings with selected examples and a complete, classified evidence basis.')}</h1>{flow}<p>Each finding has its own candidate evidence pool, assembled from passages assigned to its supporting codes plus any negative-case candidates. The total therefore varies between findings. Every sentence within one finding is checked against that finding’s same pool; the counts show what directly supports it, adds a condition, points against it, or was reviewed but did not address that exact sentence.</p>{sections}<p class="source-note">{escape(writeup.caution)}</p>{flow}"""
    css = _AUDIT_CSS + ".source-note{border-left:4px solid #0f766e;background:#f0fdfa;padding:13px 16px}"
    return _document(
        f"Sourced findings — {BRAND}", body, extra_css=css, script=_AUDIT_SCRIPT
    )


def render_public_case_profiles(
    profiles: CaseProfilesRead,
    *,
    knowledge_available: bool = False,
    typology: ParticipantTypologyRead | None = None,
) -> str:
    cards = "".join(
        '<article class="case-card">'
        f'<h2>{escape(profile.document_name)}</h2>'
        f'<p>{escape(profile.overview)}</p>'
        f'<p><strong>{len(profile.positions)}</strong> positions · '
        f'<strong>{len(profile.tensions)}</strong> tensions or qualifications</p>'
        f'<a href="/public/example/cases/{quote(profile.document_id, safe="")}">Read this interviewee profile →</a>'
        '</article>'
        for profile in profiles.profiles
    )
    flow = _flow(
        ("/public/example/matrix", "Code and evidence explorer"),
        (
            ("/public/example/knowledge", "Cross-case knowledge")
            if knowledge_available
            else ("/public/example/findings", "Sourced findings")
        ),
    )
    type_analysis = ""
    type_contents = ""
    if typology is not None:
        dimension_groups = {
            group.group_id: group
            for dimension in typology.dimensions
            for group in dimension.groups
        }
        dimensions = []
        for dimension in typology.dimensions:
            groups = "".join(
                '<article class="type-group">'
                f'<h3>{escape(group.label)}</h3>'
                f'<p>{escape(group.description)}</p>'
                f'<p><strong>{len(group.members)}</strong> interviewees</p>'
                '<div class="member-links">'
                + "".join(
                    f'<a href="/public/example/cases/{quote(member.document_id, safe="")}">{escape(member.document_name.removeprefix("Open Science interview "))}</a>'
                    for member in group.members
                )
                + "</div></article>"
                for group in dimension.groups
            )
            dimensions.append(
                f'<section id="type-{escape(dimension.dimension_id, quote=True)}">'
                f'<h2>{escape(dimension.label)}</h2>'
                f'<p>{escape(dimension.description)}</p>'
                f'<div class="type-grid">{groups}</div></section>'
            )
        contrasts = []
        for contrast in typology.contrasts:
            compared = " compared with ".join(
                dimension_groups[group_id].label for group_id in contrast.group_ids
            )
            code_links = "".join(
                f'<a href="/public/example/codes/{quote(code_id, safe="")}">{escape(name)}</a>'
                for code_id, name in contrast.codes
            )
            evidence = "".join(
                '<details class="supporting">'
                f'<summary>{escape(item.document_name)} · {escape(item.code_name)}</summary>'
                f'<blockquote>“{escape(item.quote_text)}”</blockquote></details>'
                for item in contrast.supporting_evidence
            )
            qualifications = "".join(
                '<details class="supporting qualification">'
                f'<summary>Variation · {escape(item.document_name)} · {escape(item.code_name)}</summary>'
                f'<blockquote>“{escape(item.quote_text)}”</blockquote></details>'
                for item in contrast.qualifying_evidence
            )
            contrasts.append(
                '<article class="contrast-card">'
                f'<p class="eyebrow">{escape(compared)}</p>'
                f'<h3>{escape(contrast.title)}</h3>'
                f'<p class="contrast-statement">{escape(contrast.statement)}</p>'
                f'<div class="code-links">{code_links}</div>'
                f'<details><summary>Inspect {len(contrast.supporting_evidence)} supporting passages'
                f' and {len(contrast.qualifying_evidence)} qualifications</summary>'
                f'{evidence}{qualifications}</details></article>'
            )
        position_maps = []
        for position_map in typology.position_maps:
            position_cards = []
            map_document_ids = {
                member.document_id
                for position in position_map.positions
                for member in position.members
            }
            for position in position_map.positions:
                group_counts: dict[tuple[str, str], int] = {}
                for member in position.members:
                    for group in member.participant_groups:
                        group_counts[group] = group_counts.get(group, 0) + 1
                group_summary = "".join(
                    f'<span>{escape(dimension)}: {escape(group)} · {count}</span>'
                    for (dimension, group), count in sorted(
                        group_counts.items(),
                        key=lambda item: (-item[1], item[0]),
                    )
                )
                members = []
                for member in position.members:
                    evidence = "".join(
                        '<details class="supporting">'
                        f'<summary>{escape(item.code_name)}</summary>'
                        f'<blockquote>“{escape(item.quote_text)}”</blockquote></details>'
                        for item in member.evidence
                    )
                    member_groups = "".join(
                        f'<span>{escape(dimension)}: {escape(group)}</span>'
                        for dimension, group in member.participant_groups
                    )
                    members.append(
                        '<article class="position-member">'
                        f'<h5>{escape(member.document_name)}</h5>'
                        f'<p class="member-statement">{escape(member.position_statement)}</p>'
                        f'<div class="group-badges">{member_groups}</div>'
                        f'<details><summary>Inspect {len(member.evidence)} source '
                        f'passage{"s" if len(member.evidence) != 1 else ""}</summary>'
                        f'{evidence}</details>'
                        f'<a class="subdued-link" href="/public/example/cases/'
                        f'{quote(member.document_id, safe="")}">Open full interviewee '
                        'profile →</a></article>'
                    )
                evidence_count = sum(len(member.evidence) for member in position.members)
                position_cards.append(
                    '<details class="position-card">'
                    f'<summary><span>{escape(position.label)}</span>'
                    f'<small>{len(position.members)} interviewees · {evidence_count} '
                    f'passages</small></summary>'
                    f'<p>{escape(position.description)}</p>'
                    f'<div class="group-composition">{group_summary}</div>'
                    f'<div class="position-members">{"".join(members)}</div></details>'
                )
            code_links = "".join(
                f'<a href="/public/example/codes/{quote(code_id, safe="")}">{escape(name)}</a>'
                for code_id, name in position_map.codes
            )
            overlap = (
                f'<p class="overlap-note"><strong>{len(position_map.overlapping_document_ids)} '
                'interviewees occupy more than one position</strong> because their '
                'evidence expresses conditionality or ambivalence.</p>'
                if position_map.overlapping_document_ids
                else ""
            )
            reviewed = (
                f' · {position_map.excluded_document_count} reviewed but not classified'
                if position_map.excluded_document_count
                else ""
            )
            coverage = (
                f'<p class="coverage-note"><strong>Coverage:</strong> '
                f'{len(map_document_ids)} source-backed cases selected; '
                f'{len(position_map.unclassified_document_ids)} code-relevant cases '
                'not yet classified'
                + _tip(
                    "position-map coverage",
                    "Until every code-relevant case receives a semantic assignment or exclusion, these counts describe selected evidence examples rather than prevalence.",
                )
                + '.</p>'
                if position_map.unclassified_document_ids
                else (
                    '<p class="coverage-note"><strong>Coverage:</strong> every '
                    'code-relevant case was assigned to a position or explicitly '
                    'excluded after semantic review'
                    + _tip(
                        "complete position-map coverage",
                        "Complete means every case in this map's code-defined candidate pool received a terminal semantic decision. It does not imply population prevalence or statistical significance.",
                    )
                    + '.</p>'
                    if typology.position_map_coverage_mode == "complete_terminal"
                    else ""
                )
            )
            position_maps.append(
                f'<article class="position-map" id="position-map-{escape(position_map.map_id, quote=True)}">'
                f'<h3>{escape(position_map.question)}</h3>'
                f'<p><strong>{len(position_map.positions)} distinct positions</strong> · '
                f'{len(map_document_ids)} of {position_map.eligible_document_count} '
                'code-relevant interviews have a selected source-backed position'
                f'{reviewed}</p>{coverage}'
                f'<div class="code-links">{code_links}</div>{overlap}'
                f'<div class="position-spectrum">{"".join(position_cards)}</div></article>'
            )
        type_contents = (
            '<nav class="contents" aria-label="Interviewee analysis contents">'
            '<h2>On this page</h2><ol>'
            '<li><a href="#position-maps">Positions and disagreements</a></li>'
            '<li><a href="#participant-types">How participant types differ</a></li>'
            '<li><a href="#individual-profiles">Individual interviewee profiles</a></li>'
            '</ol></nav>'
        )
        type_analysis = (
            '<section id="position-maps" class="participant-types">'
            '<h2>Positions and disagreements '
            + _tip(
                "position maps",
                "Source-bound answers to consequential analytic questions. Counts describe this loaded corpus, not a wider population. One interviewee can occupy multiple positions when their evidence is conditional or ambivalent.",
            )
            + '</h2><p class="lead">Move beyond who mentioned a topic: compare '
            'the distinct answers interviewees gave, how participant types are '
            'represented within each answer, and the exact evidence for every '
            'case assignment.</p>'
            + "".join(position_maps)
            + '</section><section id="participant-types" class="participant-types">'
            '<h2>How participant types differ '
            + _tip(
                "participant types",
                "Evidence-backed analytic groupings derived from what participants said about their research and route into Open Science. Groups are not demographic labels, and one interviewee may belong to groups in different dimensions.",
            )
            + '</h2><p class="lead">Compare how research orientation and routes into '
            'Open Science relate to different practices, positions, and constraints. '
            'Every grouping and contrast is tied to exact interview evidence.</p>'
            + "".join(dimensions)
            + '<section id="type-contrasts"><h2>Cross-group patterns</h2>'
            '<div class="contrast-list">'
            + "".join(contrasts)
            + "</div></section></section>"
        )
    body = f"""{_nav(previous=None)}<h1>Interviewee patterns and profiles {_tip('interviewee profiles', 'Evidence-grounded comparison across participant types plus one coherent profile for each source interview.')}</h1>{flow}<p>Start with the position maps to compare distinct answers to consequential questions. Then examine how participant types differ or open any individual profile and its exact source evidence.</p>{type_contents}{type_analysis}<section id="individual-profiles"><h2>Individual interviewee profiles</h2><div class="case-grid">{cards}</div></section>{flow}"""
    css = ".case-grid,.type-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}.case-card,.type-group{margin:0}.case-card h2{font-size:1.15rem}.case-card p{display:-webkit-box;-webkit-line-clamp:5;-webkit-box-orient:vertical;overflow:hidden}.participant-types{padding:0;background:transparent;border:0}.participant-types>section{margin:18px 0}.type-group{border:1px solid #dce2ec;border-radius:12px;padding:16px;background:#f8fafc}.type-group h3,.contrast-card h3{margin-top:0}.member-links,.code-links,.group-composition,.group-badges{display:flex;gap:7px;flex-wrap:wrap}.member-links a,.code-links a,.group-composition span,.group-badges span{background:#eef2ff;border-radius:999px;padding:5px 9px;text-decoration:none}.contrast-list{display:grid;gap:14px}.contrast-card{border-left:5px solid #4f46e5;padding:18px;background:#fff}.contrast-statement{font-size:1.08rem}.qualification{border-left-color:#d97706}.lead{font-size:1.08rem}.position-map{border-top:5px solid #4338ca}.position-map>h3{font-size:1.35rem;margin-bottom:5px}.position-spectrum{display:grid;gap:12px;margin-top:18px}.position-card{border:1px solid #cbd5e1;border-radius:12px;background:#f8fafc;padding:0}.position-card>summary{display:flex;justify-content:space-between;gap:18px;padding:15px 17px;cursor:pointer}.position-card>summary span{font-size:1.12rem;font-weight:850;color:#312e81}.position-card>summary small{color:#536078}.position-card>p,.position-card>.group-composition,.position-card>.position-members{margin-left:17px;margin-right:17px}.position-members{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:10px;margin-top:14px;margin-bottom:17px}.position-member{border:1px solid #dce2ec;border-radius:10px;background:#fff;padding:14px;margin:0}.position-member h5{font-size:1rem;margin:0 0 6px}.member-statement{border-left:3px solid #c7d2fe;padding-left:10px}.group-badges span{font-size:.8rem;background:#f1f5f9}.group-composition{margin-top:10px}.group-composition span{font-size:.83rem}.subdued-link{display:inline-block;margin-top:9px;font-size:.9rem;font-weight:650}.overlap-note{border-left:4px solid #d97706;background:#fffbeb;padding:10px 12px}.coverage-note{color:#536078;font-size:.92rem}"
    return _document(f"Interviewee profiles — {BRAND}", body, extra_css=css)


def render_public_case_profile(
    profile: CaseProfileRead, *, knowledge_available: bool = False
) -> str:
    def render_assertions(items, label: str) -> str:
        rendered = []
        for index, item in enumerate(items, start=1):
            code_links = "".join(
                f'<a href="/public/example/codes/{quote(code_id, safe="")}">{escape(name)}</a>'
                for code_id, name in item.codes
            )
            passages = []
            for evidence_index, evidence in enumerate(item.evidence, start=1):
                emphasized = escape(evidence.quote_text)
                if evidence.start_char is not None and evidence.emphasis:
                    class Emphasis:
                        def __init__(self, row):
                            self.start_char, self.end_char, self.exact_text = row
                    emphasized = _render_emphasized_quote(
                        evidence.quote_text,
                        evidence.start_char,
                        [Emphasis(row) for row in evidence.emphasis],
                    )
                speaker = f" · {escape(evidence.speaker)}" if evidence.speaker else ""
                passages.append(
                    f'<details class="supporting"><summary>Supporting passage {evidence_index} · {escape(evidence.code_name)}</summary><blockquote>“{emphasized}”</blockquote><footer>{escape(profile.document_name)}{speaker}</footer></details>'
                )
            rendered.append(
                f'<article class="case-assertion" id="{escape(item.assertion_id, quote=True)}"><h3>{escape(item.text)}</h3><div class="code-links">{code_links}</div>{"".join(passages)}</article>'
            )
        return f'<section><h2>{escape(label)}</h2>{"".join(rendered)}</section>' if rendered else ""

    emphasized_codes = "".join(
        f'<a href="/public/example/codes/{quote(code_id, safe="")}">{escape(name)}</a>'
        for code_id, name in profile.emphasized_codes
    )
    following = (
        ("/public/example/knowledge", "Cross-case knowledge")
        if knowledge_available
        else ("/public/example/findings", "Sourced findings")
    )
    body = f"""{_nav(previous=('/public/example/cases', 'All interviewee profiles'))}<h1>{escape(profile.document_name)}</h1><section class="overview"><h2>Case overview</h2><p>{escape(profile.overview)}</p><h3>Concepts represented in this profile</h3><div class="code-links">{emphasized_codes}</div></section>{render_assertions(profile.positions, 'Positions and experiences')}{render_assertions(profile.tensions, 'Tensions and qualifications')}{_flow(('/public/example/cases', 'All interviewee profiles'), following)}"""
    css = ".overview{border-left:5px solid #4f46e5}.case-assertion{border-top:1px solid #e2e8f0;padding:16px 0}.case-assertion:first-of-type{border-top:0}.case-assertion h3{font-size:1.05rem}.code-links{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}.code-links a{background:#eef2ff;border-radius:999px;padding:5px 10px;text-decoration:none}.supporting footer{color:#536078;font-size:.9rem}"
    return _document(f"{profile.document_name} — {BRAND}", body, extra_css=css)


def _depth_evidence(
    evidence: list[AnalyticDepthEvidenceRead],
    label: str,
) -> str:
    passages = "".join(
        '<details class="supporting"><summary>'
        f'{escape(item.document_name)} · {escape(item.code_name)}</summary>'
        f'<blockquote>“{escape(item.quote_text)}”</blockquote></details>'
        for item in evidence
    )
    return (
        f'<details class="depth-evidence"><summary>{escape(label)} · '
        f'{len(evidence)} passage{"s" if len(evidence) != 1 else ""}</summary>'
        f'{passages}</details>'
    )


def _render_analytic_depth(depth: AnalyticDepthRead) -> str:
    kind_labels = {
        "included_meaning": "Included meaning",
        "distinguished_neighbor": "Distinguished neighbor",
        "condition": "Boundary condition",
        "disagreement": "Disagreement",
    }
    boundaries = "".join(
        '<article class="depth-card">'
        f'<p class="eyebrow">Concept boundary · {len(item.facets)} facets</p>'
        f'<h3>{escape(item.concept)}</h3>'
        f'<p class="depth-question">{escape(item.analytic_question)}</p>'
        f'<p>{escape(item.synthesis)}</p>'
        '<div class="depth-facets">'
        + "".join(
            '<article class="depth-facet">'
            f'<span class="badge">{escape(kind_labels[facet.kind])}</span>'
            f'<h4>{escape(facet.label)}</h4>'
            f'<p>{escape(facet.statement)}</p>'
            + _depth_evidence(facet.evidence, "Inspect exact evidence")
            + '</article>'
            for facet in item.facets
        )
        + '</div></article>'
        for item in depth.concept_boundaries
    )
    phase_labels = {
        "prior_state": "Prior state",
        "trigger": "Trigger",
        "change": "Change",
        "current_practice": "Current practice",
        "remaining_barrier": "Remaining barrier",
    }
    trajectories = "".join(
        '<details class="depth-card trajectory-card"><summary>'
        f'<span>{escape(item.title)}</span><small>{escape(item.document_name)} · '
        f'{len(item.stages)} evidenced stages</small></summary>'
        f'<p>{escape(item.synthesis)}</p><div class="trajectory-stages">'
        + "".join(
            '<article class="trajectory-stage">'
            f'<p class="eyebrow">{escape(phase_labels[stage.phase])}</p>'
            f'<p>{escape(stage.statement)}</p>'
            + _depth_evidence(stage.evidence, "Source for this stage")
            + '</article>'
            for stage in item.stages
        )
        + f'</div><a class="subdued-link" href="/public/example/cases/'
        f'{quote(item.document_id, safe="")}">Open complete interviewee profile →'
        '</a></details>'
        for item in depth.trajectories
    )
    mechanisms = "".join(
        '<details class="depth-card mechanism-card"><summary>'
        f'<span>{escape(item.title)}</span><small>'
        f'{len(item.supporting_evidence)} supporting · '
        f'{len(item.qualifying_evidence)} qualifying · '
        f'{len(item.contradictory_evidence)} contradictory</small></summary>'
        f'<p class="depth-question">{escape(item.analytic_question)}</p>'
        '<div class="mechanism-chain">'
        f'<article><span>Context</span><p>{escape(item.context)}</p></article>'
        f'<article><span>Resource or condition</span><p>{escape(item.resource_or_condition)}</p></article>'
        f'<article><span>Reasoning or mechanism</span><p>{escape(item.reasoning_or_mechanism)}</p></article>'
        f'<article><span>Response</span><p>{escape(item.response)}</p></article>'
        f'<article><span>Outcome</span><p>{escape(item.outcome)}</p></article>'
        '</div><h4>Where this explanation applies</h4><ul>'
        + "".join(f'<li>{escape(value)}</li>' for value in item.scope_conditions)
        + '</ul>'
        + _depth_evidence(item.supporting_evidence, "Supporting evidence")
        + (
            _depth_evidence(item.qualifying_evidence, "Qualifying evidence")
            if item.qualifying_evidence
            else ""
        )
        + (
            _depth_evidence(item.contradictory_evidence, "Counterevidence")
            if item.contradictory_evidence
            else ""
        )
        + '</details>'
        for item in depth.mechanism_chains
    )
    runs = " · ".join(
        f'{escape(item.task.replace("_", " "))}: '
        f'{escape(item.model_name.rsplit("/", 1)[-1])} · '
        f'{escape(item.reasoning_effort)} thinking'
        for item in depth.runs
    )
    return (
        '<section id="concept-boundaries"><h2>How participants define and '
        'delimit key concepts</h2><p>These maps distinguish included meanings, '
        'neighboring concepts, conditions, and disagreements instead of treating '
        'a code hierarchy as a definition.</p>'
        f'{boundaries}</section><section id="trajectories"><h2>How awareness and '
        'practice changed</h2><p>Each trajectory reconstructs only temporal '
        'links stated within one interview. Open a case to inspect every stage.</p>'
        f'{trajectories}</section><section id="mechanism-chains"><h2>How '
        'participants explain change</h2><p>These source-grounded chains show '
        'what appears to work, through what reasoning, under which conditions. '
        'They are qualitative explanations, not causal-effect estimates.</p>'
        f'{mechanisms}<p class="audit-model">Generation: {runs}</p></section>'
    )


def render_public_cross_case_knowledge(
    knowledge: CrossCaseKnowledgeRead,
    *,
    analytic_depth: AnalyticDepthRead | None = None,
    corpus_answer: CorpusAnswerRead | None = None,
    selected_code_id: str | None = None,
    candidate_theory_available: bool = False,
) -> str:
    """Render the code-by-case task view without inventing new semantic labels."""
    available_codes = {item.code_id: item for item in knowledge.codes}
    if selected_code_id is None:
        selected = next(
            (item for item in knowledge.codes if item.position_count > 0),
            knowledge.codes[0],
        )
    else:
        selected = available_codes.get(selected_code_id)
        if selected is None:
            raise ValueError(f"Unknown cross-case code: {selected_code_id}")
    matching = [
        item
        for item in knowledge.positions
        if selected.code_id in {code.code_id for code in item.codes}
    ]
    options = "".join(
        f'<option value="{escape(item.code_id, quote=True)}"'
        f'{" selected" if item.code_id == selected.code_id else ""}>'
        f'{escape(item.code_name)} — {item.position_count} positions across '
        f'{item.case_count} interviews</option>'
        for item in knowledge.codes
    )
    position_rows = "".join(
        '<article class="position-row">'
        f'<p class="case-name">{escape(item.document_name)}</p>'
        f'<h3>{escape(item.text)}</h3>'
        '<div class="position-meta">'
        + "".join(
            f'<a href="/public/example/knowledge?code_id={quote(code.code_id, safe="")}">{escape(code.code_name)}</a>'
            for code in item.codes
        )
        + f'<span>{item.evidence_count} source passage'
        f'{"s" if item.evidence_count != 1 else ""}</span></div>'
        f'<a class="subdued-link" href="{escape(item.profile_href, quote=True)}">Open this position in its interviewee profile →</a>'
        '</article>'
        for item in matching
    )
    if not position_rows:
        position_rows = '<p class="empty">No case-profile position is linked to this code.</p>'
    relationship_rows = "".join(
        _knowledge_relationship_summary(item) for item in knowledge.relationships
    )
    flow = _flow(
        ("/public/example/cases", "Interviewee profiles"),
        (
            ("/public/example/theory", "Candidate grounded theory")
            if candidate_theory_available
            else ("/public/example/findings", "Sourced findings")
        ),
    )
    audit_model = knowledge.relationship_audit_model_name.rsplit("/", 1)[-1]
    depth_contents = (
        f'<li><a href="#concept-boundaries">Concept boundaries</a> <small>· {len(analytic_depth.concept_boundaries)} concepts</small></li>'
        f'<li><a href="#trajectories">Trajectories and turning points</a> <small>· {len(analytic_depth.trajectories)} cases</small></li>'
        f'<li><a href="#mechanism-chains">Mechanism chains</a> <small>· {len(analytic_depth.mechanism_chains)} explanations</small></li>'
        if analytic_depth
        else ""
    )
    depth_html = _render_analytic_depth(analytic_depth) if analytic_depth else ""
    answer_html = ""
    if corpus_answer:
        claims = "".join(
            '<article class="corpus-answer-claim">'
            f'<h3>{escape(claim.statement)}</h3><div class="answer-basis">'
            + "".join(f'<span>{escape(label)}</span>' for label in claim.basis_labels)
            + '</div>'
            + _depth_evidence(claim.evidence, "Inspect cited interview evidence")
            + '</article>'
            for claim in corpus_answer.claims
        )
        answer_html = (
            '<article class="corpus-answer"><p class="eyebrow">Answer from the '
            'loaded analysis</p>'
            f'<h3>{escape(corpus_answer.summary)}</h3>{claims}'
            f'<p class="audit-model">{escape(corpus_answer.model_name.rsplit("/", 1)[-1])}'
            f' · {escape(corpus_answer.reasoning_effort)} thinking</p></article>'
        )
    ask_html = (
        '<section id="ask-corpus"><h2>Ask the corpus '
        + _tip(
            "Ask the corpus",
            "Your question is answered only from the accepted concept boundaries, trajectories, mechanisms, and complete participant-position maps shown on this page. Every supported claim must cite exact interview evidence.",
        )
        + '</h2><p>Ask a bounded analytic question in ordinary language. The '
        'answer must use the accepted analysis below and step down to exact '
        'interview passages; if that evidence is insufficient, it says so.</p>'
        '<form method="get" action="/public/example/knowledge" class="ask-corpus-form" '
        'data-ask-corpus-form aria-describedby="ask-corpus-status ask-corpus-error">'
        '<label for="corpus-question">What do you want to understand?</label>'
        '<input id="corpus-question" name="question" minlength="5" maxlength="500" '
        'required placeholder="How does awareness become sustained Open Science practice?">'
        '<button id="ask-corpus-submit" type="submit">Ask the corpus</button>'
        '<p id="ask-corpus-status" class="ask-corpus-status" role="status" aria-live="polite"></p>'
        '<p id="ask-corpus-error" class="ask-corpus-error" role="alert"></p></form>'
        '<div class="suggested-questions"><span>Try:</span>'
        '<a href="/public/example/knowledge?question=How+do+participants+distinguish+Open+Science+from+Open+Access%3F">Open Science versus Open Access</a>'
        '<a href="/public/example/knowledge?question=How+does+awareness+become+sustained+Open+Science+practice%3F">From awareness to practice</a>'
        '<a href="/public/example/knowledge?question=What+conditions+make+data+sharing+feasible%3F">Conditions for data sharing</a>'
        f'</div>{answer_html}</section>'
    )
    body = f"""{_nav(previous=None)}<h1>Cross-case analysis</h1>{flow}<p>Move from individual interviews to source-auditable comparison and explanation: definitions, trajectories, mechanisms, positions, and tested analytic relationships.</p><nav class="contents" aria-label="Cross-case knowledge contents"><h2>On this page</h2><ol><li><a href="#ask-corpus">Ask the corpus</a></li>{depth_contents}<li><a href="#positions">Positions by code</a> <small>· {knowledge.position_count} positions across {knowledge.case_count} interviews</small></li><li><a href="#audited-relationships">Audited analytic relationships</a> <small>· {len(knowledge.relationships)} proposed links</small></li></ol></nav>{ask_html}{depth_html}<section id="positions"><h2>Which interviewees take which positions on a code?</h2><p>Positions come from the source-bound interviewee profiles and are grouped here without semantic reinterpretation.</p><form method="get" action="/public/example/knowledge" class="code-filter"><label for="code_id">Choose a code</label><select id="code_id" name="code_id">{options}</select><button type="submit">Show positions</button></form><div class="selection-summary"><strong>{escape(selected.code_name)}</strong><span>{len(matching)} positions across {selected.case_count} of {knowledge.case_count} interviews {_tip('position occurrence', 'Counts refer to source-bound position statements in the generated interviewee profiles, not raw code applications or population prevalence.')}</span></div><div class="position-list">{position_rows}</div></section><section id="audited-relationships"><h2>Which cases support or limit proposed relationships?</h2><p>Each relationship was checked against every unique passage assigned to either endpoint code. Direct support must express the link itself; mentioning only one endpoint remains “other reviewed.”</p><p class="audit-model">Relationship audit: <strong>{escape(audit_model)}</strong> · {escape(knowledge.relationship_audit_reasoning_effort)} thinking</p><div class="relationship-list">{relationship_rows}</div></section>{flow}"""
    css = ".ask-corpus-form{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:9px}.ask-corpus-form label{grid-column:1/-1;font-weight:800}.ask-corpus-form input,.ask-corpus-form button{font:inherit;padding:11px 13px;border:1px solid #aab5c5;border-radius:9px}.ask-corpus-form button{background:#4f46e5;color:#fff;border-color:#4f46e5;font-weight:800}.suggested-questions{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px;align-items:center}.suggested-questions a,.answer-basis span{background:#eef2ff;border-radius:999px;padding:4px 9px;font-size:.86rem;text-decoration:none}.corpus-answer{border-top:1px solid #dce2ec;margin-top:20px;padding-top:18px}.corpus-answer>h3{font-size:1.18rem}.corpus-answer-claim{border-left:4px solid #4f46e5;padding:8px 14px;margin:14px 0}.corpus-answer-claim h3{font-size:1.03rem}.answer-basis{display:flex;gap:6px;flex-wrap:wrap}.code-filter{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px;align-items:end;background:#f8fafc;border:1px solid #dce2ec;border-radius:12px;padding:15px;margin:14px 0}.code-filter label{grid-column:1/-1;font-weight:800}.code-filter select,.code-filter button{font:inherit;padding:10px 12px;border:1px solid #aab5c5;border-radius:9px;background:#fff}.code-filter button{background:#4f46e5;color:#fff;border-color:#4f46e5;font-weight:800;cursor:pointer}.selection-summary{display:flex;justify-content:space-between;gap:18px;align-items:baseline;border-left:5px solid #4f46e5;background:#f8faff;padding:14px 16px;margin:18px 0}.selection-summary strong{font-size:1.2rem}.position-list{display:grid;gap:12px}.position-row{border-top:1px solid #dce2ec;padding:16px 0}.position-row:first-child{border-top:0}.position-row h3{font-size:1.08rem;margin:3px 0 9px}.case-name{color:#536078;font-size:.88rem;font-weight:750;margin:0}.position-meta{display:flex;gap:7px;align-items:center;flex-wrap:wrap;margin:8px 0}.position-meta a,.position-meta span{background:#eef2ff;border-radius:999px;padding:4px 9px;font-size:.83rem;text-decoration:none}.position-meta span{background:#f1f5f9;color:#536078}.subdued-link{display:inline-block;margin-top:4px;font-size:.9rem}.knowledge-relationship{border-top:1px solid #dce2ec;padding:18px 0}.knowledge-relationship:first-child{border-top:0}.knowledge-relationship h3{font-size:1.08rem;margin:0 0 8px}.relationship-counts{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}.relationship-counts span{border-radius:999px;padding:4px 9px;background:#f1f5f9;font-size:.86rem}.relationship-counts .support{background:#dcfce7;color:#166534}.relationship-counts .qualify{background:#fef3c7;color:#92400e}.relationship-counts .contradict{background:#fee2e2;color:#991b1b}.audit-model{color:#536078;font-size:.9rem}.depth-card{border-top:1px solid #dce2ec;padding:18px 0;margin:0}.depth-card h3{font-size:1.35rem}.depth-question{color:#4338ca;font-weight:700}.depth-facets{display:grid;grid-template-columns:1fr 1fr;gap:12px}.depth-facet{border:1px solid #dce2ec;border-radius:10px;padding:14px}.depth-facet h4{margin:8px 0}.depth-evidence>summary{cursor:pointer;color:#4338ca;font-weight:750}.trajectory-card>summary,.mechanism-card>summary{display:flex;justify-content:space-between;gap:16px;cursor:pointer;font-weight:800;font-size:1.08rem}.trajectory-card>summary small,.mechanism-card>summary small{color:#536078;font-weight:600}.trajectory-stages{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px}.trajectory-stage{border-top:4px solid #6366f1;background:#f8faff;padding:12px}.mechanism-chain{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px}.mechanism-chain article{background:#f8faff;border:1px solid #dce2ec;border-radius:9px;padding:11px}.mechanism-chain span{display:block;color:#4338ca;font-size:.78rem;font-weight:850;text-transform:uppercase;letter-spacing:.04em}"
    css += ".ask-corpus-form button:disabled{background:#718096;border-color:#718096;cursor:wait}.ask-corpus-status,.ask-corpus-error{grid-column:1/-1;margin:2px 0 0;min-height:1.5em}.ask-corpus-status{color:#4338ca;font-weight:700}.ask-corpus-error{color:#b42318;font-weight:700}"
    script = """<script>
(()=>{
const form=document.querySelector('[data-ask-corpus-form]');
const question=document.getElementById('corpus-question');
const button=document.getElementById('ask-corpus-submit');
const status=document.getElementById('ask-corpus-status');
const error=document.getElementById('ask-corpus-error');
let progressTimer;
let requestTimeout;

function progressMessage(seconds){
  if(seconds<20)return 'Reviewing the accepted analysis and source evidence…';
  if(seconds<60)return `Still reviewing the corpus… ${seconds} seconds elapsed.`;
  return `Building the evidence-linked answer… ${seconds} seconds elapsed. This can take about 90 seconds.`;
}

function setBusy(busy){
  button.disabled=busy;
  question.readOnly=busy;
  button.textContent=busy?'Reviewing corpus…':'Ask the corpus';
  form.setAttribute('aria-busy',String(busy));
}

async function responseError(response){
  const fallback=`The corpus answer could not be generated (${response.status}). Please try again.`;
  try{
    if((response.headers.get('content-type')||'').includes('application/json')){
      const payload=await response.json();
      if(typeof payload.detail==='string')return payload.detail;
    }else{
      const message=(await response.text()).trim();
      if(message&&!message.startsWith('<'))return message;
    }
  }catch(ignored){}
  return fallback;
}

async function askCorpus(url){
  error.textContent='';
  setBusy(true);
  let elapsed=0;
  status.textContent=progressMessage(elapsed);
  progressTimer=window.setInterval(()=>{elapsed+=1;status.textContent=progressMessage(elapsed)},1000);
  const controller=new AbortController();
  requestTimeout=window.setTimeout(()=>controller.abort(),100000);
  try{
    const response=await fetch(url,{headers:{Accept:'text/html'},signal:controller.signal});
    if(!response.ok)throw new Error(await responseError(response));
    const html=await response.text();
    if(!html.includes('data-ask-corpus-form'))throw new Error('The server returned an incomplete corpus answer. Please try again.');
    window.clearInterval(progressTimer);
    window.clearTimeout(requestTimeout);
    status.textContent='Answer ready. Opening the evidence-linked result…';
    window.history.pushState({},'',url);
    document.open();
    document.write(html);
    document.close();
  }catch(problem){
    window.clearInterval(progressTimer);
    window.clearTimeout(requestTimeout);
    status.textContent='';
    error.textContent=problem.name==='AbortError'
      ? 'The answer took longer than 100 seconds. Please try the question again.'
      : (problem.message||'The corpus answer could not be generated. Please try again.');
    setBusy(false);
  }
}

form.addEventListener('submit',event=>{
  if(!form.reportValidity())return;
  event.preventDefault();
  const url=new URL(form.action,window.location.href);
  url.searchParams.set('question',question.value.trim());
  askCorpus(url.href);
});

document.querySelectorAll('.suggested-questions a').forEach(link=>link.addEventListener('click',event=>{
  event.preventDefault();
  const url=new URL(link.href);
  question.value=url.searchParams.get('question')||'';
  askCorpus(url.href);
}));

const existingAnswer=document.querySelector('.corpus-answer');
if(existingAnswer)requestAnimationFrame(()=>existingAnswer.scrollIntoView({block:'start'}));
})();
</script>"""
    return _document(
        f"Cross-case knowledge — {BRAND}", body, extra_css=css, script=script
    )


def _theory_evidence(
    evidence: list[TheoryEvidenceRead],
    label: str,
) -> str:
    if not evidence:
        return ""
    passages = "".join(
        '<article class="theory-passage">'
        f'<p class="source"><a href="/public/example/cases/{quote(item.document_id, safe="")}">'
        f'{escape(item.document_name)}</a> · '
        f'<a href="/public/example/codes/{quote(item.code_id, safe="")}">{escape(item.code_name)}</a>'
        + (f" · {escape(item.speaker)}" if item.speaker else "")
        + f'</p><blockquote>“{escape(item.quote_text)}”</blockquote></article>'
        for item in evidence
    )
    documents = len({item.document_id for item in evidence})
    return (
        f'<details class="theory-evidence"><summary>{escape(label)} · '
        f'{len(evidence)} passages across {documents} interviews</summary>{passages}</details>'
    )


def _theory_audit_evidence(evidence: list[EvidenceCandidate], label: str) -> str:
    if not evidence:
        return ""
    passages = "".join(
        '<article class="theory-passage">'
        f'<p class="source"><a href="/public/example/cases/{quote(item.document_id, safe="")}">'
        f'{escape(item.document_name)}</a> · '
        + " · ".join(
            f'<a href="/public/example/codes/{quote(code_id, safe="")}">{escape(code_id)}</a>'
            for code_id in item.code_ids
        )
        + (f" · {escape(item.speaker)}" if item.speaker else "")
        + f'</p><blockquote>“{escape(item.quote_text)}”</blockquote></article>'
        for item in evidence
    )
    documents = len({item.document_id for item in evidence})
    return (
        f'<details class="theory-evidence"><summary>{escape(label)} · '
        f'{len(evidence)} passages across {documents} interviews</summary>{passages}</details>'
    )


def _gt_source_evidence(
    evidence: list[GroundedTheorySourceUnitRead], label: str
) -> str:
    if not evidence:
        return ""
    documents = len({item.document_id for item in evidence})
    passages = "".join(
        '<article class="theory-passage"><p class="source"><a href="/public/example/cases/'
        + quote(item.document_id, safe="")
        + '"><strong>'
        + escape(item.document_name)
        + "</strong></a>"
        + (f" · {escape(item.speaker)}" if item.speaker else "")
        + f" · characters {item.start_char}–{item.end_char}</p>"
        + f"<blockquote>{escape(item.text)}</blockquote></article>"
        for item in evidence
    )
    return (
        f'<details class="theory-evidence gt-evidence"><summary>{escape(label)} · '
        f'{len(evidence)} source units across {documents} interviews</summary>'
        f"{passages}</details>"
    )


def _render_grounded_theory_appraisal(
    appraisal: GroundedTheoryPropositionAppraisalRead,
) -> str:
    rows = {item.disposition: item for item in appraisal.dispositions}
    supporting_ids = {
        item.source_unit_id for item in rows["supporting"].evidence
    }
    challenging_ids = {
        item.source_unit_id
        for disposition in ("qualifying", "contradictory")
        for item in rows[disposition].evidence
    }
    overlap_count = len(supporting_ids & challenging_ids)
    overlap_note = (
        f'<p class="audit-basis">{overlap_count} source '
        f'{"unit is" if overlap_count == 1 else "units are"} counted in both direct support '
        'and added conditions because the same passage supports the core relationship while '
        'narrowing its scope.</p>'
        if overlap_count
        else ""
    )
    evidence = (
        _gt_source_evidence(rows["supporting"].evidence, "Direct supporting source units")
        + _gt_source_evidence(rows["qualifying"].evidence, "Source units that add a condition")
        + _gt_source_evidence(rows["contradictory"].evidence, "Source units that point against")
    )
    conditions = (
        '<div class="revision-conditions"><strong>Scope conditions added</strong><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in appraisal.added_scope_conditions)
        + "</ul></div>"
        if appraisal.added_scope_conditions
        else ""
    )
    if appraisal.revision_action in {"retain", "needs_more_evidence"}:
        revision = (
            '<div class="gt-appraisal-outcome"><h5>Resulting proposition</h5>'
            f'<p>{escape(appraisal.revised_statements[0])}</p></div>'
        )
    else:
        revised = "".join(
            f"<li>{escape(statement)}</li>" for statement in appraisal.revised_statements
        )
        revision = (
            '<div class="revision-comparison"><section><h5>Original proposition</h5>'
            f'<p>{escape(appraisal.original_statement)}</p></section>'
            '<section class="revision-proposed"><h5>Evidence-based revision</h5>'
            f'<ol>{revised}</ol></section></div>'
        )
    return (
        '<details class="gt-appraisal"'
        + (" open" if appraisal.revision_action != "retain" else "")
        + '><summary><span>Evidence appraisal</span>'
        f'<strong>{escape(_humanize(appraisal.revision_action))}</strong></summary>'
        f'<p class="audit-basis">{appraisal.candidate_source_unit_count} candidate source units '
        f'across {appraisal.candidate_document_count} interviews were reviewed '
        + _tip(
            "candidate pool",
            "Every source unit reached through this proposition's linked grounded-theory categories was reviewed.",
        )
        + '</p><div class="relationship-counts">'
        f'<span class="support">{rows["supporting"].source_unit_count} direct support</span>'
        f'<span class="qualify">{rows["qualifying"].source_unit_count} adds a condition</span>'
        f'<span class="contradict">{rows["contradictory"].source_unit_count} points against</span>'
        f'<span>{rows["unrelated"].source_unit_count} other reviewed</span></div>{overlap_note}'
        f'<p><strong>Fit:</strong> {escape(_humanize(appraisal.fit_status))}. '
        f'{escape(appraisal.fit_rationale)}</p>'
        f'<p><strong>Explanatory form:</strong> {escape(_humanize(appraisal.workability_status))}. '
        f'<span class="theory-grammar">Condition: {escape(appraisal.stated_condition or "not stated")} · '
        f'Process/response: {escape(appraisal.stated_process_or_response or "not stated")} · '
        f'Consequence: {escape(appraisal.stated_consequence or "not stated")}</span></p>'
        f'<p><strong>Variation:</strong> {escape(appraisal.variation_summary)}</p>'
        f'<p><strong>Decision:</strong> {escape(_humanize(appraisal.revision_action))}. '
        f'{escape(appraisal.revision_rationale)}</p>{revision}'
        f'<p><strong>What changed:</strong> {escape(appraisal.change_summary)}</p>'
        f'<p><strong>What remains:</strong> {escape(appraisal.retained_logic)}</p>'
        f'{conditions}{evidence}<p class="revision-run">Appraised by '
        f'{escape(appraisal.run.model_name)} with '
        f'{escape(appraisal.run.reasoning_effort)} thinking.</p></details>'
    )


def _render_grounded_theory_development(
    development: GroundedTheoryDevelopmentRead,
) -> str:
    is_full_corpus = (
        development.method_status == "full_corpus_iterative_gt_development"
    )
    incident_names = {item.incident_id: item.open_code for item in development.incidents}
    category_names = {item.category_id: item.name for item in development.categories}
    document_order = " → ".join(development.document_names_in_order)

    def change_summary(item: GroundedTheoryIterationRead) -> str:
        counts = {
            value: sum(change.change_type == value for change in item.category_changes)
            for value in ("introduced", "refined", "retained", "merged", "split")
        }
        return " · ".join(
            f"{count} {_humanize(value).lower()}"
            for value, count in counts.items()
            if count
        )
    incidents = "".join(
        f'<details class="gt-incident" id="{item.incident_id}"><summary>'
        f'<span>{escape(item.open_code)}</span><small>{len(item.evidence)} source units</small>'
        f'</summary><p>{escape(item.meaning)}</p>'
        f'<p><strong>Action or process:</strong> {escape(item.action_or_process)}</p>'
        '<div class="category-detail"><div><h4>Properties</h4><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in item.properties)
        + '</ul></div><div><h4>Dimensions</h4><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in item.dimensions)
        + "</ul></div></div>"
        + _gt_source_evidence(item.evidence, "Open exact source units")
        + "</details>"
        for item in development.incidents
    )
    comparisons = "".join(
        '<details class="gt-comparison"><summary><span>'
        + escape(_humanize(item.comparison_type))
        + " — "
        + " ↔ ".join(
            f'<a href="#{escape(value)}">{escape(incident_names[value])}</a>'
            for value in item.incident_ids
        )
        + '</span></summary><p class="comparison-lineage">Compared incidents link '
        'back to their exact source units.</p><p><strong>What the comparison showed:</strong> '
        + escape(item.observation)
        + '</p><p><strong>How it changed the analysis:</strong> '
        + escape(item.analytic_consequence)
        + "</p></details>"
        for item in development.comparisons
    )
    categories = "".join(
        f'<details class="gt-category" id="{item.category_id}"><summary><span>'
        f'{escape(item.name)}</span><small>{len(item.incident_ids)} incidents · '
        f'{len(item.evidence)} source units</small></summary>'
        f'<p>{escape(item.definition)}</p><p><strong>Role in the explanation:</strong> '
        f'{escape(item.explanatory_role)}</p>'
        '<div class="category-detail"><div><h4>Properties</h4><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in item.properties)
        + '</ul></div><div><h4>Dimensions</h4><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in item.dimensions)
        + "</ul></div></div>"
        + _gt_source_evidence(item.evidence, "Inspect category source units")
        + "</details>"
        for item in development.categories
    )
    memos = "".join(
        '<details class="gt-memo"><summary><span>'
        + escape(item.title)
        + '</span><small>Decision-bearing memo</small></summary>'
        + f'<p><strong>Observation:</strong> {escape(item.observation)}</p>'
        + f'<p><strong>Analytic decision:</strong> {escape(item.analytic_decision)}</p>'
        + f'<p><strong>Remaining uncertainty:</strong> {escape(item.uncertainty)}</p>'
        + '<p class="linked-categories">Categories: '
        + " · ".join(escape(category_names[value]) for value in item.category_ids)
        + "</p>"
        + _gt_source_evidence(item.evidence, "Evidence considered in this memo")
        + "</details>"
        for item in development.memos
    )
    core = development.core_process
    core_process = (
        '<article class="gt-core-process"><p class="eyebrow">Core process</p>'
        f'<h3>{escape(core.name)}</h3><p>{escape(core.explanation)}</p>'
        '<div class="gt-process-grid"><div><h4>Conditions</h4><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in core.conditions)
        + '</ul></div><div><h4>Actions and responses</h4><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in core.actions_or_responses)
        + '</ul></div><div><h4>Consequences</h4><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in core.consequences)
        + "</ul></div></div>"
        + _gt_source_evidence(core.evidence, "Evidence integrating the core process")
        + "</article>"
    )
    relationships = "".join(
        '<article class="gt-relationship"><div class="relationship-path"><span>'
        + escape(item.source_category)
        + "</span><strong>"
        + escape(_humanize(item.relationship_type))
        + "</strong><span>"
        + escape(item.target_category)
        + f"</span></div><p>{escape(item.explanation)}</p>"
        + _gt_source_evidence(item.evidence, "Inspect relationship source units")
        + "</article>"
        for item in development.relationships
    )
    propositions = "".join(
        f'<article class="gt-proposition" id="{item.proposition_id}"><p class="eyebrow">'
        f'Proposition {index}</p><h4>{escape(item.statement)}</h4><p class="linked-categories">'
        + " · ".join(escape(value) for value in item.category_names)
        + "</p>"
        + _gt_source_evidence(item.supporting_evidence, "Supporting source units")
        + _gt_source_evidence(item.qualifying_evidence, "Qualifying source units")
        + (_render_grounded_theory_appraisal(item.appraisal) if item.appraisal else "")
        + "</article>"
        for index, item in enumerate(development.propositions, start=1)
    )
    iterations = "".join(
        '<details class="gt-iteration"'
        + (" open" if item.iteration_number == len(development.iteration_history) else "")
        + '><summary><span>Iteration '
        + str(item.iteration_number)
        + " · added "
        + ", ".join(escape(value) for value in item.document_names_added)
        + f'</span><small>{item.document_count_after_iteration} interviews analyzed · '
        + escape(change_summary(item))
        + '</small>'
        + '</summary><p><strong>Comparison memo:</strong> '
        + escape(item.comparison_memo)
        + '</p><p><strong>What remained uncertain:</strong> '
        + escape(item.remaining_uncertainty)
        + '</p><div class="gt-change-list">'
        + "".join(
            '<article class="gt-change"><div><strong>'
            + escape(change.category_name)
            + '</strong><span class="status-chip">'
            + escape(_humanize(change.change_type))
            + '</span></div><p>'
            + escape(change.change_summary)
            + '</p><p><strong>Analytic consequence:</strong> '
            + escape(change.analytic_consequence)
            + "</p>"
            + _gt_source_evidence(change.evidence, "Inspect evidence behind this change")
            + "</article>"
            for change in item.category_changes
        )
        + '</div><p class="revision-run">Generated by '
        + escape(item.run.model_name)
        + " with "
        + escape(item.run.reasoning_effort)
        + " thinking.</p></details>"
        for item in development.iteration_history
    )
    adequacy = "".join(
        '<article class="gt-adequacy"><div class="adequacy-heading"><h4>'
        + escape(item.category_name)
        + '</h4><span class="status-chip">'
        + escape(_humanize(item.status))
        + '</span></div><p>'
        + escape(item.assessment)
        + '</p><div class="category-detail"><div><h5>Variation accounted for</h5><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in item.variation_accounted_for)
        + '</ul></div><div><h5>Unresolved gaps</h5>'
        + (
            "<ul>"
            + "".join(f"<li>{escape(value)}</li>" for value in item.unresolved_gaps)
            + "</ul>"
            if item.unresolved_gaps
            else "<p>No material gap identified within the fixed corpus.</p>"
        )
        + "</div></div>"
        + _gt_source_evidence(item.evidence, "Inspect evidence informing this assessment")
        + "</article>"
        for item in development.category_adequacy
    )
    sampling = "".join(
        '<article class="gt-sampling-question"><h4>'
        + escape(item.question)
        + '</h4><p class="linked-categories">'
        + " · ".join(escape(value) for value in item.category_names)
        + '</p><p><strong>Evidence gap:</strong> '
        + escape(item.evidence_gap)
        + '</p><p><strong>Most useful next cases or data:</strong> '
        + escape(item.suggested_next_cases_or_data)
        + "</p></article>"
        for item in development.theoretical_sampling_questions
    )
    full_corpus_opening = (
        '<h3>1. How the theory changed as interviews were added</h3>' + iterations
        if is_full_corpus
        else ""
    )
    adequacy_section = (
        '<h3>8. Fixed-corpus adequacy, category by category</h3>'
        '<section class="gt-fixed-assessment"><h4>What this corpus supports</h4><p>'
        + escape(development.fixed_corpus_assessment or "")
        + '</p><p class="method-note">Adequacy here means the fixed corpus supports a useful '
        'provisional account. It does not mean theoretical saturation: purposively sampled '
        'new cases could still change categories, relationships, or exceptions.</p></section>'
        + adequacy
        + '<h3>9. What to sample next</h3>'
        + sampling
        if is_full_corpus
        else ""
    )
    heading_offset = 1 if is_full_corpus else 0
    return (
        '<section class="gt-development" id="development">'
        '<p class="eyebrow">'
        + (
            "Full-corpus iterative grounded-theory development"
            if is_full_corpus
            else "Five-interview grounded-theory development"
        )
        + "</p>"
        '<h2>How this theory was developed</h2>'
        '<p>This method walkthrough begins with source incidents rather than a '
        'pre-existing codebook or theory. It shows each analytic transformation, '
        + (
            "how categories changed across five ordered comparison rounds, "
            if is_full_corpus
            else ""
        )
        + 'and retains the evidence behind it.</p>'
        '<dl class="definition-list"><dt>Analysis order</dt>'
        + (
            f'<dd>{len(development.document_names_in_order)} interviews across '
            f'{len(development.iteration_history)} iterations</dd>'
            if is_full_corpus
            else f'<dd>{escape(document_order)}</dd>'
        )
        + '<dt>Development record</dt>'
        f'<dd>{len(development.incidents)} incidents · {len(development.comparisons)} '
        f'comparisons · {len(development.categories)} categories · '
        f'{len(development.memos)} memos</dd><dt>Generated by</dt>'
        f'<dd>{escape(development.run.model_name)} · '
        f'{escape(development.run.reasoning_effort)} thinking</dd></dl>'
        + full_corpus_opening
        + core_process
        + f'<h3>{1 + heading_offset}. Open coding: incidents in the data</h3>{incidents}'
        + f'<h3>{2 + heading_offset}. Constant comparison</h3>{comparisons}'
        + f'<h3>{3 + heading_offset}. Categories developed from incidents</h3>{categories}'
        + f'<h3>{4 + heading_offset}. Theoretical memos and decisions</h3>{memos}'
        + f'<h3>{5 + heading_offset}. Category relationships</h3>{relationships}'
        + f'<h3>{6 + heading_offset}. Candidate propositions and evidence appraisal</h3>{propositions}'
        + adequacy_section
        + (
            ""
            if is_full_corpus
            else '<p class="method-note">This is a bounded five-interview prototype. It '
            'demonstrates the development path; it does not claim theoretical saturation '
            'or empirical validation.</p>'
        )
        + "</section>"
    )


def render_public_candidate_grounded_theory(
    theory: CandidateGroundedTheoryRead,
    quality_audit: TheoryQualityAuditRead | None = None,
    development: GroundedTheoryDevelopmentRead | None = None,
) -> str:
    """Render the integrated explanatory model before its source step-down."""
    category_links = {
        item.name: f"#{item.category_id}" for item in theory.categories
    }
    contents = "".join(
        f'<li><a href="#{item.category_id}">{escape(item.name)}</a>'
        f' <small>· {len(item.evidence)} cited passages</small></li>'
        for item in theory.categories
    )
    categories = "".join(
        f'<details class="theory-category" id="{item.category_id}"'
        + (" open" if item.name == theory.core_category else "")
        + f'><summary><span>{escape(item.name)}</span>'
        + ("<strong>Core category</strong>" if item.name == theory.core_category else "")
        + f'<small>{len(item.evidence)} cited passages</small></summary>'
        f'<p class="category-definition">{escape(item.definition)}</p>'
        f'<p><strong>Role in the explanation:</strong> {escape(item.explanatory_role)}</p>'
        '<div class="category-detail"><div><h4>Properties</h4><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in item.properties)
        + '</ul></div><div><h4>Variations and dimensions</h4><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in item.dimensions)
        + "</ul></div></div>"
        + _theory_evidence(item.evidence, "Inspect category evidence")
        + "</details>"
        for item in theory.categories
    )
    relationships = "".join(
        '<article class="theory-relationship" id="'
        + item.relationship_id
        + '"><div class="relationship-path"><a href="'
        + category_links[item.source_category]
        + '">'
        + escape(item.source_category)
        + '</a><strong>'
        + escape(_humanize(item.relation_type))
        + '</strong><a href="'
        + category_links[item.target_category]
        + '">'
        + escape(item.target_category)
        + '</a></div><p>'
        + escape(item.explanation)
        + "</p>"
        + (
            '<p class="scope"><strong>Applies when:</strong> '
            + "; ".join(escape(value) for value in item.scope_conditions)
            + "</p>"
            if item.scope_conditions
            else ""
        )
        + _theory_evidence(item.supporting_evidence, "Supporting evidence")
        + _theory_evidence(item.qualifying_evidence, "Qualifying evidence")
        + _theory_evidence(item.contradictory_evidence, "Contradictory evidence")
        + "</article>"
        for item in theory.relationships
    )
    audit_by_id = (
        {item.proposition_id: item for item in quality_audit.propositions}
        if quality_audit is not None
        else {}
    )
    def audit_html(index: int) -> str:
        audit = audit_by_id.get(f"theory-proposition-{index:02d}")
        if audit is None:
            return ""
        rows = {item.disposition: item for item in audit.dispositions}
        evidence = "".join(
            _theory_audit_evidence(rows[key].passages, label)
            for key, label in (
                ("supporting", "Direct support"),
                ("qualifying", "Adds a condition"),
                ("contradictory", "Points against"),
            )
        )
        revision = audit.proposed_revision
        revision_html = ""
        if revision is not None:
            conditions = (
                '<div class="revision-conditions"><strong>Conditions added</strong><ul>'
                + "".join(
                    f"<li>{escape(value)}</li>" for value in revision.added_scope_conditions
                )
                + "</ul></div>"
                if revision.added_scope_conditions
                else ""
            )
            revision_evidence = (
                _theory_audit_evidence(
                    revision.supporting_evidence, "Evidence preserving the core explanation"
                )
                + _theory_audit_evidence(
                    revision.qualifying_evidence, "Evidence requiring the revision"
                )
                + _theory_audit_evidence(
                    revision.contradictory_evidence, "Evidence pointing against the revision"
                )
            )
            revision_html = (
                '<section class="theory-revision"><div class="revision-heading">'
                '<div><p class="eyebrow">Theory Lab · proposed revision</p>'
                '<h4>How the evidence changes this proposition</h4></div>'
                f'<span>{escape(_humanize(revision.revision_action))}</span></div>'
                '<div class="revision-comparison"><section><h5>Original proposition</h5>'
                f'<p>{escape(revision.original_statement)}</p></section>'
                '<section class="revision-proposed"><h5>Proposed proposition</h5>'
                f'<p>{escape(revision.revised_statement)}</p></section></div>'
                f'<p><strong>What changed:</strong> {escape(revision.change_summary)}</p>'
                f'<p><strong>What the revision preserves:</strong> {escape(revision.retained_logic)}</p>'
                f'{conditions}{revision_evidence}'
                '<p class="revision-run">Proposal only—not yet applied to the theory or paper. '
                f'Generated by {escape(revision.run.model_name)} with '
                f'{escape(revision.run.reasoning_effort)} thinking.</p></section>'
            )
        return (
            '<section class="theory-quality-audit"><h4>Evidence-steppable theory-quality audit</h4>'
            f'<p class="audit-basis">{audit.candidate_passage_count} candidate passages across '
            f'{audit.candidate_document_count} interviews and {audit.candidate_code_count} linked codes '
            + _tip("candidate pool", "Every source passage reached through the proposition's linked theoretical categories was reviewed. Other reviewed is the exact remaining pool after semantic labels.")
            + '</p><div class="relationship-counts">'
            f'<span class="support">{rows["supporting"].passage_count} direct support</span>'
            f'<span class="qualify">{rows["qualifying"].passage_count} adds a condition</span>'
            f'<span class="contradict">{rows["contradictory"].passage_count} points against</span>'
            f'<span>{rows["unrelated"].passage_count} other reviewed</span></div>'
            f'<p><strong>Fit:</strong> {escape(_humanize(audit.fit_status))}. {escape(audit.fit_rationale)}</p>'
            f'<p><strong>Explanatory form:</strong> {escape(_humanize(audit.workability_status))}. '
            f'<span class="theory-grammar">Condition: {escape(audit.stated_condition or "not stated")} · '
            f'Process/response: {escape(audit.stated_process_or_response or "not stated")} · '
            f'Consequence: {escape(audit.stated_consequence or "not stated")}</span></p>'
            f'<p><strong>Variation:</strong> {escape(audit.variation_summary)}</p>'
            f'<p><strong>Revision decision:</strong> {escape(_humanize(audit.revision_action))}. {escape(audit.revision_rationale)}</p>'
            + evidence
            + _theory_audit_evidence(audit.selected_supporting_exemplars, "Selected supporting exemplars")
            + revision_html
            + '</section>'
        )

    propositions = "".join(
        f'<article class="theory-proposition" id="{item.proposition_id}">'
        f'<p class="eyebrow">Proposition {index}</p><h3>{escape(item.statement)}</h3>'
        '<p class="linked-categories">'
        + " · ".join(
            f'<a href="{category_links[name]}">{escape(name)}</a>'
            for name in item.category_names
        )
        + "</p>"
        + _theory_evidence(item.supporting_evidence, "Supporting evidence")
        + _theory_evidence(item.qualifying_evidence, "Qualifying evidence")
        + _theory_evidence(item.contradictory_evidence, "Contradictory evidence")
        + audit_html(index)
        + "</article>"
        for index, item in enumerate(theory.propositions, start=1)
    )
    memos = "".join(
        f'<details class="theory-memo" id="{item.memo_id}"><summary>{escape(item.title)}</summary>'
        f'<p><strong>Comparison:</strong> {escape(item.comparison)}</p>'
        f'<p><strong>Analytic decision:</strong> {escape(item.analytic_decision)}</p>'
        f'<p><strong>Remaining uncertainty:</strong> {escape(item.uncertainty)}</p>'
        + _theory_evidence(item.evidence, "Evidence used in this memo")
        + "</details>"
        for item in theory.analytic_memos
    )
    gaps = "".join(
        '<article class="theory-gap"><h3>'
        + escape(item.unresolved_question)
        + '</h3><p><strong>Why it matters:</strong> '
        + escape(item.why_it_matters)
        + '</p><p><strong>Most useful next case or data:</strong> '
        + escape(item.suggested_next_case_or_data)
        + "</p></article>"
        for item in theory.adequacy_gaps
    )
    has_grounded_theory_report = (
        development is not None
        and development.method_status == "full_corpus_iterative_gt_development"
    )
    flow = _flow(
        ("/public/example/knowledge", "Cross-case analysis"),
        (
            ("/public/example/theory/report", "Grounded-theory report")
            if has_grounded_theory_report
            else ("/public/example/findings", "Sourced findings")
        ),
    )
    generation_basis = (
        f"{theory.run.model_name.rsplit('/', 1)[-1]} · "
        f"{theory.run.reasoning_effort} thinking"
        if theory.run.generation_mode == "model_generated"
        else "Accepted concept, mechanism, contrast, and evidence objects"
    )
    development_html = (
        _render_grounded_theory_development(development)
        if development is not None
        else ""
    )
    development_contents = (
        '<li><a href="#development">How this theory was developed</a></li>'
        if development is not None
        else ""
    )
    is_full_corpus = (
        development is not None
        and development.method_status == "full_corpus_iterative_gt_development"
    )
    primary_title = development.core_process.name if is_full_corpus else theory.title
    primary_explanation = (
        development.core_process.explanation
        if is_full_corpus
        else theory.theory_in_one_sentence
    )
    primary_category_label = (
        f"{len(development.categories)} integrated theoretical categories"
        if is_full_corpus
        else theory.core_category
    )
    primary_generation_basis = (
        f"{development.run.model_name} · {development.run.reasoning_effort} thinking"
        if is_full_corpus
        else generation_basis
    )
    complementary_label = "Complementary earlier code-derived synthesis" if is_full_corpus else ""
    body = (
        f'{_nav(previous=("/public/example/knowledge", "Cross-case analysis"))}'
        '<p class="eyebrow">'
        + ("Full-corpus candidate grounded theory" if is_full_corpus else "Candidate grounded theory from the fixed corpus")
        + '</p>'
        f'<h1>{escape(primary_title)}</h1>{flow}'
        '<section class="theory-answer'
        + (" full-corpus-answer" if is_full_corpus else "")
        + '"><h2>'
        + ("Integrated explanation" if is_full_corpus else "Theory in one sentence")
        + '</h2>'
        f'<p>{escape(primary_explanation)}</p>'
        '<dl class="definition-list">'
        + (
            f'<dt>Corpus</dt><dd>{len(development.document_names_in_order)} interviews across '
            f'{len(development.iteration_history)} comparison iterations</dd>'
            if is_full_corpus
            else f'<dt>Central process</dt><dd>{escape(theory.central_process)}</dd>'
        )
        + f'<dt>{"Integrated categories" if is_full_corpus else "Core category"}</dt><dd>{escape(primary_category_label)}</dd>'
        f'<dt>Built from</dt><dd>{escape(primary_generation_basis)}</dd></dl>'
        '<p class="method-note">This model integrates the completed fixed-corpus analysis. '
        'It proposes what connects the categories and what evidence would develop the theory next; '
        'it does not claim that new theoretical-sampling data were collected or that saturation was reached.</p></section>'
        '<nav class="contents" aria-label="Candidate theory contents"><h2>On this page</h2><ol>'
        f'{development_contents}<li><a href="#categories">'
        + (complementary_label or "Full-corpus theoretical categories")
        + f'</a></li>{contents}'
        '<li><a href="#relationships">'
        + ("Earlier synthesis: process and relationships" if is_full_corpus else "Process and relationships")
        + '</a></li><li><a href="#propositions">'
        + ("Earlier synthesis: testable propositions" if is_full_corpus else "Testable propositions")
        + (' and theory-quality audit' if quality_audit is not None else '')
        + '</a></li>'
        '<li><a href="#memos">Analytic memos</a></li>'
        '<li><a href="#gaps">What evidence would develop the theory</a></li></ol></nav>'
        f'{development_html}<section id="categories"><h2>'
        + (complementary_label or "Full-corpus theoretical categories")
        + '</h2>'
        + (
            f'<article class="theory-answer"><h3>{escape(theory.title)}</h3>'
            f'<p>{escape(theory.theory_in_one_sentence)}</p></article>'
            if is_full_corpus
            else ""
        )
        + f'{categories}</section>'
        f'<section id="relationships"><h2>{"Earlier code-derived process and relationships" if is_full_corpus else "How the process works"}</h2>{relationships}</section>'
        f'<section id="propositions"><h2>{"Earlier code-derived propositions" if is_full_corpus else "Theoretical propositions"}</h2>{propositions}</section>'
        f'<section id="integration"><h2>{"Earlier code-derived integrated explanation" if is_full_corpus else "Integrated explanation"}</h2><p>{escape(theory.integrative_narrative)}</p></section>'
        f'<section id="memos"><h2>Analytic memos</h2>{memos}</section>'
        '<section id="gaps"><h2>What evidence would develop the theory next</h2>'
        '<p>These are targeted theoretical-sampling recommendations, not missing-data boilerplate.</p>'
        f'{gaps}</section>{flow}'
    )
    css = ".theory-answer{border-left:6px solid #4f46e5}.theory-answer>p:first-of-type{font-size:1.35rem;font-weight:780;line-height:1.38}.method-note{color:#536078;border-top:1px solid #dce2ec;padding-top:13px}.theory-category{border-top:1px solid #dce2ec;padding:15px 0}.theory-category>summary{display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:12px;align-items:center;cursor:pointer;font-size:1.15rem;font-weight:800}.theory-category>summary strong{background:#ede9fe;color:#5b21b6;border-radius:999px;padding:3px 8px;font-size:.78rem}.theory-category>summary small{color:#536078;font-size:.82rem}.category-definition{font-size:1.08rem}.category-detail{display:grid;grid-template-columns:1fr 1fr;gap:24px}.theory-relationship,.theory-proposition,.theory-gap{border-top:1px solid #dce2ec;padding:18px 0}.relationship-path{display:grid;grid-template-columns:1fr auto 1fr;gap:12px;align-items:center;text-align:center}.relationship-path a,.relationship-path span{background:#eef2ff;border-radius:10px;padding:12px;text-decoration:none}.relationship-path strong{color:#4338ca;text-transform:uppercase;font-size:.78rem;letter-spacing:.06em}.scope{background:#fffbeb;border-left:4px solid #f59e0b;padding:10px 12px}.theory-evidence{margin:10px 0;border-left:4px solid #6366f1;padding:8px 12px;background:#f8faff}.theory-evidence>summary{cursor:pointer;color:#4338ca;font-weight:780}.theory-passage{border-top:1px solid #dce2ec;padding-top:10px}.theory-passage blockquote{white-space:pre-wrap;margin:8px 0 14px}.linked-categories a{background:#eef2ff;border-radius:999px;padding:4px 9px;text-decoration:none;font-size:.86rem}.theory-memo{border-top:1px solid #dce2ec;padding:13px 0}.theory-memo>summary{cursor:pointer;font-size:1.05rem;font-weight:800}.theory-quality-audit{margin-top:18px;background:#f8fafc;border:1px solid #dce2ec;border-radius:10px;padding:15px}.theory-quality-audit h4{margin:0 0 8px}.audit-basis{color:#536078;font-size:.9rem}.theory-grammar{color:#536078}.theory-revision{margin-top:20px;border:2px solid #6d5ce7;border-radius:14px;background:#fff;padding:18px}.revision-heading{display:flex;align-items:flex-start;justify-content:space-between;gap:18px}.revision-heading h4{font-size:1.25rem}.revision-heading>span{background:#ede9fe;color:#5b21b6;border-radius:999px;padding:5px 10px;font-weight:800}.revision-comparison{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin:14px 0}.revision-comparison section{border:1px solid #dce2ec;border-radius:10px;padding:14px}.revision-comparison h5{margin:0 0 8px;color:#536078;text-transform:uppercase;letter-spacing:.06em}.revision-comparison p{font-size:1.08rem;line-height:1.5}.revision-proposed{background:#f2f0ff;border-color:#8b7cf6!important}.revision-proposed p{font-weight:760;color:#2f2465}.revision-conditions{background:#fffbeb;border-left:4px solid #f59e0b;padding:10px 14px}.revision-run{color:#536078;border-top:1px solid #dce2ec;padding-top:12px;font-size:.88rem}.gt-development{border:2px solid #4f46e5;background:#fbfbff}.gt-core-process{border-left:6px solid #4f46e5;background:#f3f4ff;padding:18px;border-radius:10px}.gt-core-process h3{font-size:1.35rem}.gt-process-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}.gt-incident,.gt-comparison,.gt-category,.gt-memo,.gt-iteration{border-top:1px solid #dce2ec;padding:12px 0}.gt-incident>summary,.gt-category>summary,.gt-memo>summary,.gt-iteration>summary{display:flex;justify-content:space-between;gap:16px;cursor:pointer;font-weight:800}.gt-comparison>summary{cursor:pointer;font-weight:800}.gt-comparison a{color:inherit;text-decoration-thickness:1px;text-underline-offset:2px}.comparison-lineage{color:#536078;font-size:.9rem}.gt-incident small,.gt-category small,.gt-memo small,.gt-iteration small{color:#536078}.gt-relationship,.gt-proposition,.gt-adequacy,.gt-sampling-question{border-top:1px solid #dce2ec;padding:16px 0}.gt-proposition>h4{font-size:1.28rem;line-height:1.4}.gt-appraisal{margin-top:18px;border:1px solid #c7d2fe;border-radius:12px;background:#f8faff;overflow:hidden}.gt-appraisal>summary{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:13px 15px;cursor:pointer;font-weight:820;background:#eef2ff}.gt-appraisal>summary strong{background:#4338ca;color:#fff;border-radius:999px;padding:4px 10px;font-size:.82rem}.gt-appraisal>p,.gt-appraisal>div,.gt-appraisal>details{margin-left:15px;margin-right:15px}.gt-appraisal-outcome{border-left:5px solid #4f46e5;background:#fff;padding:10px 14px}.gt-appraisal-outcome h5{margin:0;color:#536078;text-transform:uppercase;letter-spacing:.06em}.gt-appraisal-outcome p{font-size:1.08rem;font-weight:740}.gt-appraisal .revision-proposed ol{padding-left:22px}.gt-appraisal .revision-proposed li{margin-bottom:8px;font-weight:740}.gt-change-list{display:grid;gap:10px}.gt-change{border:1px solid #dce2ec;border-radius:10px;padding:12px;background:#fff}.gt-change>div,.adequacy-heading{display:flex;justify-content:space-between;align-items:center;gap:12px}.status-chip{background:#e0e7ff;color:#3730a3;border-radius:999px;padding:4px 9px;font-size:.78rem;font-weight:800}.gt-fixed-assessment{border-left:6px solid #0f766e;background:#f0fdfa;padding:16px}.gt-adequacy h4,.gt-sampling-question h4{font-size:1.12rem;margin:0}.gt-sampling-question{background:#f8fafc;padding:16px;margin-top:10px;border-radius:10px}"
    css += ".theory-answer.full-corpus-answer>p:first-of-type{font-size:1.08rem;font-weight:500;line-height:1.58}.gt-appraisal .relationship-counts{display:flex;flex-wrap:wrap;gap:8px}.gt-appraisal .relationship-counts span{background:#fff;border:1px solid #dce2ec;border-radius:999px;padding:5px 9px}"
    return _document(f"{primary_title} — {BRAND}", body, extra_css=css)


def _effective_evidence_group(
    evidence: list[GroundedTheoryEffectiveEvidenceRead], label: str
) -> str:
    if not evidence:
        return ""
    document_count = len({item.evidence.document_id for item in evidence})
    rows = "".join(
        '<article class="theory-passage"><p class="source"><a href="/public/example/cases/'
        + quote(item.evidence.document_id, safe="")
        + '"><strong>'
        + escape(item.evidence.document_name)
        + "</strong></a>"
        + (f" · {escape(item.evidence.speaker)}" if item.evidence.speaker else "")
        + f" · characters {item.evidence.start_char}–{item.evidence.end_char}</p>"
        + f'<p class="evidence-rationale">{escape(item.rationale)}</p>'
        + f"<blockquote>{escape(item.evidence.text)}</blockquote></article>"
        for item in evidence
    )
    return (
        '<details class="theory-evidence effective-evidence"><summary>'
        f"{escape(label)} · {len(evidence)} passages across {document_count} interviews"
        f"</summary>{rows}</details>"
    )


def _render_process_tracing_source_fitness(
    source_fitness: GroundedTheoryProcessTracingSourceFitnessRead,
) -> str:
    cases = source_fitness.candidate_case_narratives
    comparison_headers = "".join(
        '<th scope="col"><a href="#fitness-case-'
        + quote(case.case_id, safe="")
        + '">'
        + escape(case.label)
        + "</a></th>"
        for case in cases
    )

    def text_row(label: str, field: str) -> str:
        cells = "".join(
            f"<td>{escape(getattr(case, field))}</td>" for case in cases
        )
        return f'<tr><th scope="row">{escape(label)}</th>{cells}</tr>'

    role_cells = "".join(
        '<td><span class="comparison-role comparison-role-'
        + escape(case.comparison_role, quote=True)
        + '">'
        + escape(_humanize(case.comparison_role))
        + "</span></td>"
        for case in cases
    )
    missing_cells = "".join(
        "<td><ul>"
        + "".join(f"<li>{escape(item)}</li>" for item in case.missing_for_process_tracing)
        + "</ul></td>"
        for case in cases
    )
    comparison_rows = (
        text_row("Condition or context", "condition_or_context")
        + text_row("Reported process", "reported_process")
        + text_row("Reported outcome", "reported_outcome")
        + f'<tr><th scope="row">Comparative role</th>{role_cells}</tr>'
        + f'<tr><th scope="row">Still needed for Process Tracing</th>{missing_cells}</tr>'
    )
    comparison_matrix = (
        '<div class="fitness-matrix"><h6>Cross-case comparison of the current interviews</h6>'
        '<p>This matrix makes variation visible without treating retrospective interview '
        'accounts as completed process tracing.</p><div class="fitness-matrix-scroll">'
        '<table><thead><tr><th scope="col">Comparison dimension</th>'
        f'{comparison_headers}</tr></thead>'
        f'<tbody>{comparison_rows}</tbody></table></div></div>'
    )
    case_cards: list[str] = []
    for case in source_fitness.candidate_case_narratives:
        sequence = "".join(f"<li>{escape(item)}</li>" for item in case.observed_sequence)
        missing = "".join(
            f"<li>{escape(item)}</li>" for item in case.missing_for_process_tracing
        )
        evidence = "".join(
            '<article class="fitness-passage"><p class="source"><a href="/public/example/cases/'
            + quote(item.document_id, safe="")
            + '"><strong>'
            + escape(item.document_name)
            + "</strong></a>"
            + (f" · {escape(item.speaker)}" if item.speaker else "")
            + f" · <code>{escape(item.source_unit_id)}</code></p>"
            + f"<blockquote>{escape(item.text)}</blockquote></article>"
            for item in case.evidence
        )
        case_cards.append(
            f'<article class="fitness-case" id="fitness-case-{escape(case.case_id, quote=True)}">'
            '<div class="testing-method-heading">'
            f'<h6>{escape(case.label)}</h6><span>{escape(case.role.replace("_", " "))}</span></div>'
            f'<p>{escape(case.permitted_use)}</p><ol>{sequence}</ol>'
            f'<details><summary>Exact interview evidence</summary>{evidence}</details>'
            f'<details><summary>Still missing for Process Tracing</summary><ul>{missing}</ul></details>'
            "</article>"
        )
    agenda = "".join(
        f"<li>{escape(item)}</li>" for item in source_fitness.evidence_acquisition_agenda
    )
    return (
        '<section class="source-fitness"><div class="testing-heading"><div>'
        '<p class="eyebrow">What the current interviews can support</p>'
        '<h5>Exploratory appraisal supported; independent test not supported</h5>'
        '</div><span>source-fitness decision</span></div>'
        f'<p>{escape(source_fitness.rationale)}</p>'
        '<p class="fitness-permitted"><strong>Permitted now:</strong> '
        f'{escape(source_fitness.permitted_output)}</p>'
        f'{comparison_matrix}<div class="fitness-cases">{"".join(case_cards)}</div>'
        '<div class="fitness-agenda"><h6>Evidence needed for an authentic test</h6>'
        f'<ul>{agenda}</ul></div><p class="fitness-prohibited"><strong>Do not claim:</strong> '
        f'{escape(source_fitness.prohibited_claim)}</p></section>'
    )


def _render_theory_testing_comparison(
    comparison: GroundedTheoryTestingComparisonRead,
) -> str:
    method_cards = []
    for method in comparison.method_designs:
        method_cards.append(
            '<article class="testing-method"><div class="testing-method-heading">'
            f'<h5>{escape(method.label)}</h5><span>{escape(method.status.replace("_", " "))}</span>'
            f'</div><p class="testing-fit">{escape(method.method_fit)}</p>'
            f'<p><strong>Observation unit:</strong> {escape(method.observation_unit)}</p>'
            f'<p><strong>What it tests:</strong> {escape(method.test_target)}</p>'
            f'<p><strong>Design:</strong> {escape(method.design)}</p>'
            '<details><summary>Required new data</summary><ul>'
            + "".join(f"<li>{escape(value)}</li>" for value in method.required_new_data)
            + '</ul></details><details><summary>Observable implications</summary><ul>'
            + "".join(f"<li>{escape(value)}</li>" for value in method.observable_implications)
            + '</ul></details><details><summary>Rival explanations</summary><ul>'
            + "".join(f"<li>{escape(value)}</li>" for value in method.rival_explanations)
            + '</ul></details><details><summary>Assumptions</summary><ul>'
            + "".join(f"<li>{escape(value)}</li>" for value in method.assumptions)
            + '</ul></details><p class="qualitative-role"><strong>Role of the current '
            f'interviews:</strong> {escape(method.current_qualitative_evidence_role)}</p></article>'
        )
    source_fitness = _render_process_tracing_source_fitness(
        comparison.process_tracing_source_fitness
    )
    return (
        f'<section class="theory-testing-comparison" id="theory-testing-{escape(comparison.proposition_id)}">'
        '<div class="testing-heading"><div><p class="eyebrow">From theory to testing</p>'
        f'<h4>{escape(comparison.question)}</h4></div><span>Two candidate designs</span></div>'
        f'<p>{escape(comparison.why_this_proposition)}</p>'
        f'<div class="testing-methods">{"".join(method_cards)}</div>'
        '<div class="testing-recommendation"><h5>Recommended first test</h5>'
        f'<p><strong>Within-case process tracing.</strong> {escape(comparison.recommendation_rationale)}</p>'
        f'<p><strong>What this does not establish:</strong> {escape(comparison.shared_non_claim)}</p>'
        f'</div>{source_fitness}<p class="machine-readable">This comparison is part of the typed theory model at '
        '<a href="/public/example/data/theory-model">/public/example/data/theory-model</a>.</p></section>'
    )


def _render_p5_semantic_thread(
    theory_model: GroundedTheoryTheoryModelRead,
    *,
    theory_test_return: ProcessTracingTheoryTestReturnRead | None = None,
) -> str:
    comparison = theory_model.theory_testing_comparison
    proposition = next(
        (
            item
            for item in theory_model.propositions
            if item.effective_id == comparison.proposition_id
        ),
        None,
    )
    if proposition is None:
        raise ValueError("The P5 cross-view thread requires its authoritative proposition")
    identity = f"{comparison.proposition_id} · {comparison.proposition_version_id}"
    has_new_case_result = theory_test_return is not None
    result_summary = (
        '<aside class="semantic-thread-result"><p class="eyebrow">New case result</p>'
        f'<h3>The new case did not confirm or reject {P5_PUBLIC_NAME}.</h3>'
        '<p>It documented relevant burdens, available responses, and the final access '
        'decision. It did not preserve the contemporaneous decision record needed to tell '
        'whether those burdens shaped the choice rather than merely fitting an established '
        f'routine.</p><p><strong>Decision:</strong> keep {P5_PUBLIC_NAME} as an unconfirmed candidate and '
        'seek the dated decision, ethics or consent, and policy-change records.</p>'
        '<a class="primary" href="#p5-new-case-result">Read the case result and evidence</a>'
        '</aside>'
        if has_new_case_result
        else ""
    )
    return (
        '<section class="semantic-thread" id="p5-semantic-thread">'
        '<div class="semantic-thread-heading"><div><p class="eyebrow">One analytic thread</p>'
        '<h2>Follow one explanation from interviews to '
        + ("a real case result" if has_new_case_result else "research design")
        + '</h2></div>'
        '<details class="semantic-thread-id"><summary>Internal reference</summary>'
        f'<code>{escape(identity)}</code></details></div>'
        '<p class="semantic-thread-statement">'
        f'{escape(proposition.authoritative_statement)}</p>'
        '<p>The wording and identity stay fixed while each view answers a different question. '
        'These are projections of one proposition—not separate claims.</p>'
        + result_summary
        +
        '<nav class="semantic-thread-steps'
        + (" has-new-case" if has_new_case_result else "")
        + '" aria-label="Views of the disclosure-burden explanation">'
        '<a href="#effective-P5"><strong>1 · Proposition</strong>'
        '<span>Read the authoritative wording and semantic structure.</span></a>'
        '<a href="#theory-map" data-focus-proposition="P5"><strong>2 · Graph</strong>'
        '<span>Locate the same proposition in the integrated theory.</span></a>'
        '<a href="#evidence-P5"><strong>3 · Evidence</strong>'
        '<span>Inspect its supporting, qualifying, and challenging passages.</span></a>'
        '<a href="#theory-testing-P5"><strong>4 · Research design</strong>'
        '<span>Compare methods and inspect source fitness.</span></a>'
        + (
            '<a href="#p5-new-case-result"><strong>5 · New case result</strong>'
            '<span>See what an independent case added—and what remains unresolved.</span>'
            '<code>retain unconfirmed</code></a>'
            if has_new_case_result
            else ""
        )
        + '</nav></section>'
    )


def _render_process_tracing_theory_test_return(
    theory_return: ProcessTracingTheoryTestReturnRead,
) -> str:
    """Render one method-owned case appraisal without inventing a shared score."""
    selected_evidence = {
        item.evidence_id: item for item in theory_return.evidence_packet.selected_evidence
    }
    findings = []
    for finding in theory_return.theory_update.findings:
        passages = []
        for evidence_id in finding.evidence_ids:
            evidence = selected_evidence[evidence_id]
            quote_text = (
                f'<blockquote>“{escape(evidence.source_quote)}”</blockquote>'
                if evidence.source_quote
                else '<p class="muted">An exact excerpt is not included in this public return.</p>'
            )
            passages.append(
                '<article class="new-case-evidence">'
                f'<p><strong>{escape(evidence.source_title)}</strong></p>{quote_text}'
                f'<p>{escape(evidence.description)}</p></article>'
            )
        findings.append(
            '<article class="new-case-finding"><h3>'
            + escape(finding.wording)
            + '</h3><details><summary>Inspect selected source evidence</summary>'
            + "".join(passages)
            + '</details></article>'
        )

    unresolved = "".join(
        f'<li>{escape(_p5_public_text(item.wording))}</li>'
        for item in theory_return.theory_update.unresolved
    )
    failed_claims = "".join(
        '<article class="publication-failure"><p><strong>Unsupported statement:</strong> “'
        + escape(item.claim_text)
        + '”</p><p>'
        + escape(item.reasoning)
        + '</p></article>'
        for item in theory_return.method_appraisal.publication_gate.failed_claims
    )
    source_rows = "".join(
        '<li><strong>'
        + escape(item.title)
        + '</strong> · '
        + escape(item.source_kind.replace("_", " "))
        + f' · {item.evidence_count} evidence items</li>'
        for item in theory_return.evidence_packet.sources
    )
    limits = "".join(
        f'<li>{escape(item)}</li>' for item in theory_return.case_scope.selection_and_scope_limits
    )
    excluded = "".join(
        f'<li>{escape(item)}</li>' for item in theory_return.theory_update.excluded_inferences
    )
    gaps = "".join(
        f'<li>{escape(item)}</li>' for item in theory_return.evidence_packet.high_priority_gaps
    )
    return (
        '<section id="p5-new-case-result" class="new-case-result">'
        '<p class="eyebrow">A real case tested the explanation</p>'
        f'<h2>What did a new case add to {P5_PUBLIC_NAME}?</h2>'
        f'<p class="new-case-verdict"><strong>Result: not enough to confirm or reject {P5_PUBLIC_NAME}.</strong> '
        + _tip(
            "why inconclusive",
            "The sources show relevant burdens, response options, and the final access policy, but not the contemporaneous decision record needed to tell whether those burdens caused the choice rather than merely justifying an established routine.",
        )
        + '</p><p class="theory-summary">'
        + escape(_p5_public_text(theory_return.theory_update.summary))
        + '</p><div class="new-case-flow">'
        '<article><span>1</span><h3>What the sources show</h3><p>'
        f'{theory_return.evidence_packet.evidence_count} evidence items from '
        f'{theory_return.evidence_packet.source_count} sources document relevant burdens, '
        'possible responses, and the controlled-access outcome.</p></article>'
        '<article><span>2</span><h3>What the method found</h3><p>The direct-rule-only account '
        f'was weakened, but {P5_PUBLIC_NAME} could not be distinguished from an established preference or '
        'routine.</p></article>'
        f'<article><span>3</span><h3>What happens to the theory</h3><p><strong>Keep {P5_PUBLIC_NAME} as an '
        'unconfirmed candidate.</strong> The case justifies targeted evidence collection, not '
        'a confidence score or a theory revision.</p></article></div>'
        '<h3>Findings supported by the new sources</h3><div class="new-case-findings">'
        + "".join(findings)
        + '</div><div class="new-case-open"><div><h3>What remains unanswered</h3><ul>'
        + unresolved
        + '</ul><h4>Evidence that would resolve it</h4><ul>'
        + gaps
        + '</ul></div><aside><h3>Why the Process Tracing conclusion is withheld '
        + _tip(
            "publication gate",
            "Process Tracing checks every public causal statement against its cited evidence. One unsupported chronology statement blocks publication until repaired; it does not turn an inconclusive case into confirmation or rejection.",
        )
        + '</h3>'
        + failed_claims
        + '</aside></div><details class="new-case-provenance"><summary>Sources, scope, and '
        'method custody</summary><p><strong>Case:</strong> '
        + escape(theory_return.case_scope.case_name)
        + '</p><p><strong>Question:</strong> '
        + escape(theory_return.case_scope.research_question)
        + '</p><p><strong>Window:</strong> '
        + escape(theory_return.case_scope.focal_window)
        + '</p><h4>Sources</h4><ul>'
        + source_rows
        + '</ul><h4>Limits</h4><ul>'
        + limits
        + '</ul><h4>Do not infer</h4><ul>'
        + excluded
        + '</ul><p class="machine-readable">Process Tracing owns this case appraisal; '
        'Qualitative Coding owns the explanation and its revision status. Read the exact '
        'internal reference and returned object at '
        '<a href="/public/example/data/p5-theory-test-return">'
        '/public/example/data/p5-theory-test-return</a>.</p><p class="muted">'
        f'Process Tracing revision {escape(theory_return.analysis_repository_revision[:12])} · '
        f'QC theory revision {escape(theory_return.target.revision[:12])}</p></details></section>'
    )


def _render_effective_proposition(
    proposition: GroundedTheoryEffectivePropositionRead,
    development: GroundedTheoryDevelopmentRead,
    theory_proposition: GroundedTheoryTheoryModelPropositionRead,
    predicate_signature: GroundedTheoryPredicateSignatureRead,
    testing_comparison: GroundedTheoryTestingComparisonRead | None = None,
) -> str:
    supporting = [
        item for item in proposition.evidence_assessments if "supporting" in item.stances
    ]
    qualifying = [
        item for item in proposition.evidence_assessments if "qualifying" in item.stances
    ]
    contradictory = [
        item for item in proposition.evidence_assessments if "contradictory" in item.stances
    ]
    other = [
        item
        for item in proposition.evidence_assessments
        if item.addressing_status == "non_addressing"
    ]
    uncertain = [
        item
        for item in proposition.evidence_assessments
        if item.addressing_status == "uncertain"
    ]
    category_ids = {item.name: item.category_id for item in development.categories}
    categories = " · ".join(
        f'<a href="/public/example/theory#{escape(category_ids[name])}">{escape(name)}</a>'
        for name in proposition.category_names
    )
    relationships_by_id = {
        item.relationship_id: item for item in development.relationships
    }
    related_relationships = "".join(
        f'<li><a href="#map-{escape(relationship_id)}">'
        f'{escape(relationships_by_id[relationship_id].source_category)} '
        f'{escape(_humanize(relationships_by_id[relationship_id].relationship_type).lower())} '
        f'{escape(relationships_by_id[relationship_id].target_category)}</a></li>'
        for relationship_id in proposition.relationship_ids
    )
    boundaries = (
        '<div class="effective-boundaries"><h4>Where this explanation changes</h4><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in proposition.boundary_conditions)
        + "</ul></div>"
        if proposition.boundary_conditions
        else ""
    )
    split_note = (
        '<p class="revision-note"><strong>Split from source Proposition 4.</strong> '
        "This statement has its own passage-by-passage evidence assessment.</p>"
        if proposition.effective_id in {"P4a", "P4b"}
        else ""
    )
    overlap_count = len(
        {
            item.evidence.source_unit_id
            for item in supporting
        }
        & {item.evidence.source_unit_id for item in qualifying}
    )
    overlap = (
        f'<p class="audit-basis">{overlap_count} passage'
        f'{" is" if overlap_count == 1 else "s are"} both supporting and qualifying; '
        "the labels are intentionally multi-valued.</p>"
        if overlap_count
        else ""
    )
    coverage = (
        f"{proposition.candidate_source_unit_count} linked-category passages across "
        f"{proposition.candidate_document_count} interviews were classified against this "
        "exact statement."
    )
    if proposition.challenge_search_source_unit_count:
        coverage += (
            f" The accepted challenge search also scanned all "
            f"{proposition.challenge_search_source_unit_count} participant passages across "
            f"{proposition.challenge_search_document_count} interviews."
        )
    component_rows = []
    for component in theory_proposition.components:
        if isinstance(component, GroundedTheoryRelationComponentRead):
            scope_values = [
                f"{key.replace('_', ' ')}: {str(value).replace('_', ' ')}"
                for key, value in component.scope.model_dump(exclude_none=True).items()
            ]
            description = (
                f"{component.predicate.replace('_', ' ')} · {component.relation_type} · "
                f"{component.temporal_form} · {component.configurational_form} · "
                f"{component.polarity} · {component.modality}"
                + (f" · {'; '.join(scope_values)}" if scope_values else "")
            )
        elif isinstance(component, GroundedTheoryReferenceComponentRead):
            description = (
                f"{component.role_in_parent or 'reference'} · {component.label} · "
                f"referent {component.referent_ref}"
            )
        elif isinstance(component, GroundedTheoryGroupComponentRead):
            description = (
                f"{component.role_in_parent or 'group'} · {component.operator.replace('_', ' ')} · "
                f"{component.group_force.replace('_', ' ')} · "
                + (
                    f"minimum {component.minimum_satisfied} · "
                    if component.minimum_satisfied is not None
                    else "no truth-cardinality claim · "
                )
                + f"{'ordered' if component.ordered else 'unordered'} · "
                + component.inference_policy.replace("_", " ")
            )
        elif isinstance(component, GroundedTheoryQualifierComponentRead):
            description = f"{component.qualifier_kind} · {component.label}"
        else:  # pragma: no cover - discriminated union makes this unreachable
            raise ValueError("Unknown proposition component type")
        component_rows.append(
            f'<li><code>{escape(component.component_id)}</code> — {escape(description)} '
            f'<span class="evidence-target-status">{escape(component.evidence_status.replace("_", " "))}</span></li>'
        )
    meaning_rows = "".join(
        '<li><blockquote>'
        + escape(unit.wording_span)
        + '</blockquote><p><strong>'
        + escape(unit.disposition.replace("_", " "))
        + "</strong> → "
        + escape(", ".join(unit.component_refs) if unit.component_refs else "no component")
        + f". {escape(unit.rationale)}</p></li>"
        for unit in theory_proposition.meaning_units
    )
    component_status_counts = {
        status: sum(item.evidence_status == status for item in theory_proposition.components)
        for status in (
            "component_adjudicated",
            "proposition_level_inherited",
            "structural_only",
        )
    }
    predicate_roles = ", ".join(
        f"{item.role} ({'/'.join(item.allowed_component_types)})"
        for item in predicate_signature.roles
    )
    binding_rows = "".join(
        '<li><strong>'
        + escape(
            f"{item.binding_coverage} · {item.binding_type.replace('_', ' ')} · {item.role}"
        )
        + f":</strong> {escape(item.category_name)}. "
        + (
            f"Feature: {escape(item.concept_feature_ref.label)}. "
            if item.concept_feature_ref is not None
            else ""
        )
        + f"{escape(item.rationale)}</li>"
        for item in theory_proposition.category_bindings
    )
    projection = theory_proposition.projection
    semantic_contract = (
        '<details class="semantic-contract"><summary>Inspect semantic structure and '
        'quantitative translation</summary><div class="semantic-contract-grid"><div>'
        '<h4>Structured meaning</h4><dl>'
        f'<dt>Relation type</dt><dd>{escape(theory_proposition.relation_type)}</dd>'
        f'<dt>Temporal form</dt><dd>{escape(theory_proposition.temporal_form.replace("_", " "))}</dd>'
        f'<dt>Configuration</dt><dd>{escape(theory_proposition.configurational_form)}</dd>'
        f'<dt>Semantic family</dt><dd>{escape(theory_proposition.semantic_family)}</dd>'
        f'<dt>Modality</dt><dd>{escape(theory_proposition.modality.replace("_", " "))}</dd>'
        f'<dt>Epistemic status</dt><dd>{escape(theory_proposition.epistemic_status.replace("_", " "))}</dd>'
        '</dl>'
        + '<h4>Authoritative wording coverage</h4><p class="semantic-coverage-summary">'
        + f'{len(theory_proposition.meaning_units)} meaning units cover all '
        + f'{len(theory_proposition.authoritative_statement)} characters. '
        + f'{component_status_counts["component_adjudicated"]} components have direct '
        + 'component-level adjudication; '
        + f'{component_status_counts["proposition_level_inherited"]} inherit proposition-level '
        + f'evidence; {component_status_counts["structural_only"]} are structural only.</p>'
        + f'<ol class="meaning-unit-ledger">{meaning_rows}</ol>'
        + '<h4>Predicate contract</h4>'
        + f'<p><strong>{escape(predicate_signature.predicate.replace("_", " "))}:</strong> '
        + f'{escape(predicate_signature.semantic_boundary)}</p>'
        + f'<p><strong>Required roles:</strong> {escape(predicate_roles)}. '
        + '<strong>Member-level inference:</strong> '
        + f'{escape(predicate_signature.distributive_inference.replace("_", " "))}.</p>'
        + f'<h4>Versioned proposition components</h4><ul>{"".join(component_rows)}</ul>'
        + f'<h4>Category bindings</h4><ul>{binding_rows}</ul>'
        + '</div><div><h4>Quantitative translation</h4>'
        f'<p><strong>Verdict:</strong> {escape(projection.verdict)}</p>'
        f'<p><strong>Preserve:</strong> {escape(projection.preserve)}</p>'
        f'<p><strong>Possible transformation:</strong> {escape(projection.transform)}</p>'
        f'<p><strong>Meaning at risk:</strong> {escape(projection.meaning_at_risk)}</p>'
        f'<p><strong>Aggregation loss:</strong> {escape(projection.aggregation_loss)}</p>'
        f'<p><strong>Configurational loss:</strong> {escape(projection.configurational_loss)}</p>'
        f'<p><strong>Prefer a non-SEM projection:</strong> {"Yes" if projection.non_sem_projection_preferred else "Not necessarily"}</p>'
        '</div></div></details>'
    )
    testing = (
        _render_theory_testing_comparison(testing_comparison)
        if testing_comparison is not None
        else ""
    )
    proposition_label = (
        "Tested explanation"
        if proposition.effective_id == "P5"
        else f"Effective proposition {proposition.effective_id}"
    )
    return (
        f'<article class="effective-proposition" id="effective-{escape(proposition.effective_id)}">'
        f'<header class="effective-heading"><div><p class="eyebrow">{escape(proposition_label)}</p>'
        f'<h3>{escape(proposition.authoritative_statement)}</h3>'
        f'</div><span class="intent intent-{escape(proposition.inferential_intent)}">'
        f'{escape(theory_inferential_label(proposition.inferential_intent))}</span></header>'
        f'{split_note}<p class="proposition-assessment">'
        f"{escape(proposition.assessment_summary)}</p>"
        '<div class="proposition-grammar"><div><h4>Condition</h4><p>'
        + escape(proposition.stated_condition)
        + '</p></div><div><h4>Process or response</h4><p>'
        + escape(proposition.stated_process_or_response)
        + '</p></div><div><h4>Consequence</h4><p>'
        + escape(proposition.stated_consequence)
        + f"</p></div></div>{boundaries}{semantic_contract}{testing}"
        f'<p class="linked-categories"><strong>Source categories:</strong> {categories}</p>'
        f'<details class="related-map-links"><summary>{len(proposition.relationship_ids)} '
        f'related links in the explanatory map</summary><ul>{related_relationships}</ul></details>'
        f'<h4 class="proposition-evidence-heading" id="evidence-{escape(proposition.effective_id)}">'
        f'Evidence appraisal · {escape(proposition.effective_id)}</h4>'
        f'<p class="audit-basis">{escape(coverage)} '
        + _tip(
            "evidence basis",
            "The linked-category pool is fully classified for this exact statement. The separate corpus-wide challenge search looked outside that pool for the strongest evidence pointing against it.",
        )
        + '</p><div class="effective-counts">'
        f'<span class="support">{len(supporting)} direct support</span>'
        f'<span class="qualify">{len(qualifying)} adds a condition</span>'
        f'<span class="contradict">{len(contradictory)} points against</span>'
        f'<span>{len(other)} other reviewed '
        + _tip(
            "other reviewed",
            "These passages were in the linked-category candidate pool but did not address this exact proposition. They are counted for coverage, not presented as evidence for or against the claim.",
        )
        + "</span>"
        + (f"<span>{len(uncertain)} uncertain</span>" if uncertain else "")
        + f"</div>{overlap}"
        + _effective_evidence_group(supporting, "Direct supporting passages")
        + _effective_evidence_group(qualifying, "Passages that add a condition")
        + _effective_evidence_group(contradictory, "Passages that point against")
        + _effective_evidence_group(uncertain, "Uncertain assessments")
        + "</article>"
    )


def _render_p5_second_model_review(review: P5SecondModelReview) -> str:
    """Show what a separate model found in the supplied case packet."""
    assessment = review.review
    if assessment.verdict != "retain_unconfirmed":
        raise ValueError("The second-model review does not support this case summary")
    observations = "".join(
        f"<li>{escape(item)}</li>" for item in assessment.supported_observations
    )
    unsupported = "".join(
        f"<li>{escape(item)}</li>" for item in assessment.unsupported_inferences
    )
    next_evidence = "".join(
        f"<li>{escape(item)}</li>" for item in assessment.next_evidence
    )
    return (
        '<section id="p5-second-model-review" class="new-case-result">'
        '<p class="eyebrow">Independent model check</p>'
        '<h2>Did a second model agree with the case result?</h2>'
        '<p class="new-case-verdict"><strong>Yes, with the same limit: the explanation remains unconfirmed.</strong></p>'
        '<p>The documents describe reasons to limit access to sensitive interviews and show '
        'the final access policy. They do not show the dated decisions that would tell us '
        'which reason actually drove that policy.</p>'
        '<div class="new-case-finding"><h3>What would help settle it?</h3><ul>'
        '<li>Notes or emails from when the team chose the access rules.</li>'
        '<li>A dated record of how those rules changed.</li></ul></div>'
        '<details><summary>Read the model’s exact review and evidence IDs</summary>'
        f'<p>{escape(assessment.reason)}</p>'
        '<h3>Supported observations</h3><ul>'
        f'{observations}</ul><h3>Unsupported inferences</h3><ul>'
        f'{unsupported}</ul><h3>Model-requested evidence</h3><ul>'
        f'{next_evidence}</ul></details>'
        '<p class="scope">This check used a different model to review the frozen case packet. '
        'It did not independently retrieve the original sources, and agreement between '
        'models does not confirm the explanation. Reviewer: '
        f'{escape(review.model)}. '
        '<a href="/public/example/data/p5-second-model-review">Read the review data</a>.</p>'
        '</section>'
    )


def render_public_grounded_theory_report(
    development: GroundedTheoryDevelopmentRead,
    theory_view: GroundedTheoryTheoryViewRead,
    theory_model: GroundedTheoryTheoryModelRead,
    theory_test_return: ProcessTracingTheoryTestReturnRead | None = None,
    second_review: P5SecondModelReview | None = None,
) -> str:
    """Render the accepted full-corpus theory as one readable evidence-linked report."""
    if development.method_status != "full_corpus_iterative_gt_development":
        raise ValueError("The grounded-theory report requires the full-corpus artifact")
    if development.narrative_report is None:
        raise ValueError("The grounded-theory report requires a narrative synthesis")
    if theory_model.source_grounded_theory_sha256 != theory_view.source_grounded_theory_sha256:
        raise ValueError("The theory model and researcher view have different source lineage")
    if [item.effective_id for item in theory_model.propositions] != [
        item.effective_id for item in theory_view.effective_propositions
    ]:
        raise ValueError("The theory model and researcher view have different propositions")
    if theory_test_return is not None:
        target = theory_test_return.target
        p5 = next(
            item for item in theory_model.propositions if item.effective_id == "P5"
        )
        if (
            target.proposition_id != p5.effective_id
            or target.theory_version != p5.proposition_version_id
            or target.authoritative_wording != p5.authoritative_statement
        ):
            raise ValueError("The Process Tracing return does not target this P5 version")
    if second_review is not None and theory_test_return is None:
        raise ValueError("The second-model review requires its case return")

    adequacy_by_name = {
        item.category_name: item for item in development.category_adequacy
    }
    contents = (
        '<nav class="gt-report-contents" aria-label="Grounded-theory report contents">'
        '<h2>In this report</h2><ol>'
        '<li><a href="#theory-in-one-view">The theory in one view</a></li>'
        '<li><a href="#theory-map">Interactive theory graph</a></li>'
        '<li><a href="#effective-propositions">Seven effective propositions</a></li>'
        '<li><a href="#theory-testing-P5">How the explanation could be tested</a></li>'
        + (
            f'<li><a href="#p5-new-case-result">What a new case added to {P5_PUBLIC_NAME}</a></li>'
            if theory_test_return is not None
            else ""
        )
        + (
            '<li><a href="#p5-second-model-review">What a second model checked</a></li>'
            if second_review is not None
            else ""
        )
        + '<li><a href="#quantitative-follow-up">Qualitative-to-quantitative translation</a></li>'
        '<li><a href="#narrative">Analysis in brief</a></li>'
        '<li><a href="#analytic-audit">Complete analytic audit</a></li>'
        '</ol></nav>'
    )
    relationship_labels = {
        "condition": "SHAPES",
        "enables": "ENABLES",
        "constrains": "CONSTRAINS",
        "response": "RESPONDS THROUGH",
        "consequence": "CONTRIBUTES TO",
        "variation": "VARIES WITH",
    }
    map_relationships = "".join(
        f'<article class="theory-map-edge" id="map-{escape(item.relationship_id)}">'
        f'<span>{escape(item.source_category)}</span><strong>'
        f'{escape(relationship_labels.get(item.relationship_type, _humanize(item.relationship_type)))}</strong>'
        f'<span>{escape(item.target_category)}</span><p>{escape(item.explanation)}</p></article>'
        for item in development.relationships
    )
    theory_overview = (
        '<section id="theory-in-one-view" class="gt-theory-overview">'
        '<p class="eyebrow">The candidate theory</p>'
        f'<h2>{escape(theory_view.theory_name)}</h2>'
        f'<p class="theory-summary">{escape(theory_view.theory_summary)}</p>'
        '<p class="audit-basis">The proposition wording below is authoritative. The summary '
        'and map are derived views bound to the accepted artifact.</p></section>'
    )
    p5_semantic_thread = _render_p5_semantic_thread(
        theory_model,
        theory_test_return=theory_test_return,
    )
    theory_map = (
        '<section id="theory-map" class="gt-theory-map"><h2>Interactive theory graph</h2>'
        '<p><strong>Integrated theory</strong> distinguishes administrative theory membership '
        'from substantive, role-labeled category bindings. Use <strong>Proposition '
        'structure</strong> for the versioned relation, grouping, qualifier, and reference components, or '
        '<strong>Category relationships</strong> for accepted links between categories. A category '
        'that contributes only to a proposition is intentionally omitted from that relationship-only view.</p>'
        '<p id="theory-integration-summary" class="theory-integration-summary">Checking how '
        'each category participates in the accepted theory…</p>'
        '<div class="theory-graph-tabs" role="tablist" aria-label="Theory graph views">'
        '<button class="active" type="button" data-theory-view="integrated" role="tab" '
        'aria-selected="true">Integrated theory</button>'
        '<button type="button" data-theory-view="propositions" role="tab" '
        'aria-selected="false">Proposition structure</button>'
        '<button type="button" data-theory-view="categories" role="tab" '
        'aria-selected="false">Category relationships</button>'
        '<button id="theory-category-links-toggle" type="button" aria-pressed="false">'
        'Show category links</button>'
        '<button id="theory-graph-fit" type="button">Fit graph</button></div>'
        '<div class="theory-graph-legend" aria-label="Theory graph legend">'
        '<span class="theory">Core theory</span><span class="proposition">Process proposition</span>'
        '<span class="constitutive">Constitutive proposition</span>'
        '<span class="interpretive">Interpretive proposition</span>'
        '<span class="category">Category</span><span class="expression">Administrative membership</span>'
        '<span class="membership">Semantic category binding</span>'
        '<span class="condition">Reference component</span>'
        '<span class="process">Relation or group component</span><span class="consequence">Qualifier component</span>'
        '</div><div class="theory-graph-workspace">'
        '<div id="theory-graph-canvas" aria-label="Interactive reified n-ary theory graph">'
        '<p id="theory-graph-loading">Loading the accepted theory graph…</p></div>'
        '<aside id="theory-graph-detail" aria-live="polite"><p class="eyebrow">Graph inspector</p>'
        '<h3>Select the core theory, a proposition, category, or relationship</h3>'
        '<p>The core theory contains seven independently inspectable propositions. Category '
        'bindings identify an exact role, qualifier, unresolved association, or ancillary use; '
        'they are not generic claims of causation. Turn on category links for the accepted '
        'category-to-category overlay.</p></aside></div>'
        '<details class="theory-map-text"><summary>Read the core process and all eight links as text</summary>'
        '<div class="core-process-map"><div><h3>Conditions</h3><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in development.core_process.conditions)
        + '</ul></div><div class="core-node"><p class="eyebrow">Core process</p><h3>'
        + escape(development.core_process.name)
        + '</h3><p>'
        + escape(development.core_process.explanation)
        + '</p></div><div><h3>Consequences</h3><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in development.core_process.consequences)
        + '</ul></div></div><h3>Eight typed category links</h3><div class="theory-map-edges">'
        + map_relationships
        + "</div></details></section>"
    )
    model_propositions_by_id = {
        item.effective_id: item for item in theory_model.propositions
    }
    signatures_by_predicate = {
        item.predicate: item for item in theory_model.predicate_signatures
    }
    effective_propositions = (
        '<section id="effective-propositions" class="effective-propositions">'
        '<h2>Seven effective propositions</h2><p>The source artifact authored six propositions. '
        'Its evidence appraisal retained five and split Proposition 4 into two independently '
        'assessable statements, producing the seven effective propositions below.</p>'
        + "".join(
            _render_effective_proposition(
                item,
                development,
                model_propositions_by_id[item.effective_id],
                signatures_by_predicate[
                    next(
                        component.predicate
                        for component in model_propositions_by_id[
                            item.effective_id
                        ].components
                        if isinstance(component, GroundedTheoryRelationComponentRead)
                        and component.component_id
                        == model_propositions_by_id[item.effective_id].root_component_id
                    )
                ],
                (
                    theory_model.theory_testing_comparison
                    if item.effective_id
                    == theory_model.theory_testing_comparison.proposition_id
                    else None
                ),
            )
            for item in theory_view.effective_propositions
        )
        + "</section>"
    )
    new_case_result = (
        _render_process_tracing_theory_test_return(theory_test_return)
        if theory_test_return is not None
        else ""
    )
    second_model_result = (
        _render_p5_second_model_review(second_review)
        if second_review is not None
        else ""
    )
    quantitative = theory_view.quantitative_follow_up
    specification = theory_model.quantitative_specification
    readiness = "".join(
        f'<article><h3>{escape(item.dimension)}</h3><p class="readiness-status">'
        f'{escape(item.status)}</p><p>{escape(item.rationale)}</p></article>'
        for item in specification.readiness_dimensions
    )
    constructs = "".join(
        f'<article><h3>{escape(item.label)}</h3><p>{escape(item.meaning)}</p>'
        f'<p><strong>Candidate form:</strong> {escape(item.candidate_form)}</p>'
        f'<p><strong>Measurement status:</strong> {escape(item.measurement_status)}</p></article>'
        for item in specification.candidate_constructs
    )
    labels = {item.construct_id: item.label for item in specification.candidate_constructs}
    paths = "".join(
        '<article class="candidate-path"><div><strong>'
        + escape(labels[item.source_construct_id])
        + '</strong><span>→</span><strong>'
        + escape(labels[item.target_construct_id])
        + '</strong></div><p><span class="path-label">'
        + escape(item.label)
        + '</span> · '
        + escape(item.qualitative_basis)
        + f'</p><p>{escape(item.transformation_or_assumption)}</p></article>'
        for item in specification.candidate_paths
    )
    generated_hypotheses = "".join(
        '<article class="generated-hypothesis"><h4>'
        + escape(item.wording)
        + '</h4><p><strong>Why it is separate:</strong> '
        + escape(item.derivation_basis)
        + '</p><p><strong>Evidence status:</strong> Not established by an accepted '
        + 'qualitative proposition.</p><p><strong>Needed next:</strong> '
        + escape(item.required_next_evidence)
        + '</p></article>'
        for item in specification.hypothesis_generation_register
    )
    quantitative_follow_up = (
        '<section id="quantitative-follow-up" class="quantitative-follow-up">'
        '<div class="quantitative-heading"><div><p class="eyebrow">Later research design</p>'
        '<h2>From qualitative theory to a candidate quantitative design</h2></div>'
        '<span>Conceptual follow-up only—not an estimated SEM</span></div>'
        f'<p class="theory-summary">{escape(quantitative.explanation)}</p>'
        f'<p><strong>Proposed observation unit:</strong> {escape(specification.observation_unit)}</p>'
        f'<h3>Readiness by dimension</h3><div class="readiness-grid">{readiness}</div>'
        '<details class="quantitative-detail" open><summary>10 candidate constructs and their measurement status</summary>'
        f'<div class="construct-grid">{constructs}</div></details>'
        '<h3>Candidate paths and where they came from</h3><p>These arrows are proposed '
        'research questions. They are not effects established by the interviews.</p>'
        f'<div class="candidate-paths">{paths}</div>'
        '<h3>New hypothesis-generation register</h3><p>These ideas were introduced '
        'during downstream design. They are not displayed as paths derived from the '
        'accepted qualitative propositions.</p>'
        f'<div class="generated-hypotheses">{generated_hypotheses}</div>'
        '<details class="quantitative-detail"><summary>Data and design required before estimation</summary><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in specification.required_data)
        + '</ul></details><p class="scope"><strong>Do not infer:</strong> '
        + escape(specification.prohibited_inference)
        + '</p><p class="machine-readable">The same reviewed model is available as JSON at '
        '<a href="/public/example/data/theory-model">/public/example/data/theory-model</a>.</p></section>'
    )
    narrative = development.narrative_report
    narrative_findings = "".join(
        '<article class="gt-narrative-finding"><h3>'
        + escape(item.heading)
        + f'</h3><p>{escape(item.narrative)}</p>'
        '<p class="linked-categories"><strong>Grounded in:</strong> '
        + " · ".join(
            f'<a href="#report-{escape(value)}">{escape(value.replace("gt-development-proposition-", "Proposition "))}</a>'
            for value in item.proposition_ids
        )
        + " · "
        + " · ".join(
            f'<a href="#report-{escape(value)}">{escape(next(category.name for category in development.categories if category.category_id == value))}</a>'
            for value in item.category_ids
        )
        + "</p>"
        + _gt_source_evidence(item.evidence, "Inspect evidence used in this finding")
        + "</article>"
        for item in narrative.findings
    )
    narrative_section = (
        '<section id="narrative" class="gt-report-section gt-narrative">'
        f'<h2>{escape(narrative.title)}</h2>'
        f'<p class="report-thesis">{escape(narrative.executive_summary)}</p>'
        '<details class="gt-method"><summary>How this analysis was developed</summary>'
        f'<p>{escape(narrative.methods_summary)}</p></details>'
        f'{narrative_findings}'
        '<h3>What the explanation adds up to</h3>'
        f'<p>{escape(narrative.integrative_discussion)}</p>'
        '<details class="gt-method"><summary>Limits of this analysis</summary><ul>'
        + "".join(f'<li>{escape(value)}</li>' for value in narrative.limitations)
        + "</ul></details></section>"
    )
    core = development.core_process
    explanation = (
        '<section id="explanation" class="gt-report-section gt-report-lead">'
        '<h2>The explanatory model</h2>'
        '<p class="eyebrow">Core process</p>'
        f'<h2>{escape(core.name)}</h2><p class="report-thesis">{escape(core.explanation)}</p>'
        '<div class="gt-process-grid"><div><h3>Conditions</h3><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in core.conditions)
        + '</ul></div><div><h3>Actions and responses</h3><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in core.actions_or_responses)
        + '</ul></div><div><h3>Consequences</h3><ul>'
        + "".join(f"<li>{escape(value)}</li>" for value in core.consequences)
        + "</ul></div></div>"
        + _gt_source_evidence(core.evidence, "Inspect evidence for the core process")
        + "</section>"
    )

    category_cards = []
    for item in development.categories:
        adequacy = adequacy_by_name[item.name]
        gaps = (
            "<ul>"
            + "".join(f"<li>{escape(value)}</li>" for value in adequacy.unresolved_gaps)
            + "</ul>"
            if adequacy.unresolved_gaps
            else "<p>No material gap was identified inside this fixed corpus.</p>"
        )
        category_cards.append(
            f'<article class="gt-report-card" id="report-{item.category_id}">'
            f'<div class="gt-report-heading"><h3>{escape(item.name)}</h3>'
            f'<span>{escape(_humanize(adequacy.status))}</span></div>'
            f'<p class="report-claim">{escape(item.definition)}</p>'
            f'<p><strong>Explanatory role:</strong> {escape(item.explanatory_role)}</p>'
            f'<p><strong>Adequacy in this corpus:</strong> {escape(adequacy.assessment)}</p>'
            '<div class="category-detail"><div><h4>Variation accounted for</h4><ul>'
            + "".join(
                f"<li>{escape(value)}</li>" for value in adequacy.variation_accounted_for
            )
            + f'</ul></div><div><h4>Unresolved gaps</h4>{gaps}</div></div>'
            + _gt_source_evidence(item.evidence, "Inspect category evidence")
            + _gt_source_evidence(adequacy.evidence, "Inspect adequacy evidence")
            + "</article>"
        )
    categories = (
        '<section id="categories" class="gt-report-section"><h2>Theoretical categories</h2>'
        '<p>These categories specify the conditions, actions, constraints, and consequences '
        'that make up the core process. Their status reflects the accepted fixed-corpus '
        'adequacy appraisal.</p>'
        + "".join(category_cards)
        + "</section>"
    )

    relationship_cards = "".join(
        f'<article class="gt-report-card relationship-report-card" id="report-{escape(relationship.relationship_id)}">'
        '<div class="relationship-path"><a href="#report-'
        + next(
            item.category_id
            for item in development.categories
            if item.name == relationship.source_category
        )
        + '">'
        + escape(relationship.source_category)
        + "</a><strong>"
        + escape(relationship_labels.get(relationship.relationship_type, _humanize(relationship.relationship_type)))
        + '</strong><a href="#report-'
        + next(
            item.category_id
            for item in development.categories
            if item.name == relationship.target_category
        )
        + '">'
        + escape(relationship.target_category)
        + f"</a></div><p class=\"report-claim\">{escape(relationship.explanation)}</p>"
        + _gt_source_evidence(relationship.evidence, "Inspect relationship evidence")
        + "</article>"
        for relationship in development.relationships
    )
    relationships = (
        '<section id="relationships" class="gt-report-section"><h2>How the categories connect</h2>'
        '<p>Each typed link below is part of the accepted explanatory model. Open its '
        'evidence to inspect the exact interview passages used to support it.</p>'
        f"{relationship_cards}</section>"
    )

    proposition_cards = []
    for index, item in enumerate(development.propositions, start=1):
        appraisal = item.appraisal
        if appraisal is None:
            raise ValueError("Every full-corpus proposition must have an appraisal")
        rows = {row.disposition: row for row in appraisal.dispositions}
        resulting = "".join(
            f"<li>{escape(statement)}</li>" for statement in appraisal.revised_statements
        )
        proposition_cards.append(
            f'<article class="gt-report-card proposition-report-card" id="report-{item.proposition_id}">'
            f'<p class="eyebrow">Proposition {index}</p><ol class="final-proposition">{resulting}</ol>'
            '<p class="linked-categories"><strong>Connects:</strong> '
            + " · ".join(
                f'<a href="#report-{next(category.category_id for category in development.categories if category.name == name)}">{escape(name)}</a>'
                for name in item.category_names
            )
            + "</p>"
            f'<p><strong>Fit:</strong> {escape(_humanize(appraisal.fit_status))}. '
            f'{escape(appraisal.fit_rationale)}</p>'
            f'<p><strong>Variation:</strong> {escape(appraisal.variation_summary)}</p>'
            f'<p><strong>Evidence-based decision:</strong> '
            f'{escape(_humanize(appraisal.revision_action))}. '
            f'{escape(appraisal.change_summary)}</p>'
            + (
                '<div class="gt-challenge-search"><p><strong>Corpus-wide challenge search:</strong> '
                f'{appraisal.challenge_search_source_unit_count} participant passages across '
                f'{appraisal.challenge_search_document_count} interviews were scanned independently '
                'of the linked-category evidence.</p>'
                + "".join(
                    '<article><p><strong>'
                    + escape(_humanize(attempt.disposition))
                    + ':</strong> '
                    + escape(attempt.rationale)
                    + '</p>'
                    + _gt_source_evidence([attempt.evidence], "Inspect this attempted challenge")
                    + "</article>"
                    for attempt in appraisal.strongest_challenge_attempts
                )
                + "</div>"
                if appraisal.challenge_search_scope
                else ""
            )
            + _gt_source_evidence(rows["supporting"].evidence, "Direct supporting evidence")
            + _gt_source_evidence(rows["qualifying"].evidence, "Evidence adding conditions")
            + _gt_source_evidence(rows["contradictory"].evidence, "Evidence pointing against")
            + "</article>"
        )
    propositions = (
        '<section id="propositions" class="gt-report-section"><h2>Evidence-appraised propositions</h2>'
        '<p>The wording shown first is the accepted result after the full candidate pool was '
        'reviewed. Retained propositions preserve their original wording; narrowed '
        'propositions incorporate the recorded scope correction.</p>'
        + "".join(proposition_cards)
        + "</section>"
    )

    iteration_cards = "".join(
        '<details class="gt-report-iteration"><summary><span>Iteration '
        + str(item.iteration_number)
        + " · added "
        + ", ".join(escape(name) for name in item.document_names_added)
        + f"</span><small>{item.document_count_after_iteration} interviews analyzed</small></summary>"
        '<details class="gt-batch-incidents"><summary>'
        + str(len(item.batch_incidents))
        + ' pre-consolidation incidents from this batch</summary>'
        + "".join(
            '<article><h4>' + escape(incident.open_code) + '</h4>'
            f'<p>{escape(incident.meaning)}</p>'
            + _gt_source_evidence(incident.evidence, "Inspect incident evidence")
            + "</article>"
            for incident in item.batch_incidents
        )
        + "</details>"
        f'<p><strong>Consolidation decision:</strong> {escape(item.incident_consolidation_memo or "Not recorded.")}</p>'
        f'<p><strong>Comparison memo:</strong> {escape(item.comparison_memo)}</p>'
        f'<p><strong>Remaining uncertainty:</strong> {escape(item.remaining_uncertainty)}</p>'
        + "".join(
            '<article class="gt-change"><div><strong>'
            + escape(change.category_name)
            + '</strong><span class="status-chip">'
            + escape(_humanize(change.change_type))
            + f'</span></div><p>{escape(change.change_summary)}</p>'
            f'<p><strong>Analytic consequence:</strong> {escape(change.analytic_consequence)}</p>'
            + _gt_source_evidence(change.evidence, "Inspect evidence behind this change")
            + "</article>"
            for change in item.category_changes
        )
        + "</details>"
        for item in development.iteration_history
    )
    development_history = (
        '<section id="development-history" class="gt-report-section"><h2>How the theory changed</h2>'
        '<p>The interviews were added in five declared comparison rounds. These records show '
        'whether each round introduced, refined, retained, merged, or split the developing '
        'categories.</p>'
        + iteration_cards
        + "</section>"
    )

    sampling = "".join(
        '<article class="gt-sampling-question"><h3>'
        + escape(item.question)
        + '</h3><p class="linked-categories">'
        + " · ".join(escape(name) for name in item.category_names)
        + f'</p><p><strong>Evidence gap:</strong> {escape(item.evidence_gap)}</p>'
        f'<p><strong>Most useful next cases or data:</strong> '
        f'{escape(item.suggested_next_cases_or_data)}</p></article>'
        for item in development.theoretical_sampling_questions
    )
    adequacy = (
        '<section id="adequacy" class="gt-report-section"><h2>What the corpus supports—and what to sample next</h2>'
        f'<div class="gt-fixed-assessment"><h3>Fixed-corpus assessment</h3>'
        f'<p>{escape(development.fixed_corpus_assessment or "")}</p></div>'
        '<h3>Questions for theoretical sampling</h3><p>These questions identify the '
        'next evidence that would discriminate among remaining explanations; they are not '
        'claims that the fixed corpus already answers.</p>'
        + sampling
        + "</section>"
    )

    flow = _flow(
        ("/public/example/theory", "Candidate grounded theory"),
        ("/public/example/findings", "Sourced findings"),
    )
    theory_view_model = theory_view.run.model_name.removeprefix("codex/")
    body = (
        f'{_nav(previous=("/public/example/theory", "Candidate grounded theory"))}'
        '<p class="eyebrow">Accepted full-corpus explanatory analysis</p>'
        '<h1>Grounded-theory report</h1>'
        f'<div class="card stats"><span><strong>{len(development.document_names_in_order)}</strong> interviews</span>'
        f'<span><strong>{len(development.iteration_history)}</strong> comparison iterations</span>'
        f'<span><strong>{len(development.categories)}</strong> categories</span>'
        f'<span><strong>{len(theory_view.effective_propositions)}</strong> effective propositions</span>'
        f'<span><strong>{escape(theory_view_model)}</strong> model · '
        f'{escape(theory_view.run.reasoning_effort)} thinking</span></div>'
        '<p>This report presents the accepted full-corpus candidate theory as one coherent '
        'explanation, then lets every proposition step down to the exact evidence reviewed '
        'against it.</p>'
        f"{flow}{contents}{theory_overview}{p5_semantic_thread}{theory_map}{effective_propositions}"
        f"{new_case_result}{second_model_result}{quantitative_follow_up}{narrative_section}"
        '<details class="gt-full-audit" id="analytic-audit"><summary>Open the complete analytic audit</summary>'
        f"{explanation}{categories}{relationships}{propositions}{development_history}{adequacy}</details>{flow}"
    )
    css = (
        ".gt-report-contents{background:#fff;border:1px solid #dce2ec;border-radius:14px;padding:18px 22px;margin:20px 0}"
        ".gt-report-contents h2{font-size:1.05rem;margin-top:0}.gt-report-contents li{margin:7px 0}"
        ".semantic-thread{border:2px solid #4f46e5;background:linear-gradient(135deg,#f8faff,#fff);scroll-margin-top:18px}.semantic-thread-heading{display:flex;justify-content:space-between;gap:20px;align-items:flex-start}.semantic-thread-heading h2{margin-top:4px}.semantic-thread-id{flex:none;font-size:.8rem;color:#536078}.semantic-thread-id summary{cursor:pointer}.semantic-thread-id code{display:block;margin-top:5px;color:#3730a3;background:#eef2ff;border-radius:6px;padding:4px 7px}.semantic-thread-statement{font-size:1.08rem;font-weight:740;line-height:1.55}.semantic-thread-result{border:2px solid #0f766e;border-radius:12px;background:#f0fdfa;padding:16px;margin:16px 0}.semantic-thread-result h3{font-size:1.28rem;margin:4px 0 8px}.semantic-thread-result .eyebrow{color:#0f766e;margin:0}.semantic-thread-result .primary{background:#0f766e;border-color:#0f766e;color:#fff}.semantic-thread-steps{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:16px}.semantic-thread-steps.has-new-case{grid-template-columns:repeat(5,1fr)}.semantic-thread-steps a{display:flex;flex-direction:column;gap:8px;min-height:132px;border:1px solid #c7d2fe;border-radius:11px;background:#fff;padding:13px;text-decoration:none;color:#172033}.semantic-thread-steps a:hover,.semantic-thread-steps a:focus-visible{border-color:#4f46e5;box-shadow:0 0 0 2px #e0e7ff}.semantic-thread-steps span{color:#536078;font-size:.9rem}.semantic-thread-steps code{align-self:flex-start;margin-top:auto;color:#3730a3;background:#eef2ff;border-radius:6px;padding:3px 6px}.proposition-evidence-heading{scroll-margin-top:18px;margin-top:18px}"
        ".new-case-result{border:2px solid #0f766e;background:linear-gradient(135deg,#f0fdfa,#fff);scroll-margin-top:18px}.new-case-verdict{font-size:1.24rem;border-left:6px solid #0f766e;background:#fff;padding:13px 15px}.new-case-flow{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:18px 0}.new-case-flow article{position:relative;border:1px solid #99d5ca;border-radius:12px;background:#fff;padding:16px}.new-case-flow article>span{display:grid;place-items:center;width:28px;height:28px;border-radius:50%;background:#0f766e;color:#fff;font-weight:850}.new-case-flow h3{margin:9px 0 4px}.new-case-findings{display:grid;gap:10px}.new-case-finding{border:1px solid #99d5ca;border-radius:11px;background:#fff;padding:14px}.new-case-finding h3{font-size:1.02rem;margin-top:0}.new-case-finding summary,.new-case-provenance summary{cursor:pointer;font-weight:780;color:#115e59}.new-case-evidence{border-top:1px solid #dce2ec;padding:10px 0}.new-case-evidence blockquote{white-space:pre-wrap;margin:8px 0;background:#f8fafc;padding:10px 12px}.new-case-open{display:grid;grid-template-columns:1.15fr .85fr;gap:14px;margin-top:18px}.new-case-open>div,.new-case-open>aside{border-radius:12px;padding:16px;background:#fff}.new-case-open>aside{border:2px solid #d97706;background:#fffbeb}.publication-failure{border-top:1px solid #f0c36b}.new-case-provenance{margin-top:16px;border:1px solid #99d5ca;border-radius:10px;padding:12px;background:#fff}"
        ".gt-report-section{scroll-margin-top:18px}.gt-report-lead{border-left:6px solid #4f46e5}"
        ".report-thesis{font-size:1.18rem;line-height:1.62}.gt-process-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}"
        ".gt-report-card{border-top:1px solid #dce2ec;padding:18px 0}.gt-report-heading{display:flex;justify-content:space-between;gap:16px;align-items:center}"
        ".gt-report-heading span,.status-chip{background:#e0e7ff;color:#3730a3;border-radius:999px;padding:4px 9px;font-size:.78rem;font-weight:800}"
        ".report-claim,.final-proposition{font-size:1.12rem;font-weight:720;line-height:1.5}.final-proposition{padding-left:24px}"
        ".category-detail{display:grid;grid-template-columns:1fr 1fr;gap:24px}.relationship-path{display:grid;grid-template-columns:1fr auto 1fr;gap:12px;align-items:center;text-align:center}"
        ".relationship-path a{background:#eef2ff;border-radius:10px;padding:12px;text-decoration:none}.relationship-path strong{color:#4338ca;text-transform:uppercase;font-size:.78rem}"
        ".theory-evidence{margin:10px 0;border-left:4px solid #6366f1;padding:8px 12px;background:#f8faff}.theory-evidence>summary{cursor:pointer;color:#4338ca;font-weight:780}"
        ".theory-passage{border-top:1px solid #dce2ec;padding-top:10px}.theory-passage blockquote{white-space:pre-wrap;margin:8px 0 14px}"
        ".linked-categories a{background:#eef2ff;border-radius:999px;padding:4px 9px;text-decoration:none;font-size:.86rem}"
        ".gt-report-iteration{border-top:1px solid #dce2ec;padding:13px 0}.gt-report-iteration>summary{display:flex;justify-content:space-between;gap:14px;cursor:pointer;font-weight:800}"
        ".gt-change{border:1px solid #dce2ec;border-radius:10px;padding:12px;margin:10px 0}.gt-change>div{display:flex;justify-content:space-between;gap:12px}"
        ".gt-fixed-assessment{border-left:6px solid #0f766e;background:#f0fdfa;padding:16px}.gt-sampling-question{background:#f8fafc;border-radius:10px;padding:16px;margin:10px 0}"
        ".gt-narrative{border-left:6px solid #4f46e5}.gt-narrative-finding{border-top:1px solid #dce2ec;padding:18px 0}.gt-narrative-finding>p:first-of-type{font-size:1.08rem;line-height:1.65}.gt-method,.gt-full-audit{border:1px solid #dce2ec;border-radius:12px;padding:14px;margin:16px 0}.gt-method>summary,.gt-full-audit>summary{cursor:pointer;font-weight:820}.gt-full-audit>summary{font-size:1.15rem;color:#3730a3}.gt-challenge-search{border-left:5px solid #b45309;background:#fffbeb;padding:12px 15px;margin:16px 0}.gt-challenge-search article{border-top:1px solid #fde68a;padding-top:8px}"
        ".semantic-contract,.quantitative-detail{border:1px solid #c7d2fe;border-radius:10px;padding:12px 14px;margin:14px 0;background:#f8faff}.semantic-contract>summary,.quantitative-detail>summary{cursor:pointer;font-weight:800;color:#3730a3}.semantic-contract-grid{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-top:12px}.semantic-contract dl{display:grid;grid-template-columns:130px 1fr;gap:6px 12px}.semantic-contract dt{font-weight:800}.semantic-contract dd{margin:0}.readiness-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.readiness-grid article,.construct-grid article,.candidate-path{border:1px solid #dce2ec;border-radius:10px;padding:13px;background:#fff}.readiness-grid h3,.construct-grid h3{font-size:1rem;margin:0}.readiness-status{color:#115e59;font-weight:800}.construct-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:12px}.candidate-paths{display:grid;grid-template-columns:1fr 1fr;gap:10px}.candidate-path>div{display:grid;grid-template-columns:1fr auto 1fr;gap:9px;align-items:center;text-align:center}.candidate-path>div strong{background:#eef2ff;border-radius:8px;padding:8px}.path-label{font-weight:800;color:#0f766e}.machine-readable{margin-top:16px;font-size:.92rem;color:#536078}"
        ".semantic-coverage-summary{border-left:4px solid #0f766e;background:#f0fdfa;padding:9px 12px}.meaning-unit-ledger{padding-left:22px}.meaning-unit-ledger li{margin:10px 0;border-bottom:1px solid #dce2ec}.meaning-unit-ledger blockquote{margin:0;color:#27364d}.meaning-unit-ledger p{margin:5px 0 10px;color:#536078}.evidence-target-status{display:inline-block;border-radius:999px;background:#e2e8f0;padding:2px 6px;font-size:.76rem}.generated-hypotheses{display:grid;grid-template-columns:1fr;gap:10px}.generated-hypothesis{border:2px dashed #d97706;border-radius:10px;padding:13px;background:#fffbeb}.generated-hypothesis h4{margin:0}"
        ".theory-testing-comparison{border:2px solid #0f766e;background:#f0fdfa;padding:18px;margin:20px 0;scroll-margin-top:18px}.testing-heading,.testing-method-heading{display:flex;justify-content:space-between;gap:16px;align-items:flex-start}.testing-heading h4{font-size:1.25rem;margin-top:4px}.testing-heading>span,.testing-method-heading>span{background:#ccfbf1;color:#115e59;border-radius:999px;padding:5px 9px;font-size:.76rem;font-weight:800}.testing-methods{display:grid;grid-template-columns:1fr 1fr;gap:12px}.testing-method{border:1px solid #99d5ca;border-radius:11px;padding:15px;background:#fff}.testing-method h5,.testing-recommendation h5{font-size:1.05rem;margin:0}.testing-fit{font-weight:720;color:#115e59}.testing-method details{border-top:1px solid #dce2ec;padding:8px 0}.testing-method summary{cursor:pointer;font-weight:760}.qualitative-role{border-left:4px solid #6366f1;background:#f8faff;padding:9px 11px}.testing-recommendation{border-left:5px solid #0f766e;background:#fff;padding:13px 15px;margin-top:14px}.source-fitness{margin-top:16px;border:2px solid #d97706;background:#fffbeb}.source-fitness h5{font-size:1.16rem;margin:4px 0}.source-fitness h6{font-size:1rem;margin:3px 0}.source-fitness>.testing-heading>span,.source-fitness .testing-method-heading>span{background:#fef3c7;color:#92400e}.fitness-cases{display:grid;gap:12px}.fitness-case{border:1px solid #f0c36b;border-radius:11px;padding:14px;background:#fff}.fitness-case details{border-top:1px solid #e5e7eb;padding:8px 0}.fitness-case summary{cursor:pointer;font-weight:760}.fitness-passage{border-top:1px solid #e5e7eb;padding-top:9px}.fitness-passage blockquote{white-space:pre-wrap;margin:8px 0 14px}.fitness-permitted{border-left:4px solid #0f766e;background:#f0fdfa;padding:10px 12px}.fitness-agenda{background:#fff;padding:13px;border-radius:10px}.fitness-prohibited{border-left:4px solid #b91c1c;background:#fef2f2;padding:10px 12px}"
        ".fitness-matrix{margin:18px 0;background:#fff;border-radius:12px;padding:14px}.fitness-matrix>p{color:#536078}.fitness-matrix-scroll{overflow-x:auto}.fitness-matrix table{width:100%;min-width:760px;border-collapse:collapse;font-size:.86rem;line-height:1.42}.fitness-matrix th,.fitness-matrix td{border:1px solid #dce2ec;padding:9px;vertical-align:top;text-align:left}.fitness-matrix thead th{background:#f8fafc;color:#334155}.fitness-matrix thead th:not(:first-child){min-width:190px}.fitness-matrix tbody th{width:150px;min-width:150px;background:#fffdf5}.fitness-matrix td{min-width:190px}.fitness-matrix ul{margin:0;padding-left:17px}.fitness-matrix li{margin-bottom:6px}.comparison-role{display:inline-block;border-radius:999px;padding:4px 8px;font-size:.76rem;font-weight:800;background:#e0e7ff;color:#3730a3}.comparison-role-contrasting_outcome{background:#fee2e2;color:#991b1b}.fitness-case{scroll-margin-top:18px}"
        ".gt-theory-overview{border-left:7px solid #4f46e5;background:linear-gradient(135deg,#fff,#f4f3ff)}.gt-theory-overview h2{font-size:1.85rem;margin-bottom:10px}.theory-summary{font-size:1.13rem;line-height:1.7}.gt-theory-map{width:min(1380px,calc(100vw - 44px));margin-left:50%;transform:translateX(-50%)}.theory-integration-summary{border-left:4px solid #d97706;background:#fffbeb;padding:10px 13px;color:#78350f}.theory-graph-tabs{display:flex;gap:9px;align-items:center;margin:18px 0 10px}.theory-graph-tabs button{border:1px solid #cbd3df;border-radius:9px;background:#fff;color:#334155;padding:8px 12px;font-weight:780;cursor:pointer}.theory-graph-tabs button.active,.theory-graph-tabs button[aria-pressed=\"true\"]{background:#312e81;color:#fff;border-color:#312e81}.theory-graph-tabs #theory-graph-fit{margin-left:auto}.theory-graph-legend{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}.theory-graph-legend span{border-radius:999px;padding:4px 9px;font-size:.78rem;font-weight:780}.theory-graph-legend .theory{background:#0f172a;color:#fff}.theory-graph-legend .proposition{background:#ede9fe;color:#4c1d95}.theory-graph-legend .constitutive{background:#dcfce7;color:#166534}.theory-graph-legend .interpretive{background:#ffedd5;color:#9a3412}.theory-graph-legend .category{background:#eef2ff;color:#3730a3}.theory-graph-legend .expression{background:#fef3c7;color:#92400e}.theory-graph-legend .membership{background:#f1f5f9;color:#475569;border:1px dashed #94a3b8}.theory-graph-legend .condition{background:#e0f2fe;color:#075985}.theory-graph-legend .process{background:#fef3c7;color:#92400e}.theory-graph-legend .consequence{background:#dcfce7;color:#166534}.theory-graph-workspace{display:grid;grid-template-columns:minmax(0,2.8fr) minmax(280px,.75fr);height:960px;border:1px solid #cbd3df;border-radius:14px;overflow:hidden;background:#f8fafc}.theory-graph-workspace #theory-graph-canvas{min-width:0;height:100%;background:#fff}.theory-graph-workspace aside{border-left:1px solid #cbd3df;padding:18px;overflow:auto;background:#f8fafc}.theory-graph-workspace aside h3{line-height:1.35}.graph-inspector-counts{display:flex;gap:6px;flex-wrap:wrap}.graph-inspector-counts span{border:1px solid #cbd3df;border-radius:999px;padding:3px 7px;font-size:.78rem;background:#fff}.graph-inspector-list{padding-left:20px}.graph-inspector-link,.graph-inspector-button{display:inline-block;margin:10px 8px 0 0}.graph-inspector-button{border:1px solid #4f46e5;border-radius:8px;background:#fff;color:#3730a3;padding:7px 10px;font-weight:760;cursor:pointer}.theory-map-text{margin-top:14px;border:1px solid #dce2ec;border-radius:10px;padding:12px}.theory-map-text>summary{cursor:pointer;font-weight:780}.core-process-map{display:grid;grid-template-columns:1fr 1.45fr 1fr;gap:14px;align-items:stretch;margin-top:14px}.core-process-map>div{border:1px solid #dce2ec;border-radius:12px;padding:16px;background:#f8fafc}.core-process-map .core-node{background:#312e81;color:#fff;border-color:#312e81}.core-node .eyebrow{color:#c7d2fe}.theory-map-edges{display:grid;grid-template-columns:1fr 1fr;gap:12px}.theory-map-edge{display:grid;grid-template-columns:1fr auto 1fr;gap:9px;align-items:center;border:1px solid #dce2ec;border-radius:12px;padding:12px;background:#fff}.theory-map-edge>span{background:#eef2ff;border-radius:8px;padding:9px;text-align:center;font-weight:720}.theory-map-edge>strong{color:#4338ca;font-size:.72rem;text-align:center}.theory-map-edge>p{grid-column:1/-1;margin:4px 0 0;color:#536078}.effective-proposition{border-top:1px solid #cbd3df;padding:26px 0;scroll-margin-top:18px}.effective-heading{display:flex;justify-content:space-between;gap:24px;align-items:flex-start}.effective-heading h3{font-size:1.35rem;line-height:1.42;margin-top:4px}.intent{flex:none;border-radius:999px;background:#e0e7ff;color:#3730a3;padding:6px 10px;font-size:.8rem;font-weight:800}.intent-causal_hypothesis{background:#ffedd5;color:#9a3412}.intent-constitutive{background:#dcfce7;color:#166534}.proposition-assessment{font-size:1.04rem;color:#344054}.revision-note{border-left:4px solid #7c3aed;background:#f5f3ff;padding:9px 12px}.proposition-grammar,.quantitative-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.proposition-grammar>div,.quantitative-grid>div{background:#f8fafc;border-radius:10px;padding:13px}.proposition-grammar h4{margin:0}.effective-boundaries{border-left:4px solid #f59e0b;background:#fffbeb;padding:10px 14px;margin:13px 0}.related-map-links{margin:10px 0;color:#536078}.related-map-links>summary{cursor:pointer;font-weight:750}.related-map-links li{margin:5px 0}.related-map-links a{font-weight:650}.effective-counts{display:flex;flex-wrap:wrap;gap:8px}.effective-counts span{border:1px solid #dce2ec;border-radius:999px;padding:5px 9px;background:#fff}.effective-counts .support{border-color:#86efac;background:#f0fdf4}.effective-counts .qualify{border-color:#fde68a;background:#fffbeb}.effective-counts .contradict{border-color:#fca5a5;background:#fef2f2}.evidence-rationale{color:#536078;font-size:.92rem}.quantitative-follow-up{border-left:7px solid #0f766e}.quantitative-heading{display:flex;justify-content:space-between;gap:20px;align-items:flex-start}.quantitative-heading>span{background:#ccfbf1;color:#115e59;border-radius:999px;padding:6px 10px;font-size:.8rem;font-weight:800}.gt-full-audit{scroll-margin-top:18px}"
        "@media(max-width:800px){.semantic-thread-steps{grid-template-columns:1fr 1fr}.semantic-thread-heading{display:block}.semantic-thread-heading>span{display:inline-block}.new-case-flow,.new-case-open{grid-template-columns:1fr}.theory-graph-workspace{grid-template-columns:1fr;height:1120px}.theory-graph-workspace aside{border-left:0;border-top:1px solid #cbd3df}.testing-methods,.proposition-grammar,.readiness-grid,.construct-grid,.candidate-paths{grid-template-columns:1fr}}"
    )
    head = '<script src="/public/assets/cytoscape-3.30.4.min.js"></script>'
    script = """<script>
const theoryCanvas=document.getElementById('theory-graph-canvas');
const theoryDetail=document.getElementById('theory-graph-detail');
const theoryTabs=[...document.querySelectorAll('[data-theory-view]')];
const categoryLinksToggle=document.getElementById('theory-category-links-toggle');
let theoryGraphData=null;
let theoryCy=null;
let theoryView='integrated';
let showCategoryLinks=false;
let expandedPropositionId=null;
let pendingTheoryNodeId=null;
function compactTheoryLabel(value,max=76){return value.length>max?value.slice(0,max-1)+'…':value}
function addInspectorText(label,value){const p=document.createElement('p');if(label){const strong=document.createElement('strong');strong.textContent=label+': ';p.appendChild(strong)}p.appendChild(document.createTextNode(value));theoryDetail.appendChild(p)}
function addInspectorList(label,values){if(!values?.length)return;const heading=document.createElement('h4');heading.textContent=label;theoryDetail.appendChild(heading);const list=document.createElement('ul');list.className='graph-inspector-list';values.forEach(value=>{const item=document.createElement('li');item.textContent=value;list.appendChild(item)});theoryDetail.appendChild(list)}
function addInspectorLink(href,label){const link=document.createElement('a');link.className='graph-inspector-link';link.href=href;link.textContent=label;if(href.startsWith('#report-'))link.addEventListener('click',()=>{document.getElementById('analytic-audit').open=true});theoryDetail.appendChild(link)}
function addInspectorButton(label,handler){const button=document.createElement('button');button.type='button';button.className='graph-inspector-button';button.textContent=label;button.addEventListener('click',handler);theoryDetail.appendChild(button)}
function resetTheoryDetail(){theoryDetail.replaceChildren();const eyebrow=document.createElement('p');eyebrow.className='eyebrow';eyebrow.textContent='Graph inspector';theoryDetail.appendChild(eyebrow);const title=document.createElement('h3');title.textContent=theoryView==='integrated'?'Select the core theory, a proposition, category, or relationship':theoryView==='propositions'?'Select a proposition or role':'Select a category or typed relationship';theoryDetail.appendChild(title);const text=document.createElement('p');text.textContent=theoryView==='integrated'?'Start with the dark core-theory node. Each connected proposition states one part of that explanation; categories show the concepts used to build it. Select a proposition to inspect or expand its role structure.':theoryView==='propositions'?'Each proposition node reifies one complete analytic claim. Its labeled links identify the condition, process or response, and consequence without turning the claim into a causal estimate.':'This view shows only accepted category-to-category relationships. A category used solely inside a proposition is omitted here rather than shown as a misleading isolated node.';theoryDetail.appendChild(text)}
function updateTheoryIntegrationSummary(){const categories=theoryGraphData.nodes.filter(node=>node.node_type==='category');const whole=categories.filter(node=>['semantic_and_relationship','semantic_only'].includes(node.integration_status));const partial=categories.filter(node=>['partial_semantic_and_relationship','partial_semantic_only'].includes(node.integration_status));const both=categories.filter(node=>node.integration_status==='semantic_and_relationship');const unresolved=categories.filter(node=>['tag_only','ancillary','unresolved'].includes(node.integration_status));const parts=[whole.length+' of '+categories.length+' categories play a complete role or qualifier in at least one proposition; '+both.length+' also have accepted category-to-category links.'];if(partial.length){parts.push(partial.map(node=>node.label).join('; ')+' contributes through one narrower feature rather than through the whole category.')}if(unresolved.length){parts.push('The theory leaves the use of these categories unresolved: '+unresolved.map(node=>node.label).join('; ')+'.')}document.getElementById('theory-integration-summary').textContent=parts.join(' ')}
function showTheoryDetail(data){theoryDetail.replaceChildren();const eyebrow=document.createElement('p');eyebrow.className='eyebrow';eyebrow.textContent=data.node_type==='theory'?'Core theory':data.node_type==='proposition'?'Reified proposition':data.node_type==='component'?'Versioned proposition component':data.node_type==='category'?'Theoretical category':'Typed relationship';theoryDetail.appendChild(eyebrow);const title=document.createElement('h3');title.textContent=data.label;theoryDetail.appendChild(title);addInspectorText('',data.detail);if(data.node_type==='theory'){addInspectorList('Integrated categories',data.category_names);addInspectorLink(data.href,'Open the complete theory explanation →')}else if(data.node_type==='proposition'){addInspectorText('Relation type',data.relation_type.replaceAll('_',' '));addInspectorText('Temporal form',data.temporal_form.replaceAll('_',' '));addInspectorText('Configurational form',data.configurational_form.replaceAll('_',' '));addInspectorText('Epistemic status',data.epistemic_status.replaceAll('_',' '));addInspectorList('Where this explanation changes',data.boundary_conditions);addInspectorList('Bound categories',data.category_names);const counts=document.createElement('div');counts.className='graph-inspector-counts';[['supporting_count','supporting'],['qualifying_count','qualifying'],['contradictory_count','contradictory'],['other_reviewed_count','other reviewed']].forEach(([key,label])=>{const chip=document.createElement('span');chip.textContent=data[key]+' '+label;counts.appendChild(chip)});theoryDetail.appendChild(counts);if(theoryView==='integrated'){addInspectorButton(expandedPropositionId===data.proposition_id?'Hide components':'Show versioned components',()=>{expandedPropositionId=expandedPropositionId===data.proposition_id?null:data.proposition_id;renderTheoryGraph(data.node_id)})}addInspectorLink(data.href,'Open the full proposition and evidence →')}else if(data.node_type==='component'){addInspectorText('Component type',data.component_type.replaceAll('_',' '));if(data.role)addInspectorText('Role in parent',data.role.replaceAll('_',' '));if(data.referent_ref)addInspectorText('Stable referent',data.referent_ref);if(data.polarity)addInspectorText('Polarity',data.polarity);if(data.modality)addInspectorText('Modality',data.modality);if(data.evidence_status)addInspectorText('Evidence status',data.evidence_status.replaceAll('_',' '));if(data.scope){addInspectorList('Scope',Object.entries(data.scope).filter(([,value])=>value!==null).map(([key,value])=>key.replaceAll('_',' ')+': '+value))}if(data.group_force){addInspectorText('Group force',data.group_force.replaceAll('_',' '));addInspectorText('Truth cardinality',data.minimum_satisfied===null?'No truth-cardinality claim':'At least '+data.minimum_satisfied+' member'+(data.minimum_satisfied===1?'':'s'));addInspectorText('Order',data.ordered?'ordered':'unordered');if(data.inference_policy)addInspectorText('Inference policy',data.inference_policy.replaceAll('_',' '));if(data.transition_origin_ref)addInspectorText('Transition origin',data.transition_origin_ref);addInspectorList('Permitted destinations',data.permitted_destination_refs)}addInspectorLink(data.href,'Open the complete proposition →')}else if(data.node_type==='category'){addInspectorText('Explanatory role',data.explanatory_role);addInspectorText('Semantic status',data.integration_status.replaceAll('_',' '));addInspectorList('Binding types',data.semantic_binding_types.map(value=>value.replaceAll('_',' ')));addInspectorList('Binding coverage',data.semantic_binding_coverages);addInspectorList('Used by propositions',data.connected_proposition_ids);const bindingEdges=theoryGraphData.edges.filter(edge=>edge.edge_type==='category_binding'&&edge.source_id===data.node_id);addInspectorList('Exact proposition bindings',bindingEdges.map(edge=>edge.proposition_id+' · '+edge.binding_coverage+' · '+edge.binding_type.replaceAll('_',' ')+' · '+edge.binding_role+(edge.concept_feature_id?' · feature '+edge.concept_feature_id:'')));const relationshipEdges=theoryGraphData.edges.filter(edge=>edge.edge_type==='category_relationship'&&(edge.source_id===data.node_id||edge.target_id===data.node_id));if(relationshipEdges.length){addInspectorList('Typed category relationships',relationshipEdges.map(edge=>{const source=theoryGraphData.nodes.find(node=>node.node_id===edge.source_id);const target=theoryGraphData.nodes.find(node=>node.node_id===edge.target_id);return source.label+' '+edge.label.toLowerCase()+' '+target.label}))}addInspectorLink(data.href,'Open the category audit →')}else{if(data.binding_type){addInspectorText('Binding type',data.binding_type.replaceAll('_',' '));addInspectorText('Coverage',data.binding_coverage);addInspectorText('Bound role',data.binding_role);if(data.concept_feature_id)addInspectorText('Bound feature',data.concept_feature_id);if(data.evidence_count)addInspectorText('Direct binding evidence',data.evidence_count+' passages')}if(data.relationship_id)addInspectorText('Evidence basis',data.evidence_count+' passages across '+data.document_count+' interviews');addInspectorLink(data.href,data.relationship_id?'Open the relationship evidence →':'Open the complete proposition →')}}
function propositionPositions(nodes){const positions={};const propositions=nodes.filter(node=>node.node_type==='proposition');propositions.forEach((node,index)=>{const col=index%2,row=Math.floor(index/2),base={x:340+col*820,y:90+row*520};positions[node.node_id]=base;const components=nodes.filter(item=>item.proposition_id===node.proposition_id&&item.node_type==='component');components.forEach((item,componentIndex)=>{const componentCol=componentIndex%4,componentRow=Math.floor(componentIndex/4);positions[item.node_id]={x:base.x-285+componentCol*190,y:base.y+150+componentRow*125}})});return positions}
function graphDisplayLabel(node){if(node.node_type==='theory')return compactTheoryLabel(node.label,100);if(node.node_type==='proposition')return compactTheoryLabel(node.detail,84);return compactTheoryLabel(node.label,node.node_type==='component'?68:76)}
function renderTheoryGraph(selectedNodeId=null){
  if(!theoryGraphData)return;
  if(theoryCy)theoryCy.destroy();
  resetTheoryDetail();
  const relationshipCategoryIds=new Set(theoryGraphData.edges.filter(edge=>edge.edge_type==='category_relationship').flatMap(edge=>[edge.source_id,edge.target_id]));
  const nodes=theoryGraphData.nodes.filter(node=>theoryView==='integrated'?['theory','proposition','category'].includes(node.node_type)||(node.node_type==='component'&&node.proposition_id===expandedPropositionId):theoryView==='propositions'?['proposition','component'].includes(node.node_type):node.node_type==='category'&&relationshipCategoryIds.has(node.node_id));
  const nodeIds=new Set(nodes.map(node=>node.node_id));
  const edges=theoryGraphData.edges.map(edge=>{if(theoryView==='integrated'&&edge.edge_type==='category_binding'&&!nodeIds.has(edge.target_id)){const collapsedTarget='theory-proposition-'+edge.proposition_id;if(nodeIds.has(collapsedTarget))return{...edge,edge_id:edge.edge_id+'-collapsed',target_id:collapsedTarget,label:edge.label+' · component '+edge.component_id}}return edge}).filter(edge=>nodeIds.has(edge.source_id)&&nodeIds.has(edge.target_id)&&(theoryView!=='integrated'||showCategoryLinks||edge.edge_type!=='category_relationship'));
  const positions=theoryView==='propositions'?propositionPositions(nodes):{};
  const elements=[
    ...nodes.map(node=>({data:{...node,id:node.node_id,display_label:graphDisplayLabel(node)},position:positions[node.node_id]})),
    ...edges.map(edge=>({data:{...edge,id:edge.edge_id,source:edge.source_id,target:edge.target_id}})),
  ];
  const layout=theoryView==='integrated'
    ?{name:'breadthfirst',directed:true,circle:true,roots:'#theory-core-process',fit:true,padding:52,animate:false,avoidOverlap:true,spacingFactor:1}
    :theoryView==='propositions'
      ?{name:'preset',fit:true,padding:48,animate:false}
      :{name:'breadthfirst',directed:true,padding:48,spacingFactor:1.45,avoidOverlap:true,animate:false};
  theoryCy=cytoscape({container:theoryCanvas,elements,boxSelectionEnabled:false,style:[
    {selector:'node',style:{'shape':'round-rectangle','background-color':'#f8fafc','border-color':'#94a3b8','border-width':2,'label':'data(display_label)','color':'#172033','font-size':15,'font-weight':700,'text-wrap':'wrap','text-max-width':200,'text-valign':'center','text-halign':'center','width':220,'height':88,'padding':8}},
    {selector:'node[node_type = "theory"]',style:{'background-color':'#0f172a','border-color':'#0f172a','color':'#fff','font-size':17,'width':300,'height':116,'text-max-width':260}},
    {selector:'node[node_type = "proposition"]',style:{'background-color':'#312e81','border-color':'#312e81','color':'#fff','font-size':15,'width':270,'height':108,'text-max-width':235}},
    {selector:'node[inferential_intent = "constitutive"]',style:{'background-color':'#166534','border-color':'#166534'}},
    {selector:'node[inferential_intent = "interpretive"]',style:{'background-color':'#92400e','border-color':'#92400e'}},
    {selector:'node[component_type = "reference"]',style:{'background-color':'#e0f2fe','border-color':'#0284c7'}},
    {selector:'node[component_type = "relation"]',style:{'background-color':'#fef3c7','border-color':'#d97706'}},
    {selector:'node[component_type = "group"]',style:{'background-color':'#f3e8ff','border-color':'#9333ea'}},
    {selector:'node[component_type = "qualifier"]',style:{'background-color':'#dcfce7','border-color':'#16a34a'}},
    {selector:'node[node_type = "category"]',style:{'background-color':'#eef2ff','border-color':'#4f46e5','width':240,'height':94,'text-max-width':210}},
    {selector:'edge',style:{'width':2.5,'line-color':'#64748b','target-arrow-shape':'none','curve-style':'bezier','label':'data(label)','font-size':12,'font-weight':800,'color':'#334155','text-rotation':'autorotate','text-background-color':'#fff','text-background-opacity':.96,'text-background-padding':3}},
    {selector:'edge[edge_type = "theory_proposition"]',style:{'width':3,'line-color':'#d97706','color':'#92400e'}},
    {selector:'edge[edge_type = "proposition_component"]',style:{'line-color':'#d97706','target-arrow-color':'#d97706','target-arrow-shape':'triangle'}},
    {selector:'edge[edge_type = "component_structure"]',style:{'line-color':'#0284c7','target-arrow-color':'#0284c7','target-arrow-shape':'triangle'}},
    {selector:'edge[edge_type = "category_binding"]',style:{'width':2.7,'line-style':'dashed','line-color':'#64748b','color':'#475569','target-arrow-color':'#64748b','target-arrow-shape':'triangle'}},
    {selector:'edge[binding_type = "qualifier_bound"]',style:{'line-color':'#16a34a','target-arrow-color':'#16a34a','color':'#166534'}},
    {selector:'edge[binding_type = "tag_only"],edge[binding_type = "ancillary"],edge[binding_type = "unresolved"]',style:{'line-style':'dotted','line-color':'#94a3b8','target-arrow-color':'#94a3b8','color':'#64748b'}},
    {selector:'edge[edge_type = "category_relationship"]',style:{'width':3,'line-color':'#4f46e5','target-arrow-color':'#4f46e5','target-arrow-shape':'triangle'}},
    {selector:':selected',style:{'border-color':'#0f766e','border-width':4,'line-color':'#0f766e','target-arrow-color':'#0f766e'}},
  ],layout});
  theoryCy.on('tap','node,edge',event=>showTheoryDetail({...event.target.data()}));
  theoryCy.on('tap',event=>{if(event.target===theoryCy&&theoryView==='integrated'&&expandedPropositionId){expandedPropositionId=null;renderTheoryGraph()}});
  theoryCy.fit(undefined,48);
  const initialSelectionId=selectedNodeId||(theoryView==='integrated'?'theory-core-process':null);
  if(initialSelectionId){const selected=theoryCy.$id(initialSelectionId);if(selected.length){selected.select();showTheoryDetail({...selected.data()})}}
  const loading=document.getElementById('theory-graph-loading');
  if(loading)loading.remove();
}
theoryTabs.forEach(tab=>tab.addEventListener('click',()=>{theoryView=tab.dataset.theoryView;expandedPropositionId=null;theoryTabs.forEach(item=>{const active=item===tab;item.classList.toggle('active',active);item.setAttribute('aria-selected',String(active))});categoryLinksToggle.hidden=theoryView!=='integrated';renderTheoryGraph()}));
categoryLinksToggle.addEventListener('click',()=>{showCategoryLinks=!showCategoryLinks;categoryLinksToggle.setAttribute('aria-pressed',String(showCategoryLinks));categoryLinksToggle.textContent=showCategoryLinks?'Hide category links':'Show category links';renderTheoryGraph()});
document.getElementById('theory-graph-fit').addEventListener('click',()=>theoryCy&&theoryCy.fit(undefined,48));
document.querySelectorAll('[data-focus-proposition]').forEach(link=>link.addEventListener('click',()=>{theoryView='integrated';expandedPropositionId=null;pendingTheoryNodeId='theory-proposition-'+link.dataset.focusProposition;theoryTabs.forEach(tab=>{const active=tab.dataset.theoryView==='integrated';tab.classList.toggle('active',active);tab.setAttribute('aria-selected',String(active))});categoryLinksToggle.hidden=false;if(theoryGraphData)renderTheoryGraph(pendingTheoryNodeId)}));
fetch('/public/example/data/theory-graph').then(response=>{if(!response.ok)throw new Error('The accepted theory graph could not be loaded.');return response.json()}).then(data=>{data.nodes.forEach(node=>{if(node.scope){node.scope=Object.fromEntries(Object.entries(node.scope).map(([key,value])=>[key,typeof value==='string'?value.replaceAll('_',' '):value]))}});theoryGraphData=data;updateTheoryIntegrationSummary();renderTheoryGraph(pendingTheoryNodeId)}).catch(error=>{document.getElementById('theory-graph-loading').textContent=error.message+' The complete proposition cards remain available below.'});
</script>"""
    return _document(
        f"Grounded-theory report — {BRAND}",
        body,
        extra_css=css,
        head=head,
        script=script,
    )


def _knowledge_relationship_summary(item: RelationshipEvidenceAuditRead) -> str:
    counts = {row.disposition: row for row in item.dispositions}
    relationship = _humanize(item.relationship_type)
    proposition = item.relationship_label or (
        f"{item.source_code_name} {relationship.lower()} {item.target_code_name}"
    )
    rq_text = " · ".join(f"RQ{index}" for index in item.research_question_indices)
    meta = "".join(
        f"<span>{escape(value)}</span>"
        for value in (
            _humanize(item.analytic_role) if item.analytic_role else "",
            rq_text,
            relationship,
        )
        if value
    )
    selection = (
        f'<p><strong>Why this belongs in the core:</strong> {escape(item.selection_reason)}</p>'
        if item.selection_reason
        else ""
    )
    return (
        f'<article class="knowledge-relationship"><h3>{escape(proposition)}</h3>'
        f'<p class="relationship-semantic-meta">{meta}</p>'
        f'<p class="muted">{escape(item.source_code_name)} → {escape(item.target_code_name)}</p>'
        f'<p>{item.candidate_passage_count} candidate passages across '
        f'{item.candidate_document_count} interviews were reviewed.</p>'
        '<div class="relationship-counts">'
        f'<span class="support">{counts["supporting"].passage_count} direct support'
        f'{_tip("direct support", "Passages that directly express the proposed relationship.")}</span>'
        f'<span class="qualify">{counts["qualifying"].passage_count} add a condition'
        f'{_tip("adds a condition", "Passages that narrow when or how the relationship applies.")}</span>'
        f'<span class="contradict">{counts["contradictory"].passage_count} point against'
        f'{_tip("points against", "Passages containing evidence that challenges or reverses the relationship.")}</span>'
        f'<span>{counts["unrelated"].passage_count} other reviewed'
        f'{_tip("other reviewed", "Candidate passages that did not address the relationship itself. This is the exact unlabeled remainder.")}</span></div>'
        f'{selection}'
        f'<a class="subdued-link" href="/public/example/relationships/{quote(item.relationship_id, safe="")}">Inspect the complete relationship audit →</a></article>'
    )


def render_public_relationship_evidence_audit(
    audit: RelationshipEvidenceAuditPackageRead,
    relationship_id: str,
) -> str:
    relationship = next(
        (item for item in audit.relationships if item.relationship_id == relationship_id),
        None,
    )
    if relationship is None:
        raise ValueError(f"Unknown relationship evidence audit: {relationship_id}")
    proposition = relationship.relationship_label or (
        f"{relationship.source_code_name} "
        f"{_humanize(relationship.relationship_type).lower()} "
        f"{relationship.target_code_name}"
    )
    rq_text = " · ".join(
        f"RQ{index}" for index in relationship.research_question_indices
    )
    disposition_labels = {
        "supporting": (
            "Direct support",
            "Passages whose substantive content directly instantiates the proposed link.",
        ),
        "qualifying": (
            "Adds a condition",
            "Passages that state a boundary, condition, or important variation in how the link applies.",
        ),
        "contradictory": (
            "Points against",
            "Passages that reverse, challenge, or materially undermine the proposed link.",
        ),
        "unrelated": (
            "Other reviewed",
            "Endpoint-code passages that were reviewed but did not address this relationship itself.",
        ),
    }
    sections = []
    for row in relationship.dispositions:
        label, explanation = disposition_labels[row.disposition]
        passages = "".join(
            f'<article class="audit-passage" id="{escape(item.passage_id, quote=True)}">'
            f'<p class="case-name">{escape(item.document_name)}'
            f'{" · " + escape(item.speaker) if item.speaker else ""}</p>'
            f'<blockquote>“{_render_emphasized_quote(item.quote_text, item.start_char, item.emphasis)}”</blockquote>'
            f'<a class="subdued-link" href="/public/example/cases/{quote(item.document_id, safe="")}">Open interviewee profile →</a>'
            '</article>'
            for item in row.passages
        )
        sections.append(
            f'<details class="disposition {row.disposition}">'
            f'<summary>{label} · {row.passage_count} passages across '
            f'{row.document_count} interviews {_tip(label, explanation)}</summary>'
            f'{passages or "<p>No passages received this disposition.</p>"}</details>'
        )
    semantic_meta = "".join(
        f"<span>{escape(value)}</span>"
        for value in (
            _humanize(relationship.analytic_role) if relationship.analytic_role else "",
            rq_text,
            _humanize(relationship.relationship_type),
        )
        if value
    )
    selection = (
        f'<p class="relationship-selection"><strong>Why this belongs in the core:</strong> {escape(relationship.selection_reason)}</p>'
        if relationship.selection_reason
        else ""
    )
    body = f"""{_nav(previous=('/public/example/knowledge', 'Cross-case knowledge'))}<p class="eyebrow">Audited analytic relationship</p><h1>{escape(proposition)}</h1><p class="relationship-semantic-meta">{semantic_meta}</p><p class="muted"><a href="/public/example/codes/{quote(relationship.source_code_id, safe='')}">{escape(relationship.source_code_name)}</a> → <a href="/public/example/codes/{quote(relationship.target_code_id, safe='')}">{escape(relationship.target_code_name)}</a></p>{selection}<p>This relationship was checked against all {relationship.candidate_passage_count} unique passages assigned to either endpoint code, spanning {relationship.candidate_document_count} interviews. A passage can receive more than one label when it contains mixed evidence—for example, direct support plus a condition or a countervailing point. “Other reviewed” is the exact remainder that received none of those labels.</p><div class="card stats"><span><strong>{relationship.supporting_passage_count}</strong> supporting passages</span><span><strong>{relationship.supporting_document_count}</strong> interviews with support</span><span><strong>{relationship.candidate_passage_count}</strong> candidate passages reviewed</span></div>{''.join(sections)}{_flow(('/public/example/knowledge', 'Cross-case knowledge'), ('/public/example/findings', 'Sourced findings'))}"""
    css = ".relationship-semantic-meta{display:flex;gap:7px;flex-wrap:wrap}.relationship-semantic-meta span{background:#eef2ff;border-radius:999px;padding:4px 9px;color:#3730a3;font-size:.86rem}.relationship-selection{background:#f8fafc;border-left:4px solid #6366f1;padding:10px 13px}.disposition{background:#fff;border:1px solid #dce2ec;border-radius:12px;padding:0;margin:14px 0}.disposition>summary{cursor:pointer;font-size:1.02rem;font-weight:800;padding:15px 17px}.disposition.supporting{border-left:5px solid #16a34a}.disposition.qualifying{border-left:5px solid #d97706}.disposition.contradictory{border-left:5px solid #dc2626}.audit-passage{border-top:1px solid #e2e8f0;padding:15px 18px;scroll-margin-top:24px}.audit-passage:target{outline:3px solid #f59e0b}.audit-passage blockquote{white-space:pre-wrap;margin:8px 0 10px}.evidence-emphasis{background:#fef08a;padding:0 .08em}.relationship-verb{color:#0f766e;font-size:.78em}.case-name{color:#536078;font-size:.88rem;font-weight:750;margin:0}"
    return _document(
        f"Relationship evidence audit — {BRAND}", body, extra_css=css
    )


def render_public_research_report(
    report: ResearchReportRead,
    *,
    report_in_walkthrough: bool = False,
    manuscript_available: bool = False,
) -> str:
    coverage = (
        "Complete report"
        if report.coverage == "complete"
        else "Partial report · "
        + ", ".join(f"RQ{item}" for item in report.included_rq_indexes)
        + f" of {report.total_research_questions}"
    )

    def block_html(block) -> str:
        references = "".join(
            f'<li><a href="{escape(item.href, quote=True)}">View source evidence</a><span>{escape(item.label)}</span></li>'
            for item in block.references
        )
        return (
            f'<article class="report-block {escape(block.role, quote=True)}">'
            f'<h3>{escape(block.heading)}</h3><p>{escape(block.text)}</p>'
            f'<details><summary>Evidence and analytic basis</summary><ul class="report-references">{references}</ul></details>'
            "</article>"
        )

    contents = ""
    if len(report.sections) > 1:
        contents = (
            '<nav class="report-contents" id="report-contents" '
            'aria-label="Research question contents"><h2>In this report</h2><ol>'
            + "".join(
                f'<li><a href="#rq-{section.rq_index}"><strong>RQ{section.rq_index}</strong> '
                f"{escape(section.question_text)}</a></li>"
                for section in report.sections
            )
            + "</ol></nav>"
        )

    section_fragments = []
    for position, section in enumerate(report.sections):
        next_section = (
            report.sections[position + 1]
            if position + 1 < len(report.sections)
            else None
        )
        section_navigation = ""
        if contents:
            next_link = (
                f'<a class="next" href="#rq-{next_section.rq_index}">'
                f"Next: Research question {next_section.rq_index} →</a>"
                if next_section is not None
                else ""
            )
            section_navigation = (
                '<nav class="report-section-nav" aria-label="Research question navigation">'
                '<a href="#report-contents">↑ Report contents</a>'
                f"{next_link}</nav>"
            )
        section_fragments.append(
            f'<section class="report-section" id="rq-{section.rq_index}">'
            f'<p class="eyebrow">Research question {section.rq_index}</p>'
            f"<h2>{escape(section.question_text)}</h2>"
            f'<div class="report-answer"><h3>{escape(section.answer.heading)}</h3>'
            f'<p>{escape(section.answer.text)}</p><ul class="report-references">'
            + "".join(
                f'<li><a href="{escape(item.href, quote=True)}">View source evidence</a>'
                f"<span>{escape(item.label)}</span></li>"
                for item in section.answer.references
            )
            + "</ul></div>"
            + "".join(block_html(block) for block in section.blocks)
            + section_navigation
            + "</section>"
        )
    sections = "".join(section_fragments)
    previous = (
        ("/public/example/research", "Research goal and corpus")
        if report_in_walkthrough
        else ("/public/example/cases", "Interviewee profiles")
    )
    following = (
        ("/public/example/paper", "Analysis paper")
        if manuscript_available
        else ("/public/example/matrix", "Code and evidence explorer")
        if report_in_walkthrough
        else ("/public/example/findings", "Sourced findings")
    )
    flow = _flow(previous, following)
    profile = report.analytic_goal.analytic_profile.replace("_", " ").title()
    category = report.analytic_goal.category_development.replace("_", " ").title()
    model_label = report.model_name.rsplit("/", 1)[-1]
    thinking = (
        f'<span><strong>{escape(report.reasoning_effort.title())}</strong> thinking level'
        + _tip(
            "thinking level",
            "The configured reasoning effort used for this report-generation call.",
        )
        + "</span>"
        if report.reasoning_effort is not None
        else ""
    )
    body = f"""{_nav(previous=previous if report_in_walkthrough else None)}<h1>Research report</h1><p class="badge">{escape(coverage)}</p><p>This report answers the loaded research questions using evidence-audited findings, case profiles, qualifications, and typed relationships. Open any basis item to inspect its source.</p><div class="card report-basis"><h2>Report basis</h2><div class="stats"><span><strong>{report.corpus_scope.document_count}</strong> interviews{_tip("interviews", "The English-language transcripts A02 through A26. A01 is the released German-language interview and is outside this comparator.")}</span><span><strong>{escape(profile)}</strong> approach</span><span><strong>{escape(category)}</strong> category development</span><span><strong>{escape(model_label)}</strong> generation model{_tip("generation model", "The configured model that selected and composed this report from the complete compact semantic catalog. Source identities, links, and rendering are validated deterministically.")}</span>{thinking}</div></div>{flow}{contents}{sections}{flow}"""
    css = ".report-contents{border:1px solid #dce2ec;border-radius:12px;background:#f8fafc;padding:16px 20px;margin:24px 0}.report-contents h2{font-size:1.05rem;margin:0 0 10px}.report-contents ol{margin:0;padding-left:24px}.report-contents li{margin:9px 0}.report-contents a{text-decoration:none}.report-contents strong{color:#3730a3;margin-right:5px}.report-section{scroll-margin-top:20px}.report-section-nav{display:flex;justify-content:space-between;gap:16px;border-top:1px solid #e2e8f0;margin:24px 0 36px;padding-top:16px}.report-section-nav a{text-decoration:none}.report-section-nav .next{margin-left:auto}.report-answer{border-left:5px solid #4f46e5;background:#f8faff;padding:18px 20px;margin:18px 0}.report-answer h3{margin-top:0}.report-block{border-top:1px solid #e2e8f0;padding:18px 0}.report-block h3{font-size:1.08rem}.report-references{display:grid;gap:9px;padding-left:0;list-style:none}.report-references li{display:grid;gap:3px;border-left:3px solid #c7d2fe;padding-left:11px}.report-references span{color:#536078;font-size:.91rem}"
    return _document(f"Research report — {BRAND}", body, extra_css=css)


def render_public_analysis_manuscript(
    manuscript: AnalysisManuscriptRead,
    *,
    historical_baseline: bool = False,
) -> str:
    """Render the frozen QC-only manuscript as a readable, source-steppable paper."""

    def citations(paragraph: ManuscriptParagraphRead) -> str:
        if not paragraph.citations:
            return ""
        links = "".join(
            f'<a href="#citation-{escape(item.alias, quote=True)}">'
            f"{escape(item.alias)}</a>"
            for item in paragraph.citations
        )
        return (
            '<p class="paper-citations"><span>Analytic basis</span>'
            f"{links}</p>"
        )

    def paragraphs(section: ManuscriptSectionRead) -> str:
        return "".join(
            f"<p>{escape(item.text)}</p>{citations(item)}{quotes(item)}"
            for item in section.paragraphs
        )

    def quotes(paragraph: ManuscriptParagraphRead) -> str:
        return "".join(
            '<figure class="paper-quote">'
            f"<blockquote>“{escape(item.quote_text)}”</blockquote>"
            "<figcaption>"
            f"{escape(item.speaker or item.document_name)} · "
            f'<a href="{escape(item.href, quote=True)}">{escape(item.document_name)}'
            " — open full source context</a></figcaption></figure>"
            for item in paragraph.quotes
        )

    def section_html(
        section: ManuscriptSectionRead, *, section_id: str, level: int = 2
    ) -> str:
        heading = f"h{level}"
        return (
            f'<section class="paper-section" id="{escape(section_id, quote=True)}">'
            f"<{heading}>{escape(section.heading)}</{heading}>"
            f"{paragraphs(section)}</section>"
        )

    contents = [
        ("abstract", "Abstract"),
        ("introduction", manuscript.introduction.heading),
        ("methods", manuscript.methods.heading),
        ("results", "Results"),
        ("discussion", manuscript.discussion.heading),
        ("limitations", manuscript.limitations.heading),
        ("conclusion", manuscript.conclusion.heading),
        ("analytic-appendix", "Source-linked analytic appendix"),
    ]
    contents_html = "".join(
        f'<li><a href="#{section_id}">{escape(label)}</a></li>'
        for section_id, label in contents
    )
    results = "".join(
        section_html(
            section,
            section_id=f"result-{index}",
            level=3,
        )
        for index, section in enumerate(manuscript.results, start=1)
    )
    appendix = "".join(
        '<article class="appendix-entry" '
        f'id="citation-{escape(item.alias, quote=True)}">'
        f'<h3><span>{escape(item.alias)}</span> {escape(item.label)}</h3>'
        f'<p><a href="{escape(item.href, quote=True)}">Open analytic source →</a></p>'
        "<details><summary>Open underlying interview evidence "
        f"({len(item.evidence_links)})</summary><ol>"
        + "".join(
            f'<li><a href="{escape(href, quote=True)}">'
            f"Source passage {index}</a></li>"
            for index, href in enumerate(item.evidence_links, start=1)
        )
        + "</ol></details></article>"
        for item in manuscript.appendix
    )
    model = manuscript.model_name.rsplit("/", 1)[-1]
    thinking = manuscript.reasoning_effort or "not recorded"
    if historical_baseline:
        revision_label = "Frozen pre-revision baseline"
        alternate = '<a href="/public/example/paper">View revised paper</a>'
        markdown_href = "/public/example/paper/baseline.md"
    elif manuscript.revision == "revised":
        revision_label = "Revised reader manuscript"
        alternate = '<a href="/public/example/paper/baseline">View frozen baseline</a>'
        markdown_href = "/public/example/paper.md"
    else:
        revision_label = "Source-audited analysis paper"
        alternate = ""
        markdown_href = "/public/example/paper.md"
    body = (
        f"{_nav(previous=('/public/example/report', 'Research report'))}"
        '<article class="paper">'
        f'<p class="eyebrow">{revision_label}</p>'
        f"<h1>{escape(manuscript.title)}</h1>"
        '<div class="paper-provenance"><span>Produced solely from frozen '
        f'{BRAND} outputs; the published human paper was withheld</span><span>{escape(model)} · '
        f"{escape(thinking)} thinking</span>"
        f'{alternate}<a href="{markdown_href}">Download Markdown</a></div>'
        '<nav class="paper-contents" aria-label="Paper contents"><h2>Contents</h2>'
        f"<ol>{contents_html}</ol></nav>"
        '<section class="paper-section abstract" id="abstract"><h2>Abstract</h2>'
        f"<p>{escape(manuscript.abstract.text)}</p>"
        f"{citations(manuscript.abstract)}"
        f"{quotes(manuscript.abstract)}"
        f'<p class="keywords"><strong>Keywords:</strong> {escape(", ".join(manuscript.keywords))}</p>'
        "</section>"
        f"{section_html(manuscript.introduction, section_id='introduction')}"
        f"{section_html(manuscript.methods, section_id='methods')}"
        '<section class="paper-section" id="results"><h2>Results</h2>'
        f"{results}</section>"
        f"{section_html(manuscript.discussion, section_id='discussion')}"
        f"{section_html(manuscript.limitations, section_id='limitations')}"
        f"{section_html(manuscript.conclusion, section_id='conclusion')}"
        '<section class="paper-section appendix" id="analytic-appendix">'
        "<h2>Source-linked analytic appendix</h2>"
        "<p>Each entry identifies the accepted analytic object cited in the "
        "paper and steps through to its underlying interview evidence.</p>"
        f'<details class="appendix-catalog"><summary>Open all {len(manuscript.appendix)} '
        f"analytic sources</summary>{appendix}</details></section></article>"
        f"{_flow(('/public/example/report', 'Research report'), ('/public/example/matrix', 'Code and evidence explorer'))}"
    )
    css = """
.paper{max-width:820px;margin:auto}.paper>h1{font:750 2.5rem/1.12 Georgia,serif;letter-spacing:-.025em;margin-bottom:16px}
.paper-provenance{display:flex;gap:10px 18px;flex-wrap:wrap;color:#536078;border-top:1px solid #dce2ec;border-bottom:1px solid #dce2ec;padding:12px 0}.paper-provenance a{margin-left:auto}
.paper-contents{background:#fff;border:1px solid #dce2ec;border-radius:12px;padding:18px 22px;margin:28px 0}.paper-contents h2{font-size:1.05rem;margin:0 0 9px}.paper-contents ol{columns:2;margin:0;padding-left:22px}.paper-contents li{break-inside:avoid;margin:6px 0}.paper-contents a{text-decoration:none}
.paper-section{border:0;border-radius:0;padding:0;margin:38px 0;background:transparent;scroll-margin-top:18px}.paper-section h2{font:750 1.75rem/1.2 Georgia,serif;border-bottom:2px solid #c7d2fe;padding-bottom:8px}.paper-section h3{font:730 1.28rem/1.25 Georgia,serif;margin-top:30px}.paper-section>p{font:17px/1.72 Georgia,serif;color:#263248}
.abstract{background:#fff;border-left:5px solid #4f46e5;padding:20px 24px}.abstract h2{margin-top:0}.keywords{font-size:.95rem!important;color:#536078!important}
.paper-citations{display:flex!important;gap:7px;align-items:center;flex-wrap:wrap;font:600 .78rem/1.4 system-ui!important;color:#64748b!important;margin-top:-7px}.paper-citations span{text-transform:uppercase;letter-spacing:.06em}.paper-citations a{background:#eef2ff;border-radius:999px;padding:3px 8px;text-decoration:none}
.paper-quote{margin:18px 0 25px;padding:15px 18px;border-left:4px solid #6366f1;background:#f8faff}.paper-quote blockquote{margin:0;font:italic 16px/1.65 Georgia,serif;color:#303c54}.paper-quote figcaption{margin-top:9px;color:#64748b;font-size:.84rem}.paper-quote figcaption a{font-weight:650}
.appendix-entry{background:#fff;border:1px solid #dce2ec;border-radius:10px;padding:14px 17px;margin:12px 0;scroll-margin-top:18px}.appendix-entry:target{outline:3px solid #a5b4fc}.appendix-entry h3{font:700 1rem/1.35 system-ui;margin:0}.appendix-entry h3 span{color:#4338ca;margin-right:5px}.appendix-entry p{margin:7px 0;font:inherit}.appendix-entry details{margin-top:7px}.appendix-entry summary{cursor:pointer;font-weight:700}.appendix-entry ol{columns:2}
.appendix-catalog>summary{cursor:pointer;background:#eef2ff;border:1px solid #c7d2fe;border-radius:9px;color:#3730a3;font-weight:800;padding:12px 15px}
@media print{body{background:#fff}.page-nav,.flow-nav,.paper-contents,.paper-provenance a{display:none}.paper{max-width:none}.paper-section{page-break-inside:auto}.appendix-entry{page-break-inside:avoid}}
"""
    return _document(manuscript.title, body, extra_css=css)


_AUDIT_CSS = """
.contents{border:1px solid #dce2ec;border-radius:12px;background:#f8fafc;padding:15px 18px;margin:20px 0}.contents h2{font-size:1rem;margin:0 0 8px}.contents ol{margin:0;padding-left:22px}.contents li{margin:6px 0}.contents a{text-decoration:none}.contents small{color:#64748b}.audit-controls{display:flex;gap:8px;margin-top:11px}.audit-controls button{border:1px solid #cbd5e1;background:#fff;border-radius:7px;color:#475569;padding:6px 9px;font:600 .82rem system-ui;cursor:pointer}.audit-card{border:1px solid #dce2ec;border-left:5px solid #4f46e5;border-radius:12px;padding:0 20px 20px;margin:18px 0;scroll-margin-top:20px}.audit-card>summary{list-style:none;cursor:pointer;padding:20px 0 14px}.audit-card>summary::-webkit-details-marker{display:none}.audit-heading{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:13px;align-items:start}.audit-index{display:inline-block;border-radius:999px;background:#eef2ff;color:#3730a3;padding:5px 10px;font-size:.82rem;font-weight:700;white-space:nowrap}.audit-title h2{margin:0;color:#172033;font-size:1.42rem;font-weight:720;line-height:1.32}.audit-occurrence{display:block;color:#536078;font-size:.88rem;margin-top:7px}.collapse-hint{color:#64748b;font-size:.82rem;white-space:nowrap}.audit-card:not([open]) .collapse-hint::before{content:'Expand'}.audit-card[open] .collapse-hint::before{content:'Collapse'}.audit-meta{border-top:1px solid #e2e8f0;margin-top:20px;padding-top:14px}.audit-meta-label{color:#536078;font-size:.88rem;margin:0 0 8px}.audit-stats,.disposition-counts{display:flex;gap:8px;flex-wrap:wrap}.audit-stat,.disposition-count{background:#f1f5f9;border-radius:7px;padding:6px 9px;color:#475569;font-size:.85rem}.audit-stat strong,.disposition-count strong{color:#172033}.disposition-count.other{background:#f8fafc;color:#64748b}.claim-universe{color:#64748b;font-size:.85rem;margin:10px 0 7px}.audit-meta h3{font-size:.92rem;margin:14px 0 8px}.atomic-claim{border-top:1px solid #e2e8f0;padding-top:18px;margin-top:18px}.atomic-claim h3{color:#243047;font-size:1.08rem;font-weight:650;line-height:1.42}.primary-claim{margin-top:4px}.claim-details{margin-top:12px}.exemplar-disclosure{margin:10px 0}.exemplar-disclosure>summary{cursor:pointer;color:#4f46e5;font-size:.9rem;font-weight:600}.exemplar-links{display:grid;gap:5px;margin:8px 0 0 14px}.exemplar-links a{color:#536078;font-size:.88rem;text-decoration:underline;text-decoration-color:#cbd5e1;text-underline-offset:3px}.code-links{display:flex;gap:8px;flex-wrap:wrap}.code-links a{background:#eef2ff;border-radius:999px;padding:5px 10px;text-decoration:none}.audit-quote{margin:12px 0;padding:13px 15px;border-left:4px solid #6366f1;background:#f8faff;white-space:pre-wrap;scroll-margin-top:24px}.audit-quote:target{outline:3px solid #f59e0b;outline-offset:3px}.audit-quote p{margin-top:0}.audit-quote footer{color:#536078;font-size:.9rem}.frequency-basis{border-left:4px solid #0f766e;background:#f0fdfa;padding:9px 12px}.all-evidence{margin:15px 0 0}.all-evidence a{color:#4f46e5;font-size:.9rem;font-weight:600}.disposition-section{border-top:1px solid #e2e8f0;padding-top:13px;margin-top:16px}.disposition-section>summary{cursor:pointer;font-weight:800}.multilabel-note{font-size:.88rem;color:#64748b}@media(max-width:600px){.audit-card{padding:0 15px 16px}.audit-heading{grid-template-columns:1fr}.audit-index{justify-self:start}.collapse-hint{justify-self:start}.audit-title h2{font-size:1.22rem}}
"""


_AUDIT_SCRIPT = """<script>document.querySelectorAll('[data-audit-action]').forEach(button=>button.addEventListener('click',()=>{const open=button.dataset.auditAction==='expand';document.querySelectorAll('details.audit-card').forEach(card=>card.open=open)}));</script>"""


_DISPOSITION_PRESENTATION = {
    "supporting": (
        "Direct support",
        "This passage directly supports the exact claim shown above.",
    ),
    "qualifying": (
        "Adds a condition",
        "This passage supports some of the claim but adds a condition, limit, or important nuance.",
    ),
    "contradictory": (
        "Points against",
        "This passage gives evidence against the claim or shows a case where it does not hold.",
    ),
    "unrelated": (
        "Other reviewed",
        "This passage entered the review pool because it was coded to the broader finding, but it does not address this exact sentence. Keeping the count shows that the full candidate pool was checked.",
    ),
}


def _disposition_count(claim, disposition: str) -> int:
    return next(
        row.passage_count
        for row in claim.dispositions
        if row.disposition == disposition
    )


def _audit_card_dom_id(proposition_id: str) -> str:
    return "audit-" + proposition_id.replace(":", "-")


def _render_audit_contents(audit: EvidenceAuditRead, *, kind: str) -> str:
    propositions = [
        item for item in audit.propositions if item.proposition_kind == kind
    ]
    singular = "Finding" if kind == "key_finding" else "Pattern"
    items = []
    for index, proposition in enumerate(propositions, start=1):
        primary = proposition.atomic_claims[0]
        supporting = next(
            row for row in primary.dispositions if row.disposition == "supporting"
        )
        items.append(
            f'<li><a href="#{_audit_card_dom_id(proposition.proposition_id)}">'
            f'{singular} {index}: {escape(primary.text)}</a> '
            f'<small>· {supporting.passage_count:,} supporting passages across '
            f'{supporting.document_count:,} interviews</small></li>'
        )
    return (
        f'<nav class="contents" aria-label="{singular} contents">'
        f'<h2>On this page</h2><ol>{"".join(items)}</ol><div class="audit-controls"><button type="button" data-audit-action="collapse">Collapse all</button><button type="button" data-audit-action="expand">Expand all</button></div></nav>'
    )


def _render_audit_cards(
    audit: EvidenceAuditRead, *, kind: str
) -> str:
    propositions = [
        item for item in audit.propositions if item.proposition_kind == kind
    ]
    cards = []
    for index, proposition in enumerate(propositions, start=1):
        label = "Finding" if kind == "key_finding" else "Cross-cutting pattern"
        audit_path = "/public/example/evidence-audit/" + quote(
            proposition.proposition_id, safe=""
        )
        code_links = "".join(
            f'<a href="/public/example/codes/{quote(code.code_id, safe="")}">{escape(code.code_name)} · {code.related_passage_count} passages</a>'
            for code in proposition.supporting_codes
        )
        claims = []
        primary_claim = proposition.atomic_claims[0]
        primary_support = next(
            row
            for row in primary_claim.dispositions
            if row.disposition == "supporting"
        )

        def render_claim_details(claim, *, primary: bool = False) -> str:
            counts = "".join(
                f'<span class="disposition-count{" other" if disposition == "unrelated" else ""}"><strong>{_disposition_count(claim, disposition):,}</strong> {escape(_DISPOSITION_PRESENTATION[disposition][0])}{_tip(_DISPOSITION_PRESENTATION[disposition][0], _DISPOSITION_PRESENTATION[disposition][1])}</span>'
                for disposition in _DISPOSITION_PRESENTATION
            )
            basis = ""
            if claim.corpus_frequency_wording and claim.corpus_basis:
                basis = (
                    '<p class="frequency-basis"><strong>Corpus basis for “'
                    + escape(claim.corpus_frequency_wording)
                    + '”:</strong> '
                    + escape(claim.corpus_basis)
                    + ".</p>"
                )
            exemplars = "".join(
                f'<a href="{audit_path}#{escape(_audit_passage_dom_id(claim.claim_id, "supporting", passage.passage_id), quote=True)}">Open full supporting passage {example_index} · {escape(passage.document_name)} →</a>'
                for example_index, passage in enumerate(
                    claim.selected_exemplars, start=1
                )
            )
            return (
                f'<div class="{"primary-claim" if primary else "claim-details"}">{basis}'
                f'<p class="claim-universe"><strong>{proposition.related_passage_count:,}</strong> candidate passages reviewed for this finding {_tip("candidate passages", "The complete, deduplicated passage pool assembled from this finding’s supporting codes plus any negative-case candidates. Every atomic claim inside the same finding is checked against this same pool.")}</p>'
                f'<div class="disposition-counts">{counts}</div>'
                f'<details class="exemplar-disclosure"><summary>{len(claim.selected_exemplars)} selected supporting passages</summary><div class="exemplar-links">{exemplars}</div></details></div>'
            )

        primary_details = render_claim_details(primary_claim, primary=True)
        for claim in proposition.atomic_claims[1:]:
            claims.append(
                f'<div class="atomic-claim"><h3>{escape(claim.text)}</h3>'
                f'{render_claim_details(claim)}</div>'
            )
        negative_stat = (
            f'<span class="audit-stat"><strong>{proposition.negative_case_passage_count:,}</strong> reached by negative-case review {_tip("negative-case review passages", "Passages added to or also present in the candidate pool because the analysis had identified them as possible conditions, exceptions, or counterexamples.")}</span>'
            if proposition.negative_case_passage_count
            else ""
        )
        cards.append(
            f'<details class="audit-card" id="{_audit_card_dom_id(proposition.proposition_id)}" open><summary class="audit-heading"><span class="audit-index">{label} {index}</span><span class="audit-title"><h2>{escape(primary_claim.text)}</h2><span class="audit-occurrence">{primary_support.passage_count:,} directly supporting passages across {primary_support.document_count:,} interviews</span></span><span class="collapse-hint" aria-hidden="true"></span></summary>{primary_details}'
            f'{"".join(claims)}<div class="audit-meta"><p class="audit-meta-label">Evidence basis and supporting codes</p>'
            f'<div class="audit-stats"><span class="audit-stat"><strong>{proposition.related_passage_count:,}</strong> candidate passages reviewed {_tip("candidate passages reviewed", "The deduplicated evidence pool used for every atomic claim in this finding. Different findings have different totals because they draw from different supporting codes and negative-case candidates.")}</span>'
            f'<span class="audit-stat"><strong>{proposition.coded_passage_count:,}</strong> reached through supporting codes {_tip("passages reached through supporting codes", "Unique passages assigned to one or more codes that the analysis linked to this finding.")}</span>'
            f'<span class="audit-stat"><strong>{proposition.related_document_count:,} of {proposition.corpus_document_count:,}</strong> interviews represented {_tip("interviews represented", "How many interview documents contributed at least one passage to this finding’s candidate pool.")}</span>{negative_stat}</div>'
            f'<h3>Supporting codes</h3><div class="code-links">{code_links}</div>'
            f'<p class="multilabel-note">Each atomic sentence is checked against the full candidate pool. A passage may both directly support a sentence and add a condition, so those labels can overlap. “Other reviewed” is the exact remainder that did not address that sentence.</p></div>'
            f'<p class="all-evidence"><a href="{audit_path}">View the complete evidence audit →</a></p></details>'
        )
    return "".join(cards)


def render_public_evidence_audit_detail(
    audit: EvidenceAuditRead, proposition_id: str
) -> str:
    proposition = next(
        (item for item in audit.propositions if item.proposition_id == proposition_id),
        None,
    )
    if proposition is None:
        raise ValueError(f"Unknown evidence-audit proposition: {proposition_id}")
    back_path = (
        "/public/example/findings"
        if proposition.proposition_kind == "key_finding"
        else "/public/example/insights"
    )
    claims = []
    for index, claim in enumerate(proposition.atomic_claims, start=1):
        groups = []
        for row in claim.dispositions:
            display_label, explanation = _DISPOSITION_PRESENTATION[row.disposition]
            passages = "".join(
                _render_audit_passage(
                    item,
                    anchor_id=_audit_passage_dom_id(
                        claim.claim_id, row.disposition, item.passage_id
                    ),
                )
                for item in row.passages
            )
            groups.append(
                '<details class="disposition-section">'
                f'<summary>{escape(display_label)} — {row.passage_count:,} passages across {row.document_count:,} interviews {_tip(display_label, explanation)}</summary>'
                f'{passages or "<p>No passages received this disposition.</p>"}</details>'
            )
        basis = (
            f'<p class="frequency-basis"><strong>Corpus basis for “{escape(claim.corpus_frequency_wording)}”:</strong> {escape(claim.corpus_basis or "")}</p>'
            if claim.corpus_frequency_wording
            else ""
        )
        claims.append(
            f'<section><h2>Claim {index}</h2><p class="takeaway">{escape(claim.text)}</p>{basis}{"".join(groups)}</section>'
        )
    body = (
        f'{_nav(previous=(back_path, "Back to analysis"))}<h1>Complete evidence audit</h1>'
        f'<p><strong>{proposition.related_passage_count:,} candidate passages</strong> across {proposition.related_document_count:,} of {proposition.corpus_document_count:,} interviews were reviewed for every claim below. {proposition.coded_passage_count:,} were reached through supporting codes'
        f'{f"; {proposition.negative_case_passage_count:,} were reached by negative-case review" if proposition.negative_case_passage_count else ""}. '
        f'Direct support, added conditions, and evidence pointing against a claim can overlap. “Other reviewed” is the exact remainder that did not address that claim.</p>{"".join(claims)}'
        f'{_flow((back_path, "Back to analysis"), None)}'
    )
    script = """<script>if(location.hash){const target=document.getElementById(decodeURIComponent(location.hash.slice(1)));if(target){const group=target.closest('details');if(group)group.open=true;requestAnimationFrame(()=>target.scrollIntoView({block:'center'}))}}</script>"""
    return _document(
        f"Evidence audit — {BRAND}", body, extra_css=_AUDIT_CSS, script=script
    )


def _render_sourced_sections(writeup: SourcedWriteupRead) -> str:
    citations = {citation.marker: citation for citation in writeup.citations}
    sections = []
    for section in writeup.sections:
        quotes = []
        for index, group in enumerate(section.citation_groups, start=1):
            group_citations = [citations[marker] for marker in group if marker in citations]
            if not group_citations:
                continue
            first = group_citations[0]
            linked_codes = ", ".join(
                dict.fromkeys(citation.code_name for citation in group_citations)
            )
            quotes.append(
                f"""<details class="supporting"><summary>Supporting excerpt {index} · {escape(first.document_name)} {_tip('supporting excerpt', 'An exact interview passage selected as direct support for this finding. It is evidence, not a frequency estimate.')}</summary><blockquote>“{escape(first.quote_text)}”</blockquote><p class="muted">Linked code: {escape(linked_codes)}</p></details>"""
            )
        sections.append(
            f"""<section><h2>{escape(section.heading)}</h2>{_takeaway(section.text)}{''.join(quotes)}</section>"""
        )
    return "".join(sections)


def _takeaway(text: str) -> str:
    first, separator, remainder = text.partition(". ")
    if not separator:
        return f'<p class="takeaway"><strong>• {escape(text)}</strong></p>'
    return (
        f'<p class="takeaway"><strong>• {escape(first)}.</strong> '
        f"{escape(remainder)}</p>"
    )


def _render_goal(writeup: SourcedWriteupRead) -> str:
    goal = writeup.analytic_goal
    if goal is None:
        return f"""<section class="context"><h2>Research goal</h2><p>{escape(writeup.analytic_goal_statement)}</p></section>"""
    questions = "".join(f"<li>{escape(item)}</li>" for item in goal.research_questions)
    outputs = "".join(
        f"<li>{escape(_humanize(item))}</li>" for item in goal.requested_outputs
    )
    focus = (
        f"<h3>Interpretive focus {_tip('interpretive focus', 'The distinctions and variation the analysis was instructed to preserve.')}</h3><p>{escape(goal.interpretive_focus)}</p>"
        if goal.interpretive_focus
        else ""
    )
    limits = ""
    if goal.non_claims:
        items = "".join(f"<li>{escape(item)}</li>" for item in goal.non_claims)
        limits = f"<h3>Corpus boundaries {_tip('corpus boundaries', 'Specific source material or inference types outside this analysis.')}</h3><ul>{items}</ul>"
    return f"""<section class="context"><h2>Research goal</h2><p class="source"><strong>Source:</strong> These are faithful plain-language restatements of the study's published RQ1–RQ3. The same frozen questions governed the {BRAND} run and the researcher comparison.</p><h3>Research questions {_tip('research questions', 'The questions the analysis was required to answer. They were frozen before coding began.')}</h3><ol>{questions}</ol><h3>Analysis configuration</h3><dl class="definition-list"><dt>Approach {_tip('approach', 'Qualitative content analysis systematically organizes source material into categories while preserving meaning and context.')}</dt><dd>{escape(_humanize(goal.analytic_profile))}</dd><dt>Category development {_tip('category development', 'Hybrid means the interview guide supplied initial areas of interest while the analysis could add or refine categories from the interviews.')}</dt><dd>{escape(_humanize(goal.category_development))}</dd><dt>Intended use {_tip('intended use', 'Descriptive mapping organizes what participants said, including variation and relationships, without treating the analysis as a causal experiment.')}</dt><dd>{escape(_humanize(goal.intended_use))}</dd></dl><h3>Requested outputs {_tip('requested outputs', 'The analytic products the run was instructed to generate.')}</h3><ul class="tags">{outputs}</ul>{focus}{limits}</section>"""


def _render_scope(writeup: SourcedWriteupRead) -> str:
    scope = writeup.corpus_scope
    rows = [("Documents", f"{scope.document_count:,}", "The interview transcripts included in this analysis.")]
    rows.extend(
        (label, value, explanation)
        for label, value, explanation in (
            ("Phenomenon", scope.phenomenon, "The experience or topic the study examines."),
            ("Participants", scope.population, "The cases represented in the loaded interview corpus."),
            ("Sampling frame", scope.sampling_frame, "The source collection from which the analyzed interviews were selected."),
        )
        if value
    )
    details = "".join(
        f"<dt>{escape(label)} {_tip(label, explanation)}</dt><dd>{escape(value)}</dd>"
        for label, value, explanation in rows
    )
    lists = ""
    for heading, items, explanation in (
        ("Included", scope.inclusion_criteria, "Rules defining which released interviews entered the analysis."),
        ("Excluded", scope.exclusion_criteria, "Rules defining which source material remained outside the analysis."),
    ):
        if items:
            rendered = "".join(f"<li>{escape(item)}</li>" for item in items)
            lists += f"<h3>{heading} {_tip(heading, explanation)}</h3><ul>{rendered}</ul>"
    return f"""<section class="context"><h2>Corpus scope</h2><dl class="definition-list">{details}</dl>{lists}</section>"""


def _render_pattern_card(pattern, code_names: dict[str, str]) -> str:
    names = [code_names.get(code_id, code_id) for code_id in pattern.code_ids]
    code_links = "".join(
        f'<a href="/public/example/codes/{quote(code_id, safe="")}">{escape(code_names.get(code_id, code_id))}</a>'
        for code_id in pattern.code_ids
    )
    if pattern.pattern_kind == "consensus_code":
        label = "Broadly represented topic"
        label_help = (
            "A code found in many interview documents. This measures interview "
            "coverage, not participant agreement."
        )
        summary = (
            f'“{names[0]}” appears in {pattern.count} of {pattern.total} interviews.'
        )
        explanation = (
            "At least one passage in each counted interview received this code. "
            "It does not mean every participant agreed with one position."
        )
    elif pattern.pattern_kind == "divergent_code":
        label = "Less common topic"
        label_help = (
            "A code found in a smaller subset of interview documents. It may mark "
            "a subgroup, exception, or narrower issue; the count alone does not decide which."
        )
        summary = (
            f'“{names[0]}” appears in {pattern.count} of {pattern.total} interviews.'
        )
        explanation = (
            "This is interview coverage only. Inspect the linked code evidence to "
            "understand why the topic is less widely represented."
        )
    elif pattern.pattern_kind == "code_co_occurrence":
        label = "Topics present in the same interviews"
        label_help = (
            "Two codes both appear somewhere in the same interview document. This "
            "does not by itself mean they occur in the same passage or have a causal link."
        )
        summary = (
            f'“{names[0]}” and “{names[1]}” both appear in '
            f"{pattern.count} of {pattern.total} interviews."
        )
        explanation = (
            "This is document-level co-presence. Open either code to inspect the "
            "passages before interpreting the connection."
        )
    elif pattern.pattern_kind == "perspective_consensus":
        label = "Convergent perspective"
        label_help = (
            "An analytic summary of a position the cross-interview analysis treated "
            "as convergent. It is not a count of participants who explicitly endorsed it."
        )
        summary = pattern.summary.removeprefix(
            "Participants converge on the position: "
        )
        explanation = (
            "This is an interpretive cross-interview statement, not a prevalence estimate."
        )
    elif pattern.pattern_kind == "perspective_divergence":
        label = "Divergent perspective"
        label_help = (
            "An analytic summary of a position that differs from or complicates a "
            "broader pattern. It is not a count of dissenting participants."
        )
        summary = pattern.summary.removeprefix(
            "Participants diverge on the position: "
        )
        explanation = (
            "This identifies meaningful variation; it does not imply a quantified split."
        )
    else:
        label = _humanize(pattern.pattern_kind)
        label_help = "A descriptive pattern recorded across the analyzed interviews."
        summary = pattern.summary
        explanation = "Counts refer only to the loaded corpus."
    occurrence = (
        "Prominence is not quantified; this is one recorded interpretive pattern."
        if pattern.pattern_kind in {"perspective_consensus", "perspective_divergence"}
        else f"Occurrence: {pattern.count:,} of {pattern.total:,} interviews."
    )
    return (
        f'<article class="insight"><span class="badge">{escape(label)}{_tip(label, label_help)}</span>'
        f'<p class="insight-summary">{escape(summary)}</p>'
        f'<p class="occurrence">{escape(occurrence)}</p>'
        f'<p class="pattern-explanation">{escape(explanation)}</p>'
        f'<div class="code-links">{code_links}</div></article>'
    )


def render_public_insights(
    features: PublicAnalysisFeaturesRead, audit: EvidenceAuditRead | None = None
) -> str:
    code_names = {node.code_id: node.name for node in features.code_nodes}
    patterns_by_kind: dict[str, list] = {}
    for pattern in features.patterns:
        patterns_by_kind.setdefault(pattern.pattern_kind, []).append(pattern)
    pattern_group_labels = {
        "consensus_code": "Broadly represented topics",
        "divergent_code": "Less common topics",
        "code_co_occurrence": "Topics present in the same interviews",
        "perspective_consensus": "Convergent perspectives",
        "perspective_divergence": "Divergent perspectives",
    }
    pattern_groups = []
    pattern_contents = []
    for pattern_kind, patterns in patterns_by_kind.items():
        group_id = "patterns-" + pattern_kind.replace("_", "-")
        group_label = pattern_group_labels.get(pattern_kind, _humanize(pattern_kind))
        pattern_contents.append(
            f'<li><a href="#{group_id}">{escape(group_label)}</a> '
            f'<small>· {len(patterns):,} patterns</small></li>'
        )
        pattern_groups.append(
            f'<details class="pattern-group" id="{group_id}" open><summary><h3>{escape(group_label)} · {len(patterns):,}</h3></summary>'
            f'<div class="insight-grid">{"".join(_render_pattern_card(pattern, code_names) for pattern in patterns)}</div></details>'
        )
    negative_cards = []
    for case in features.negative_cases:
        excerpts = "".join(
            f'<details class="supporting"><summary>Contrary excerpt {index}</summary><blockquote>“{escape(excerpt)}”</blockquote></details>'
            for index, excerpt in enumerate(case.supporting_excerpts, start=1)
        )
        target_claims = "".join(
            f'<p class="target-claim"><span>Interpretation being limited</span>{escape(target.text)}</p>'
            for target in case.target_claims
        )
        negative_cards.append(
            f"""<article class="negative" id="negative-{escape(case.claim_id, quote=True)}"><h3>{escape(code_names.get(case.code_ids[0], case.code_ids[0]) if case.code_ids else 'Interpretive limit')}</h3><p class="occurrence"><strong>{case.passage_count:,}</strong> contrary passage across <strong>{case.document_count:,}</strong> interview</p>{target_claims}<p class="insight-summary">{escape(case.text)}</p><div class="code-links">{''.join(f'<a href="/public/example/codes/{quote(code_id, safe="")}">Inspect {escape(code_names.get(code_id, code_id))} evidence</a>' for code_id in case.code_ids)}</div>{excerpts}</article>"""
        )
    audited_patterns = (
        '<section id="cross-cutting-patterns"><h2>Cross-cutting patterns</h2><p>A cross-cutting pattern connects ideas that recur across multiple findings or different parts of the codebook. For example, “conditional openness” connects commitments to access and transparency with privacy, copyright, and disciplinary constraints. These are broader interpretations, not simple frequency labels; each sentence is audited against its complete candidate evidence pool in the same way as a finding.</p>'
        + _render_audit_contents(audit, kind="cross_cutting_pattern")
        + _render_audit_cards(audit, kind="cross_cutting_pattern")
        + "</section>"
        if audit is not None
        else ""
    )
    page_contents = f'<nav class="contents" aria-label="Advanced insights contents"><h2>On this page</h2><ol><li><a href="#cross-cutting-patterns">Cross-cutting patterns</a> <small>· {len([item for item in audit.propositions if item.proposition_kind == "cross_cutting_pattern"]) if audit else 0}</small></li><li><a href="#code-level-limits">Limits on specific code interpretations</a> <small>· {len(features.negative_cases)}</small></li><li><a href="#observed-patterns">Observed corpus patterns</a> <small>· {len(features.patterns)}</small></li><li><a href="#relationships">Relationships and pathways</a> <small>· {len(features.code_relationships)} analytic links</small></li></ol></nav>'
    body = f"""{_nav(previous=('/public/example/findings', 'Sourced findings'))}<h1>Advanced insights</h1><p>These are additional ways to inspect the completed analysis: broad patterns across the corpus, evidence that narrows a specific interpretation, and proposed links among concepts.</p>{page_contents}<div class="card stats"><span><strong>{features.total_claims:,}</strong> grounded claims {_tip('grounded claims', 'Analytic statements linked to source evidence or to a recorded analytic object.')}</span><span><strong>{len(features.patterns):,}</strong> observed patterns {_tip('observed patterns', 'Descriptive regularities such as code prevalence, divergence, and co-occurrence within the analyzed interviews.')}</span><span><strong>{len(features.negative_cases):,}</strong> counterexamples or limits {_tip('counterexamples or limits', 'Interview evidence that points in another direction or narrows how broadly a specific code-level interpretation should be read.')}</span><span><strong>{len(features.code_relationships):,}</strong> analytic relationships {_tip('analytic relationships', 'Proposed links between analytic concepts or codes, with their recorded explanation.')}</span></div>{audited_patterns}<section id="code-level-limits"><h2>Limits on specific code interpretations {_tip('limits on specific code interpretations', 'Each item below targets the named code-level claim. These five items do not target the cross-cutting patterns above, so they are grouped by the interpretation they actually limit.')}</h2><p>These counterexamples belong to specific code-level interpretations rather than to the cross-cutting patterns above. Each card names the interpretation it limits and its exact contrary-passage count.</p>{''.join(negative_cards)}</section><section id="observed-patterns"><h2>Observed corpus patterns {_tip('observed corpus patterns', 'Programmatically accounted patterns across the loaded corpus. Counts describe this corpus, not an external population.')}</h2><nav class="contents" aria-label="Observed pattern types"><h3>Pattern types</h3><ol>{''.join(pattern_contents)}</ol></nav>{''.join(pattern_groups)}</section><section id="relationships"><h2>Relationships and pathways</h2><p>Compare proposed links between analytic concepts with links among people, institutions, objects, and practices mentioned in the interviews. Each view keeps its explanation and evidence available for inspection.</p><a class="primary" href="/public/example/graphs">Explore relationships and pathways</a></section>{_flow(('/public/example/findings', 'Sourced findings'), ('/public/example/graphs', 'Relationships and pathways'))}"""
    css = _AUDIT_CSS + ".insight-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:12px}.pattern-group{scroll-margin-top:20px;border-top:1px solid #e2e8f0;margin-top:18px;padding-top:8px}.pattern-group>summary{cursor:pointer}.pattern-group>summary h3{display:inline-block;margin:10px 0}.insight{margin:0}.insight-summary{font-size:1.03rem;line-height:1.48;margin:11px 0}.pattern-explanation{color:#536078;font-size:.93rem;margin:8px 0 12px}.negative{border:1px solid #fecaca;border-left:5px solid #dc2626;border-radius:10px;padding:18px;margin:14px 0}.negative h3{margin:0 0 6px}.occurrence{color:#536078;font-size:.9rem}.target-claim{background:#fff7ed;border-radius:8px;padding:10px 12px}.target-claim span{display:block;color:#9a3412;font-size:.78rem;font-weight:700;text-transform:uppercase;letter-spacing:.04em;margin-bottom:4px}.primary{background:#4f46e5;color:#fff;border-color:#4f46e5}"
    return _document(
        f"Advanced insights — {BRAND}",
        body,
        extra_css=css,
        script=_AUDIT_SCRIPT,
    )


def render_public_graphs(
    features: PublicAnalysisFeaturesRead,
    *,
    comparison_available: bool,
    relationship_audit: RelationshipEvidenceAuditPackageRead | None = None,
) -> str:
    next_step = (
        ("/public/example/comparison", "Researcher comparison")
        if comparison_available
        else None
    )
    code_names = {node.code_id: node.name for node in features.code_nodes}
    code_counts = {
        node.code_id: node.application_count for node in features.code_nodes
    }
    audited_relationships = {
        item.relationship_id: item
        for item in (relationship_audit.relationships if relationship_audit else [])
    }
    entity_names = {node.entity_id: node.name for node in features.entity_nodes}
    code_relationships = "".join(
        _relationship_card(
            card_id=f"relationship-{edge.edge_id}",
            source_id=edge.source_id,
            source=code_names.get(edge.source_id, edge.source_id),
            relationship=edge.relationship_type,
            proposition=edge.relationship_label,
            analytic_role=edge.analytic_role,
            research_question_indices=edge.research_question_indices,
            selection_reason=edge.selection_reason,
            target_id=edge.target_id,
            target=code_names.get(edge.target_id, edge.target_id),
            explanation=edge.explanation,
            evidence_excerpts=edge.evidence_excerpts,
            conditions=edge.conditions,
            consequences=edge.consequences,
            strength=edge.strength,
            source_count=code_counts.get(edge.source_id),
            target_count=code_counts.get(edge.target_id),
            source_evidence_count=(
                audited_relationships[edge.edge_id].supporting_passage_count
                if edge.edge_id in audited_relationships
                else edge.source_evidence_count
            ),
            source_document_count=(
                audited_relationships[edge.edge_id].supporting_document_count
                if edge.edge_id in audited_relationships
                else edge.source_document_count
            ),
            source_audited=edge.edge_id in audited_relationships,
            disposition_counts=(
                {
                    row.disposition: row.passage_count
                    for row in audited_relationships[edge.edge_id].dispositions
                }
                if edge.edge_id in audited_relationships
                else None
            ),
            audit_href=(
                f'/public/example/relationships/{quote(edge.edge_id, safe="")}'
                if edge.edge_id in audited_relationships
                else None
            ),
        )
        for edge in features.code_relationships
    )
    entity_relationships = "".join(
        _relationship_card(
            card_id=None,
            source_id=None,
            source=entity_names.get(edge.source_id, edge.source_id),
            relationship=edge.relationship_type,
            target_id=None,
            target=entity_names.get(edge.target_id, edge.target_id),
            explanation=edge.explanation,
            evidence_excerpts=edge.evidence_excerpts,
            conditions=edge.conditions,
            consequences=edge.consequences,
            strength=edge.strength,
            source_evidence_count=edge.source_evidence_count,
            source_document_count=edge.source_document_count,
        )
        for edge in features.entity_relationships
    )
    relationship_types: dict[str, int] = {}
    linked_code_ids: set[str] = set()
    for edge in features.code_relationships:
        relationship_types[edge.relationship_type] = (
            relationship_types.get(edge.relationship_type, 0) + 1
        )
        linked_code_ids.update((edge.source_id, edge.target_id))
    type_tags = "".join(
        f'<li>{escape(_humanize(name))} · {count}</li>'
        for name, count in relationship_types.items()
    )
    relationship_overview = f'<div class="relationship-overview"><p><strong>{len(features.code_relationships)}</strong> audited core links across <strong>{len(linked_code_ids)}</strong> analytic codes {_tip("audited core links", "The non-redundant explanatory relationships selected for the declared research questions. Every link passed a complete two-endpoint source audit; 321 more local or redundant catalog relationships remain outside this default view.")}</p><ul class="tags">{type_tags}</ul></div>'
    legacy_targets = "".join(
        f'<aside class="legacy-reference-target" id="relationship-{escape(item.relationship_id, quote=True)}"><strong>Earlier report relationship reference</strong><p>{escape(item.source_code_name)} {_humanize(item.relationship_type).lower()} {escape(item.target_code_name)}. The report retains this original reference; the audited semantic core below is the current relationship view.</p></aside>'
        for item in features.legacy_relationship_references
    )
    body = f"""{_nav(previous=('/public/example/insights', 'Advanced insights'))}<h1>Relationships and mechanisms</h1><p>Use these views to understand mechanisms, qualifications, tensions, and contextual variation—not merely which topics appeared together. Counterexamples remain beside the specific interpretations they limit on the Advanced insights page rather than being duplicated here.</p>{legacy_targets}<nav class="contents" aria-label="Relationship views contents"><h2>On this page</h2><ol><li><a href="#analytic-relationships" data-view-link="codes">Analytic relationships</a> <small>· {len(features.code_relationships)} audited core links across {len(linked_code_ids)} codes</small></li><li><a href="#entity-pathways" data-view-link="entities">Concept and mechanism map</a> <small>· {len(features.entity_nodes)} selected research-setting concepts and {len(features.entity_relationships)} source-linked pathways</small></li></ol></nav><div class="graph-tabs" role="tablist" aria-label="Relationship views"><button class="active" data-view="codes" role="tab" aria-selected="true">Analytic relationships {_tip('analytic relationships', 'Audited links between analytic codes. The network shows the topology; the evidence list below remains the complete review surface.')}</button><button data-view="entities" role="tab" aria-selected="false">Concept and mechanism map {_tip('concept and mechanism map', 'A curated map of recurring actors, infrastructure, research objects, practices, and constraints. It is not an exhaustive named-entity inventory.')}</button></div><section class="view-panel" data-panel="codes" id="analytic-relationships"><h2>How analytic concepts connect</h2><p class="muted">The network shows the 35 source-audited relationships selected as the non-redundant explanatory core for RQ1–RQ3. Every arrow is annotated with its relationship family; arrow color identifies analytic role. Filters reduce visual density but never remove annotations from relationships that remain visible. Labels do not imply frequency or causal proof.</p><div class="analytic-role-legend" aria-label="Analytic role colors"><span class="mechanism">Mechanism</span><span class="qualification">Qualification</span><span class="tension">Tension</span><span class="contextual-variation">Contextual variation</span></div><div class="graph-tools"><label for="analytic-graph-search">Find a concept</label><input id="analytic-graph-search" type="search" placeholder="Search analytic codes"><label for="analytic-rq-filter">Research question</label><select id="analytic-rq-filter"><option value="">All RQs</option><option value="1">RQ1</option><option value="2">RQ2</option><option value="3">RQ3</option></select><label for="analytic-role-filter">Analytic role</label><select id="analytic-role-filter"><option value="">All roles</option><option value="mechanism">Mechanism</option><option value="qualification">Qualification</option><option value="tension">Tension</option><option value="contextual_variation">Contextual variation</option></select><button id="analytic-fit" type="button">Fit network</button><span id="analytic-graph-count" class="muted"></span></div><div class="analytic-graph-workspace"><div id="analytic-graph" aria-label="Interactive analytic relationship network"><p id="analytic-loading">Loading audited relationships…</p></div><aside id="analytic-graph-detail" aria-live="polite"><h3 id="analytic-detail-title">Select a concept or relationship</h3><p id="analytic-detail-kind" class="badge">Network guide</p><div id="analytic-detail-content"><p>Concepts are analytic codes. Arrows are audited semantic relationships. The inspector shows their role, research-question relevance, source coverage, qualifications, and counterevidence.</p></div></aside></div><p class="graph-fallback-link"><a href="/public/example/knowledge#audited-relationships">Compare all audited relationships in one list →</a></p>{relationship_overview}<h2>Complete relationship evidence</h2><div class="relationship-list">{code_relationships or '<p>No analytic code relationships were generated.</p>'}</div></section><section class="view-panel" data-panel="entities" id="entity-pathways" hidden><h2>How the research setting connects</h2><p class="muted">This curated graph distills recurring, explanatory connections among actors, institutions, infrastructure, research objects, practices, and constraints. It is a concept-and-mechanism map rather than a comprehensive named-entity inventory. Every pathway is linked to exact interview passages.</p><div class="graph-tools"><label for="graph-search">Find a concept</label><input id="graph-search" type="search" placeholder="Search research-setting concepts"><button id="fit" type="button">Fit map</button><span id="graph-count" class="muted"></span></div><div id="graph" aria-label="Interactive concept and mechanism map"><p id="loading">Loading concept and mechanism map…</p></div><aside id="graph-detail" hidden><button id="close-detail" type="button" aria-label="Close graph details">×</button><h2 id="detail-title"></h2><p id="detail-type" class="badge"></p><p id="detail-text"></p></aside><h2>Complete pathway evidence</h2><div class="relationship-list">{entity_relationships or '<p>No concept pathways were generated.</p>'}</div></section>{_flow(('/public/example/insights', 'Advanced insights'), next_step)}"""
    css = _AUDIT_CSS + "main{max-width:1440px}.graph-tabs{display:flex;gap:7px;overflow-x:auto;margin:20px 0}.graph-tabs>button,.graph-tools button{flex:0 0 auto;border:1px solid #cbd3df;background:#fff;border-radius:9px;padding:9px 12px;font:700 14px system-ui;cursor:pointer}.graph-tabs>button.active{background:#4f46e5;color:#fff;border-color:#4f46e5}.view-panel{margin-top:12px;scroll-margin-top:20px}.relationship-overview{background:#f8fafc;border:1px solid #dce2ec;border-radius:11px;padding:12px 15px;margin:14px 0}.relationship-overview p{margin:0 0 8px}.relationship-list{display:grid;gap:18px}.relationship-card{border:1px solid #dce2ec;border-radius:14px;padding:20px;background:#fbfcff}.relationship-proposition{display:grid;grid-template-columns:minmax(0,1fr) minmax(130px,220px) minmax(0,1fr);gap:12px;align-items:center}.relationship-node{display:block;background:#eef2ff;color:#312e81;border-radius:9px;padding:10px 12px;font-weight:600;text-decoration:none}.relationship-node small{display:block;color:#536078;font-size:.78rem;font-weight:500;margin-top:3px}.relationship-verb{text-align:center;color:#0f766e;font-size:.9rem;font-weight:700}.relationship-occurrence{color:#536078;font-size:.88rem;margin:13px 0}.relationship-evidence-label{color:#536078;font-size:.82rem;text-transform:uppercase;letter-spacing:.04em;margin:18px 0 4px}.relationship-evidence{font-size:1.02rem;line-height:1.5;margin:0 0 8px}.relationship-analysis{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:14px 0}.relationship-analysis section{background:#fff;border:1px solid #dce2ec;border-radius:10px;padding:13px}.relationship-analysis h3{font-size:.9rem;margin:0 0 7px}.relationship-analysis ul{margin:0;padding-left:20px}.relationship-analysis li{margin:5px 0;line-height:1.4}.relationship-sources{margin:12px 0}.relationship-sources summary{cursor:pointer;font-weight:700}.relationship-sources blockquote{margin:9px 0;padding:10px 13px;border-left:3px solid #818cf8;background:#fff;line-height:1.45}.strength{display:block;color:#536078;font-size:.88rem;margin-top:10px}.analytic-role-legend{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}.analytic-role-legend span{border-left:5px solid;border-radius:6px;background:#f8fafc;padding:5px 9px;font-size:.84rem;font-weight:700}.analytic-role-legend .mechanism{border-color:#2563eb}.analytic-role-legend .qualification{border-color:#d97706}.analytic-role-legend .tension{border-color:#dc2626}.analytic-role-legend .contextual-variation{border-color:#7c3aed}.graph-tools{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:12px 0}.graph-tools input{padding:9px 11px;border:1px solid #aab5c5;border-radius:9px;font:inherit}.analytic-graph-workspace{display:grid;grid-template-columns:minmax(0,1fr) 330px;gap:14px;align-items:start}#analytic-graph{min-height:760px;background:#fff;border:1px solid #dce2ec;border-radius:14px;position:relative;overflow:hidden}#analytic-loading,#loading{padding:22px;color:#536078}#analytic-graph-detail{min-height:260px;background:#f8fafc;border:1px solid #dce2ec;border-radius:14px;padding:18px;position:sticky;top:18px}#analytic-graph-detail h3{font-size:1.12rem;margin:0 0 8px;color:#172033}#analytic-detail-content h4{font-size:.78rem;text-transform:uppercase;letter-spacing:.045em;color:#536078;margin:18px 0 6px}#analytic-detail-content p{line-height:1.48;margin:7px 0}#analytic-detail-content ul{padding-left:20px;margin:6px 0}#analytic-detail-content li{line-height:1.4;margin:5px 0}.disposition-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;margin:10px 0}.disposition-grid span{background:#fff;border:1px solid #dce2ec;border-radius:8px;padding:8px;font-size:.84rem}.graph-fallback-link{margin:10px 0 22px}#graph{height:700px;background:#fff;border:1px solid #dce2ec;border-radius:14px;position:relative;overflow:hidden}#graph-detail{position:fixed;right:22px;top:120px;width:min(420px,calc(100vw - 32px));max-height:70vh;overflow:auto;background:#fff;border:1px solid #cbd3df;border-radius:14px;padding:20px;white-space:pre-wrap;box-shadow:0 18px 50px #17203333;z-index:30}#close-detail{float:right;border:0;background:transparent;font-size:1.6rem;cursor:pointer}@media(max-width:700px){.relationship-proposition,.relationship-analysis{grid-template-columns:1fr}.relationship-verb{text-align:left}.relationship-verb::after{content:' →'}#graph{height:520px}#graph-detail{right:16px;top:90px}}"
    css += ".legacy-reference-target{display:none;scroll-margin-top:24px}.legacy-reference-target:target{display:block;background:#fff7ed;border:1px solid #fdba74;border-left:5px solid #f97316;border-radius:10px;padding:14px 16px}.legacy-reference-target:target p{margin-bottom:0}.graph-tools select{padding:9px 11px;border:1px solid #aab5c5;border-radius:9px;background:#fff;font:inherit}.relationship-title{font-size:1.28rem;line-height:1.35;margin:0 0 8px;color:#172033}.relationship-semantic-meta{display:flex;gap:7px;flex-wrap:wrap;margin:7px 0 14px}.relationship-semantic-meta span{background:#eef2ff;color:#3730a3;border-radius:999px;padding:4px 9px;font-size:.84rem}.relationship-counts{display:flex;gap:7px;flex-wrap:wrap;margin:10px 0}.relationship-counts span{background:#f1f5f9;border-radius:999px;padding:4px 9px;font-size:.84rem}.relationship-counts .support{background:#dcfce7;color:#166534}.relationship-counts .qualify{background:#fef3c7;color:#92400e}.relationship-counts .contradict{background:#fee2e2;color:#991b1b}.relationship-selection{background:#fff;border-left:4px solid #6366f1;padding:9px 12px}.analytic-meta{display:flex;gap:6px;flex-wrap:wrap;margin:9px 0}.analytic-meta span{background:#eef2ff;border-radius:999px;padding:4px 8px;font-size:.8rem;color:#3730a3}"
    head = '<script src="/public/assets/cytoscape-3.30.4.min.js"></script>'
    script = """<script>
const tabs=[...document.querySelectorAll('.graph-tabs>button')];
const panels=[...document.querySelectorAll('.view-panel')];
const entityCount=document.getElementById('graph-count');
const entityDetail=document.getElementById('graph-detail');
let features=null,entityCy=null,analyticCy=null,current='codes';

function addText(parent,tag,text,className){const element=document.createElement(tag);element.textContent=text;if(className)element.className=className;parent.appendChild(element);return element}
function addList(parent,title,items){if(!items.length)return;addText(parent,'h4',title);const list=document.createElement('ul');items.forEach(item=>addText(list,'li',item));parent.appendChild(list)}
function showAnalyticDetail(data){
  const title=document.getElementById('analytic-detail-title');
  const kind=document.getElementById('analytic-detail-kind');
  const content=document.getElementById('analytic-detail-content');
  content.replaceChildren();
  if(data.kind==='analytic code'){
    title.textContent=data.label;kind.textContent='Analytic code';
    addText(content,'p',data.positionCount+' cross-case positions across '+data.caseCount+' interviews.');
    const link=addText(content,'a','Open every coded passage →');link.href=data.href;
    return;
  }
  title.textContent=data.proposition;
  kind.textContent='Audited relationship';
  const meta=document.createElement('div');meta.className='analytic-meta';
  [data.role.replaceAll('_',' '),data.rqs.map(value=>'RQ'+value).join(' · '),data.label].filter(Boolean).forEach(value=>addText(meta,'span',value));content.appendChild(meta);
  addText(content,'p',data.sourceLabel+' → '+data.targetLabel,'muted');
  addText(content,'p',data.supportingPassageCount+' directly supporting passages across '+data.supportingDocumentCount+' interviews, from '+data.candidatePassageCount+' candidate passages reviewed.');
  const dispositionGrid=document.createElement('div');dispositionGrid.className='disposition-grid';
  const dispositionNames={supporting:'Direct support',qualifying:'Adds a condition',contradictory:'Points against',unrelated:'Other reviewed'};
  data.dispositions.forEach(item=>addText(dispositionGrid,'span',item.passage_count+' '+dispositionNames[item.disposition]));content.appendChild(dispositionGrid);
  addText(content,'p','A passage may both support the relationship and add a condition. “Other reviewed” is the exact remainder that did neither and did not point against it.');
  if(data.selectionReason){addText(content,'h4','Why this belongs in the core');addText(content,'p',data.selectionReason)}
  addList(content,'Why this link was proposed',data.evidenceSummaries);
  addList(content,'When it applies',data.conditions);
  addList(content,'What follows',data.consequences);
  const link=addText(content,'a','Open the complete evidence audit →');link.href=data.auditHref;
}
function analyticPositions(graph){
  const neighbors=new Map(graph.nodes.map(node=>[node.node_id,new Set()]));
  const outgoing=new Map(graph.nodes.map(node=>[node.node_id,[]]));
  const incoming=new Map(graph.nodes.map(node=>[node.node_id,0]));
  graph.edges.forEach(edge=>{neighbors.get(edge.source_id).add(edge.target_id);neighbors.get(edge.target_id).add(edge.source_id);outgoing.get(edge.source_id).push(edge.target_id);incoming.set(edge.target_id,incoming.get(edge.target_id)+1)});
  const labels=new Map(graph.nodes.map(node=>[node.node_id,node.label]));
  const unseen=new Set(graph.nodes.map(node=>node.node_id));const components=[];
  while(unseen.size){const first=[...unseen].sort((a,b)=>labels.get(a).localeCompare(labels.get(b)))[0];const pending=[first],component=[];unseen.delete(first);while(pending.length){const id=pending.pop();component.push(id);[...neighbors.get(id)].sort().forEach(next=>{if(unseen.delete(next))pending.push(next)})}components.push(component)}
  components.sort((a,b)=>a.map(id=>labels.get(id)).sort()[0].localeCompare(b.map(id=>labels.get(id)).sort()[0]));
  const positions={};let yCursor=70;
  components.forEach(component=>{
    const roots=component.filter(id=>incoming.get(id)===0).sort((a,b)=>labels.get(a).localeCompare(labels.get(b)));
    const queue=(roots.length?roots:[component.slice().sort((a,b)=>labels.get(a).localeCompare(labels.get(b)))[0]]).map(id=>[id,0]);const depths=new Map();
    while(queue.length){const [id,depth]=queue.shift();if(depths.has(id)&&depths.get(id)<=depth)continue;depths.set(id,depth);outgoing.get(id).filter(next=>component.includes(next)).forEach(next=>queue.push([next,depth+1]))}
    component.forEach(id=>{if(!depths.has(id))depths.set(id,0)});
    const levels=new Map();component.forEach(id=>{const depth=depths.get(id);if(!levels.has(depth))levels.set(depth,[]);levels.get(depth).push(id)});
    const maxAtLevel=Math.max(...[...levels.values()].map(ids=>ids.length));const bandHeight=Math.max(110,maxAtLevel*100);
    levels.forEach((ids,depth)=>{ids.sort((a,b)=>labels.get(a).localeCompare(labels.get(b)));ids.forEach((id,index)=>{positions[id]={x:145+depth*330,y:yCursor+index*100}})});
    yCursor+=bandHeight+45;
  });
  return {positions,height:Math.max(760,yCursor+20)};
}
function fitAnalytic(){if(analyticCy)analyticCy.fit(undefined,45)}
function renderAnalyticGraph(graph){
  const loading=document.getElementById('analytic-loading');
  document.getElementById('analytic-graph-count').textContent=graph.node_count+' analytic codes · '+graph.edge_count+' audited relationships · '+graph.component_count+' disconnected groups';
  if(!graph.canvas_renderable){loading.textContent='The network exceeds the '+graph.canvas_node_limit+'-concept or '+graph.canvas_edge_limit+'-relationship display limit. Use the complete evidence list below; no relationships were omitted from it.';return}
  const layout=analyticPositions(graph);const container=document.getElementById('analytic-graph');container.style.height=Math.min(900,Math.max(760,layout.height))+'px';
  const nodeLabels=new Map(graph.nodes.map(node=>[node.node_id,node.label]));
  const nodes=graph.nodes.map(node=>({data:{id:node.node_id,label:node.label,kind:'analytic code',positionCount:node.position_count,caseCount:node.case_count,href:node.code_href},position:layout.positions[node.node_id]}));
  const outgoingLabelIndex=new Map();
  const edges=graph.edges.map(edge=>{const index=outgoingLabelIndex.get(edge.source_id)||0;outgoingLabelIndex.set(edge.source_id,index+1);return {data:{id:edge.edge_id,source:edge.source_id,target:edge.target_id,label:edge.relationship_label,labelOffset:58+(index*34),proposition:edge.proposition,role:edge.analytic_role||'',rqs:edge.research_question_indices,selectionReason:edge.selection_reason,kind:'audited relationship',sourceLabel:nodeLabels.get(edge.source_id),targetLabel:nodeLabels.get(edge.target_id),evidenceSummaries:edge.evidence_summaries,conditions:edge.conditions,consequences:edge.consequences,candidatePassageCount:edge.candidate_passage_count,supportingPassageCount:edge.supporting_passage_count,supportingDocumentCount:edge.supporting_document_count,dispositions:edge.dispositions,auditHref:edge.audit_href}}});
  analyticCy=cytoscape({container,elements:[...nodes,...edges],style:[{selector:'node',style:{'shape':'round-rectangle','background-color':'#eef2ff','border-color':'#4f46e5','border-width':2,'label':'data(label)','color':'#172033','font-size':12,'font-weight':700,'text-wrap':'wrap','text-max-width':178,'text-valign':'center','text-halign':'center','width':210,'height':76,'padding':8}},{selector:'edge',style:{'width':3,'line-color':'#64748b','target-arrow-color':'#64748b','target-arrow-shape':'triangle','curve-style':'bezier','control-point-step-size':58,'source-label':'data(label)','source-text-offset':'data(labelOffset)','source-text-rotation':'autorotate','font-size':10,'font-weight':700,'color':'#0f766e','text-background-color':'#ffffff','text-background-opacity':1,'text-background-padding':3}},{selector:'edge[role = "mechanism"]',style:{'line-color':'#2563eb','target-arrow-color':'#2563eb'}},{selector:'edge[role = "qualification"]',style:{'line-color':'#d97706','target-arrow-color':'#d97706'}},{selector:'edge[role = "tension"]',style:{'line-color':'#dc2626','target-arrow-color':'#dc2626'}},{selector:'edge[role = "contextual_variation"]',style:{'line-color':'#7c3aed','target-arrow-color':'#7c3aed'}},{selector:'.dimmed',style:{'opacity':.13}},{selector:':selected',style:{'background-color':'#ccfbf1','border-color':'#0f766e','line-color':'#0f766e','target-arrow-color':'#0f766e'}}],layout:{name:'preset',fit:false,animate:false}});
  analyticCy.on('tap','node,edge',event=>showAnalyticDetail({...event.target.data()}));
  analyticCy.on('tap',event=>{if(event.target===analyticCy){applyAnalyticFilters();document.getElementById('analytic-detail-title').textContent='Select a concept or relationship';document.getElementById('analytic-detail-kind').textContent='Network guide';const content=document.getElementById('analytic-detail-content');content.replaceChildren();addText(content,'p','Concepts are analytic codes. Arrows are proposed relationships whose supporting, qualifying, contradictory, and other reviewed passages were audited against the source corpus.')}});
  loading.remove();applyAnalyticFilters();
}
function applyAnalyticFilters(){
  if(!analyticCy)return;
  const rq=document.getElementById('analytic-rq-filter').value;
  const role=document.getElementById('analytic-role-filter').value;
  const visibleNodes=new Set();let visibleEdges=0;
  analyticCy.edges().forEach(edge=>{const show=(!rq||edge.data('rqs').map(String).includes(rq))&&(!role||edge.data('role')===role);edge.style('display',show?'element':'none');if(show){visibleEdges+=1;visibleNodes.add(edge.data('source'));visibleNodes.add(edge.data('target'))}});
  analyticCy.nodes().forEach(node=>node.style('display',visibleNodes.has(node.id())?'element':'none'));
  document.getElementById('analytic-graph-count').textContent=visibleNodes.size+' analytic codes · '+visibleEdges+' audited relationships';
  fitAnalytic();
}
function showEntityDetail(data){document.getElementById('detail-title').textContent=data.label||'Relationship';document.getElementById('detail-type').textContent=data.kind||'';document.getElementById('detail-text').textContent=[data.detail,data.meta].filter(Boolean).join('\\n\\n');entityDetail.hidden=false}
function fitEntity(){if(entityCy)entityCy.fit(undefined,35)}
function shortEdgeLabel(type){return ({socialize_and_enable_open_practices:'enables practice',provide_formal_information_and_access_pathways:'provides access',can_require_or_encourage_deposit_of_materials:'requires deposit',finance_or_mandate_open_access_under_uneven_conditions:'funds or mandates',serves_as_a_repository_platform_for_data_code_and_materials:'hosts materials',require_restricted_or_transformed_sharing_arrangements:'restricts sharing',are_perceived_as_differently_positioned_for_open_practice:'differs by field'})[type]||type.replaceAll('_',' ')}
function renderEntityMap(){
  if(entityCy||!features)return;
  const connected=new Set(features.entity_relationships.flatMap(x=>[x.source_id,x.target_id]));
  const nodes=features.entity_nodes.filter(x=>connected.has(x.entity_id)).map(x=>({data:{id:x.entity_id,label:x.name.length>34?x.name.slice(0,31)+'…':x.name,fullLabel:x.name,kind:x.entity_type,detail:x.description||'Select a connected arrow to inspect the recorded relationship.',meta:''}}));
  const edges=features.entity_relationships.map(x=>({data:{id:x.edge_id,source:x.source_id,target:x.target_id,label:shortEdgeLabel(x.relationship_type),fullLabel:x.relationship_type.replaceAll('_',' '),kind:'source-linked pathway',detail:x.explanation,meta:x.source_evidence_count+' exact passages across '+x.source_document_count+' interviews',evidence:x.evidence_excerpts}}));
  entityCy=cytoscape({
    container:document.getElementById('graph'),
    elements:[...nodes,...edges],
    style:[
      {selector:'node',style:{'shape':'round-rectangle','background-color':'#eef2ff','border-color':'#4f46e5','border-width':2,'label':'data(label)','color':'#172033','font-size':12,'font-weight':700,'text-wrap':'wrap','text-max-width':145,'text-valign':'center','text-halign':'center','width':170,'height':72,'padding':8}},
      {selector:'edge',style:{'width':3,'line-color':'#94a3b8','target-arrow-color':'#64748b','target-arrow-shape':'triangle','curve-style':'bezier','label':'data(label)','font-size':9,'color':'#334155','text-rotation':'autorotate','text-background-color':'#ffffff','text-background-opacity':.95,'text-background-padding':3,'text-margin-y':-7}},
      {selector:':selected',style:{'background-color':'#ccfbf1','border-color':'#0f766e','line-color':'#0f766e','target-arrow-color':'#0f766e'}}
    ],
    layout:{name:'breadthfirst',directed:true,padding:55,spacingFactor:1.35,avoidOverlap:true,animate:false}
  });
  entityCy.on('tap','node,edge',event=>{const data={...event.target.data()};if(data.fullLabel)data.label=data.fullLabel;if(data.evidence?.length)data.detail+='\\n\\nSelected source passages:\\n'+data.evidence.slice(0,3).map((x,i)=>(i+1)+'. '+x).join('\\n\\n');showEntityDetail(data)});
  entityCount.textContent=nodes.length+' selected research-setting concepts · '+edges.length+' source-linked pathways';
  document.getElementById('loading').remove();
  fitEntity()
}
function switchView(view){current=view;tabs.forEach(tab=>{const active=tab.dataset.view===view;tab.classList.toggle('active',active);tab.setAttribute('aria-selected',String(active))});panels.forEach(panel=>panel.hidden=panel.dataset.panel!==view);if(view==='entities'){renderEntityMap();requestAnimationFrame(()=>{entityCy&&entityCy.resize();fitEntity()})}else requestAnimationFrame(()=>{analyticCy&&analyticCy.resize();fitAnalytic()})}
tabs.forEach(tab=>tab.addEventListener('click',()=>switchView(tab.dataset.view)));
document.getElementById('analytic-fit').addEventListener('click',fitAnalytic);
document.getElementById('analytic-rq-filter').addEventListener('change',applyAnalyticFilters);
document.getElementById('analytic-role-filter').addEventListener('change',applyAnalyticFilters);
document.getElementById('fit').addEventListener('click',fitEntity);
document.getElementById('close-detail').addEventListener('click',()=>entityDetail.hidden=true);
document.getElementById('analytic-graph-search').addEventListener('input',event=>{if(!analyticCy)return;const query=event.target.value.trim().toLowerCase();const matching=new Set();analyticCy.nodes().forEach(node=>{if(!query||String(node.data('label')).toLowerCase().includes(query))matching.add(node.id())});analyticCy.nodes().forEach(node=>node.toggleClass('dimmed',Boolean(query)&&!matching.has(node.id())));analyticCy.edges().forEach(edge=>edge.toggleClass('dimmed',Boolean(query)&&!matching.has(edge.data('source'))&&!matching.has(edge.data('target'))))});
document.getElementById('graph-search').addEventListener('input',event=>{if(!entityCy)return;const query=event.target.value.trim().toLowerCase();entityCy.nodes().forEach(node=>{const matches=!query||String(node.data('fullLabel')).toLowerCase().includes(query);node.style('opacity',matches?1:.15)});entityCy.edges().style('opacity',query?.15:1)});
document.querySelectorAll('[data-view-link]').forEach(link=>link.addEventListener('click',event=>{event.preventDefault();switchView(link.dataset.viewLink);history.replaceState(null,'',link.getAttribute('href'));requestAnimationFrame(()=>document.querySelector(link.getAttribute('href')).scrollIntoView({block:'start'}))}));
fetch('/public/example/data/analytic-relationship-graph').then(response=>{if(!response.ok)throw new Error('Audited relationships could not be loaded.');return response.json()}).then(renderAnalyticGraph).catch(error=>{document.getElementById('analytic-loading').textContent=error.message+' The complete evidence list remains available below.'});
fetch('/public/example/data/features').then(response=>{if(!response.ok)throw new Error('Concept and mechanism map could not be loaded.');return response.json()}).then(data=>{features=data;if(current==='entities')renderEntityMap()}).catch(error=>{document.getElementById('loading').textContent=error.message});
</script>"""
    return _document(
        f"Relationships and tensions — {BRAND}",
        body,
        extra_css=css,
        head=head,
        script=script,
    )


def _relationship_card(
    *,
    card_id: str | None,
    source_id: str | None,
    source: str,
    relationship: str,
    target_id: str | None,
    target: str,
    explanation: str,
    evidence_excerpts: list[str],
    conditions: list[str],
    consequences: list[str],
    strength: float | None,
    proposition: str = "",
    analytic_role: str | None = None,
    research_question_indices: list[int] | None = None,
    selection_reason: str = "",
    source_count: int | None = None,
    target_count: int | None = None,
    source_evidence_count: int = 0,
    source_document_count: int = 0,
    source_audited: bool = False,
    disposition_counts: dict[str, int] | None = None,
    audit_href: str | None = None,
) -> str:
    readable_relationship = _humanize(relationship)
    rq_values = research_question_indices or []
    confidence = (
        f'<span class="strength">Relationship confidence: {strength:.2f}'
        + _tip(
            "relationship confidence",
            "A model-recorded confidence score from 0 to 1 for this proposed link. It is not a count of participants or passages, and it does not measure causal effect.",
        )
        + "</span>"
        if strength is not None
        else ""
    )
    source_content = escape(source)
    target_content = escape(target)
    if source_count is not None:
        source_content += (
            f'<small>{source_count:,} coded passages</small>'
        )
    if target_count is not None:
        target_content += (
            f'<small>{target_count:,} coded passages</small>'
        )
    source_node = (
        f'<a class="relationship-node" href="/public/example/codes/{quote(source_id, safe="")}">{source_content}</a>'
        if source_id
        else f'<span class="relationship-node">{source_content}</span>'
    )
    target_node = (
        f'<a class="relationship-node" href="/public/example/codes/{quote(target_id, safe="")}">{target_content}</a>'
        if target_id
        else f'<span class="relationship-node">{target_content}</span>'
    )
    occurrence = (
        f'<p class="relationship-occurrence"><strong>{source_evidence_count:,}</strong> source-bound supporting passages across <strong>{source_document_count:,}</strong> interviews</p>'
        if source_audited or source_evidence_count
        else '<p class="relationship-occurrence"><strong>Occurrence not yet source-audited.</strong> '
        + f'{len(evidence_excerpts):,} model-selected evidence summaries are recorded, but endpoint code counts and model confidence are not prominence measures.'
        + _tip(
            "relationship occurrence",
            "A valid occurrence count requires exact source-bound passages and distinct interview identities that support this particular relationship. The current legacy relationship record does not yet retain those anchors.",
        )
        + "</p>"
    )
    disposition_summary = ""
    if disposition_counts is not None:
        disposition_summary = (
            '<div class="relationship-counts">'
            f'<span class="support">{disposition_counts.get("supporting", 0)} direct support</span>'
            f'<span class="qualify">{disposition_counts.get("qualifying", 0)} add a condition</span>'
            f'<span class="contradict">{disposition_counts.get("contradictory", 0)} point against</span>'
            f'<span>{disposition_counts.get("unrelated", 0)} other reviewed</span>'
            '</div>'
        )
    audit_link = (
        f'<p><a class="subdued-link" href="{escape(audit_href, quote=True)}">Inspect supporting, qualifying, contradictory, and other reviewed passages →</a></p>'
        if audit_href
        else ""
    )
    analysis_sections = []
    for heading, help_text, items in (
        (
            "When this relationship applies",
            "Conditions the analysis recorded as shaping or limiting this relationship.",
            conditions,
        ),
        (
            "What follows",
            "Consequences or implications the analysis associated with this relationship.",
            consequences,
        ),
    ):
        if items:
            analysis_sections.append(
                f'<section><h3>{heading}{_tip(heading, help_text)}</h3><ul>'
                + "".join(f"<li>{escape(item)}</li>" for item in items)
                + "</ul></section>"
            )
    source_details = (
        '<details class="relationship-sources"><summary>Evidence selected by the relationship analysis '
        + _tip(
            "relationship evidence",
            "Source-grounded excerpts recorded by the semantic relationship stage. Open either linked concept above to inspect the complete coded-evidence collection.",
        )
        + "</summary>"
        + "".join(f"<blockquote>{escape(item)}</blockquote>" for item in evidence_excerpts)
        + "</details>"
        if evidence_excerpts
        else ""
    )
    card_identity = f' id="{escape(card_id, quote=True)}"' if card_id else ""
    title = (
        f'<h3 class="relationship-title">{escape(proposition)}</h3>'
        if proposition
        else ""
    )
    semantic_meta = ""
    if analytic_role or rq_values:
        role = _humanize(analytic_role) if analytic_role else ""
        rq_text = " · ".join(f"RQ{index}" for index in rq_values)
        semantic_meta = (
            '<p class="relationship-semantic-meta">'
            + (f'<span>{escape(role)}</span>' if role else "")
            + (f'<span>{escape(rq_text)}</span>' if rq_text else "")
            + f'<span>{escape(readable_relationship)}</span>'
            + '</p>'
        )
    selection = (
        f'<p class="relationship-selection"><strong>Why this belongs in the core:</strong> {escape(selection_reason)}</p>'
        if selection_reason
        else ""
    )
    return (
        f'<article class="relationship-card"{card_identity}>{title}{semantic_meta}<div class="relationship-proposition">'
        f'{source_node}'
        f'<span class="relationship-verb">{escape(readable_relationship)}</span>'
        f'{target_node}</div>'
        f'{occurrence}{disposition_summary}'
        f'<p class="relationship-evidence-label">Why the analysis proposed this link</p>'
        f'<p class="relationship-evidence">{escape(explanation)}</p>'
        f'<div class="relationship-analysis">{"".join(analysis_sections)}</div>'
        f'{selection}{source_details}{audit_link}{confidence}</article>'
    )


def render_public_comparison(comparison: PublicOpenScienceComparisonRead) -> str:
    dimension_explanations = {
        "goal_fit": "How directly the analysis answers the declared research questions and intended use.",
        "evidence_fidelity": "How accurately claims reflect their cited source evidence.",
        "contextual_interpretive_adequacy": "How well the analysis preserves context, ambiguity, conditions, and variation.",
        "analytic_coherence": "How clearly codes, propositions, and interpretations fit together.",
        "coverage_disconfirmation": "How well the analysis covers relevant variation and addresses evidence that challenges broad findings.",
        "utility_contribution": "How useful and informative the analysis is for the stated research purpose.",
        "transparency_reproducibility": "How inspectable the analytic structure, evidence, and decisions are.",
        "boundary_discipline": "How consistently the analysis stays within the supplied corpus and declared scope.",
    }
    rows = "".join(
        f"""<tr><th>{escape(_humanize(row.dimension))} {_tip(row.dimension, dimension_explanations[row.dimension])}</th><td class="result {row.terra_result}">{escape(_comparison_result(row.terra_result))}</td><td class="result {row.gemini_result}">{escape(_comparison_result(row.gemini_result))}</td></tr>"""
        for row in comparison.dimensions
    )
    methods = "".join(f"<li>{escape(item)}</li>" for item in comparison.method)
    questions = "".join(
        f"<li>{escape(question)}</li>" for question in comparison.research_questions
    )
    judge_cards = "".join(
        f"""<article><h3>{escape(judge.judge_name)} judge {_tip(judge.judge_name, 'A blind evaluation model that saw anonymous, identically formatted analyses rather than their origins.')}</h3><p><strong>{judge.presentations}</strong> order-balanced presentations · <strong>{len(judge.controls_passed)}</strong> controls passed</p><p class="winner">Overall: {escape(_comparison_result(judge.overall_result))}</p></article>"""
        for judge in comparison.judges
    )
    overall_summary = " ".join(
        f"{judge.judge_name} judged the overall result as "
        f"{_comparison_result(judge.overall_result).lower()}."
        for judge in comparison.judges
    )
    side_by_side = _render_comparison_answers(comparison)
    body = f"""{_nav(previous=('/public/example/graphs', 'Relationships and tensions'))}<h1>Compare with the original researcher analysis</h1><p>The same interview corpus and research questions were used to compare the study author's coding with independently generated {BRAND}. Both were converted into the same anonymous output format before judging.</p><section><h2>Comparison result</h2><div class="judge-grid">{judge_cards}</div><p><strong>{escape(overall_summary)}</strong></p><div class="table-shell"><table><thead><tr><th>Quality dimension</th><th>gpt-5.6-terra</th><th>Gemini</th></tr></thead><tbody>{rows}</tbody></table></div></section><section><h2>How the comparison worked {_tip('comparison method', 'The comparison hid which analysis came from the researcher and which came from the system until all judgments and controls were complete.')}</h2><ol>{methods}</ol></section><section><h2>Shared research questions</h2><ol>{questions}</ol></section>{side_by_side}{_flow(('/public/example/graphs', 'Relationships and tensions'), None)}"""
    css = ".judge-grid,.comparison-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.judge-grid article{border:1px solid #dce2ec;border-radius:12px;padding:16px}.winner{color:#065f46;background:#d1fae5;padding:9px;border-radius:8px}.table-shell{overflow:auto}table{border-collapse:collapse;width:100%}th,td{text-align:left;border-bottom:1px solid #dce2ec;padding:11px}.result.super_analysis{color:#065f46;font-weight:800}.result.mixed,.result.tie{color:#92400e;font-weight:750}.comparison-column{background:#fff;border:1px solid #dce2ec;border-radius:12px;padding:18px}.proposition{border-top:1px solid #e5e7eb;padding:11px 0}.proposition:first-of-type{border-top:0}@media(max-width:700px){.judge-grid,.comparison-grid{grid-template-columns:1fr}}"
    return _document(
        f"Researcher comparison — {BRAND}", body, extra_css=css
    )


def render_public_qualitative_comparison(
    comparison: QualitativeManuscriptComparison,
) -> str:
    """Render the order-balanced, qualitative-analysis-only paper comparison."""

    def result(value: str) -> str:
        return {
            "system": BRAND,
            "human": "Researcher analysis",
            "tie": "Tie",
            "tradeoff": "Stable tradeoff",
            "mixed": "Order-sensitive",
        }[value]

    dimensions = [
        dimension
        for dimension in comparison.judges[0].dimension_results
    ]
    rows = "".join(
        "<tr><th>"
        + escape(_humanize(dimension.value))
        + "</th>"
        + "".join(
            f'<td class="result {escape(judge.dimension_results[dimension])}">'
            f"{escape(result(judge.dimension_results[dimension]))}</td>"
            for judge in comparison.judges
        )
        + "</tr>"
        for dimension in dimensions
    )
    judge_headers = "".join(
        f"<th>{escape(judge.model_name.rsplit('/', 1)[-1])}</th>"
        for judge in comparison.judges
    )
    judge_cards = "".join(
        "<article><h3>"
        + escape(judge.model_name.rsplit("/", 1)[-1])
        + "</h3><p>"
        + escape(judge.reasoning_effort.title())
        + " thinking · "
        + str(len(judge.presentations))
        + " candidate orders · "
        + str(len(judge.controls_passed))
        + " controls passed</p><p class=\"comparison-verdict\">Overall: "
        + escape(result(judge.overall_result))
        + "</p></article>"
        for judge in comparison.judges
    )
    overall_summary = " ".join(
        (
            f"{judge.model_name.rsplit('/', 1)[-1]} was order-sensitive overall."
            if judge.overall_result == "mixed"
            else f"{judge.model_name.rsplit('/', 1)[-1]} found a stable tradeoff "
            "with no single overall winner."
            if judge.overall_result == "tradeoff"
            else f"{judge.model_name.rsplit('/', 1)[-1]} found an overall tie."
            if judge.overall_result == "tie"
            else f"{judge.model_name.rsplit('/', 1)[-1]} preferred "
            f"{result(judge.overall_result)} overall."
        )
        for judge in comparison.judges
    )

    def rq_rows(analysis: NormalizedQualitativeAnalysis, rq_id: str) -> str:
        answer = next(
            item
            for item in analysis.answers_by_research_question
            if item.research_question_id == rq_id
        )
        return "".join(
            '<article class="comparison-proposition">'
            f"<p>{escape(item.text)}</p>"
            "<details><summary>"
            f"{len(item.evidence_quotes)} source quotation"
            f"{'' if len(item.evidence_quotes) == 1 else 's'}"
            "</summary>"
            + "".join(
                f"<blockquote>“{escape(quote.quote_text)}”"
                f"<footer>{escape(quote.participant_id)}</footer></blockquote>"
                for quote in item.evidence_quotes
            )
            + "</details></article>"
            for item in answer.propositions
        )

    side_by_side = ""
    for index, question in enumerate(comparison.research_questions, start=1):
        rq_id = f"RQ{index}"
        side_by_side += (
            f'<section id="{rq_id.lower()}"><h2>{rq_id}: {escape(question)}</h2>'
            '<div class="comparison-grid"><div><h3>'
            + BRAND
            + "</h3>"
            + rq_rows(comparison.system_analysis, rq_id)
            + "</div><div><h3>Researcher analysis</h3>"
            + rq_rows(comparison.human_analysis, rq_id)
            + "</div></div></section>"
        )
    scope = "".join(f"<li>{escape(item)}</li>" for item in comparison.shared_scope)
    excluded = "".join(
        f"<li>{escape(item)}</li>" for item in comparison.excluded_advantages
    )
    scorecard_protocol = all(
        judge.protocol == "independent_scorecards_v2" for judge in comparison.judges
    )
    method_note = (
        "Each anonymous analysis was rated independently before a separate blind "
        "adjudication compared the two scorecards in both candidate orders."
        if scorecard_protocol
        else "The anonymous analyses were compared directly in both candidate orders."
    )
    body = (
        f"{_nav(previous=('/public/example/graphs', 'Relationships and tensions'))}"
        "<h1>Compare the two qualitative analyses</h1>"
        "<p>This comparison asks a narrow question: how do the two interview-based "
        "analyses answer the same research questions when they are placed in the same "
        "anonymous format?</p>"
        '<section><h2>What was compared</h2><div class="comparison-scope">'
        f"<div><h3>Shared scope</h3><ul>{scope}</ul></div>"
        f"<div><h3>Excluded from judging</h3><ul>{excluded}</ul></div></div></section>"
        '<section><h2>Blind-review result</h2><p class="comparison-summary">'
        + escape(overall_summary)
        + " "
        + escape(method_note)
        + " “Stable tradeoff” means both orders found the same split of strengths "
        "without one overall winner. “Order-sensitive” means the preferred origin "
        "changed when A and B were swapped; those cells are not treated as wins.</p>"
        f'<div class="judge-grid">{judge_cards}</div>'
        '<div class="table-shell"><table><thead><tr><th>Quality dimension</th>'
        f"{judge_headers}</tr></thead><tbody>{rows}</tbody></table></div>"
        f"<p>{escape(comparison.bounded_conclusion)}</p></section>"
        '<nav class="paper-contents" aria-label="Comparison contents"><h2>Compare by research question</h2>'
        "<ol>"
        + "".join(
            f'<li><a href="#rq{index}">RQ{index}</a></li>'
            for index in range(1, 4)
        )
        + "</ol></nav>"
        + side_by_side
        + f"{_flow(('/public/example/graphs', 'Relationships and tensions'), None)}"
    )
    css = """
.comparison-scope,.judge-grid,.comparison-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
.judge-grid article,.comparison-grid>div{border:1px solid #dce2ec;border-radius:12px;padding:17px;background:#fff}
.comparison-verdict{font-weight:800;color:#92400e;background:#fef3c7;border-radius:8px;padding:9px}
.comparison-summary{border-left:4px solid #d97706;background:#fffbeb;padding:12px 15px}
.table-shell{overflow:auto;margin-top:18px}table{border-collapse:collapse;width:100%}th,td{text-align:left;border-bottom:1px solid #dce2ec;padding:11px}
.result.system{color:#065f46;font-weight:800}.result.human{color:#1d4ed8;font-weight:800}.result.tie{color:#475569;font-weight:750}.result.tradeoff,.result.mixed{color:#92400e;font-weight:750}
.comparison-proposition{border:0;border-top:1px solid #e2e8f0;border-radius:0;padding:14px 0;margin:0}.comparison-proposition:first-of-type{border-top:0}.comparison-proposition p{margin-top:0}.comparison-proposition summary{cursor:pointer;color:#536078;font-weight:700}.comparison-proposition blockquote{border-left:3px solid #c7d2fe;margin:11px 0;padding-left:12px;color:#334155}.comparison-proposition footer{color:#64748b;font-size:.85rem;margin-top:5px}
"""
    return _document(
        f"Qualitative analysis comparison — {BRAND}",
        body,
        extra_css=css,
    )


def _render_comparison_answers(comparison: PublicOpenScienceComparisonRead) -> str:
    sections = []
    for index, _question in enumerate(comparison.research_questions, start=1):
        rq = f"RQ{index}"
        super_rows = comparison.super_analysis.answers_by_research_question.get(rq, [])
        researcher_rows = comparison.researcher_analysis.answers_by_research_question.get(
            rq, []
        )
        sections.append(
            f"""<section><h2>{rq}: side-by-side answers</h2><div class="comparison-grid"><div class="comparison-column"><h3>{BRAND}</h3>{_render_propositions(super_rows)}</div><div class="comparison-column"><h3>Original researcher coding</h3>{_render_propositions(researcher_rows)}</div></div></section>"""
        )
    sections.append(
        f"""<section><h2>Negative and deviant cases</h2><div class="comparison-grid"><div class="comparison-column"><h3>{BRAND}</h3>{_render_propositions(comparison.super_analysis.negative_or_deviant_cases)}</div><div class="comparison-column"><h3>Original researcher coding</h3>{_render_propositions(comparison.researcher_analysis.negative_or_deviant_cases)}</div></div></section>"""
    )
    return "".join(sections)


def _render_propositions(propositions) -> str:
    return "".join(
        f"""<article class="proposition"><p><strong>• {escape(row.text)}</strong></p><p class="muted">Interpretive qualification: {escape(row.uncertainty)}</p></article>"""
        for row in propositions
    )


def _comparison_result(value: str) -> str:
    return {
        "super_analysis": BRAND,
        "researcher_analysis": "Original researcher analysis",
        "mixed": "Mixed",
        "tie": "Tie",
    }[value]


def _humanize(value: str) -> str:
    return value.replace("_", " ").strip().capitalize()
