"""
Self-contained HTML review UI served by the FastAPI server.

Uses string.Template so that CSS/JS curly braces don't need escaping.
The single substitution variable is $project_id.
"""

from string import Template


_REVIEW_HTML = Template(r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Code Review</title>
<style>
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; background: #f5f5f5; color: #1a1a1a; line-height: 1.5; }
a { color: #2563eb; }

/* Header */
.header { position: sticky; top: 0; z-index: 100; background: #fff; border-bottom: 1px solid #e0e0e0; padding: 12px 24px; display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
.header h1 { font-size: 18px; font-weight: 600; }
.badge { display: inline-block; padding: 2px 10px; border-radius: 12px; font-size: 12px; font-weight: 600; }
.badge-review { background: #fef3c7; color: #92400e; }
.badge-running { background: #dbeafe; color: #1e40af; }
.badge-completed { background: #d1fae5; color: #065f46; }
.badge-pending { background: #e5e7eb; color: #374151; }
.stats { margin-left: auto; font-size: 13px; color: #666; display: flex; gap: 16px; }

/* Reviewer orientation */
.orientation { max-width: 900px; margin: 14px auto 0; padding: 14px 16px; background: #fff; border: 1px solid #d9e2ec; border-radius: 8px; }
.orientation-title { font-weight: 700; font-size: 14px; color: #111827; margin-bottom: 6px; }
.orientation-grid { display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; }
.orientation-list { padding-left: 20px; font-size: 13px; color: #374151; }
.orientation-list li { margin: 2px 0; }
.orientation-note { font-size: 12px; color: #4b5563; border-top: 1px solid #edf2f7; padding-top: 8px; }
.legend { display: flex; gap: 8px; flex-wrap: wrap; font-size: 12px; }
.legend-item { display: inline-flex; align-items: center; gap: 4px; padding: 3px 8px; border: 1px solid #d1d5db; border-radius: 999px; background: #f9fafb; cursor: help; }
.hint { display: inline-flex; align-items: center; justify-content: center; width: 16px; height: 16px; border-radius: 50%; background: #e5e7eb; color: #374151; font-size: 11px; font-weight: 700; cursor: help; }
.mode-help { max-width: 900px; margin: 10px auto 0; padding: 10px 14px; border-left: 4px solid #2563eb; background: #eff6ff; color: #1f2937; font-size: 13px; border-radius: 6px; }
.mode-help-title { font-weight: 700; margin-bottom: 3px; }
.mode-help ul { padding-left: 18px; }
.mode-help li { margin: 2px 0; }

/* Action bar */
.action-bar { background: #fff; border-bottom: 1px solid #e0e0e0; padding: 10px 24px; display: flex; gap: 10px; flex-wrap: wrap; align-items: center; position: sticky; top: 55px; z-index: 99; }
.btn { padding: 7px 16px; border: 1px solid #d1d5db; border-radius: 6px; font-size: 13px; font-weight: 500; cursor: pointer; background: #fff; transition: all 0.15s; }
.btn:hover { background: #f3f4f6; }
.btn-primary { background: #2563eb; color: #fff; border-color: #2563eb; }
.btn-primary:hover { background: #1d4ed8; }
.btn-success { background: #059669; color: #fff; border-color: #059669; }
.btn-success:hover { background: #047857; }
.btn-danger { background: #dc2626; color: #fff; border-color: #dc2626; }
.btn-danger:hover { background: #b91c1c; }
.btn:disabled { opacity: 0.5; cursor: not-allowed; }
.decision-count { font-size: 13px; color: #666; margin-left: auto; }
.mode-switch { display: flex; gap: 4px; align-items: center; border: 1px solid #d1d5db; border-radius: 6px; padding: 2px; background: #f9fafb; }
.mode-btn { border: 0; border-radius: 4px; padding: 5px 12px; background: transparent; }
.mode-btn.active { background: #fff; color: #111827; box-shadow: 0 1px 2px rgba(0,0,0,0.08); }

/* Toast */
.toast { position: fixed; top: 20px; right: 20px; z-index: 200; padding: 12px 20px; border-radius: 8px; font-size: 14px; color: #fff; display: none; box-shadow: 0 4px 12px rgba(0,0,0,0.15); }
.toast-success { background: #059669; }
.toast-error { background: #dc2626; }

/* Card list */
.cards { padding: 16px 24px; display: flex; flex-direction: column; gap: 12px; max-width: 900px; margin: 0 auto; }

/* Code card */
.card { background: #fff; border: 1px solid #e0e0e0; border-radius: 8px; border-left: 4px solid #d1d5db; overflow: hidden; }
.card.decision-approve { border-left-color: #059669; }
.card.decision-reject { border-left-color: #dc2626; }
.card.decision-modify { border-left-color: #d97706; }
.card.decision-merge { border-left-color: #7c3aed; }
.card.decision-split { border-left-color: #ea580c; }
.card.decision-reject .card-name { text-decoration: line-through; opacity: 0.6; }

.card-top { padding: 12px 16px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.card-actions { display: flex; gap: 4px; }
.card-actions .btn { padding: 4px 10px; font-size: 12px; }
.card-actions .btn.active { outline: 2px solid #2563eb; outline-offset: -2px; }
.card-name { font-weight: 600; font-size: 15px; }
.card-mentions { font-size: 12px; color: #888; }
.card-confidence { margin-left: auto; font-size: 13px; font-weight: 600; color: #666; }
.card-provenance { font-size: 11px; padding: 1px 6px; border-radius: 4px; background: #f3f4f6; color: #666; }

.card-body { padding: 0 16px 12px; }
.card-desc { font-size: 13px; color: #555; margin-bottom: 6px; }
.card-quotes { font-size: 12px; color: #777; }
.card-quotes q { font-style: italic; }
.claim-text { font-size: 14px; color: #333; margin-bottom: 8px; }
.claim-meta { display: flex; gap: 8px; flex-wrap: wrap; font-size: 12px; color: #666; margin-bottom: 8px; }
.claim-pill { padding: 1px 6px; border-radius: 4px; background: #f3f4f6; }
.claim-scope { font-size: 12px; color: #777; margin-top: 4px; }
.anchor-list { margin-top: 8px; display: flex; flex-direction: column; gap: 6px; }
.anchor-row { border: 1px solid #e5e7eb; border-radius: 6px; padding: 6px 8px; background: #fafafa; }
.anchor-title { font-size: 11px; font-weight: 600; color: #555; margin-bottom: 3px; }
.anchor-quote { font-size: 12px; color: #333; }
.anchor-meta { font-size: 11px; color: #777; margin-top: 3px; }

/* Modify fields */
.modify-fields { margin-top: 8px; display: flex; flex-direction: column; gap: 6px; }
.modify-fields label { font-size: 12px; font-weight: 600; color: #555; }
.modify-fields input, .modify-fields textarea { width: 100%; padding: 6px 10px; border: 1px solid #d1d5db; border-radius: 4px; font-size: 13px; font-family: inherit; }
.modify-fields textarea { resize: vertical; min-height: 60px; }

/* Merge fields */
.merge-fields { margin-top: 8px; }
.merge-fields select { padding: 6px 10px; border: 1px solid #d1d5db; border-radius: 4px; font-size: 13px; min-width: 200px; }

/* Split fields */
.split-fields { margin-top: 8px; display: flex; flex-direction: column; gap: 6px; }
.split-row { display: flex; gap: 8px; align-items: center; }
.split-row input { flex: 1; padding: 6px 10px; border: 1px solid #d1d5db; border-radius: 4px; font-size: 13px; }
.split-add { font-size: 12px; color: #2563eb; cursor: pointer; background: none; border: none; }

/* Applications accordion */
.app-toggle { display: flex; align-items: center; gap: 6px; cursor: pointer; padding: 8px 16px; border-top: 1px solid #f0f0f0; font-size: 13px; font-weight: 500; color: #555; user-select: none; }
.app-toggle:hover { background: #fafafa; }
.app-toggle .arrow { transition: transform 0.15s; }
.app-toggle.open .arrow { transform: rotate(90deg); }
.app-list { display: none; padding: 0 16px 12px; }
.app-list.open { display: block; }
.app-item { border: 1px solid #e5e7eb; border-radius: 6px; padding: 8px 12px; margin-bottom: 6px; font-size: 13px; }
.app-item.app-decision-approve { border-left: 3px solid #059669; }
.app-item.app-decision-reject { border-left: 3px solid #dc2626; text-decoration: line-through; opacity: 0.6; }
.app-quote { font-style: italic; color: #555; }
.app-meta { display: flex; gap: 12px; font-size: 12px; color: #888; margin-top: 4px; }
.app-actions { margin-top: 4px; display: flex; gap: 4px; }
.app-actions .btn { padding: 2px 8px; font-size: 11px; }
.app-actions .btn.active { outline: 2px solid #2563eb; outline-offset: -2px; }

/* Rationale */
.rationale-row { padding: 0 16px 12px; }
.rationale-row input { width: 100%; padding: 6px 10px; border: 1px solid #d1d5db; border-radius: 4px; font-size: 12px; }
.rationale-row label { font-size: 11px; color: #888; }

/* Loading */
.loading { text-align: center; padding: 60px; font-size: 16px; color: #888; }

/* Empty state */
.empty { text-align: center; padding: 60px; color: #888; }

/* Focused review workbench */
:root { --ink:#172033; --muted:#667085; --line:#dce2ec; --canvas:#f4f6fa; --indigo:#4f46e5; --indigo-dark:#3730a3; }
body { background:var(--canvas); color:var(--ink); }
.header { position:relative; background:linear-gradient(120deg,#172554,#312e81 58%,#0f766e); color:#fff; border:0; padding:18px clamp(16px,3vw,36px); box-shadow:0 4px 18px rgba(23,32,51,.14); }
.header h1 { font-size:clamp(20px,2vw,27px); }
.header a { color:#fff; border:1px solid rgba(255,255,255,.4); padding:7px 11px; border-radius:999px; text-decoration:none; }
.stats { color:#e0e7ff; }
.orientation { max-width:1180px; margin:14px auto 0; padding:0; overflow:hidden; }
.orientation summary { cursor:pointer; padding:12px 16px; font-weight:750; list-style:none; }
.orientation summary::-webkit-details-marker { display:none; }
.orientation summary::after { content:"＋"; float:right; color:var(--indigo); }
.orientation[open] summary::after { content:"−"; }
.orientation-grid { padding:0 16px 14px; }
.action-bar { top:0; padding:10px clamp(12px,3vw,28px); box-shadow:0 3px 12px rgba(23,32,51,.06); }
.mode-switch { max-width:100%; overflow-x:auto; scrollbar-width:thin; }
.mode-btn { white-space:nowrap; }
#approveAllBtn { background:#fff; color:#475467; border-color:#cbd3df; }
#saveResumeBtn { background:#0f766e; border-color:#0f766e; }
.mode-help { max-width:1180px; margin:12px auto 0; }
.cards { max-width:1180px; display:grid; grid-template-columns:310px minmax(0,1fr); align-items:start; gap:10px 18px; }
.cards > .card { grid-column:1; cursor:pointer; border-radius:12px; box-shadow:0 2px 8px rgba(23,32,51,.04); transition:border-color .15s,box-shadow .15s,transform .15s; }
.cards > .card:hover { border-color:#a5b4fc; transform:translateY(-1px); }
.cards > .card.focused { grid-column:2; grid-row:1; align-self:start; position:sticky; top:78px; cursor:default; border-left-color:var(--indigo); box-shadow:0 12px 34px rgba(23,32,51,.12); }
.cards > .card.focused:hover { transform:none; }
.cards > .card:not(.focused) .card-top,
.cards > .card:not(.focused) .rationale-row,
.cards > .card:not(.focused) .app-toggle,
.cards > .card:not(.focused) .app-list,
.cards > .card:not(.focused) .anchor-list,
.cards > .card:not(.focused) .modify-fields,
.cards > .card:not(.focused) .merge-fields,
.cards > .card:not(.focused) .split-fields { display:none; }
.cards > .card:not(.focused) .card-body { padding:13px 14px; }
.cards > .card:not(.focused) .card-desc,
.cards > .card:not(.focused) .claim-text { display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; margin:4px 0; }
.cards > .card:not(.focused) .card-quotes,
.cards > .card:not(.focused) .claim-scope { display:none; }
.focused .card-top { border-bottom:1px solid #edf0f4; background:#fafbfc; }
.focused .card-actions { flex-wrap:wrap; }
.focused .card-actions .btn { padding:6px 11px; }
.focused .card-body { padding:18px; }
.focused .card-name,.focused .claim-text { font-size:18px; font-weight:750; }
.rationale-row { border-top:1px solid #edf0f4; padding-top:12px; }
@media (max-width:800px) {
  .header { align-items:flex-start; }
  .stats { margin-left:0; width:100%; }
  .cards { display:flex; flex-direction:column; padding:12px; }
  .cards > .card { width:100%; }
  .cards > .card.focused { position:static; order:-1; }
  .action-bar { position:static; }
  .mode-help { margin:10px 12px 0; }
}
</style>
</head>
<body>

<div class="header" id="header">
  <h1 id="projectName">Loading...</h1>
  <span class="badge badge-pending" id="statusBadge">...</span>
  <div class="stats" id="stats"></div>
  <a href="/graph/$project_id" style="font-size:13px;margin-left:8px;" title="Open the analysis workspace for this project.">Analysis</a>
  <a href="/demo/open-science" style="font-size:13px;" title="Run the real public-corpus comparison walkthrough.">Real Demo</a>
</div>

<details class="orientation" aria-label="Review instructions">
  <summary>How to review this project</summary>
  <div class="orientation-grid">
    <div>
      <div class="orientation-title">Start here</div>
      <ol class="orientation-list">
        <li>Read each tab as a review checklist, not as a finished research report.</li>
        <li>Check whether every claim is understandable, scoped, and tied to visible evidence.</li>
        <li>Only use Approve/Reject/Modify if you want to test the review controls.</li>
      </ol>
    </div>
    <div class="legend" aria-label="Review legend">
      <span class="legend-item" title="Confidence is model/system supplied confidence. Treat it as a review cue, not proof.">Confidence <span class="hint">?</span></span>
      <span class="legend-item" title="Support status describes whether source anchors are present or mixed; it does not mean the claim is true.">Support <span class="hint">?</span></span>
      <span class="legend-item" title="Evidence anchors show source document, character offsets, quote hash, and application ID when available.">Evidence anchors <span class="hint">?</span></span>
      <span class="legend-item" title="Decisions are pending until you save them. The demo is safe to inspect without saving.">Decisions <span class="hint">?</span></span>
    </div>
    <div class="orientation-note">This is a software review surface: judge whether the outputs are readable, scoped, and auditable. This demo is not methodological validity evidence or SOTA evidence.</div>
  </div>
</details>

<div class="action-bar">
  <div class="mode-switch" role="tablist" aria-label="Review mode">
    <button class="btn mode-btn active" id="codeModeBtn" onclick="setReviewMode('codes')" title="Review code labels, descriptions, and example quotes." aria-label="Show codes for review">Codes</button>
    <button class="btn mode-btn" id="claimModeBtn" onclick="setReviewMode('claims')" title="Review analytic claims, scopes, support status, and evidence anchors." aria-label="Show claims for review">Claims</button>
    <button class="btn mode-btn" id="negativeCaseModeBtn" onclick="setReviewMode('negative_cases')" title="Review contrary or disconfirming evidence against claims." aria-label="Show negative cases for review">Negative Cases</button>
    <button class="btn mode-btn" id="relationshipModeBtn" onclick="setReviewMode('relationships')" title="Review proposed code and entity relationships plus their evidence." aria-label="Show relationships for review">Relationships</button>
    <button class="btn mode-btn" id="abductiveCandidateModeBtn" onclick="setReviewMode('abductive_candidates')" title="Review provisional explanations, rivals, implications, and evidence gaps." aria-label="Show abductive candidates for review">Abductive Candidates</button>
    <button class="btn mode-btn" id="codebookPolicyModeBtn" onclick="setReviewMode('codebook_policy')" title="Inspect or update the project's typed codebook policy and native seed." aria-label="Show codebook policy">Codebook Policy</button>
    <button class="btn mode-btn" id="manualCodingModeBtn" onclick="setReviewMode('manual_coding')" title="Record source-verified human coding decisions separately from model applications." aria-label="Show manual coding">Manual Coding</button>
    <button class="btn mode-btn" id="calibrationModeBtn" onclick="setReviewMode('calibration')" title="Freeze a blind packet, then inspect separate blind fidelity and assisted correction burden." aria-label="Show calibration">Calibration</button>
  </div>
  <button class="btn btn-success" id="approveAllBtn" onclick="approveAll()" title="Approve all visible codes only. This does not approve claims, negative cases, or relationships.">Approve All Codes</button>
  <button class="btn btn-primary" id="saveBtn" onclick="submitDecisions(false)" title="Save the decisions you selected on this page.">Save Decisions</button>
  <button class="btn btn-primary" id="saveResumeBtn" onclick="submitDecisions(true)" title="Save decisions and ask the pipeline to resume if it is paused. Not needed for simply inspecting this demo.">Save &amp; Resume Pipeline</button>
  <span class="decision-count" id="decisionCount"></span>
</div>

<div class="mode-help" id="modeHelp" aria-live="polite"></div>

<div class="toast" id="toast"></div>

<div id="content">
  <div class="loading">Loading project data...</div>
</div>

<script>
const PROJECT_ID = "$project_id";
const API_BASE = "";

let projectData = null;
let decisions = new Map();  // targetId -> {target_type, target_id, action, rationale, new_value}
let expandedCodes = new Set();
let focusedCardId = null;
const reviewParams = new URLSearchParams(window.location.search);
const reviewModes = new Set(["codes", "claims", "negative_cases", "relationships", "abductive_candidates", "codebook_policy", "manual_coding", "calibration"]);
let reviewMode = reviewModes.has(reviewParams.get("mode")) ? reviewParams.get("mode") : "codes";
const reviewTargetId = reviewParams.get("target_id");

// -------------------------------------------------------------------
// Data loading
// -------------------------------------------------------------------

async function loadProject() {
  try {
    let path = "/projects/" + PROJECT_ID + "/review/codes";
    if (reviewMode === "claims") {
      path = "/projects/" + PROJECT_ID + "/review/claims";
    } else if (reviewMode === "negative_cases") {
      path = "/projects/" + PROJECT_ID + "/review/negative-cases";
    } else if (reviewMode === "relationships") {
      path = "/projects/" + PROJECT_ID + "/review/relationships";
    } else if (reviewMode === "abductive_candidates") {
      path = "/projects/" + PROJECT_ID + "/review/abductive-candidates";
    } else if (reviewMode === "codebook_policy") {
      path = "/projects/" + PROJECT_ID + "/codebook/policy";
    } else if (reviewMode === "manual_coding") {
      path = "/projects/" + PROJECT_ID + "/manual-codings";
    } else if (reviewMode === "calibration") {
      path = "/projects/" + PROJECT_ID + "/calibration-runs";
    }
    const resp = await fetch(API_BASE + path);
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: resp.statusText }));
      throw new Error(err.detail || resp.statusText);
    }
    projectData = await resp.json();
    if (reviewMode === "codebook_policy") {
      const proposalsResp = await fetch(
        API_BASE + "/projects/" + PROJECT_ID + "/codebook/proposals"
      );
      if (!proposalsResp.ok) {
        const err = await proposalsResp.json().catch(() => ({ detail: proposalsResp.statusText }));
        throw new Error(err.detail || proposalsResp.statusText);
      }
      const proposalData = await proposalsResp.json();
      projectData.proposals = proposalData.items || [];
      projectData.active_codebook_version = proposalData.active_codebook_version;
      const seedReviewsResp = await fetch(
        API_BASE + "/projects/" + PROJECT_ID + "/codebook/seed-reviews"
      );
      if (!seedReviewsResp.ok) {
        const err = await seedReviewsResp.json().catch(() => ({ detail: seedReviewsResp.statusText }));
        throw new Error(err.detail || seedReviewsResp.statusText);
      }
      const seedReviewData = await seedReviewsResp.json();
      projectData.seedMergeReviews = seedReviewData.items || [];
    }
    decisions = new Map();
    render();
  } catch (e) {
    document.getElementById("content").innerHTML =
      '<div class="empty">Failed to load project: ' + escapeHtml(e.message) + '</div>';
  }
}

// -------------------------------------------------------------------
// Rendering
// -------------------------------------------------------------------

function render() {
  if (!projectData) return;
  updateModeButtons();

  // Header
  document.getElementById("projectName").textContent = projectData.project_name || projectData.project_id || "Project";
  const badge = document.getElementById("statusBadge");
  const status = projectData.pipeline_status || "unknown";
  badge.textContent = status.replace(/_/g, " ");
  badge.className = "badge badge-" + (
    status === "paused_for_review" ? "review" :
    status === "running" ? "running" :
    status === "completed" ? "completed" : "pending"
  );
  document.getElementById("saveResumeBtn").style.display =
    status === "paused_for_review" ? "" : "none";

  const summary = projectData.summary || {};
  if (reviewMode === "claims") {
    document.getElementById("stats").innerHTML =
      "<span>" + (summary.claims_count || projectData.total_claims || 0) + " claims</span>" +
      "<span>" + (projectData.returned || 0) + " shown</span>";
  } else if (reviewMode === "negative_cases") {
    document.getElementById("stats").innerHTML =
      "<span>" + (projectData.total_negative_cases || 0) + " negative cases</span>" +
      "<span>" + (projectData.returned || 0) + " shown</span>";
  } else if (reviewMode === "relationships") {
    document.getElementById("stats").innerHTML =
      "<span>" + (summary.relationships_count || projectData.total_relationships || 0) + " relationships</span>" +
      "<span>" + (projectData.returned || 0) + " shown</span>";
  } else if (reviewMode === "abductive_candidates") {
    document.getElementById("stats").innerHTML =
      "<span>" + (summary.abductive_candidates_count || projectData.total_abductive_candidates || 0) + " candidates</span>" +
      "<span>" + (projectData.returned || 0) + " shown</span>";
  } else if (reviewMode === "manual_coding") {
    document.getElementById("stats").innerHTML =
      "<span>" + (summary.documents_count || 0) + " documents</span>" +
      "<span>" + (summary.decisions_count || 0) + " human decisions</span>";
  } else if (reviewMode === "calibration") {
    document.getElementById("stats").innerHTML = "<span>" + (summary.runs_count || 0) + " frozen packets</span>";
  } else {
    document.getElementById("stats").innerHTML =
      "<span>" + (summary.codes_count || 0) + " codes</span>" +
      "<span>" + (summary.applications_count || 0) + " applications</span>";
  }

  updateDecisionCount();
  renderModeHelp();

  if (reviewMode === "claims") {
    renderClaims(); focusReviewTarget();
    return;
  }
  if (reviewMode === "negative_cases") {
    renderNegativeCases(); focusReviewTarget();
    return;
  }
  if (reviewMode === "relationships") {
    renderRelationships(); focusReviewTarget();
    return;
  }
  if (reviewMode === "abductive_candidates") {
    renderAbductiveCandidates(); focusReviewTarget();
    return;
  }
  if (reviewMode === "codebook_policy") {
    renderCodebookPolicy();
    return;
  }
  if (reviewMode === "manual_coding") {
    renderManualCoding();
    return;
  }
  if (reviewMode === "calibration") {
    renderCalibration();
    return;
  }
  if (reviewMode === "codes" && reviewTargetId) {
    for (const code of (projectData.codes || [])) {
      if ((code.applications || []).some(function(app) { return app.id === reviewTargetId; })) {
        expandedCodes.add(code.id);
      }
    }
  }
  renderCodes();
  focusReviewTarget();
}

function renderManualCoding() {
  const documents = projectData.documents || [];
  const codes = projectData.codes || [];
  const segments = projectData.segments || [];
  const decisions = projectData.decisions || [];
  let html = '<div class="cards"><div class="card"><div class="card-body">';
  html += '<h3>Manual coding</h3>';
  html += '<p>Human decisions are stored separately from model applications. Applied decisions accept arbitrary spans and multiple codes; no-code, uncertain, and needs-discussion decisions must exactly match one listed segment.</p>';
  if (!documents.length) {
    html += '<p>No source documents are available for manual coding.</p></div></div></div>';
    document.getElementById("content").innerHTML = html;
    return;
  }
  html += '<div class="modify-fields">';
  html += '<label>Document</label><select id="manualDoc" onchange="renderManualDocument()">';
  for (const doc of documents) html += '<option value="' + escapeAttr(doc.id) + '">' + escapeHtml(doc.name || doc.id) + '</option>';
  html += '</select>';
  html += '<label>Disposition</label><select id="manualDisposition"><option value="applied">Applied codes</option><option value="no_code">No code</option><option value="uncertain">Uncertain</option><option value="needs_discussion">Needs discussion</option></select>';
  html += '<label>Start character</label><input id="manualStart" type="number" min="0" value="0">';
  html += '<label>End character (exclusive)</label><input id="manualEnd" type="number" min="1" value="1">';
  html += '<label>Code IDs (comma-separated; applied only)</label><input id="manualCodeIds" placeholder="' + escapeAttr(codes.map(function(c) { return c.id; }).join(', ')) + '">';
  html += '<label>Segment (required for no-code, uncertain, or needs discussion)</label><select id="manualSegment" onchange="selectManualSegment()"><option value="">Select a complete segment</option>';
  for (const segment of segments) html += '<option value="' + escapeAttr(segment.id) + '" data-doc="' + escapeAttr(segment.doc_id) + '" data-start="' + segment.start_char + '" data-end="' + segment.end_char + '">' + escapeHtml(segment.doc_id + ' [' + segment.start_char + ', ' + segment.end_char + '): ' + segment.text.slice(0, 100)) + '</option>';
  html += '</select>';
  html += '<label>Coder</label><input id="manualActor" placeholder="Your name or coder ID">';
  html += '<label>Rationale (optional)</label><textarea id="manualRationale"></textarea>';
  html += '<button class="btn btn-primary" onclick="submitManualCoding()">Save Human Decision</button>';
  html += '</div><div id="manualDocumentPreview"></div>';
  html += '<h4>Recorded decisions</h4>';
  if (!decisions.length) html += '<p>No human decisions have been recorded yet.</p>';
  for (const decision of decisions) {
    html += '<div class="app-item"><div class="app-quote">"' + escapeHtml(decision.quote_text) + '"</div>';
    html += '<div class="app-meta"><span>' + escapeHtml(decision.disposition) + '</span><span>' + escapeHtml((decision.code_ids || []).join(', ') || 'no codes') + '</span><span>' + escapeHtml(decision.actor) + '</span></div></div>';
  }
  html += '</div></div></div>';
  document.getElementById("content").innerHTML = html;
  renderManualDocument();
}

function renderManualDocument() {
  const select = document.getElementById("manualDoc");
  const preview = document.getElementById("manualDocumentPreview");
  if (!select || !preview) return;
  const doc = (projectData.documents || []).find(function(item) { return item.id === select.value; });
  if (!doc) return;
  preview.innerHTML = '<h4>Source text (' + doc.content.length + ' characters)</h4><pre style="white-space:pre-wrap;max-height:360px;overflow:auto;border:1px solid #e5e7eb;padding:10px">' + escapeHtml(doc.content) + '</pre>';
}

function selectManualSegment() {
  const segment = document.getElementById("manualSegment");
  const selected = segment.options[segment.selectedIndex];
  if (!selected || !selected.value) return;
  document.getElementById("manualDoc").value = selected.dataset.doc;
  document.getElementById("manualStart").value = selected.dataset.start;
  document.getElementById("manualEnd").value = selected.dataset.end;
  renderManualDocument();
}

function renderCalibration() {
  const runs = projectData.runs || [];
  let html = '<div class="cards"><div class="card"><div class="card-body">';
  html += '<h3>Calibration: blind first, assisted second</h3>';
  html += '<p><strong>Blind coding:</strong> record human decisions through the blind-decision API without exposing frozen model applications. <strong>Assisted review:</strong> after blind work, inspect model applications and record accept/reject/edit actions. Assisted counts are correction burden, never independent agreement.</p>';
  html += '<h4>Freeze a calibration packet</h4><p>Paste a strict <code>CalibrationRunRequest</code>; selected segment IDs, current corpus/codebook identity, model name, and exact frozen model spans are retained.</p>';
  html += '<textarea id="calibrationRunJson" rows="10" style="width:100%;font-family:monospace" placeholder="{&quot;name&quot;:&quot;first packet&quot;,&quot;segment_ids&quot;:[&quot;...&quot;],&quot;model_name&quot;:&quot;...&quot;,&quot;model_applications&quot;:[]}"></textarea>';
  html += '<button class="btn btn-primary" onclick="freezeCalibrationRun()">Freeze Packet</button>';
  html += '<h4>Frozen packets</h4>';
  if (!runs.length) html += '<p>No calibration packet has been frozen yet.</p>';
  for (const run of runs) {
    html += '<div class="app-item"><strong>' + escapeHtml(run.name) + '</strong><div class="app-meta"><span>blind units: ' + run.segment_ids.length + '</span><span>model: ' + escapeHtml(run.model_name) + '</span><span>blind decisions: ' + run.blind_decision_ids.length + '</span><span>assisted actions: ' + run.assisted_reviews.length + '</span></div>';
    if (!run.assisted_opened_at) {
      html += '<p>Blind coding request (model output remains hidden):</p><textarea id="blind-json-' + escapeAttr(run.id) + '" rows="5" style="width:100%;font-family:monospace" placeholder="HumanCodingDecisionRequest JSON"></textarea>';
      html += '<button class="btn" onclick="submitBlindCalibrationDecision(\'' + escapeAttr(run.id) + '\')">Save Blind Decision</button>';
      html += '<button class="btn btn-primary" onclick="openAssistedReview(\'' + escapeAttr(run.id) + '\')">End Blind Coding &amp; Open Assisted Review</button>';
    } else {
      html += '<span class="badge badge-review">assisted review open</span><button class="btn" onclick="loadAssistedApplications(\'' + escapeAttr(run.id) + '\')">Show Frozen Model Applications</button><div id="assisted-applications-' + escapeAttr(run.id) + '"></div>';
    }
    html += '<button class="btn" onclick="loadCalibrationReadout(\'' + escapeAttr(run.id) + '\')">Load Separate Readout</button><div id="calibration-readout-' + escapeAttr(run.id) + '"></div></div>';
  }
  html += '</div></div></div>';
  document.getElementById("content").innerHTML = html;
}

function renderCodes() {
  const codes = projectData.codes || [];
  if (codes.length === 0) {
    document.getElementById("content").innerHTML =
      '<div class="empty">No codes to review.</div>';
    return;
  }

  let html = '<div class="cards">';
  for (const code of codes) {
    html += renderCodeCard(code);
  }
  html += '</div>';
  document.getElementById("content").innerHTML = html;
}

function renderClaims() {
  const claims = projectData.claims || [];
  if (claims.length === 0) {
    document.getElementById("content").innerHTML =
      '<div class="empty">No claims to review.</div>';
    return;
  }

  let html = '<div class="cards">';
  for (const claim of claims) {
    html += renderClaimCard(claim);
  }
  html += '</div>';
  document.getElementById("content").innerHTML = html;
}

function renderNegativeCases() {
  const negativeCases = projectData.negative_cases || [];
  if (negativeCases.length === 0) {
    document.getElementById("content").innerHTML =
      '<div class="empty">No negative cases to review.</div>';
    return;
  }

  let html = '<div class="cards">';
  for (const negativeCase of negativeCases) {
    html += renderClaimCard(negativeCase);
  }
  html += '</div>';
  document.getElementById("content").innerHTML = html;
}

function renderRelationships() {
  const relationships = projectData.relationships || [];
  if (relationships.length === 0) {
    document.getElementById("content").innerHTML =
      '<div class="empty">No relationships to review.</div>';
    return;
  }

  let html = '<div class="cards">';
  for (const relationship of relationships) {
    html += renderRelationshipCard(relationship);
  }
  html += '</div>';
  document.getElementById("content").innerHTML = html;
}

function renderAbductiveCandidates() {
  const candidates = projectData.abductive_candidates || [];
  if (candidates.length === 0) {
    document.getElementById("content").innerHTML =
      '<div class="empty">No abductive candidates to review.</div>';
    return;
  }

  let html = '<div class="cards">';
  for (const candidate of candidates) {
    html += renderAbductiveCandidateCard(candidate);
  }
  html += '</div>';
  document.getElementById("content").innerHTML = html;
}

function renderCodebookPolicy() {
  const policy = projectData.policy;
  const policyJson = policy ? JSON.stringify(policy, null, 2) : "";
  let html = '<div class="cards"><div class="card">';
  html += '<h3>Codebook policy</h3>';
  html += '<p>Active codebook SHA-256: <code>' + escapeHtml(projectData.active_codebook_sha256 || "unknown") + '</code></p>';
  html += '<p>Recode required: <strong>' + (projectData.stale_recode_required ? "yes" : "no") + '</strong></p>';
  html += '<label for="codebookPolicyJson">Policy JSON</label>';
  html += '<textarea id="codebookPolicyJson" rows="14" style="width:100%;font-family:monospace">' + escapeHtml(policyJson) + '</textarea>';
  html += '<button class="btn btn-primary" onclick="saveCodebookPolicy()">Save Policy</button>';
  html += '<button class="btn btn-primary" onclick="enableAutonomousMode()">Use Autonomous Mode</button>';
  html += '<h4>Native seed import</h4>';
  html += '<p>Paste a strict <code>CodebookSeedRequest</code> JSON payload. Import replaces only an empty active codebook.</p>';
  html += '<textarea id="codebookSeedJson" rows="14" style="width:100%;font-family:monospace"></textarea>';
  html += '<button class="btn btn-primary" onclick="importNativeCodebookSeed()">Import Native Seed</button>';
  html += '<h4>Compose native/template seeds</h4>';
  html += '<p>Paste a strict <code>CodebookSeedCompositionRequest</code> with two or more non-conflicting seed payloads. Conflicts fail without choosing a winner.</p>';
  html += '<textarea id="codebookCompositionJson" rows="14" style="width:100%;font-family:monospace"></textarea>';
  html += '<button class="btn btn-primary" onclick="composeNativeCodebookSeeds()">Compose Seeds</button>';
  html += '<h4>Seed-conflict review</h4>';
  html += '<p>When valid seeds overlap, prepare a persisted review, decide each conflict explicitly, then apply only the fully resolved review. This never activates a codebook automatically.</p>';
  html += '<textarea id="seedMergeReviewJson" rows="14" style="width:100%;font-family:monospace" placeholder="{&quot;composition&quot;:{&quot;seeds&quot;:[...]},&quot;semantic_candidates&quot;:[...]}"></textarea>';
  html += '<button class="btn btn-primary" onclick="prepareSeedMergeReview()">Prepare Seed Review</button>';
  html += '<label for="seedMergeReviewId">Review ID</label><input id="seedMergeReviewId" style="width:100%" placeholder="Persisted review ID">';
  html += '<label for="seedMergeItemId">Conflict item ID</label><input id="seedMergeItemId" style="width:100%" placeholder="Conflict item ID">';
  html += '<textarea id="seedMergeResolutionJson" rows="10" style="width:100%;font-family:monospace" placeholder="{&quot;action&quot;:&quot;merge_into_new&quot;,&quot;actor&quot;:&quot;researcher&quot;,&quot;rationale&quot;:&quot;...&quot;,&quot;replacement_code&quot;:{...},&quot;source_to_result_code_ids&quot;:{...}}"></textarea>';
  html += '<button class="btn btn-primary" onclick="resolveSeedMergeConflict()">Save Conflict Resolution</button>';
  html += '<button class="btn btn-success" onclick="applySeedMergeReview()">Apply Resolved Seed Review</button>';
  const seedReviews = projectData.seedMergeReviews || [];
  if (!seedReviews.length) {
    html += '<p>No seed-conflict reviews are stored for this project.</p>';
  } else {
    html += '<h5>Persisted seed-conflict reviews</h5>';
    for (const item of seedReviews) {
      const review = item.review || {};
      html += '<div class="app-item"><strong>' + escapeHtml(review.id || "unknown review") + '</strong> <span class="badge">' + escapeHtml(review.status || "unknown") + '</span>';
      for (const conflict of (review.items || [])) {
        html += '<div class="app-meta">' + escapeHtml(conflict.reason + ': ' + conflict.left_seed_id + ':' + conflict.left_code_id + ' ↔ ' + conflict.right_seed_id + ':' + conflict.right_code_id) + ' — ' + escapeHtml((conflict.resolution || {}).action || "unresolved") + '</div>';
      }
      html += '</div>';
    }
  }
  html += '<h4>CSV codebook import</h4>';
  html += '<p>Required columns: <code>id,name</code>. Optional: <code>description,definition,parent_id</code>. Levels are calculated from parent IDs.</p>';
  html += '<input id="codebookCsvSourceLabel" style="width:100%" placeholder="Source label (for example, initial-codebook.csv)">';
  html += '<textarea id="codebookCsvText" rows="14" style="width:100%;font-family:monospace" placeholder="id,name,description,definition,parent_id"></textarea>';
  html += '<button class="btn btn-primary" onclick="importCsvCodebookSeed()">Import CSV Seed</button>';
  html += '<h4>Mutually exclusive code groups</h4><p>Codes in the same group cannot be applied together to one manual span.</p>';
  html += '<textarea id="exclusiveGroupsJson" rows="6" style="width:100%;font-family:monospace" placeholder="{&quot;groups&quot;:[{&quot;id&quot;:&quot;stance&quot;,&quot;name&quot;:&quot;Stance&quot;,&quot;code_ids&quot;:[&quot;yes&quot;,&quot;no&quot;]}]}"></textarea>';
  html += '<button class="btn btn-primary" onclick="saveExclusiveGroups()">Save Exclusive Groups</button>';
  html += '<h4>Version diff and stale impact</h4><input id="diffFromVersion" type="number" min="1" placeholder="Previous version"><button class="btn" onclick="loadCodebookDiff()">Load Diff</button><div id="codebookDiff"></div>';
  const proposals = projectData.proposals || [];
  html += '<h4>LLM code proposals</h4>';
  if (proposals.length === 0) {
    html += '<p>No inactive LLM proposals are waiting for review.</p>';
  } else {
    for (const proposal of proposals) {
      const code = proposal.code || {};
      html += '<div class="card">';
      html += '<strong>' + escapeHtml(code.name || code.id || "Unnamed proposal") + '</strong>';
      html += '<p>' + escapeHtml(code.definition || code.description || "No definition supplied.") + '</p>';
      html += '<p>Status: <code>' + escapeHtml(proposal.status || "unknown") + '</code>; source model: <code>' + escapeHtml(proposal.model_name || "unknown") + '</code></p>';
      const descendants = proposal.dependent_codes || [];
      if (descendants.length) {
        html += '<p>Approved with this proposal:</p><ul>';
        for (const descendant of descendants) {
          html += '<li><strong>' + escapeHtml(descendant.name || descendant.id || "Unnamed descendant") + '</strong>: ' + escapeHtml(descendant.definition || descendant.description || "No definition supplied.") + '</li>';
        }
        html += '</ul>';
      }
      const stale = proposal.seed_codebook_version !== projectData.active_codebook_version;
      if (proposal.status === "proposed" && !stale) {
        html += '<button class="btn btn-primary" onclick="decideCodebookProposal(\'' + escapeHtml(proposal.id) + '\', \"approve\")">Approve</button>';
        html += '<button class="btn btn-danger" onclick="decideCodebookProposal(\'' + escapeHtml(proposal.id) + '\', \"reject\")">Reject</button>';
      } else if (proposal.status === "proposed") {
        html += '<p>Stale after a codebook change; it can be rejected but not approved.</p>';
        html += '<button class="btn btn-danger" onclick="decideCodebookProposal(\'' + escapeHtml(proposal.id) + '\', \"reject\")">Reject</button>';
      } else if (proposal.decision_rationale) {
        html += '<p>Decision rationale: ' + escapeHtml(proposal.decision_rationale) + '</p>';
      }
      html += '</div>';
    }
  }
  html += '</div></div>';
  document.getElementById("content").innerHTML = html;
}

function renderModeHelp() {
  const el = document.getElementById("modeHelp");
  if (!el) return;
  const help = modeHelp(reviewMode);
  let html = '<div class="mode-help-title">What to inspect: ' + escapeHtml(help.title) + '</div>';
  html += '<ul>';
  for (const item of help.items) {
    html += '<li>' + escapeHtml(item) + '</li>';
  }
  html += '</ul>';
  el.innerHTML = html;
}

function modeHelp(mode) {
  if (mode === "claims") {
    return {
      title: "Claims",
      items: [
        "Can you understand the claim without reading source code?",
        "Is the scope clear enough to know what the claim applies to?",
        "Do the supporting and contrary evidence boxes make the claim auditable?",
      ],
    };
  }
  if (mode === "negative_cases") {
    return {
      title: "Negative Cases",
      items: [
        "Look for evidence that challenges or qualifies a claim.",
        "Check whether the contrary quote is visible and tied to a source span.",
        "This tab shows disconfirmation candidates; it does not prove the system found every contrary case.",
      ],
    };
  }
  if (mode === "relationships") {
    return {
      title: "Relationships",
      items: [
        "Check whether the linked codes/entities and relationship label are understandable.",
        "Use strength as a review cue, not as proof.",
        "Inspect evidence text before approving a relationship.",
      ],
    };
  }
  if (mode === "abductive_candidates") {
    return {
      title: "Abductive Candidates",
      items: [
        "Treat every candidate as a provisional hypothesis, not causal proof.",
        "Check whether the mechanism and source patterns make the explanation inspectable.",
        "Compare rival explanations, observable implications, and evidence gaps before deciding.",
      ],
    };
  }
  if (mode === "codebook_policy") {
    return {
      title: "Codebook Policy",
      items: [
        "Confirm whether the project is using legacy discovery or an explicit frozen codebook policy.",
        "Check the active codebook hash before a reproducible coding run.",
        "Import only a reviewed native seed; this view does not make LLM proposals active.",
      ],
    };
  }
  if (mode === "manual_coding") {
    return {
      title: "Manual Coding",
      items: [
        "Human decisions are stored separately from model applications, never merged into them.",
        "Applied decisions accept any exact character span; no-code, uncertain, and needs-discussion decisions must match one listed segment exactly.",
        "Record a coder ID and rationale so a manual decision stays auditable, not anonymous.",
      ],
    };
  }
  if (mode === "calibration") {
    return {
      title: "Calibration",
      items: [
        "Freeze a packet first, then record the blind decision before opening the assisted view — order matters for a clean comparison.",
        "The scored readout (e.g. exact-match F1) measures blind fidelity to the frozen model span, not overall coding quality.",
        "Open the assisted view only after saving a blind decision; it is a separate second pass, not a revision of the blind one.",
      ],
    };
  }
  return {
    title: "Codes",
    items: [
      "Check whether each label and description is understandable.",
      "Expand Applications to inspect the source quotes behind the code.",
      "Use confidence as a triage cue; it is not validation.",
    ],
  };
}

function renderCodeCard(code) {
  const d = decisions.get(code.id);
  const action = d ? d.action : null;
  const cardClass = action ? "card decision-" + action : "card";

  const apps = code.applications || [];
  const isExpanded = expandedCodes.has(code.id);

  let html = '<div class="' + cardClass + '" id="card-' + code.id +
             '" data-review-priority="' + (code.mention_count || 0) + '">';

  // Top bar: actions, name, stats
  html += '<div class="card-top">';
  html += '<div class="card-actions">';
  for (const act of ["approve", "reject", "modify", "merge", "split", "deprecate", "restore"]) {
    const activeClass = action === act ? " active" : "";
    const tooltip = actionTooltip("code", act);
    html += '<button class="btn' + activeClass + '" onclick="setDecision(\'' +
            code.id + '\',\'' + act + '\')" title="' + escapeAttr(tooltip) +
            '" aria-label="' + escapeAttr(capitalize(act) + " code " + code.name) + '">' +
            capitalize(act) + '</button>';
  }
  html += '</div>';
  html += '<span class="card-confidence" title="Confidence is a review cue, not proof of correctness.">' + (code.confidence != null ? code.confidence.toFixed(2) : "") + '</span>';
  html += '</div>';

  // Name row
  html += '<div class="card-body">';
  html += '<div class="card-name">' + escapeHtml(code.name) +
          ' <span class="card-mentions">(' + (code.mention_count || 0) + ' mentions)</span>' +
          ' <span class="card-provenance" title="Who created or last owns this artifact.">' + escapeHtml(code.provenance || "llm") + '</span></div>';
  html += '<div class="card-desc">' + escapeHtml(code.description || "") + '</div>';

  // Example quotes
  if (code.example_quotes && code.example_quotes.length > 0) {
    html += '<div class="card-quotes">Quotes: ';
    html += code.example_quotes.slice(0, 3).map(function(q) {
      return '<q>' + escapeHtml(truncate(q, 120)) + '</q>';
    }).join(", ");
    html += '</div>';
  }

  // Modify fields
  if (action === "modify") {
    const nv = d.new_value || {};
    html += '<div class="modify-fields">';
    html += '<label>New Name</label>';
    html += '<input type="text" value="' + escapeAttr(nv.name || code.name) +
            '" onchange="updateModify(\'' + code.id + '\',\'name\',this.value)">';
    html += '<label>New Description</label>';
    html += '<textarea onchange="updateModify(\'' + code.id + '\',\'description\',this.value)">' +
            escapeHtml(nv.description || code.description || "") + '</textarea>';
    html += '<label>Parent Code ID (blank = top level)</label>';
    html += '<input type="text" value="' + escapeAttr(nv.parent_id != null ? nv.parent_id : code.parent_id || "") +
            '" onchange="updateModify(\'' + code.id + '\',\'parent_id\',this.value || null)">';
    html += '</div>';
  }

  // Merge fields
  if (action === "merge") {
    const nv = d.new_value || {};
    const otherCodes = (projectData.codes || []).filter(function(c) { return c.id !== code.id; });
    html += '<div class="merge-fields">';
    html += '<label style="font-size:12px;font-weight:600;color:#555">Merge into: </label>';
    html += '<select onchange="updateMerge(\'' + code.id + '\',this.value)">';
    html += '<option value="">-- Select target code --</option>';
    for (const oc of otherCodes) {
      const sel = nv.merge_into === oc.id ? " selected" : "";
      html += '<option value="' + oc.id + '"' + sel + '>' + escapeHtml(oc.name) + '</option>';
    }
    html += '</select></div>';
  }

  // Split fields
  if (action === "split") {
    const nv = d.new_value || {};
    const newCodes = nv.new_codes || [{ name: "" }, { name: "" }];
    html += '<div class="split-fields">';
    html += '<label style="font-size:12px;font-weight:600;color:#555">Split into:</label>';
    for (let i = 0; i < newCodes.length; i++) {
      html += '<div class="split-row">';
      html += '<input type="text" placeholder="New code ID ' + (i + 1) + '" value="' +
              escapeAttr(newCodes[i].id || "") +
              '" onchange="updateSplitField(\'' + code.id + '\',' + i + ',\'id\',this.value)">';
      html += '<input type="text" placeholder="New code name ' + (i + 1) + '" value="' +
              escapeAttr(newCodes[i].name || "") +
              '" onchange="updateSplit(\'' + code.id + '\',' + i + ',this.value)">';
      html += '</div>';
    }
    html += '<button class="split-add" onclick="addSplitRow(\'' + code.id + '\')">+ Add another</button>';
    if (apps.length) {
      html += '<label style="font-size:12px;font-weight:600;color:#555">Explicitly redistribute applications:</label>';
      for (const app of apps) {
        const assigned = (nv.application_assignments || {})[app.id] || "";
        html += '<div class="split-row"><span style="font-size:12px">' + escapeHtml(truncate(app.quote_text || app.id, 70)) + '</span><select onchange="updateSplitApplication(\'' + code.id + '\',\'' + app.id + '\',this.value)"><option value="">-- choose new code --</option>';
        for (const newCode of newCodes) {
          const id = newCode.id || "";
          const selected = assigned === id ? " selected" : "";
          html += '<option value="' + escapeAttr(id) + '"' + selected + '>' + escapeHtml(newCode.name || id || "unnamed") + '</option>';
        }
        html += '</select></div>';
      }
    }
    html += '</div>';
  }

  html += '</div>';  // card-body

  // Applications accordion
  if (apps.length > 0) {
    html += '<div class="app-toggle' + (isExpanded ? " open" : "") +
            '" onclick="toggleApps(\'' + code.id + '\')" title="Show or hide source quote applications for this code.">';
    html += '<span class="arrow">&#9654;</span> Applications (' + apps.length + ')';
    html += '</div>';
    html += '<div class="app-list' + (isExpanded ? " open" : "") + '">';
    for (const app of apps) {
      html += renderAppItem(app, code.id);
    }
    html += '</div>';
  }

  // Rationale
  html += '<div class="rationale-row">';
  html += '<label>Rationale</label>';
  html += '<input type="text" placeholder="Optional rationale for this decision" value="' +
          escapeAttr(d ? d.rationale || "" : "") +
          '" title="Optional note explaining why you made this review decision." onchange="updateRationale(\'' + code.id + '\',this.value)">';
  html += '</div>';

  html += '</div>';  // card
  return html;
}

function renderClaimCard(claim) {
  const d = decisions.get(claim.id);
  const action = d ? d.action : null;
  const cardClass = action ? "card decision-" + action : "card";

  let html = '<div class="' + cardClass + '" id="claim-card-' + claim.id + '">';
  html += '<div class="card-top">';
  html += '<div class="card-actions">';
  for (const act of ["approve", "reject", "modify"]) {
    const activeClass = action === act ? " active" : "";
    const tooltip = actionTooltip("claim", act);
    html += '<button class="btn' + activeClass + '" onclick="setClaimDecision(\'' +
            claim.id + '\',\'' + act + '\')" title="' + escapeAttr(tooltip) +
            '" aria-label="' + escapeAttr(capitalize(act) + " claim") + '">' +
            capitalize(act) + '</button>';
  }
  html += '</div>';
  html += '<span class="card-provenance" title="Who created this claim.">' + escapeHtml(claim.created_by || "llm") + '</span>';
  html += '</div>';

  html += '<div class="card-body">';
  html += '<div class="claim-text">' + escapeHtml(claim.claim_text || "") + '</div>';
  html += '<div class="claim-meta">';
  html += '<span class="claim-pill" title="Claim kind: the type of analytic assertion.">' + escapeHtml(claim.kind || "claim") + '</span>';
  html += '<span class="claim-pill" title="Source stage: where this claim was generated.">' + escapeHtml(claim.source_stage || "unknown stage") + '</span>';
  html += '<span class="claim-pill" title="Support status: anchor/accounting state, not truth.">support: ' + escapeHtml(claim.support_status || "unknown") + '</span>';
  html += '<span class="claim-pill" title="Review status: whether this claim has been adjudicated.">review: ' + escapeHtml(claim.adjudication_status || "pending") + '</span>';
  html += '<span class="claim-pill" title="Supporting anchors / contrary anchors. Click through the evidence boxes below.">anchors: ' + (claim.supporting_anchors || 0) + ' / ' + (claim.contrary_anchors || 0) + '</span>';
  html += '</div>';
  html += '<div class="claim-scope">Scope: ' + escapeHtml(formatClaimScope(claim.scope || {})) + '</div>';
  if (claim.origin_object_type || claim.origin_object_id) {
    html += '<div class="claim-scope">Origin: ' + escapeHtml((claim.origin_object_type || "") + " " + (claim.origin_object_id || "")) + '</div>';
  }
  html += renderAnchorDetails("Supporting evidence", claim.supporting_anchor_details || []);
  html += renderAnchorDetails("Contrary evidence", claim.contrary_anchor_details || []);
  if (action === "modify") {
    const nv = d.new_value || {};
    html += '<div class="modify-fields">';
    html += '<label>Revised Claim Text</label>';
    html += '<textarea onchange="updateClaimModify(\'' + claim.id + '\',this.value)">' +
            escapeHtml(nv.claim_text || claim.claim_text || "") + '</textarea>';
    html += '</div>';
  }
  html += '</div>';

  html += '<div class="rationale-row">';
  html += '<label>Rationale</label>';
  html += '<input type="text" placeholder="Optional rationale for this decision" value="' +
          escapeAttr(d ? d.rationale || "" : "") +
          '" title="Optional note explaining why you made this review decision." onchange="updateRationale(\'' + claim.id + '\',this.value)">';
  html += '</div>';
  html += '</div>';
  return html;
}

function renderAnchorDetails(label, anchors) {
  if (!anchors || !anchors.length) return "";
  let html = '<div class="anchor-list">';
  for (const anchor of anchors) {
    const span = (anchor.start_char !== null && anchor.start_char !== undefined)
      ? anchor.start_char + "-" + anchor.end_char
      : "unpositioned";
    const hash = anchor.quote_hash ? " hash " + anchor.quote_hash : "";
    const app = anchor.code_application_id ? " app " + anchor.code_application_id : "";
    html += '<div class="anchor-row" title="Evidence anchor: source document, source character span, quote hash, and application ID when available.">';
    html += '<div class="anchor-title">' + escapeHtml(label) + '</div>';
    html += '<div class="anchor-quote">' + escapeHtml(anchor.quote_text || "") + '</div>';
    html += '<div class="anchor-meta">' + escapeHtml((anchor.doc_id || "unknown doc") + " " + span + hash + app) + '</div>';
    html += '</div>';
  }
  html += '</div>';
  return html;
}

function renderRelationshipCard(relationship) {
  const d = decisions.get(relationship.id);
  const action = d ? d.action : null;
  const cardClass = action ? "card decision-" + action : "card";

  let html = '<div class="' + cardClass + '" id="relationship-card-' + relationship.id + '">';
  html += '<div class="card-top">';
  html += '<div class="card-actions">';
  for (const act of ["approve", "reject", "modify"]) {
    const activeClass = action === act ? " active" : "";
    const tooltip = actionTooltip("relationship", act);
    html += '<button class="btn' + activeClass + '" onclick="setRelationshipDecision(\'' +
            relationship.id + '\',\'' + act + '\')" title="' + escapeAttr(tooltip) +
            '" aria-label="' + escapeAttr(capitalize(act) + " relationship") + '">' +
            capitalize(act) + '</button>';
  }
  html += '</div>';
  html += '<span class="card-confidence" title="Relationship strength from the producing stage; use as a review cue, not proof.">' + (relationship.strength != null ? Number(relationship.strength).toFixed(2) : "") + '</span>';
  html += '</div>';

  html += '<div class="card-body">';
  html += '<div class="card-name">' + escapeHtml(relationship.source_name || relationship.source_id || "") +
          ' &rarr; ' + escapeHtml(relationship.target_name || relationship.target_id || "") +
          ' <span class="card-provenance">' + escapeHtml(relationship.target_type || "relationship") + '</span></div>';
  html += '<div class="card-desc">' + escapeHtml(relationship.relationship_type || "related_to") + '</div>';
  html += '<div class="claim-meta">';
  html += '<span class="claim-pill">' + escapeHtml(relationship.relationship_family || "relationship") + '</span>';
  html += '<span class="claim-pill">evidence: ' + (relationship.evidence_count || 0) + '</span>';
  html += '</div>';
  if (relationship.evidence && relationship.evidence.length > 0) {
    html += '<div class="card-quotes">Evidence: ';
    html += relationship.evidence.slice(0, 3).map(function(q) {
      return '<q>' + escapeHtml(truncate(q, 120)) + '</q>';
    }).join(", ");
    html += '</div>';
  }
  if (relationship.conditions && relationship.conditions.length > 0) {
    html += '<div class="claim-scope">Conditions: ' + escapeHtml(relationship.conditions.join("; ")) + '</div>';
  }
  if (relationship.consequences && relationship.consequences.length > 0) {
    html += '<div class="claim-scope">Consequences: ' + escapeHtml(relationship.consequences.join("; ")) + '</div>';
  }
  if (action === "modify") {
    const nv = d.new_value || {};
    const evidenceField = relationship.target_type === "entity_relationship" ? "supporting_evidence" : "evidence";
    html += '<div class="modify-fields">';
    html += '<label>Relationship Type</label>';
    html += '<input type="text" value="' + escapeAttr(nv.relationship_type || relationship.relationship_type || "") +
            '" onchange="updateRelationshipModify(\'' + relationship.id + '\',\'relationship_type\',this.value,false)">';
    html += '<label>Strength</label>';
    html += '<input type="number" min="0" max="1" step="0.01" value="' +
            escapeAttr(String(nv.strength != null ? nv.strength : relationship.strength || 0)) +
            '" onchange="updateRelationshipModify(\'' + relationship.id + '\',\'strength\',this.value,false)">';
    html += '<label>Evidence (one per line)</label>';
    html += '<textarea onchange="updateRelationshipModify(\'' + relationship.id + '\',\'' + evidenceField + '\',this.value,true)">' +
            escapeHtml((nv[evidenceField] || relationship.evidence || []).join("\n")) + '</textarea>';
    if (relationship.target_type === "code_relationship") {
      html += '<label>Conditions (one per line)</label>';
      html += '<textarea onchange="updateRelationshipModify(\'' + relationship.id + '\',\'conditions\',this.value,true)">' +
              escapeHtml((nv.conditions || relationship.conditions || []).join("\n")) + '</textarea>';
      html += '<label>Consequences (one per line)</label>';
      html += '<textarea onchange="updateRelationshipModify(\'' + relationship.id + '\',\'consequences\',this.value,true)">' +
              escapeHtml((nv.consequences || relationship.consequences || []).join("\n")) + '</textarea>';
    }
    html += '</div>';
  }
  html += '</div>';

  html += '<div class="rationale-row">';
  html += '<label>Rationale</label>';
  html += '<input type="text" placeholder="Optional rationale for this decision" value="' +
          escapeAttr(d ? d.rationale || "" : "") +
          '" title="Optional note explaining why you made this review decision." onchange="updateRationale(\'' + relationship.id + '\',this.value)">';
  html += '</div>';
  html += '</div>';
  return html;
}

function renderAbductiveCandidateCard(candidate) {
  const d = decisions.get(candidate.id);
  const action = d ? d.action : null;
  const cardClass = action ? "card decision-" + action : "card";

  let html = '<div class="' + cardClass + '" id="abductive-card-' + candidate.id + '">';
  html += '<div class="card-top">';
  html += '<div class="card-actions">';
  for (const act of ["approve", "reject", "modify"]) {
    const activeClass = action === act ? " active" : "";
    const tooltip = actionTooltip("abductive candidate", act);
    html += '<button class="btn' + activeClass + '" onclick="setAbductiveCandidateDecision(\'' +
            candidate.id + '\',\'' + act + '\')" title="' + escapeAttr(tooltip) +
            '" aria-label="' + escapeAttr(capitalize(act) + " abductive candidate") + '">' +
            capitalize(act) + '</button>';
  }
  html += '</div>';
  html += '<span class="card-provenance" title="Candidate status remains provisional until evidence review.">' +
          escapeHtml(candidate.status || "candidate") + '</span>';
  if (candidate.confidence != null) {
    html += '<span class="card-confidence" title="Provisional model/system confidence; not calibration or proof.">' +
            Number(candidate.confidence).toFixed(2) + '</span>';
  }
  html += '</div>';

  html += '<div class="card-body">';
  html += '<div class="claim-text">' + escapeHtml(candidate.explanation_text || "") + '</div>';
  html += '<div class="claim-meta">';
  html += '<span class="claim-pill">provisional hypothesis</span>';
  html += '<span class="claim-pill">' + escapeHtml(candidate.source_stage || "unknown stage") + '</span>';
  html += '<span class="claim-pill">patterns: ' + escapeHtml((candidate.source_pattern_ids || []).join(", ") || "none") + '</span>';
  html += '</div>';
  html += '<div class="card-desc"><strong>Mechanism:</strong> ' + escapeHtml(candidate.mechanism_summary || "") + '</div>';
  html += renderCandidateList("Rival explanations", candidate.rival_explanations || []);
  html += renderCandidateList("Observable implications", candidate.observable_implications || []);
  html += renderCandidateList("Evidence gaps", candidate.evidence_gaps || []);
  if (action === "modify") {
    const nv = d.new_value || {};
    html += '<div class="modify-fields">';
    html += '<label>Revised Explanation</label>';
    html += '<textarea onchange="updateAbductiveCandidateModify(\'' + candidate.id + '\',\'explanation_text\',this.value,false)">' +
            escapeHtml(nv.explanation_text != null ? nv.explanation_text : candidate.explanation_text || "") + '</textarea>';
    html += '<label>Mechanism Summary</label>';
    html += '<textarea onchange="updateAbductiveCandidateModify(\'' + candidate.id + '\',\'mechanism_summary\',this.value,false)">' +
            escapeHtml(nv.mechanism_summary != null ? nv.mechanism_summary : candidate.mechanism_summary || "") + '</textarea>';
    for (const field of ["rival_explanations", "observable_implications", "evidence_gaps"]) {
      html += '<label>' + escapeHtml(candidateFieldLabel(field)) + ' (one per line)</label>';
      html += '<textarea onchange="updateAbductiveCandidateModify(\'' + candidate.id + '\',\'' + field + '\',this.value,true)">' +
              escapeHtml((nv[field] || candidate[field] || []).join("\n")) + '</textarea>';
    }
    html += '<label>Provisional Confidence</label>';
    html += '<input type="number" min="0" max="1" step="0.01" value="' +
            escapeAttr(String(nv.confidence != null ? nv.confidence : candidate.confidence != null ? candidate.confidence : "")) +
            '" onchange="updateAbductiveCandidateModify(\'' + candidate.id + '\',\'confidence\',this.value,false)">';
    html += '</div>';
  }
  html += '</div>';

  html += '<div class="rationale-row">';
  html += '<label>Rationale</label>';
  html += '<input type="text" placeholder="Optional rationale for this decision" value="' +
          escapeAttr(d ? d.rationale || "" : "") +
          '" title="Optional note explaining why you made this review decision." onchange="updateRationale(\'' + candidate.id + '\',this.value)">';
  html += '</div>';
  html += '</div>';
  return html;
}

function renderCandidateList(label, values) {
  let html = '<div class="anchor-list"><div class="anchor-row">';
  html += '<div class="anchor-title">' + escapeHtml(label) + '</div>';
  if (!values.length) {
    html += '<div class="anchor-meta">None recorded.</div>';
  } else {
    html += '<ul class="orientation-list">';
    for (const value of values) html += '<li>' + escapeHtml(value) + '</li>';
    html += '</ul>';
  }
  html += '</div></div>';
  return html;
}

function candidateFieldLabel(field) {
  const labels = {
    rival_explanations: "Rival Explanations",
    observable_implications: "Observable Implications",
    evidence_gaps: "Evidence Gaps",
  };
  return labels[field] || field;
}

function renderAppItem(app, codeId) {
  const d = decisions.get(app.id);
  const action = d ? d.action : null;
  const cls = action ? "app-item app-decision-" + action : "app-item";

  let html = '<div class="' + cls + '" id="application-card-' + escapeAttr(app.id) + '">';
  html += '<div class="app-quote">"' + escapeHtml(truncate(app.quote_text || "", 200)) + '"</div>';
  html += '<div class="app-meta">';
  if (app.speaker) html += '<span>Speaker: ' + escapeHtml(app.speaker) + '</span>';
  html += '<span>Doc: ' + escapeHtml(app.doc_name || "") + '</span>';
  if (app.confidence != null) html += '<span>' + app.confidence.toFixed(2) + '</span>';
  html += '</div>';
  html += '<div class="app-actions">';
  for (const act of ["approve", "reject"]) {
    const activeClass = action === act ? " active" : "";
    const tooltip = actionTooltip("application", act);
    html += '<button class="btn' + activeClass + '" onclick="setAppDecision(\'' +
            app.id + '\',\'' + act + '\',event)" title="' + escapeAttr(tooltip) +
            '" aria-label="' + escapeAttr(capitalize(act) + " quote application") + '">' +
            capitalize(act) + '</button>';
  }
  html += '</div>';
  html += '</div>';
  return html;
}

// -------------------------------------------------------------------
// Decision management
// -------------------------------------------------------------------

function currentClaimRows() {
  return (projectData.claims || []).concat(projectData.negative_cases || []);
}

function actionTooltip(targetType, action) {
  const labels = {
    approve: "Mark this item as acceptable for this review pass.",
    reject: "Mark this item as not acceptable for this review pass.",
    modify: "Edit this item before accepting it.",
    merge: "Combine this code into another code.",
    split: "Split this code into multiple codes.",
    deprecate: "Keep this code and its history but remove it from future use.",
    restore: "Return a deprecated code to active use.",
  };
  const suffixes = {
    code: "This affects a code label/definition, not the source transcript.",
    claim: "This affects the claim ledger review state.",
    relationship: "This affects a proposed code/entity relationship.",
    "abductive candidate": "Approval advances a provisional hypothesis to evidence review; it is not causal proof.",
    application: "This affects one quote-to-code application.",
  };
  return (labels[action] || "Review this item.") + " " + (suffixes[targetType] || "");
}

function setDecision(codeId, action) {
  const existing = decisions.get(codeId);
  if (existing && existing.action === action) {
    // Toggle off
    decisions.delete(codeId);
  } else {
    const d = { target_type: "code", target_id: codeId, action: action, rationale: "" };
    if (action === "modify") d.new_value = {};
    if (action === "merge") d.new_value = {};
    if (action === "split") d.new_value = { new_codes: [{ name: "" }, { name: "" }] };
    decisions.set(codeId, d);
  }
  rerenderCard(codeId);
  updateDecisionCount();
}

function setClaimDecision(claimId, action) {
  const existing = decisions.get(claimId);
  if (existing && existing.action === action) {
    decisions.delete(claimId);
  } else {
    const d = { target_type: "claim", target_id: claimId, action: action, rationale: "" };
    if (action === "modify") {
      const claim = currentClaimRows().find(function(c) { return c.id === claimId; });
      d.new_value = { claim_text: claim ? claim.claim_text || "" : "" };
    }
    decisions.set(claimId, d);
  }
  rerenderClaimCard(claimId);
  updateDecisionCount();
}

function setRelationshipDecision(relationshipId, action) {
  const existing = decisions.get(relationshipId);
  if (existing && existing.action === action) {
    decisions.delete(relationshipId);
  } else {
    const relationship = (projectData.relationships || []).find(function(r) { return r.id === relationshipId; });
    const d = {
      target_type: relationship.target_type,
      target_id: relationshipId,
      action: action,
      rationale: "",
    };
    if (action === "modify") {
      d.new_value = {
        relationship_type: relationship ? relationship.relationship_type || "" : "",
        strength: relationship && relationship.strength != null ? relationship.strength : 0,
      };
      if (relationship && relationship.target_type === "entity_relationship") {
        d.new_value.supporting_evidence = relationship.evidence || [];
      } else {
        d.new_value.evidence = relationship ? relationship.evidence || [] : [];
        d.new_value.conditions = relationship ? relationship.conditions || [] : [];
        d.new_value.consequences = relationship ? relationship.consequences || [] : [];
      }
    }
    decisions.set(relationshipId, d);
  }
  rerenderRelationshipCard(relationshipId);
  updateDecisionCount();
}

function setAbductiveCandidateDecision(candidateId, action) {
  const existing = decisions.get(candidateId);
  if (existing && existing.action === action) {
    decisions.delete(candidateId);
  } else {
    const candidate = (projectData.abductive_candidates || []).find(function(c) { return c.id === candidateId; });
    const d = {
      target_type: "abductive_candidate",
      target_id: candidateId,
      action: action,
      rationale: "",
    };
    if (action === "modify") {
      d.new_value = {
        explanation_text: candidate ? candidate.explanation_text || "" : "",
        mechanism_summary: candidate ? candidate.mechanism_summary || "" : "",
        rival_explanations: candidate ? candidate.rival_explanations || [] : [],
        observable_implications: candidate ? candidate.observable_implications || [] : [],
        evidence_gaps: candidate ? candidate.evidence_gaps || [] : [],
        confidence: candidate ? candidate.confidence : null,
      };
    }
    decisions.set(candidateId, d);
  }
  rerenderAbductiveCandidateCard(candidateId);
  updateDecisionCount();
}

function setAppDecision(appId, action, event) {
  if (event) event.stopPropagation();
  const existing = decisions.get(appId);
  if (existing && existing.action === action) {
    decisions.delete(appId);
  } else {
    decisions.set(appId, { target_type: "code_application", target_id: appId, action: action, rationale: "" });
  }
  // Re-render the parent code card
  const code = findCodeForApp(appId);
  if (code) rerenderCard(code.id);
  updateDecisionCount();
}

function updateRationale(codeId, value) {
  const d = decisions.get(codeId);
  if (d) d.rationale = value;
}

function updateModify(codeId, field, value) {
  const d = decisions.get(codeId);
  if (d && d.action === "modify") {
    if (!d.new_value) d.new_value = {};
    d.new_value[field] = value;
  }
}

function updateClaimModify(claimId, value) {
  const d = decisions.get(claimId);
  if (d && d.action === "modify") {
    d.new_value = { claim_text: value };
  }
}

function updateRelationshipModify(relationshipId, field, value, asLines) {
  const d = decisions.get(relationshipId);
  if (d && d.action === "modify") {
    if (!d.new_value) d.new_value = {};
    if (field === "strength") {
      const parsed = parseFloat(value);
      d.new_value[field] = isNaN(parsed) ? 0 : parsed;
    } else if (asLines) {
      d.new_value[field] = value.split("\n").map(function(v) { return v.trim(); }).filter(Boolean);
    } else {
      d.new_value[field] = value;
    }
  }
}

function updateAbductiveCandidateModify(candidateId, field, value, asLines) {
  const d = decisions.get(candidateId);
  if (d && d.action === "modify") {
    if (!d.new_value) d.new_value = {};
    if (field === "confidence") {
      const parsed = parseFloat(value);
      d.new_value[field] = isNaN(parsed) ? null : parsed;
    } else if (asLines) {
      d.new_value[field] = value.split("\n").map(function(v) { return v.trim(); }).filter(Boolean);
    } else {
      d.new_value[field] = value;
    }
  }
}

function updateMerge(codeId, targetId) {
  const d = decisions.get(codeId);
  if (d && d.action === "merge") {
    d.new_value = { merge_into: targetId };
  }
}

function updateSplit(codeId, index, value) {
  updateSplitField(codeId, index, "name", value);
}

function updateSplitField(codeId, index, field, value) {
  const d = decisions.get(codeId);
  if (d && d.action === "split") {
    if (!d.new_value) d.new_value = { new_codes: [] };
    while (d.new_value.new_codes.length <= index) d.new_value.new_codes.push({ name: "" });
    d.new_value.new_codes[index][field] = value;
  }
}

function updateSplitApplication(codeId, applicationId, newCodeId) {
  const d = decisions.get(codeId);
  if (d && d.action === "split") {
    if (!d.new_value) d.new_value = { new_codes: [] };
    if (!d.new_value.application_assignments) d.new_value.application_assignments = {};
    d.new_value.application_assignments[applicationId] = newCodeId;
  }
}

function addSplitRow(codeId) {
  const d = decisions.get(codeId);
  if (d && d.action === "split") {
    if (!d.new_value) d.new_value = { new_codes: [] };
    d.new_value.new_codes.push({ name: "" });
    rerenderCard(codeId);
  }
}

function toggleApps(codeId) {
  if (expandedCodes.has(codeId)) expandedCodes.delete(codeId);
  else expandedCodes.add(codeId);
  rerenderCard(codeId);
}

function rerenderCard(codeId) {
  const code = (projectData.codes || []).find(function(c) { return c.id === codeId; });
  if (!code) return;
  const el = document.getElementById("card-" + codeId);
  if (!el) return;
  const tmp = document.createElement("div");
  tmp.innerHTML = renderCodeCard(code);
  el.replaceWith(tmp.firstElementChild);
  activateReviewCard("card-" + codeId, false);
}

function rerenderClaimCard(claimId) {
  const claim = currentClaimRows().find(function(c) { return c.id === claimId; });
  if (!claim) return;
  const el = document.getElementById("claim-card-" + claimId);
  if (!el) return;
  const tmp = document.createElement("div");
  tmp.innerHTML = renderClaimCard(claim);
  el.replaceWith(tmp.firstElementChild);
  activateReviewCard("claim-card-" + claimId, false);
}

function rerenderRelationshipCard(relationshipId) {
  const relationship = (projectData.relationships || []).find(function(r) { return r.id === relationshipId; });
  if (!relationship) return;
  const el = document.getElementById("relationship-card-" + relationshipId);
  if (!el) return;
  const tmp = document.createElement("div");
  tmp.innerHTML = renderRelationshipCard(relationship);
  el.replaceWith(tmp.firstElementChild);
  activateReviewCard("relationship-card-" + relationshipId, false);
}

function rerenderAbductiveCandidateCard(candidateId) {
  const candidate = (projectData.abductive_candidates || []).find(function(c) { return c.id === candidateId; });
  if (!candidate) return;
  const el = document.getElementById("abductive-card-" + candidateId);
  if (!el) return;
  const tmp = document.createElement("div");
  tmp.innerHTML = renderAbductiveCandidateCard(candidate);
  el.replaceWith(tmp.firstElementChild);
  activateReviewCard("abductive-card-" + candidateId, false);
}

function setReviewMode(mode) {
  if (reviewMode === mode) return;
  reviewMode = mode;
  decisions = new Map();
  expandedCodes = new Set();
  focusedCardId = null;
  loadProject();
}

function updateModeButtons() {
  const codeBtn = document.getElementById("codeModeBtn");
  const claimBtn = document.getElementById("claimModeBtn");
  const negativeCaseBtn = document.getElementById("negativeCaseModeBtn");
  const relationshipBtn = document.getElementById("relationshipModeBtn");
  const abductiveCandidateBtn = document.getElementById("abductiveCandidateModeBtn");
  const codebookPolicyBtn = document.getElementById("codebookPolicyModeBtn");
  const manualCodingBtn = document.getElementById("manualCodingModeBtn");
  const calibrationBtn = document.getElementById("calibrationModeBtn");
  const approveAllBtn = document.getElementById("approveAllBtn");
  if (codeBtn) codeBtn.className = "btn mode-btn" + (reviewMode === "codes" ? " active" : "");
  if (claimBtn) claimBtn.className = "btn mode-btn" + (reviewMode === "claims" ? " active" : "");
  if (negativeCaseBtn) negativeCaseBtn.className = "btn mode-btn" + (reviewMode === "negative_cases" ? " active" : "");
  if (relationshipBtn) relationshipBtn.className = "btn mode-btn" + (reviewMode === "relationships" ? " active" : "");
  if (abductiveCandidateBtn) abductiveCandidateBtn.className = "btn mode-btn" + (reviewMode === "abductive_candidates" ? " active" : "");
  if (codebookPolicyBtn) codebookPolicyBtn.className = "btn mode-btn" + (reviewMode === "codebook_policy" ? " active" : "");
  if (manualCodingBtn) manualCodingBtn.className = "btn mode-btn" + (reviewMode === "manual_coding" ? " active" : "");
  if (calibrationBtn) calibrationBtn.className = "btn mode-btn" + (reviewMode === "calibration" ? " active" : "");
  if (approveAllBtn) approveAllBtn.style.display = reviewMode === "codes" ? "" : "none";
  document.querySelectorAll(".mode-btn").forEach(function(button) {
    const selected = button.classList.contains("active");
    button.setAttribute("role", "tab");
    button.setAttribute("aria-selected", selected ? "true" : "false");
    button.tabIndex = selected ? 0 : -1;
  });
}

async function freezeCalibrationRun() {
  try {
    const payload = JSON.parse(document.getElementById("calibrationRunJson").value);
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/calibration-runs", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to freeze calibration packet");
    }
    showToast("Calibration packet frozen. Record blind decisions before assisted review.", "success");
    await loadProject();
  } catch (e) {
    showToast(e.message || "Calibration packet could not be frozen.", "error");
  }
}

async function loadCalibrationReadout(runId) {
  const target = document.getElementById("calibration-readout-" + runId);
  try {
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/calibration-runs/" + runId + "/readout");
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Calibration readout unavailable");
    }
    const data = await resp.json();
    const blind = data.blind_fidelity || {};
    const assisted = data.assisted_review || {};
    target.innerHTML = '<div class="anchor-row"><strong>Blind fidelity</strong>: ' + escapeHtml(blind.status || "unknown") +
      '; exact F1: ' + escapeHtml(blind.metrics && blind.metrics.exact ? String(blind.metrics.exact.f1) : "not available") +
      '<br><strong>Assisted correction burden</strong>: accepted ' + escapeHtml(String(assisted.accept_count || 0)) +
      ', rejected ' + escapeHtml(String(assisted.reject_count || 0)) + ', edited ' + escapeHtml(String(assisted.edit_count || 0)) +
      '. This is not independent agreement.</div>';
  } catch (e) {
    target.innerHTML = '<div class="anchor-row">' + escapeHtml(e.message || "Readout unavailable") + '</div>';
  }
}

async function openAssistedReview(runId) {
  try {
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/calibration-runs/" + runId + "/open-assisted", { method: "POST" });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Could not open assisted review");
    }
    showToast("Blind coding is now closed; assisted review is open.", "success");
    await loadProject();
  } catch (e) {
    showToast(e.message || "Could not open assisted review.", "error");
  }
}

async function submitBlindCalibrationDecision(runId) {
  try {
    const payload = JSON.parse(document.getElementById("blind-json-" + runId).value);
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/calibration-runs/" + runId + "/blind-decisions", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Blind decision failed");
    }
    showToast("Blind decision saved; frozen model output remains hidden.", "success");
    await loadProject();
  } catch (e) {
    showToast(e.message || "Blind decision failed.", "error");
  }
}

async function loadAssistedApplications(runId) {
  const target = document.getElementById("assisted-applications-" + runId);
  try {
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/calibration-runs/" + runId + "/assisted-view");
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Assisted applications unavailable");
    }
    const data = await resp.json();
    let html = '<div class="anchor-list">';
    for (const app of data.model_applications || []) {
      html += '<div class="anchor-row"><div class="anchor-quote">"' + escapeHtml(app.quote_text || "") + '"</div><div class="anchor-meta">' + escapeHtml(app.code_id) + '</div>';
      html += '<button class="btn" onclick="recordAssistedAction(\'' + escapeAttr(runId) + '\',\'' + escapeAttr(app.id) + '\',\'accept\')">Accept</button><button class="btn" onclick="recordAssistedAction(\'' + escapeAttr(runId) + '\',\'' + escapeAttr(app.id) + '\',\'reject\')">Reject</button><button class="btn" onclick="recordAssistedEdit(\'' + escapeAttr(runId) + '\',\'' + escapeAttr(app.id) + '\')">Edit</button></div>';
    }
    target.innerHTML = html + '</div>';
  } catch (e) {
    target.innerHTML = '<div class="anchor-row">' + escapeHtml(e.message || "Assisted applications unavailable") + '</div>';
  }
}

async function recordAssistedAction(runId, modelApplicationId, action) {
  const actor = window.prompt("Reviewer identity:", "");
  if (actor === null) return;
  try {
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/calibration-runs/" + runId + "/assisted-reviews", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model_application_id: modelApplicationId, action: action, actor: actor }),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Assisted action failed");
    }
    showToast("Assisted " + action + " recorded as correction burden.", "success");
    await loadProject();
  } catch (e) {
    showToast(e.message || "Assisted action failed.", "error");
  }
}

async function recordAssistedEdit(runId, modelApplicationId) {
  const replacement = window.prompt("Replacement human decision ID (create it first):", "");
  if (!replacement) return;
  const actor = window.prompt("Reviewer identity:", "");
  if (actor === null) return;
  try {
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/calibration-runs/" + runId + "/assisted-reviews", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model_application_id: modelApplicationId, action: "edit", actor: actor, replacement_decision_id: replacement }),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Assisted edit failed");
    }
    showToast("Assisted edit recorded as correction burden.", "success");
    await loadProject();
  } catch (e) {
    showToast(e.message || "Assisted edit failed.", "error");
  }
}

async function submitManualCoding() {
  const codeIds = document.getElementById("manualCodeIds").value.split(",").map(function(value) { return value.trim(); }).filter(Boolean);
  const disposition = document.getElementById("manualDisposition").value;
  const payload = {
    doc_id: document.getElementById("manualDoc").value,
    start_char: Number(document.getElementById("manualStart").value),
    end_char: Number(document.getElementById("manualEnd").value),
    code_ids: disposition === "applied" ? codeIds : [],
    disposition: disposition,
    actor: document.getElementById("manualActor").value.trim(),
    rationale: document.getElementById("manualRationale").value,
    codebook_version: projectData.active_codebook_version,
    segment_id: disposition === "applied" ? null : (document.getElementById("manualSegment").value || null),
  };
  try {
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/manual-codings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to save human coding decision");
    }
    showToast("Human coding decision saved.", "success");
    await loadProject();
  } catch (e) {
    showToast(e.message || "Human coding decision failed.", "error");
  }
}

async function saveCodebookPolicy() {
  const field = document.getElementById("codebookPolicyJson");
  try {
    const payload = JSON.parse(field.value);
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/codebook/policy", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to save codebook policy");
    }
    showToast("Codebook policy saved.", "success");
    await loadProject();
  } catch (e) {
    showToast(e.message || "Policy JSON is invalid.", "error");
  }
}

async function saveExclusiveGroups() {
  try {
    const payload = JSON.parse(document.getElementById("exclusiveGroupsJson").value);
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/codebook/mutually-exclusive-groups", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    if (!resp.ok) { const err = await resp.json().catch(() => ({})); throw new Error(err.detail || "Failed to save exclusive groups"); }
    showToast("Exclusive groups saved; stale impact is recorded.", "success"); await loadProject();
  } catch (e) { showToast(e.message || "Exclusive groups JSON is invalid.", "error"); }
}

async function loadCodebookDiff() {
  const fromVersion = document.getElementById("diffFromVersion").value;
  const target = document.getElementById("codebookDiff");
  try {
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/codebook/diff?from_version=" + encodeURIComponent(fromVersion));
    if (!resp.ok) { const err = await resp.json().catch(() => ({})); throw new Error(err.detail || "Diff unavailable"); }
    const data = await resp.json();
    target.innerHTML = '<div class="anchor-row">v' + data.from_version + ' → v' + data.to_version + '; added: ' + escapeHtml(data.added_code_ids.join(", ") || "none") + '; removed: ' + escapeHtml(data.removed_code_ids.join(", ") || "none") + '; stale applications: ' + data.stale_application_count + '</div>';
  } catch (e) { target.innerHTML = '<div class="anchor-row">' + escapeHtml(e.message || "Diff unavailable") + '</div>'; }
}

async function importNativeCodebookSeed() {
  const field = document.getElementById("codebookSeedJson");
  try {
    const payload = JSON.parse(field.value);
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/codebook/seeds", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to import native seed");
    }
    showToast("Native codebook seed imported.", "success");
    await loadProject();
  } catch (e) {
    showToast(e.message || "Native seed JSON is invalid.", "error");
  }
}

async function composeNativeCodebookSeeds() {
  const field = document.getElementById("codebookCompositionJson");
  try {
    const payload = JSON.parse(field.value);
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/codebook/compose-native", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to compose codebook seeds");
    }
    showToast("Native/template codebook seeds composed.", "success");
    await loadProject();
  } catch (e) {
    showToast(e.message || "Composition JSON is invalid.", "error");
  }
}

async function prepareSeedMergeReview() {
  try {
    const payload = JSON.parse(document.getElementById("seedMergeReviewJson").value);
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/codebook/seed-reviews", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    if (!resp.ok) { const err = await resp.json().catch(() => ({})); throw new Error(err.detail || "Failed to prepare seed review"); }
    const result = await resp.json();
    document.getElementById("seedMergeReviewId").value = result.review.id;
    showToast("Seed-conflict review prepared; no codebook was activated.", "success"); await loadProject();
  } catch (e) { showToast(e.message || "Seed-review JSON is invalid.", "error"); }
}

async function resolveSeedMergeConflict() {
  const reviewId = document.getElementById("seedMergeReviewId").value.trim();
  const itemId = document.getElementById("seedMergeItemId").value.trim();
  try {
    if (!reviewId || !itemId) throw new Error("Review ID and conflict item ID are required");
    const payload = JSON.parse(document.getElementById("seedMergeResolutionJson").value);
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/codebook/seed-reviews/" + encodeURIComponent(reviewId) + "/items/" + encodeURIComponent(itemId) + "/decision", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    if (!resp.ok) { const err = await resp.json().catch(() => ({})); throw new Error(err.detail || "Failed to save seed-conflict resolution"); }
    showToast("Seed-conflict resolution saved; codebook remains inactive.", "success"); await loadProject();
  } catch (e) { showToast(e.message || "Seed-conflict resolution failed.", "error"); }
}

async function applySeedMergeReview() {
  const reviewId = document.getElementById("seedMergeReviewId").value.trim();
  try {
    if (!reviewId) throw new Error("Review ID is required");
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/codebook/seed-reviews/" + encodeURIComponent(reviewId) + "/apply", { method: "POST" });
    if (!resp.ok) { const err = await resp.json().catch(() => ({})); throw new Error(err.detail || "Failed to apply seed review"); }
    showToast("Resolved seed review applied atomically.", "success"); await loadProject();
  } catch (e) { showToast(e.message || "Seed-review activation failed.", "error"); }
}

async function importCsvCodebookSeed() {
  const sourceLabel = document.getElementById("codebookCsvSourceLabel").value.trim();
  const csvText = document.getElementById("codebookCsvText").value;
  try {
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/codebook/import-csv", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ csv_text: csvText, source_label: sourceLabel }),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to import CSV codebook");
    }
    showToast("CSV codebook seed imported.", "success");
    await loadProject();
  } catch (e) {
    showToast(e.message || "CSV import failed.", "error");
  }
}

async function enableAutonomousMode() {
  try {
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/codebook/preset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ preset: "autonomous" }),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to enable autonomous mode");
    }
    showToast("Autonomous mode enabled.", "success");
    await loadProject();
  } catch (e) {
    showToast(e.message || "Failed to enable autonomous mode.", "error");
  }
}

async function decideCodebookProposal(proposalId, action) {
  const rationale = window.prompt("Optional rationale for this " + action + " decision:", "");
  if (rationale === null) return;
  try {
    const resp = await fetch(
      API_BASE + "/projects/" + PROJECT_ID + "/codebook/proposals/" + proposalId + "/decision",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: action, rationale: rationale }),
      },
    );
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to decide codebook proposal");
    }
    showToast("Codebook proposal " + action + "d.", "success");
    await loadProject();
  } catch (e) {
    showToast(e.message || "Failed to decide codebook proposal.", "error");
  }
}

function updateDecisionCount() {
  const n = decisions.size;
  document.getElementById("decisionCount").textContent =
    n > 0 ? n + " decision" + (n !== 1 ? "s" : "") + " pending" : "";
  document.getElementById("saveBtn").disabled = n === 0;
}

function focusReviewTarget() {
  if (!reviewTargetId) {
    const cards = Array.from(document.querySelectorAll(".cards > .card"));
    const first = cards.find(function(card) {
      return Number(card.dataset.reviewPriority || 0) > 0;
    }) || cards[0];
    if (first) activateReviewCard(first.id, false);
    return;
  }
  const prefixes = {
    codes: "application-card-",
    claims: "claim-card-",
    negative_cases: "claim-card-",
    relationships: "relationship-card-",
    abductive_candidates: "abductive-card-",
  };
  const prefix = prefixes[reviewMode];
  if (!prefix) {
    showToast("This review mode does not support an exact target.", "error");
    return;
  }
  const targetId = prefix + reviewTargetId;
  const targets = Array.from(document.querySelectorAll("[id]")).filter(function(element) {
    return element.id === targetId;
  });
  if (targets.length !== 1) {
    showToast(
      targets.length === 0
        ? "Requested review target is unavailable in this mode."
        : "Requested review target is ambiguous in this mode.",
      "error"
    );
    return;
  }
  const target = targets[0];
  const card = target.closest(".cards > .card");
  if (card) activateReviewCard(card.id, false);
  target.style.outline = "3px solid #2563eb";
  target.setAttribute("tabindex", "-1");
  target.focus();
  target.scrollIntoView({ behavior: "smooth", block: "center" });
}

function activateReviewCard(cardId, moveFocus) {
  const card = document.getElementById(cardId);
  if (!card || !card.matches(".cards > .card")) return;
  document.querySelectorAll(".cards > .card").forEach(function(item) {
    const selected = item === card;
    item.classList.toggle("focused", selected);
    item.setAttribute("aria-selected", selected ? "true" : "false");
    item.tabIndex = selected ? 0 : -1;
  });
  focusedCardId = cardId;
  if (moveFocus) {
    card.focus({ preventScroll: true });
    if (window.innerWidth < 801) card.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

function findCodeForApp(appId) {
  for (const code of (projectData.codes || [])) {
    for (const app of (code.applications || [])) {
      if (app.id === appId) return code;
    }
  }
  return null;
}

// -------------------------------------------------------------------
// Submit
// -------------------------------------------------------------------

async function submitDecisions(andResume) {
  const decisionList = Array.from(decisions.values());
  if (decisionList.length === 0 && !andResume) {
    showToast("No decisions to save.", "error");
    return;
  }

  try {
    if (decisionList.length > 0) {
      const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/review/decisions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decisions: decisionList }),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to save decisions");
      }
      const result = await resp.json();
      showToast("Saved " + result.applied + " decisions.", "success");
    }

    if (andResume) {
      const resp2 = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/resume", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
      });
      if (!resp2.ok) {
        const err = await resp2.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to resume pipeline");
      }
      showToast("Pipeline resumed! Remaining stages running in background.", "success");
    }

    // Refresh data
    await loadProject();
  } catch (e) {
    showToast(e.message, "error");
  }
}

async function approveAll() {
  try {
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/review/approve-all", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || "Failed to approve all");
    }
    const result = await resp.json();
    showToast("Approved all " + result.applied + " codes.", "success");
    await loadProject();
  } catch (e) {
    showToast(e.message, "error");
  }
}

// -------------------------------------------------------------------
// Helpers
// -------------------------------------------------------------------

function showToast(msg, type) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.className = "toast toast-" + type;
  el.style.display = "block";
  setTimeout(function() { el.style.display = "none"; }, 4000);
}

function escapeHtml(s) {
  if (!s) return "";
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function escapeAttr(s) {
  if (!s) return "";
  return s.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function truncate(s, n) {
  if (!s || s.length <= n) return s;
  return s.slice(0, n) + "...";
}

function capitalize(s) {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function formatClaimScope(scope) {
  const parts = [];
  if (scope.code_ids && scope.code_ids.length) parts.push("codes " + scope.code_ids.join(", "));
  if (scope.doc_ids && scope.doc_ids.length) parts.push("docs " + scope.doc_ids.join(", "));
  if (scope.participant_ids && scope.participant_ids.length) parts.push("participants " + scope.participant_ids.join(", "));
  if (scope.corpus_level) parts.push("corpus");
  return parts.length ? parts.join("; ") : "unspecified";
}

// -------------------------------------------------------------------
// Init
// -------------------------------------------------------------------
document.addEventListener("click", function(event) {
  const card = event.target.closest(".cards > .card");
  if (card && !card.classList.contains("focused")) activateReviewCard(card.id, true);
});
document.addEventListener("keydown", function(event) {
  const card = event.target.closest(".cards > .card");
  if (card && !card.classList.contains("focused") && (event.key === "Enter" || event.key === " ")) {
    event.preventDefault();
    activateReviewCard(card.id, true);
  }
  const activeMode = event.target.closest(".mode-btn");
  if (!activeMode || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
  event.preventDefault();
  const buttons = Array.from(document.querySelectorAll(".mode-btn"));
  const index = buttons.indexOf(activeMode);
  const next = event.key === "Home" ? 0 : event.key === "End" ? buttons.length - 1 :
    (index + (event.key === "ArrowRight" ? 1 : -1) + buttons.length) % buttons.length;
  buttons[next].focus();
  buttons[next].click();
});
loadProject();
</script>
</body>
</html>
""")


def render_review_page(project_id: str) -> str:
    """Return the review HTML page with the project_id substituted in."""
    return _REVIEW_HTML.substitute(project_id=project_id)
