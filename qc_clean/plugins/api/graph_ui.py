"""
Self-contained HTML graph visualization UI served by the FastAPI server.

Uses string.Template so that CSS/JS curly braces don't need escaping.
Loads the pinned local Cytoscape.js asset for network-independent rendering.
"""

from html import escape
from string import Template


_GRAPH_HTML = Template(r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Analysis Graph</title>
<script src="/demo/assets/cytoscape-3.30.4.min.js"></script>
<style>
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
:root { --ink:#172033; --muted:#667085; --line:#dce2ec; --surface:#fff; --canvas:#f4f6fa; --indigo:#4f46e5; --indigo-dark:#3730a3; --teal:#0f766e; --warning-bg:#fff7db; --warning-ink:#7a4b00; --danger-bg:#fff0f0; --danger-ink:#9f1d1d; }
body { font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: var(--canvas); color: var(--ink); line-height: 1.5; display: flex; flex-direction: column; min-height: 100vh; }
a { color: var(--indigo-dark); text-decoration: none; }
a:hover { text-decoration: underline; }
button, input, select { font: inherit; }
button:focus-visible, a:focus-visible, input:focus-visible, select:focus-visible { outline: 3px solid #a5b4fc; outline-offset: 2px; }

/* Header */
.header { background: linear-gradient(120deg,#172554,#312e81 58%,#0f766e); color:#fff; padding: 18px clamp(16px,3vw,36px); display:flex; align-items:center; gap:20px; flex-wrap:wrap; box-shadow:0 4px 18px rgba(23,32,51,.15); }
.title-wrap { min-width:0; }
.eyebrow { color:#c7d2fe; font-size:11px; font-weight:800; letter-spacing:.12em; text-transform:uppercase; }
.header h1 { font-size:clamp(20px,2vw,28px); font-weight:750; line-height:1.2; overflow-wrap:anywhere; }
.nav-links { margin-left:auto; display:flex; gap:8px; font-size:13px; }
.nav-links a { color:#fff; border:1px solid rgba(255,255,255,.4); padding:7px 11px; border-radius:999px; background:rgba(255,255,255,.08); }

/* Tabs */
.tabs-wrap { position:sticky; top:0; z-index:30; }
.tabs { background:rgba(255,255,255,.96); border-bottom:1px solid var(--line); padding:8px clamp(12px,3vw,32px); display:flex; gap:5px; overflow-x:auto; scrollbar-width:thin; }
.tab { flex:0 0 auto; padding:8px 13px; font-size:13px; font-weight:650; cursor:pointer; background:transparent; border:1px solid transparent; border-radius:8px; color:#596277; transition:background .15s,color .15s,border-color .15s; }
.tab:hover { color:var(--ink); background:#f1f3f8; }
.tab.active { color:var(--indigo-dark); border-color:#c7d2fe; background:#eef2ff; }
.tabs-wrap::after { content:""; position:absolute; top:0; right:0; bottom:1px; width:40px; pointer-events:none; background:linear-gradient(to right, rgba(255,255,255,0), rgba(255,255,255,.96) 60%); opacity:0; transition:opacity .15s; }
.tabs-wrap.has-more-tabs::after { opacity:1; }
.workspace-status { padding:8px clamp(16px,3vw,36px); background:#eef2ff; color:#3730a3; border-bottom:1px solid #c7d2fe; font-size:12px; font-weight:600; }
.workspace-status.warning { background:var(--warning-bg); color:var(--warning-ink); border-color:#f4d37a; }

/* Toolbar */
.toolbar { background:var(--surface); border-bottom:1px solid var(--line); padding:10px clamp(16px,3vw,36px); display:flex; gap:10px; align-items:center; flex-wrap:wrap; }
.toolbar[hidden] { display: none; }
.toolbar input[type="text"], select { padding:8px 11px; border:1px solid #cbd3df; border-radius:8px; font-size:13px; background:#fff; color:var(--ink); }
.toolbar input[type="text"] { width:220px; }
.btn { padding:8px 13px; border:1px solid #cbd3df; border-radius:8px; font-size:13px; font-weight:650; cursor:pointer; background:#fff; color:#344054; transition:background .15s,border-color .15s; }
.btn:hover { background:#f7f8fa; border-color:#98a2b3; }
.btn-primary { background:var(--indigo); color:#fff; border-color:var(--indigo); }
.btn-primary:hover { background:var(--indigo-dark); }
.btn:disabled { opacity:.48; cursor:not-allowed; }
.btn:disabled:hover { background:#fff; border-color:#cbd3df; }
.stats-bar { margin-left:auto; font-size:12px; color:var(--muted); }
.graph-help { background:#f8fafc; border-bottom:1px solid var(--line); padding:9px clamp(16px,3vw,36px); font-size:13px; color:#475467; }
.graph-help strong { margin-right: 6px; }
.empty-note { position:absolute; left:24px; top:190px; z-index:10; max-width:390px; background:#fff; border:1px solid var(--line); border-radius:12px; padding:14px 16px; font-size:13px; color:#475467; box-shadow:0 8px 24px rgba(23,32,51,.1); display:none; }

/* Graph container */
#cy { flex:1; min-height:520px; background:radial-gradient(circle at 1px 1px,#dfe4ec 1px,transparent 0); background-size:24px 24px; position:relative; }

/* Detail panel */
.detail-panel { position:fixed; right:20px; top:160px; width:min(380px,calc(100vw - 32px)); background:#fff; border:1px solid var(--line); border-radius:14px; padding:20px; box-shadow:0 18px 50px rgba(23,32,51,.18); display:none; z-index:50; max-height:70vh; overflow-y:auto; }
.detail-panel h3 { font-size: 16px; font-weight: 600; margin-bottom: 8px; }
.detail-panel .close-btn { position: absolute; top: 8px; right: 12px; font-size: 18px; cursor: pointer; color: #888; background: none; border: none; }
.detail-panel .field { margin-bottom: 8px; }
.detail-panel .field-label { font-size: 11px; font-weight: 600; color: #888; text-transform: uppercase; }
.detail-panel .field-value { font-size: 13px; color: #333; }
.detail-panel .quotes { font-size: 12px; color: #555; font-style: italic; }
.badge { display:inline-flex; align-items:center; padding:3px 8px; border-radius:999px; font-size:11px; font-weight:750; background:#eef2ff; color:#3730a3; margin-right:4px; }
.badge.verified { background:#e8f7f2; color:#06705f; }
.badge.unanchored { background:#fff4e5; color:#9a4d00; }

/* Loading / empty */
.loading { display:flex; align-items:center; justify-content:center; height:100%; font-size:15px; color:var(--muted); }
.matrix-panel { flex:1; overflow:auto; padding:clamp(18px,3vw,36px); background:var(--canvas); }
.matrix-panel[hidden] { display: none; }
.matrix-controls { display:flex; gap:12px; align-items:center; margin-bottom:16px; background:#fff; border:1px solid var(--line); border-radius:12px; padding:12px 14px; }
.matrix-controls[hidden] { display: none; }
.table-shell { overflow:auto; border:1px solid var(--line); border-radius:12px; background:#fff; box-shadow:0 3px 12px rgba(23,32,51,.04); }
.matrix-table { border-collapse:separate; border-spacing:0; background:#fff; width:max-content; min-width:100%; font-size:13px; }
.matrix-table th, .matrix-table td { border-right:1px solid #e8ebf0; border-bottom:1px solid #e8ebf0; padding:9px; text-align:left; }
.matrix-table th { background:#f8fafc; position:sticky; top:0; z-index:1; color:#475467; font-size:12px; }
.matrix-table th:first-child { left: 0; z-index: 2; }
.matrix-code { position:sticky; left:0; background:#fff; min-width:220px; z-index:1; }
.matrix-cell { width:100%; min-width:105px; padding:8px; border:0; border-radius:7px; background:#f8fafc; color:#344054; cursor:pointer; text-align:center; }
.matrix-cell.has-data { background:#eef2ff; color:#3730a3; font-weight:750; }
.matrix-cell:hover, .matrix-cell:focus { background:#dbeafe; }
.matrix-warning, .matrix-error, .matrix-success { margin:10px 0; padding:12px 14px; border-radius:10px; font-size:13px; border:1px solid; }
.matrix-warning { background:var(--warning-bg); color:var(--warning-ink); border-color:#f4d37a; } .matrix-error { background:var(--danger-bg); color:var(--danger-ink); border-color:#ffcaca; }
.matrix-success { background:#e8f7f2; color:#06705f; border-color:#92d8c9; }
.evidence-drawer { margin-top:18px; max-width:980px; background:#fff; border:1px solid var(--line); border-left:4px solid var(--indigo); border-radius:12px; padding:18px; box-shadow:0 6px 20px rgba(23,32,51,.06); }
.evidence-item { border-top:1px solid #e8ebf0; padding:14px 0; } .evidence-item:first-of-type { border-top:0; }
.evidence-item small { overflow-wrap:anywhere; }
.evidence-quote { white-space: pre-wrap; font-style: italic; margin: 6px 0; }
.section-heading { margin-bottom:14px; }
.section-heading h2 { font-size:clamp(22px,3vw,30px); line-height:1.2; margin-bottom:5px; }
.section-heading p { color:var(--muted); max-width:760px; }
.metric-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px; margin:18px 0 24px; }
.metric { background:#fff; border:1px solid var(--line); border-radius:12px; padding:14px; }
.metric strong { display:block; font-size:24px; color:#312e81; line-height:1.1; }
.metric span { color:var(--muted); font-size:12px; }
.tour-hero { max-width:1000px; margin:20px 0; padding:32px clamp(20px,4vw,40px); background:linear-gradient(120deg,#4338ca,#4f46e5 65%,#3730a3); border-radius:20px; box-shadow:0 14px 34px rgba(55,48,163,.3); display:flex; gap:22px; align-items:flex-start; }
.tour-hero-icon { flex:0 0 auto; width:52px; height:52px; border-radius:14px; background:rgba(255,255,255,.16); display:grid; place-items:center; font-size:20px; color:#fff; }
.tour-hero-body h2 { font-size:clamp(22px,2.6vw,28px); color:#fff; margin-bottom:8px; }
.tour-hero-body p { color:#e0e7ff; font-size:14px; line-height:1.55; max-width:640px; margin-bottom:18px; }
.tour-hero-button { display:inline-flex; align-items:center; gap:8px; background:#fff; color:#3730a3; border:0; border-radius:12px; padding:14px 28px; font-size:16px; font-weight:800; cursor:pointer; box-shadow:0 8px 18px rgba(0,0,0,.18); transition:transform .12s ease; }
.tour-hero-button:hover { transform:translateY(-1px); }
.tour-hero-note { color:#c7d2fe !important; font-size:12px !important; margin:14px 0 0 !important; }
.walkthrough-secondary { max-width:1000px; margin:16px 0 0; padding:14px 16px; opacity:.85; }
.walkthrough-secondary h3 { font-size:14px; }
.walkthrough-secondary .btn { font-size:12px; padding:7px 12px; }
.tour-highlight { position:fixed; z-index:200; border-radius:10px; box-shadow:0 0 0 9999px rgba(15,23,42,.6); pointer-events:none; transition:top .2s,left .2s,width .2s,height .2s; }
.tour-callout { position:fixed; z-index:201; width:320px; max-width:calc(100vw - 24px); background:#fff; border-radius:14px; padding:18px; box-shadow:0 12px 32px rgba(15,23,42,.35); transition:top .2s,left .2s; }
.tour-callout .tour-eyebrow { font-size:11px; font-weight:800; letter-spacing:.08em; text-transform:uppercase; color:#4f46e5; margin-bottom:6px; }
.tour-callout h3 { font-size:16px; margin-bottom:8px; }
.tour-callout p { font-size:13px; color:#465268; line-height:1.5; }
.tour-controls { display:flex; align-items:center; justify-content:space-between; margin-top:14px; }
.tour-controls-right { display:flex; gap:8px; }
.relationship-card { background:#fff; border:1px solid var(--line); border-radius:14px; padding:18px; box-shadow:0 3px 12px rgba(23,32,51,.04); }
.relationship-card h3 { margin-bottom:6px; font-size:16px; }
.relationship-card p { color:#566176; font-size:13px; margin-bottom:12px; }
.relationship-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:18px; margin-top:18px; }
.relationship-list { display:grid; gap:10px; margin-top:12px; }
.relationship-card .relationship-list article { border:1px solid #e8ebf0; border-radius:10px; padding:12px; }
.query-layout { display:grid; grid-template-columns:minmax(280px,380px) minmax(0,1fr); gap:18px; align-items:start; }
.query-form { background:#fff; border:1px solid var(--line); border-radius:14px; padding:18px; display:grid; gap:12px; box-shadow:0 3px 12px rgba(23,32,51,.04); }
.query-form label { display:grid; gap:5px; color:#475467; font-size:12px; font-weight:700; }
.query-form input,.query-form select { width:100%; padding:9px 11px; border:1px solid #cbd3df; border-radius:8px; background:#fff; color:var(--ink); }
.query-form .inline-check { display:flex; align-items:center; gap:8px; }
.query-form .inline-check input { width:auto; }
.query-list { display:grid; gap:12px; }
.query-card { background:#fff; border:1px solid var(--line); border-radius:12px; padding:15px; }
.query-card h3 { margin-bottom:4px; }
.query-actions { display:flex; flex-wrap:wrap; gap:8px; margin-top:10px; }
.query-result { margin-top:20px; }
.query-segment { white-space:pre-wrap; background:#f8fafc; border:1px solid #e8ebf0; border-radius:8px; padding:10px; margin:8px 0; }
.attribute-layout { display:grid; grid-template-columns:minmax(300px,1fr) minmax(360px,1.25fr); gap:18px; align-items:start; }
.attribute-stack { display:grid; gap:14px; }
.attribute-card { background:#fff; border:1px solid var(--line); border-radius:14px; padding:18px; box-shadow:0 3px 12px rgba(23,32,51,.04); }
.attribute-card h3 { margin-bottom:8px; }
.attribute-card label { display:grid; gap:5px; margin-top:10px; color:#475467; font-size:12px; font-weight:700; }
.attribute-card input,.attribute-card select,.attribute-card textarea { width:100%; padding:9px 11px; border:1px solid #cbd3df; border-radius:8px; background:#fff; color:var(--ink); font:inherit; }
.attribute-row { display:grid; grid-template-columns:minmax(120px,1fr) minmax(160px,1.2fr); gap:10px; align-items:end; padding:10px 0; border-top:1px solid #e8ebf0; }
.attribute-row:first-of-type { border-top:0; }
.comparison-bars { display:grid; gap:12px; margin-top:14px; }
.comparison-bar { display:grid; grid-template-columns:minmax(130px,220px) minmax(120px,1fr) auto; gap:12px; align-items:center; }
.bar-track { height:18px; background:#eef2f6; border-radius:999px; overflow:hidden; }
.bar-fill { height:100%; background:linear-gradient(90deg,#4f46e5,#0f766e); border-radius:999px; min-width:2px; }
.bar-empty { color:var(--muted); font-weight:700; }
.sequence-layout { display:grid; grid-template-columns:minmax(250px,320px) minmax(0,1fr); gap:18px; align-items:start; }
.sequence-controls { background:#fff; border:1px solid var(--line); border-radius:14px; padding:18px; display:grid; gap:12px; position:sticky; top:12px; }
.sequence-controls label { display:grid; gap:5px; color:#475467; font-size:12px; font-weight:700; }
.sequence-controls select { width:100%; padding:9px 11px; border:1px solid #cbd3df; border-radius:8px; background:#fff; color:var(--ink); }
.sequence-list { display:grid; gap:12px; position:relative; padding-left:26px; }
.sequence-list::before { content:""; position:absolute; left:8px; top:8px; bottom:8px; width:2px; background:#c7d2fe; }
.sequence-event { position:relative; width:100%; text-align:left; background:#fff; border:1px solid var(--line); border-radius:12px; padding:15px; color:var(--ink); cursor:pointer; }
.sequence-event::before { content:""; position:absolute; left:-24px; top:20px; width:12px; height:12px; border-radius:50%; background:#4f46e5; border:3px solid #eef2ff; }
.sequence-event:hover,.sequence-event:focus { border-color:#818cf8; box-shadow:0 4px 14px rgba(79,70,229,.12); outline:none; }
.sequence-event p { margin:7px 0; white-space:pre-wrap; }
.sequence-meta { color:var(--muted); font-size:12px; overflow-wrap:anywhere; }
.writeup-shell { max-width:980px; display:grid; gap:18px; }
.writeup-section { background:#fff; border:1px solid var(--line); border-radius:14px; padding:20px; box-shadow:0 3px 12px rgba(23,32,51,.04); }
.writeup-section h3 { margin-bottom:8px; }
.writeup-quote { margin:14px 0 0; padding:14px 16px; border-left:4px solid var(--teal); background:#f3faf8; border-radius:0 10px 10px 0; }
.writeup-quote blockquote { white-space:pre-wrap; font-style:italic; }
.writeup-quote footer { margin-top:8px; color:var(--muted); font-size:12px; overflow-wrap:anywhere; }
.writeup-citation { font-weight:800; color:var(--teal); }
.code-id { color:var(--muted); font-size:11px; overflow-wrap:anywhere; }
.verify-details { margin-top:4px; font-size:11px; }
.verify-details summary { color:var(--muted); cursor:pointer; display:inline; }
.verify-details code { display:block; color:var(--muted); overflow-wrap:anywhere; margin-top:2px; }
.empty-state { padding:24px; border:1px dashed #b8c0cc; border-radius:12px; color:var(--muted); background:#fafbfc; }
.error-state h2 { font-size:17px; margin-bottom:5px; }
@media (max-width: 760px) { .header { align-items:flex-start; } .nav-links { margin-left:0; width:100%; } .tabs-wrap { position:static; } .matrix-panel { padding:16px 12px 28px; } .metric-grid { grid-template-columns:repeat(2,minmax(0,1fr)); } .relationship-grid,.query-layout,.attribute-layout,.sequence-layout { grid-template-columns:1fr; } .sequence-controls { position:static; } .attribute-row,.comparison-bar { grid-template-columns:1fr; } .matrix-controls { align-items:flex-start; flex-direction:column; } .stats-bar { margin-left:0; width:100%; } #cy { min-height:500px; } .detail-panel { right:16px; top:150px; } }
</style>
</head>
<body>

<div class="header">
  <div class="title-wrap"><div class="eyebrow">Qualitative Coding</div><h1 id="projectName">Analysis Workspace</h1></div>
  <div class="nav-links">
    $navigation_links
  </div>
</div>

<div class="tabs-wrap" id="tabsWrap">
<div class="tabs" role="tablist" aria-label="Analysis workspace views" id="tabsScroll">
  <button type="button" class="tab active" role="tab" aria-selected="true" tabindex="0" data-view="walkthrough" onclick="switchView('walkthrough')">Walkthrough</button>
  <button type="button" class="tab" role="tab" aria-selected="false" tabindex="-1" data-view="writeup" onclick="switchView('writeup')">Write-up</button>
  <button type="button" class="tab" role="tab" aria-selected="false" tabindex="-1" data-view="manuscript" onclick="switchView('manuscript')">Manuscript/Paper</button>
  <button type="button" class="tab" role="tab" aria-selected="false" tabindex="-1" data-view="human_comparison" onclick="switchView('human_comparison')">Human Comparison</button>
  <button type="button" class="tab" role="tab" aria-selected="false" tabindex="-1" data-view="matrix" onclick="switchView('matrix')">Evidence Matrix</button>
  <button type="button" class="tab" role="tab" aria-selected="false" tabindex="-1" data-view="attention" onclick="switchView('attention')">Attention</button>
  <button type="button" class="tab" role="tab" aria-selected="false" tabindex="-1" data-view="cooccurrence" onclick="switchView('cooccurrence')">Relationships</button>
  <button type="button" class="tab" role="tab" aria-selected="false" tabindex="-1" data-view="saved_queries" onclick="switchView('saved_queries')">Saved Queries</button>
  <button type="button" class="tab" role="tab" aria-selected="false" tabindex="-1" data-view="cases" onclick="switchView('cases')">Cases &amp; Attributes</button>
  <button type="button" class="tab" role="tab" aria-selected="false" tabindex="-1" data-view="sequence" onclick="switchView('sequence')">Source Sequence</button>
  <button type="button" class="tab" role="tab" aria-selected="false" tabindex="-1" data-view="hierarchy" onclick="switchView('hierarchy')">Code Hierarchy</button>
  <button type="button" class="tab" role="tab" aria-selected="false" tabindex="-1" data-view="relationships" onclick="switchView('relationships')">Code Network</button>
  <button type="button" class="tab" role="tab" aria-selected="false" tabindex="-1" data-view="entities" onclick="switchView('entities')">Entity Map</button>
  <button type="button" class="tab" role="tab" aria-selected="false" tabindex="-1" data-view="claims" onclick="switchView('claims')">Claim Graph</button>
  <a class="tab" data-view="review_calibration" href="/review/$project_id?mode=calibration" title="Blind-then-assisted calibration against a frozen packet, with a scored fidelity readout. Opens the review workspace.">Calibration</a>
  <a class="tab" data-view="review_abductive" href="/review/$project_id?mode=abductive_candidates" title="Provisional explanations with rivals, implications, and evidence gaps. Opens the review workspace.">Abductive Candidates</a>
</div>
</div>
<div class="workspace-status" id="workspaceStatus" role="status">Loading project basis…</div>

<div class="toolbar" id="graphToolbar">
  <input type="text" id="searchInput" placeholder="Search nodes..." oninput="searchNodes(this.value)">
  <button class="btn" onclick="fitGraph()">Fit to View</button>
  <button class="btn" onclick="downloadPNG()">Download PNG</button>
  <span class="stats-bar" id="statsBar"></span>
</div>

<div class="graph-help" id="graphHelp">
  <strong>What this graph shows:</strong>
  Code Hierarchy shows parent-child codebook links. Code Relationships shows non-hierarchy analytic links. Entity Map shows extracted entities and entity links.
</div>

<div id="cy">
  <div class="loading" id="loadingMsg">Loading graph data...</div>
</div>
<main class="matrix-panel" id="matrixPanel" role="tabpanel" aria-live="polite">
  <div class="matrix-controls" id="analysisControls"><label for="analysisLayer">Coding layer</label><select id="analysisLayer" onchange="reloadMatrix()"><option value="model">Model</option><option value="human">Human</option></select><span id="matrixSummary"></span></div>
  <div id="matrixContent" aria-live="polite"></div>
  <section class="evidence-drawer" id="evidenceDrawer" hidden aria-live="polite" tabindex="-1"></section>
</main>
<div class="empty-note" id="emptyNote"></div>

<div class="detail-panel" id="detailPanel" role="dialog" aria-modal="false" aria-label="Graph item details">
  <button class="close-btn" onclick="closeDetail()" aria-label="Close details">&times;</button>
  <div id="detailContent"></div>
</div>

<script>
const PROJECT_ID = "$project_id";
const API_BASE = "";

let cy = null;
let currentView = "walkthrough";
let codeData = null;
let entityData = null;
let claimData = null;
let matrixData = null;
let selectedEvidence = null;
let attentionPage = null;
let savedQueries = [];
let savedQueryResult = null;
let analysisSubjects = null;
let attributeComparison = null;
let attributeEvidencePage = null;
let attributeEvidenceGroupKey = null;
let sequencePage = null;
let sequenceQuery = null;
let sequenceLoading = false;
let sourcedWriteup = null;
let analysisManuscript = null;
let humanComparison = null;
let loadErrors = {};
let tourStepIndex = -1;
let tourRepositionHandler = null;

// One step per real tab in the nav bar, in the same left-to-right order,
// so the tour is a complete walk through every view of a finished
// analysis — not a curated subset.
const TOUR_STEPS = [
  {
    view: "writeup",
    selector: ".writeup-section",
    title: "Write-up — the plain-language summary",
    body: "Start here for the big picture. Each finding is written in plain language, with the exact quotes that support it right underneath. If a statement has no quote backing it, it isn't shown as a finding — it goes under “Needs evidence” instead.",
  },
  {
    view: "matrix",
    selector: ".matrix-table",
    title: "Evidence Matrix — every code and quote",
    body: "A table of every theme the analysis found, organized by document. Click any cell with a number to see the exact passages behind it — every result here traces back to a quote you can check yourself.",
  },
  {
    view: "attention",
    selector: "#matrixContent",
    title: "Attention — what still needs a look",
    body: "Anything incomplete, uncertain, or waiting on your review shows up here, so nothing gets missed. Worth a glance, not something to memorize.",
  },
  {
    view: "cooccurrence",
    selector: ".relationship-grid",
    title: "Relationships — two different things, kept apart",
    body: "Some codes just happen to show up in the same passage — that's simple overlap, shown on the left. Others are connections the analysis specifically pointed out, like one idea influencing another — shown on the right. They're kept separate so overlap never gets mistaken for a real connection.",
  },
  {
    view: "saved_queries",
    selector: "#savedQueryForm",
    title: "Saved Queries — ask your own question",
    body: "Search for a specific combination of themes — for example, “code A and code B in the same passage” — and save that search to run again later.",
  },
  {
    view: "cases",
    selector: "#matrixContent",
    title: "Cases & Attributes — compare groups",
    body: "If you've tagged participants or documents with attributes, like role or location, compare how themes differ across those groups — with the exact evidence behind every comparison.",
  },
  {
    view: "sequence",
    selector: ".sequence-layout",
    title: "Source Sequence — read one document in order",
    body: "Follow all the coding for a single document from start to finish, in the order it appears in the original text. This is reading order, not a timeline.",
  },
  {
    view: "hierarchy",
    selector: "#cy",
    title: "Code Hierarchy — how your codes are grouped",
    body: "A map of which codes sit under broader ones in your codebook. Click any circle for detail — where something sits on this map isn't evidence of anything by itself.",
  },
  {
    view: "relationships",
    selector: "#cy",
    title: "Code Network — codes the analysis connected",
    body: "A map of the connections the analysis drew between codes — for example, one idea creating tension with another, or leading into it.",
  },
  {
    view: "entities",
    selector: "#cy",
    title: "Entity Map — people, places, and things",
    body: "A map of the people, organizations, and other things named across your documents, and how they connect to each other.",
  },
  {
    view: "claims",
    selector: "#cy",
    title: "Claim Graph — every claim, mapped",
    body: "A map of every claim the analysis made and the evidence behind it.",
  },
  {
    view: "walkthrough",
    selector: ".tabs",
    title: "You're ready",
    body: "That was every tab up here. Evidence Matrix and Write-up are the two you'll use most day to day — the rest are here for when you need something specific. One more thing worth knowing: the “Review &amp; approve” link at the top opens a separate workspace where you can approve, edit, or reject individual codes and claims — nothing here changes until you save a decision there. When you upload your own documents, you'll land back on this same page, and this tour will be waiting whenever you want it again.",
  },
];

// -------------------------------------------------------------------
// Color palettes
// -------------------------------------------------------------------
const LEVEL_COLORS = ["#2563eb", "#059669", "#d97706", "#7c3aed", "#dc2626"];
const REL_COLORS = {
  "related_to": "#6b7280",
  "causes": "#dc2626",
  "influences": "#d97706",
  "part_of": "#2563eb",
  "leads_to": "#059669",
  "contradicts": "#7c3aed",
};

// -------------------------------------------------------------------
// Data loading
// -------------------------------------------------------------------
async function loadCodeData() {
  try {
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/graph/codes");
    if (!resp.ok) throw new Error(await responseError(resp, "Failed to load code data"));
    codeData = await resp.json();
    delete loadErrors.codes;
    document.getElementById("projectName").textContent = codeData.project_name || "Analysis Workspace";
  } catch (e) {
    codeData = null;
    loadErrors.codes = e.message;
  }
}

async function loadEntityData() {
  try {
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/graph/entities");
    if (!resp.ok) throw new Error(await responseError(resp, "Failed to load entity data"));
    entityData = await resp.json();
    delete loadErrors.entities;
  } catch (e) {
    entityData = null;
    loadErrors.entities = e.message;
  }
}

async function loadClaimData() {
  try {
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/graph/claims");
    if (!resp.ok) throw new Error(await responseError(resp, "Failed to load claim data"));
    claimData = await resp.json();
    delete loadErrors.claims;
  } catch (e) {
    claimData = null;
    loadErrors.claims = e.message;
  }
}

async function loadMatrixData() {
  const layer = document.getElementById("analysisLayer").value;
  const content = document.getElementById("matrixContent");
  content.textContent = "Loading evidence matrix…";
  try {
    const resp = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/analysis/matrix?layer=" + encodeURIComponent(layer));
    if (!resp.ok) throw new Error((await resp.json()).detail || "Failed to load evidence matrix");
    matrixData = await resp.json();
    delete loadErrors.matrix;
    document.getElementById("projectName").textContent = matrixData.project_name || "Analysis Workspace";
    updateWorkspaceStatus();
  } catch (e) {
    matrixData = null;
    loadErrors.matrix = e.message;
    content.innerHTML = '<div class="matrix-error">' + escapeHtml(e.message) + "</div>";
    updateWorkspaceStatus();
  }
}

async function loadAnalysisSubjects() {
  try {
    const response = await fetch(
      API_BASE + "/projects/" + PROJECT_ID + "/analysis-subjects"
    );
    if (!response.ok) {
      throw new Error(await responseError(response, "Failed to load cases and attributes"));
    }
    analysisSubjects = await response.json();
    delete loadErrors.analysisSubjects;
  } catch (error) {
    analysisSubjects = null;
    loadErrors.analysisSubjects = error.message;
  }
}

async function loadSourcedWriteup() {
  try {
    const response = await fetch(
      API_BASE + "/projects/" + PROJECT_ID + "/analysis/sourced-writeup"
    );
    if (!response.ok) {
      throw new Error(await responseError(response, "Sourced write-up unavailable"));
    }
    sourcedWriteup = await response.json();
    delete loadErrors.sourcedWriteup;
  } catch (error) {
    sourcedWriteup = null;
    loadErrors.sourcedWriteup = error.message;
  }
}

async function loadAnalysisManuscript() {
  try {
    const response = await fetch(
      API_BASE + "/projects/" + PROJECT_ID + "/analysis/manuscript"
    );
    if (!response.ok) {
      throw new Error(await responseError(response, "Manuscript unavailable"));
    }
    analysisManuscript = await response.json();
    delete loadErrors.analysisManuscript;
  } catch (error) {
    analysisManuscript = null;
    loadErrors.analysisManuscript = error.message;
  }
}

async function loadHumanComparison() {
  try {
    const response = await fetch(
      API_BASE + "/projects/" + PROJECT_ID + "/analysis/human-comparison"
    );
    if (!response.ok) {
      throw new Error(await responseError(response, "Human comparison unavailable"));
    }
    humanComparison = await response.json();
    delete loadErrors.humanComparison;
  } catch (error) {
    humanComparison = null;
    loadErrors.humanComparison = error.message;
  }
}

async function reloadMatrix() {
  await loadMatrixData();
  renderMatrix();
}

function renderMatrix() {
  const cyElement = document.getElementById("cy");
  const panel = document.getElementById("matrixPanel");
  const content = document.getElementById("matrixContent");
  const drawer = document.getElementById("evidenceDrawer");
  cyElement.style.display = "none";
  document.getElementById("graphToolbar").hidden = true;
  panel.hidden = false;
  document.getElementById("graphHelp").innerHTML = "<strong>What this workspace shows:</strong> Direct coding records by code and document. Select a nonzero cell to inspect retained source evidence.";
  document.getElementById("statsBar").textContent = matrixData ? matrixData.totals.records_count + " coding records" : "";
  document.getElementById("matrixSummary").textContent = matrixData ? matrixData.basis.layer + " · " + matrixData.totals.codes_count + " codes · " + matrixData.totals.documents_count + " documents · codebook v" + matrixData.basis.codebook_version + " · " + matrixData.basis.unit : "";
  if (!matrixData) return;
  drawer.hidden = true;
  let html = "";
  (matrixData.warnings || []).forEach(function(warning) { html += '<div class="matrix-warning">' + escapeHtml(warning) + "</div>"; });
  if (matrixData.rows.length === 0 || matrixData.documents.length === 0) {
    content.innerHTML = html + '<p class="matrix-warning">No active codes or source documents are available for this matrix.</p>';
    return;
  }
  html += '<div class="table-shell"><table class="matrix-table"><thead><tr><th scope="col">Code</th>';
  matrixData.documents.forEach(function(document) { html += '<th scope="col">' + escapeHtml(document.name) + "</th>"; });
  html += "</tr></thead><tbody>";
  matrixData.rows.forEach(function(row) {
    html += '<tr><th scope="row" class="matrix-code" style="padding-left:' + (8 + row.level * 16) + 'px">' + escapeHtml(row.name) + " <small>(" + row.direct_count + ")</small></th>";
    row.cells.forEach(function(cell) {
      const fullLabel = cell.count === 0 ? "0 records" : cell.count + " records: " + cell.verified_count + " verified, " + cell.unanchored_count + " unanchored";
      const visibleLabel = cell.count === 0 ? "—" : cell.count + (cell.unanchored_count ? " · review" : " · verified");
      html += '<td><button type="button" class="matrix-cell' + (cell.count ? " has-data" : "") + '" data-code-id="' + encodeURIComponent(row.code_id) + '" data-document-id="' + encodeURIComponent(cell.document_id) + '" aria-label="' + escapeHtml(row.name + ", " + cell.document_id + ": " + fullLabel) + '"' + (cell.count ? "" : " disabled") + '>' + visibleLabel + "</button></td>";
    });
    html += "</tr>";
  });
  content.innerHTML = html + "</tbody></table></div>";
}

async function selectMatrixCell(codeId, documentId, offset = 0) {
  const drawer = document.getElementById("evidenceDrawer");
  drawer.hidden = false;
  drawer.textContent = "Loading source evidence…";
  focusEvidenceDrawer();
  selectedEvidence = { codeId: codeId, documentId: documentId, offset: offset };
  const layer = document.getElementById("analysisLayer").value;
  try {
    const url = API_BASE + "/projects/" + PROJECT_ID + "/analysis/evidence?code_id=" + encodeURIComponent(codeId) + "&document_id=" + encodeURIComponent(documentId) + "&layer=" + encodeURIComponent(layer) + "&limit=50&offset=" + encodeURIComponent(offset);
    const resp = await fetch(url);
    if (!resp.ok) throw new Error((await resp.json()).detail || "Failed to load source evidence");
    const page = await resp.json();
    let html = "<h2>Evidence</h2><p>Showing " + page.returned + " of " + page.total + " record(s) for <strong>" + escapeHtml(codeName(codeId)) + "</strong>.</p>";
    page.evidence.forEach(function(item) {
      html += '<article class="evidence-item"><strong>' + escapeHtml(item.document_name) + "</strong> <span class=\"badge\">" + escapeHtml(item.integrity) + "</span>";
      html += '<div class="evidence-quote">“' + escapeHtml(item.quote_text) + "”</div>";
      html += "<small>speaker: " + escapeHtml(item.speaker || "not recorded") + "; offsets: " + escapeHtml(String(item.start_char)) + "–" + escapeHtml(String(item.end_char)) + "</small>" + verifyDetailsHtml(item.quote_hash);
      if (item.integrity === "verified" && item.layer === "model") html += '<p><button type="button" class="btn" data-save-evidence-record-id="' + encodeURIComponent(item.record_id) + '">Save to evidence collection</button></p>';
      html += "</article>";
    });
    html += '<p><button type="button" class="btn" data-theme-profile-code-id="' + encodeURIComponent(codeId) + '">Open theme profile</button></p>';
    html += '<p><button type="button" class="btn" data-evidence-page="previous"' + (page.offset === 0 ? " disabled" : "") + '>Previous</button> <button type="button" class="btn" data-evidence-page="next"' + (page.offset + page.returned >= page.total ? " disabled" : "") + '>Next</button></p>';
    drawer.innerHTML = html;
  } catch (e) {
    drawer.innerHTML = '<div class="matrix-error">' + escapeHtml(e.message) + "</div>";
  }
}

async function showThemeProfile(codeId) {
  const drawer = document.getElementById("evidenceDrawer");
  drawer.hidden = false; drawer.textContent = "Loading theme profile…";
  focusEvidenceDrawer();
  const layer = document.getElementById("analysisLayer").value;
  try {
    const response = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/analysis/themes/" + encodeURIComponent(codeId) + "?layer=" + encodeURIComponent(layer));
    if (!response.ok) throw new Error((await response.json()).detail || "Theme profile unavailable");
    const profile = await response.json();
    let html = "<h2>" + escapeHtml(profile.code.name) + "</h2><p>Evidence: " + profile.totals.evidence_count + "; claims: " + profile.totals.claims_count + "; negative cases: " + profile.totals.negative_cases_count + "; patterns: " + profile.totals.patterns_count + "; relationships: " + profile.totals.relationships_count + ".</p>";
    function linkedList(title, rows, textFor) {
      if (!rows.length) return "<h3>" + title + "</h3><p>None linked by explicit identity.</p>";
      return "<h3>" + title + "</h3><ul>" + rows.map(function(row) {
        const label = textFor(row);
        return "<li>" + (row.review_url ? '<a href="' + escapeHtml(row.review_url) + '">' + escapeHtml(label) + "</a>" : escapeHtml(label)) + "</li>";
      }).join("") + "</ul>";
    }
    html += linkedList("Claims", profile.claims, function(row) { return row.claim_text; });
    html += linkedList("Negative cases", profile.negative_cases, function(row) { return row.claim_text; });
    html += linkedList("Patterns", profile.patterns, function(row) { return row.summary; });
    html += linkedList("Code relationships", profile.relationships, function(row) { return row.relationship_type + ": " + row.source_code_id + " → " + row.target_code_id; });
    if (profile.truncated_sections.length) html += '<p class="matrix-warning">Some sections are bounded: ' + escapeHtml(profile.truncated_sections.join(", ")) + ".</p>";
    drawer.innerHTML = html;
  } catch (error) { drawer.innerHTML = '<div class="matrix-error">' + escapeHtml(error.message) + "</div>"; }
}

async function saveEvidenceToCollection(recordId) {
  const name = window.prompt("Collection name");
  if (!name || !name.trim()) return;
  try {
    const create = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/evidence-collections", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: name.trim() }) });
    if (!create.ok) throw new Error((await create.json()).detail || "Could not create collection");
    const collection = await create.json();
    const member = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/evidence-collections/" + encodeURIComponent(collection.id) + "/members", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ record_id: recordId }) });
    if (!member.ok) throw new Error((await member.json()).detail || "Could not save evidence");
    const memo = window.prompt("Optional memo (leave blank to skip)");
    if (memo && memo.trim()) {
      const saved = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/evidence-collections/" + encodeURIComponent(collection.id) + "/memos", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title: name.trim(), content: memo.trim() }) });
      if (!saved.ok) throw new Error((await saved.json()).detail || "Evidence saved, but memo could not be created");
    }
    window.alert("Evidence saved to collection: " + name.trim());
  } catch (error) { window.alert(error.message || "Could not save evidence collection"); }
}

async function renderAttention(offset = 0) {
  const panel = document.getElementById("matrixPanel"); const content = document.getElementById("matrixContent");
  panel.hidden = false; document.getElementById("cy").style.display = "none"; document.getElementById("graphToolbar").hidden = true;
  content.textContent = "Loading attention…";
  try {
    const response = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/analysis/attention?limit=100&offset=" + encodeURIComponent(offset));
    if (!response.ok) throw new Error((await response.json()).detail || "Attention unavailable");
    const attention = await response.json();
    attentionPage = attention;
    const paging = '<p>Showing ' + attention.returned + ' of ' + attention.total + ' item(s).</p>' +
      '<p><button type="button" class="btn" data-attention-page="previous"' + (attention.offset === 0 ? " disabled" : "") + '>Previous</button> ' +
      '<button type="button" class="btn" data-attention-page="next"' + (attention.offset + attention.returned >= attention.total ? " disabled" : "") + '>Next</button></p>';
    content.innerHTML = "<h2>Attention</h2>" + paging + attention.items.map(function(item) { return '<article class="evidence-item"><span class="badge">' + escapeHtml(item.severity) + '</span> <strong>' + escapeHtml(item.reason_label) + "</strong><p>" + escapeHtml(item.summary) + "</p>" + (item.review_url ? '<a href="' + escapeHtml(item.review_url) + '">Open review target</a>' : "No current review action") + "</article>"; }).join("");
  } catch (error) { content.innerHTML = '<div class="matrix-error">' + escapeHtml(error.message) + "</div>"; }
}

async function renderCooccurrence() {
  const panel = document.getElementById("matrixPanel"); const content = document.getElementById("matrixContent");
  panel.hidden = false; document.getElementById("cy").style.display = "none"; document.getElementById("graphToolbar").hidden = true;
  content.textContent = "Loading derived and asserted relationships…";
  try {
    const responses = await Promise.all([
      fetch(API_BASE + "/projects/" + PROJECT_ID + "/analysis/cooccurrence"),
      fetch(API_BASE + "/projects/" + PROJECT_ID + "/analysis/code-relationships"),
    ]);
    if (!responses[0].ok) throw new Error((await responses[0].json()).detail || "Co-occurrence unavailable");
    if (!responses[1].ok) throw new Error((await responses[1].json()).detail || "Asserted relationships unavailable");
    const data = await responses[0].json();
    const asserted = await responses[1].json();
    let html = '<div class="section-heading"><h2>Relationship explorer</h2><p>Compare observed shared-segment patterns with analytic relationships asserted by the coding pipeline. They remain separate evidence types.</p></div>';
    (data.warnings || []).concat(asserted.warnings || []).filter(function(value, index, array) { return array.indexOf(value) === index; }).forEach(function(warning) { html += '<div class="matrix-warning">' + escapeHtml(warning) + "</div>"; });
    html += '<div class="relationship-grid"><section class="relationship-card"><span class="badge">derived</span><h3>Shared-segment co-occurrence</h3><p>Descriptive counts over canonical segments. This is not semantic similarity or causal evidence.</p><div class="relationship-list">';
    if (!data.edges.length) html += '<div class="empty-state">No derived co-occurrence edges.</div>';
    html += data.edges.map(function(edge) { return "<article><strong>" + escapeHtml(codeName(edge.left_code_id) + " ↔ " + codeName(edge.right_code_id)) + "</strong><div class='code-id'>" + escapeHtml(edge.left_code_id + " ↔ " + edge.right_code_id) + "</div><p>" + edge.cooccurring_segment_count + " of " + edge.segment_denominator + " segments · " + edge.application_ids.length + " applications</p><button type='button' class='btn' data-cooccurrence-left='" + encodeURIComponent(edge.left_code_id) + "' data-cooccurrence-right='" + encodeURIComponent(edge.right_code_id) + "'>Inspect exact evidence</button></article>"; }).join("");
    html += "</div></section><section class='relationship-card'><span class='badge'>asserted</span><h3>Stored analytic relationships</h3><p>Pipeline assertions. A relationship label—even “causes”—does not by itself establish causation.</p><div class='relationship-list'>";
    if (!asserted.relationships.length) html += '<div class="empty-state">No asserted code relationships.</div>';
    html += asserted.relationships.map(function(edge) {
      const evidenceLabel = edge.evidence_integrity === "verified" ? edge.evidence_application_ids.length + " verified application(s)" : "legacy text only — unanchored";
      return "<article><strong>" + escapeHtml(codeName(edge.source_code_id) + " → " + codeName(edge.target_code_id)) + "</strong><div class='code-id'>" + escapeHtml(edge.source_code_id + " → " + edge.target_code_id) + "</div><p>" + escapeHtml(edge.relationship_type) + " · strength " + escapeHtml(String(edge.strength)) + "</p><span class='badge " + escapeHtml(edge.evidence_integrity) + "'>" + escapeHtml(evidenceLabel) + "</span><p><button type='button' class='btn' data-asserted-relationship-id='" + encodeURIComponent(edge.relationship_id) + "'>Inspect asserted evidence</button></p></article>";
    }).join("");
    content.innerHTML = html + "</div></section></div>";
  } catch (error) { content.innerHTML = '<div class="matrix-error">' + escapeHtml(error.message) + "</div>"; }
}

function queryCodeOptions(includeEmpty) {
  const rows = matrixData ? matrixData.rows.slice() : [];
  rows.sort(function(left, right) { return left.name.localeCompare(right.name); });
  let html = includeEmpty ? '<option value="">None</option>' : "";
  return html + rows.map(function(row) {
    return '<option value="' + escapeHtml(row.code_id) + '">' +
      escapeHtml(row.name) + " · " + escapeHtml(row.code_id) + "</option>";
  }).join("");
}

function queryAstLabel(query) {
  const include = query.ast.include_code_ids.map(codeName).join(
    query.ast.operator === "and" ? " AND " : " OR "
  );
  const excluded = query.ast.exclude_code_ids.length
    ? " NOT " + query.ast.exclude_code_ids.map(codeName).join(", ")
    : "";
  const proximity = query.ast.proximity
    ? " · within " + query.ast.proximity.max_segment_distance +
      " canonical segment step(s)"
    : " · same canonical segment";
  return include + excluded + proximity;
}

async function renderSavedQueries() {
  const panel = document.getElementById("matrixPanel");
  const content = document.getElementById("matrixContent");
  panel.hidden = false;
  document.getElementById("cy").style.display = "none";
  document.getElementById("graphToolbar").hidden = true;
  document.getElementById("analysisControls").hidden = true;
  document.getElementById("graphHelp").hidden = true;
  content.textContent = "Loading saved queries…";
  try {
    const response = await fetch(
      API_BASE + "/projects/" + PROJECT_ID + "/analysis/saved-queries"
    );
    if (!response.ok) {
      throw new Error(await responseError(response, "Saved queries unavailable"));
    }
    const payload = await response.json();
    savedQueries = payload.items;
    const options = queryCodeOptions(false);
    const optionalOptions = queryCodeOptions(true);
    let list = '<div class="query-list">';
    if (!savedQueries.length) {
      list += '<div class="empty-state">No saved queries yet. Create one from active code identities.</div>';
    } else {
      list += savedQueries.map(function(query) {
        return '<article class="query-card"><span class="badge">' +
          escapeHtml(query.layer) + '</span><h3>' + escapeHtml(query.name) +
          '</h3><p>' + escapeHtml(queryAstLabel(query)) +
          '</p><small>codebook v' + query.codebook_version +
          ' · source basis ' + escapeHtml(query.source_basis_sha256.slice(0, 12)) +
          '…</small><div class="query-actions"><button type="button" class="btn btn-primary" data-run-saved-query="' +
          encodeURIComponent(query.id) + '">Run query</button><button type="button" class="btn" data-delete-saved-query="' +
          encodeURIComponent(query.id) + '">Delete</button></div></article>';
      }).join("");
    }
    list += "</div>";
    content.innerHTML =
      '<div class="section-heading"><div class="eyebrow" style="color:#4f46e5">Typed evidence retrieval</div><h2>Saved Boolean and proximity queries</h2><p>Combine active code identities over canonical source segments. No text matching, embeddings, or inferred semantics are used.</p></div>' +
      '<div class="matrix-warning"><strong>Unit:</strong> ordinary AND/OR evaluates one canonical segment. Proximity 0 means the same segment; 1 permits an adjacent segment. Exclusion removes only otherwise-positive matches.</div>' +
      '<div class="query-layout"><form id="savedQueryForm" class="query-form"><h3>Create a query</h3>' +
      '<label>Name<input id="savedQueryName" name="name" required maxlength="120"></label>' +
      '<label>Coding layer<select id="savedQueryLayer" name="layer"><option value="model">Model</option><option value="human">Human</option></select></label>' +
      '<label>First code<select id="savedQueryLeft" name="left" required>' + options + '</select></label>' +
      '<label>Boolean operator<select id="savedQueryOperator" name="operator"><option value="and">AND</option><option value="or">OR</option></select></label>' +
      '<label>Second code (optional)<select id="savedQueryRight" name="right">' + optionalOptions + '</select></label>' +
      '<label>Exclude code / NOT (optional)<select id="savedQueryExclude" name="exclude">' + optionalOptions + '</select></label>' +
      '<label class="inline-check"><input id="savedQueryUseProximity" name="useProximity" type="checkbox">Use canonical-segment proximity</label>' +
      '<label>Maximum segment distance<input id="savedQueryDistance" name="distance" type="number" min="0" max="10" value="0" disabled></label>' +
      '<button type="submit" class="btn btn-primary">Save typed query</button><div id="savedQueryFormStatus" role="status"></div></form>' +
      '<section><h3>Retained queries</h3>' + list + '</section></div><section id="savedQueryResult" class="query-result" tabindex="-1" aria-live="polite"></section>';
    updateSavedQueryControls();
  } catch (error) {
    content.innerHTML = '<div class="matrix-error">' + escapeHtml(error.message) + "</div>";
  }
}

function updateSavedQueryControls() {
  const proximity = document.getElementById("savedQueryUseProximity");
  const distance = document.getElementById("savedQueryDistance");
  const operator = document.getElementById("savedQueryOperator");
  if (!proximity || !distance || !operator) return;
  const permitted = operator.value === "and";
  if (!permitted) proximity.checked = false;
  proximity.disabled = !permitted;
  distance.disabled = !permitted || !proximity.checked;
}

async function createSavedQueryFromForm(form) {
  const status = document.getElementById("savedQueryFormStatus");
  const left = form.elements.left.value;
  const right = form.elements.right.value;
  const include = right ? [left, right] : [left];
  const excluded = form.elements.exclude.value
    ? [form.elements.exclude.value]
    : [];
  const useProximity = form.elements.useProximity.checked;
  const body = {
    name: form.elements.name.value.trim(),
    layer: form.elements.layer.value,
    ast: {
      operator: form.elements.operator.value,
      include_code_ids: include,
      exclude_code_ids: excluded,
      proximity: useProximity
        ? {
            unit: "canonical_segment",
            max_segment_distance: Number(form.elements.distance.value),
          }
        : null,
    },
  };
  status.textContent = "Saving…";
  const response = await fetch(
    API_BASE + "/projects/" + PROJECT_ID + "/analysis/saved-queries",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }
  );
  if (!response.ok) {
    throw new Error(await responseError(response, "Could not save query"));
  }
  await renderSavedQueries();
}

async function runSavedQuery(queryId, offset) {
  const result = document.getElementById("savedQueryResult");
  result.textContent = "Running saved query…";
  result.scrollIntoView({ behavior: "smooth", block: "start" });
  try {
    const response = await fetch(
      API_BASE + "/projects/" + PROJECT_ID + "/analysis/saved-queries/" +
      encodeURIComponent(queryId) + "/run?limit=50&offset=" +
      encodeURIComponent(offset || 0),
      { method: "POST" }
    );
    if (!response.ok) {
      throw new Error(await responseError(response, "Saved query failed"));
    }
    const page = await response.json();
    savedQueryResult = page;
    let html = '<div class="section-heading"><h2>Query result</h2><p><strong>' +
      escapeHtml(page.query.name) + '</strong> · ' + page.returned + " of " +
      page.total + ' match(es) · deterministic result <span class="code-id">' +
      escapeHtml(page.result_id) + "</span></p></div>";
    if (!page.matches.length) {
      html += '<div class="empty-state">No canonical source windows satisfy this query.</div>';
    }
    html += page.matches.map(function(match) {
      return '<article class="evidence-drawer"><strong>' +
        escapeHtml(match.document_name) + '</strong> <span class="badge verified">source verified</span><p>Window offsets: ' +
        match.start_char + "–" + match.end_char + " · match " +
        escapeHtml(match.match_id.slice(0, 12)) + '…</p>' +
        match.segments.map(function(segment) {
          return '<div class="query-segment"><strong>Segment ' +
            segment.index + "</strong> · offsets " + segment.start_char + "–" +
            segment.end_char + "<br>" + escapeHtml(segment.text) + "</div>";
        }).join("") +
        '<h3>Contributing coding records</h3>' +
        match.evidence.map(renderEvidenceRecord).join("") + "</article>";
    }).join("");
    html += '<p><button type="button" class="btn" data-saved-query-page="previous"' +
      (page.offset === 0 ? " disabled" : "") +
      '>Previous</button> <button type="button" class="btn" data-saved-query-page="next"' +
      (page.offset + page.returned >= page.total ? " disabled" : "") +
      ">Next</button></p>";
    result.innerHTML = html;
    result.focus({ preventScroll: true });
  } catch (error) {
    savedQueryResult = null;
    result.innerHTML = '<div class="matrix-error">' + escapeHtml(error.message) + "</div>";
  }
}

async function deleteSavedQuery(queryId) {
  if (!window.confirm("Delete this saved query?")) return;
  const response = await fetch(
    API_BASE + "/projects/" + PROJECT_ID + "/analysis/saved-queries/" +
    encodeURIComponent(queryId),
    { method: "DELETE" }
  );
  if (!response.ok) {
    throw new Error(await responseError(response, "Could not delete query"));
  }
  savedQueryResult = null;
  await renderSavedQueries();
}

function declarationProvenance() {
  return {
    source_kind: "human_entered",
    source_label: "Cases & Attributes workspace",
    actor: "local researcher",
    created_at: new Date().toISOString(),
  };
}

function opaqueId(prefix) {
  return prefix + "-" + crypto.randomUUID();
}

function editableConfiguration() {
  if (!analysisSubjects) return null;
  if (!analysisSubjects.configuration) {
    analysisSubjects.configuration = {
      schema_version: 1,
      cases: [],
      memberships: [],
      attribute_definitions: [],
      attribute_assignments: [],
    };
  }
  return analysisSubjects.configuration;
}

function documentLabel(documentId) {
  const document = matrixData && matrixData.documents.find(function(item) {
    return item.id === documentId;
  });
  return document ? document.name : documentId;
}

function definitionOptions(definition) {
  if (definition.value_type === "categorical") return definition.options;
  if (definition.value_type === "ordinal") return definition.ordered_options;
  return [
    { id: false, label: definition.false_label },
    { id: true, label: definition.true_label },
  ];
}

function assignmentFor(configuration, definition, subjectId) {
  return configuration.attribute_assignments.find(function(item) {
    return item.attribute_id === definition.id &&
      item.subject_kind === definition.subject_kind &&
      item.subject_id === subjectId;
  }) || null;
}

function assignmentChoice(assignment) {
  if (!assignment) return "";
  return assignment.state === "missing"
    ? "missing:" + assignment.reason
    : "value:" + JSON.stringify(assignment.value);
}

function assignmentOptions(definition, assignment) {
  let html = assignment
    ? ""
    : '<option value="">Not recorded</option>';
  definitionOptions(definition).forEach(function(option) {
    const choice = "value:" + JSON.stringify(option.id);
    html += '<option value="' + escapeHtml(choice) + '"' +
      (assignmentChoice(assignment) === choice ? " selected" : "") + ">" +
      escapeHtml(option.label) + "</option>";
  });
  [
    ["not_collected", "Missing — not collected"],
    ["unknown", "Missing — unknown"],
    ["not_applicable", "Missing — not applicable"],
    ["withheld", "Missing — withheld"],
  ].forEach(function(item) {
    const choice = "missing:" + item[0];
    html += '<option value="' + choice + '"' +
      (assignmentChoice(assignment) === choice ? " selected" : "") + ">" +
      item[1] + "</option>";
  });
  return html;
}

function renderCasesAttributes() {
  const content = document.getElementById("matrixContent");
  document.getElementById("cy").style.display = "none";
  document.getElementById("graphToolbar").hidden = true;
  document.getElementById("matrixPanel").hidden = false;
  document.getElementById("analysisControls").hidden = true;
  document.getElementById("graphHelp").hidden = true;
  if (!analysisSubjects) {
    content.innerHTML = '<div class="matrix-error">' +
      escapeHtml(loadErrors.analysisSubjects || "Cases and attributes are unavailable") +
      "</div>";
    return;
  }
  const configuration = editableConfiguration();
  const membershipsByCase = {};
  configuration.memberships.forEach(function(item) {
    (membershipsByCase[item.case_id] ||= []).push(item);
  });
  let cases = configuration.cases.map(function(item) {
    const memberships = membershipsByCase[item.id] || [];
    const membershipText = memberships.length
      ? memberships.map(function(membership) {
          const scope = membership.scope.kind === "whole_document"
            ? "whole document"
            : membership.scope.segment_ids.length + " exact segment(s)";
          return escapeHtml(documentLabel(membership.document_id)) +
            " · " + escapeHtml(scope);
        }).join("<br>")
      : "No membership";
    return '<div class="attribute-row"><label>Case label<input data-case-label="' +
      encodeURIComponent(item.id) + '" value="' + escapeHtml(item.label) +
      '"></label><div><strong>' + escapeHtml(item.kind) +
      '</strong><br><small>' + membershipText + "</small></div></div>";
  }).join("");
  if (!cases) cases = '<div class="empty-state">No cases are configured. Add the first explicit case below; document metadata and speaker names are not inferred as cases.</div>';

  const documents = (matrixData ? matrixData.documents : []).map(function(item) {
    return '<option value="' + escapeHtml(item.id) + '">' +
      escapeHtml(item.name) + "</option>";
  }).join("");
  let definitions = configuration.attribute_definitions.map(function(definition) {
    const subjects = definition.subject_kind === "case"
      ? configuration.cases.filter(function(item) {
          return item.kind === definition.case_kind;
        }).map(function(item) { return { id:item.id, label:item.label }; })
      : (matrixData ? matrixData.documents.map(function(item) {
          return { id:item.id, label:item.name };
        }) : []);
    const assignments = subjects.map(function(subject) {
      const assignment = assignmentFor(configuration, definition, subject.id);
      return '<div class="attribute-row"><strong>' +
        escapeHtml(subject.label) + '</strong><label>Value or missing state<select data-assignment-attribute="' +
        encodeURIComponent(definition.id) + '" data-assignment-subject="' +
        encodeURIComponent(subject.id) + '">' +
        assignmentOptions(definition, assignment) + "</select></label></div>";
    }).join("");
    return '<article class="attribute-card"><span class="badge">' +
      escapeHtml(definition.value_type) + '</span><label>Attribute name<input data-definition-name="' +
      encodeURIComponent(definition.id) + '" value="' +
      escapeHtml(definition.name) + '"></label><p><small>' +
      escapeHtml(definition.subject_kind) +
      (definition.case_kind ? " · " + escapeHtml(definition.case_kind) : "") +
      " · " + escapeHtml(definition.sensitivity) +
      '</small></p><div style="margin-top:12px">' + assignments +
      "</div></article>";
  }).join("");
  if (!definitions) definitions = '<div class="empty-state">No discrete attributes are configured.</div>';

  const comparisonDefinitions = configuration.attribute_definitions.filter(function(item) {
    return item.comparison_allowed;
  }).map(function(item) {
    return '<option value="' + escapeHtml(item.id) + '">' +
      escapeHtml(item.name) + " · " + escapeHtml(item.subject_kind) + "</option>";
  }).join("");
  const codes = (codeData ? codeData.nodes : []).filter(function(item) {
    return !item.is_archived;
  }).map(function(item) {
    return '<option value="' + escapeHtml(item.id) + '"' +
      (item.id === "C_VISIBILITY" ? " selected" : "") + ">" +
      escapeHtml(item.name) + "</option>";
  }).join("");
  content.innerHTML =
    '<div class="section-heading"><div class="eyebrow" style="color:#4f46e5">Explicit analytic subjects</div><h2>Cases &amp; Attributes</h2><p>Declare who or what is compared, assign discrete values, then inspect direct-code prevalence with exact source step-down. No speaker, metadata, or label is treated as a case without this configuration.</p></div>' +
    '<div class="metric-grid"><div class="metric"><strong>' + configuration.cases.length +
    '</strong><span>cases</span></div><div class="metric"><strong>' +
    configuration.memberships.length + '</strong><span>memberships</span></div><div class="metric"><strong>' +
    configuration.attribute_definitions.length + '</strong><span>attributes</span></div><div class="metric"><strong>' +
    configuration.attribute_assignments.length + '</strong><span>recorded values</span></div></div>' +
    '<div class="matrix-warning"><strong>Comparison basis:</strong> model coding only, over completely examined unique subjects. Human prevalence remains unavailable until human non-applications have an exhaustive coverage authority.</div>' +
    '<div class="attribute-layout"><div class="attribute-stack"><section class="attribute-card"><h3>Case setup</h3>' +
    cases + '<form id="addCaseForm"><div class="attribute-row"><label>New case label<input name="label" required maxlength="240"></label><label>Whole-document membership<select name="document_id" required>' +
    documents + '</select></label></div><button class="btn" type="submit">Add case and membership</button></form></section>' +
    '<section class="attribute-card"><h3>Add a discrete attribute</h3><form id="addAttributeForm"><label>Name<input name="name" required maxlength="240"></label><label>Subject<select name="subject_kind"><option value="case">Participant case</option><option value="document">Document</option></select></label><label>Type<select name="value_type"><option value="categorical">Categorical</option><option value="ordinal">Ordinal</option><option value="boolean">Boolean</option></select></label><label>Labels (two or more, comma separated; Boolean uses the first two)<textarea name="labels" required>Group A, Group B</textarea></label><button class="btn" type="submit">Add attribute</button></form></section>' +
    '<button type="button" class="btn btn-primary" id="saveAnalysisSubjects">Save complete configuration</button><div id="analysisSubjectsStatus" role="status"></div></div>' +
    '<div class="attribute-stack"><section><h3 style="margin-bottom:10px">Attributes and assignments</h3>' +
    definitions + '</section><section class="attribute-card"><h3>Compare coded prevalence</h3><form id="attributeComparisonForm"><label>Attribute<select name="attribute_definition_id" required>' +
    comparisonDefinitions + '</select></label><label>Direct code<select name="code_id" required>' +
    codes + '</select></label><label>Missing values<select name="missing_policy"><option value="include_as_groups">Show as groups</option><option value="exclude_from_denominator">Exclude from denominator</option></select></label><button class="btn btn-primary" type="submit"' +
    (comparisonDefinitions ? "" : " disabled") + '>Run comparison</button></form></section></div></div>' +
    '<section id="attributeComparisonResult" class="query-result" tabindex="-1" aria-live="polite"></section>';
}

async function saveAnalysisSubjects() {
  const status = document.getElementById("analysisSubjectsStatus");
  status.textContent = "Saving and reloading…";
  const configuration = editableConfiguration();
  const candidate = JSON.parse(JSON.stringify(configuration));
  delete candidate.revision;
  const response = await fetch(
    API_BASE + "/projects/" + PROJECT_ID + "/analysis-subjects",
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        configuration: candidate,
        expected_config_sha256: analysisSubjects.config_sha256,
      }),
    }
  );
  if (!response.ok) {
    throw new Error(await responseError(response, "Configuration was not saved"));
  }
  analysisSubjects = await response.json();
  renderCasesAttributes();
  document.getElementById("analysisSubjectsStatus").innerHTML =
    '<div class="matrix-success"><strong>Saved:</strong> revision ' +
    analysisSubjects.configuration.revision + " was persisted and reloaded.</div>";
}

async function runAttributeComparison(form) {
  const definitionId = form.elements.attribute_definition_id.value;
  const definition = editableConfiguration().attribute_definitions.find(function(item) {
    return item.id === definitionId;
  });
  const result = document.getElementById("attributeComparisonResult");
  result.textContent = "Computing complete subject prevalence…";
  const request = {
    subject_kind: definition.subject_kind,
    attribute_definition_id: definition.id,
    code_id: form.elements.code_id.value,
    layer: "model",
    measure: "subject_prevalence",
    missing_policy: form.elements.missing_policy.value,
  };
  const response = await fetch(
    API_BASE + "/projects/" + PROJECT_ID + "/analysis/attribute-comparisons",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
    }
  );
  if (!response.ok) {
    throw new Error(await responseError(response, "Comparison unavailable"));
  }
  attributeComparison = { read: await response.json(), request: request };
  const page = attributeComparison.read;
  let groups = page.groups.map(function(group) {
    const ratio = group.positive_subject_count + " / " +
      group.denominator_subject_count;
    const width = group.prevalence === null ? 0 : Math.round(group.prevalence * 100);
    return '<div class="comparison-bar"><strong>' + escapeHtml(group.label) +
      '</strong><div>' + (group.prevalence === null
        ? '<span class="bar-empty">— · 0 / 0</span>'
        : '<div class="bar-track" aria-hidden="true"><div class="bar-fill" style="width:' +
          width + '%"></div></div><small>' + ratio + " · " + width + "%</small>") +
      '</div><button type="button" class="btn" data-attribute-group="' +
      encodeURIComponent(JSON.stringify(group.key)) + '"' +
      (group.evidence_available ? "" : " disabled") + ">Inspect evidence</button></div>";
  }).join("");
  let outside = "";
  if (page.totals.outside_case_scope_application_count) {
    outside = '<div class="matrix-warning"><strong>Outside declared case scope:</strong> ' +
      page.totals.outside_case_scope_application_count +
      ' verified application(s). <button type="button" class="btn" data-attribute-group="' +
      encodeURIComponent(JSON.stringify({kind:"outside_case_scope"})) +
      '">Inspect exact evidence</button></div>';
  }
  result.innerHTML = '<section class="attribute-card"><h2>Comparison result</h2><p>' +
    page.totals.positive_subject_count + " of " +
    page.totals.denominator_subject_count +
    " unique denominator subjects are positive for this direct code. " +
    page.totals.verified_application_count +
    ' verified application(s) remain separately counted.</p>' + outside +
    '<div class="comparison-bars">' + groups + '</div><p class="code-id">comparison ' +
    escapeHtml(page.comparison_id) +
    '</p></section><section id="attributeEvidenceResult"></section>';
  result.focus({preventScroll:true});
}

async function showAttributeEvidence(groupKey, offset) {
  const result = document.getElementById("attributeComparisonResult");
  const evidenceResult = document.getElementById("attributeEvidenceResult");
  attributeEvidenceGroupKey = groupKey;
  evidenceResult.textContent = "Loading exact group evidence…";
  const response = await fetch(
    API_BASE + "/projects/" + PROJECT_ID +
      "/analysis/attribute-comparisons/evidence",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...attributeComparison.request,
        group_key: groupKey,
        limit: 50,
        offset: offset || 0,
      }),
    }
  );
  if (!response.ok) {
    throw new Error(await responseError(response, "Evidence unavailable"));
  }
  const page = await response.json();
  attributeEvidencePage = page;
  const records = page.page_kind === "outside_case_scope"
    ? page.applications.map(renderEvidenceRecord).join("")
    : page.subjects.map(function(subject) {
        return '<article class="evidence-item"><h3>' +
          escapeHtml(subject.subject_label) + '</h3><p>Subject ID: <span class="code-id">' +
          escapeHtml(subject.subject_id) + "</span>; memberships: " +
          escapeHtml(subject.membership_ids.join(", ") || "none") +
          "; documents: " + escapeHtml(subject.document_ids.join(", ")) +
          "; segments: " + escapeHtml(subject.segment_ids.join(", ")) +
          "; positive: " + (subject.positive ? "yes" : "no") + "</p>" +
          (subject.applications.length
            ? subject.applications.map(renderEvidenceRecord).join("")
            : '<p>No selected-code application for this subject.</p>') +
          "</article>";
      }).join("");
  evidenceResult.innerHTML =
    '<section class="evidence-drawer" style="display:block"><h2>Exact group evidence</h2><p>' +
      page.returned + " of " + page.total + " result(s).</p>" + records +
      '<p><button type="button" class="btn" data-attribute-evidence-page="previous"' +
      (page.offset === 0 ? " disabled" : "") +
      '>Previous</button> <button type="button" class="btn" data-attribute-evidence-page="next"' +
      (page.offset + page.returned >= page.total ? " disabled" : "") +
      ">Next</button></p></section>";
  result.focus({preventScroll:true});
}

function renderWalkthrough() {
  const panel = document.getElementById("matrixPanel"); const content = document.getElementById("matrixContent");
  panel.hidden = false; document.getElementById("cy").style.display = "none"; document.getElementById("graphToolbar").hidden = true;
  document.getElementById("analysisControls").hidden = true; document.getElementById("graphHelp").hidden = true;
  const isReviewerDemo = PROJECT_ID === "reviewer-demo";
  const isOpenSciencePilot = PROJECT_ID === "1e50b623-1598-40aa-884a-abcbb56df01f";
  const secondaryCard = isReviewerDemo
    ? '<div class="relationship-card walkthrough-secondary"><span class="badge verified">real public corpus</span><h3>Want to run the analysis yourself?</h3><p>Use the Open Science walkthrough to analyze three released interviews first, then unlock a source-region comparison against separately stored human coding.</p><a class="btn" href="/demo/open-science">Run &amp; compare Open Science sample</a></div>'
    : isOpenSciencePilot
    ? '<div class="relationship-card walkthrough-secondary"><span class="badge verified">completed example</span><h3>Want to try it with your own documents?</h3><p>This example analyzed 25 published interviews. Start your own analysis with a small sample or your own documents.</p><a class="btn" href="/workspace/new">Analyze your documents</a></div>'
    : '<div class="relationship-card walkthrough-secondary"><span class="badge verified">your corpus</span><h3>Your analysis is ready</h3></div>';
  // The walkthrough IS the guided tour — every other view (evidence table,
  // write-up, attention, and the rest) is already one click away in the tab
  // bar above, so this page doesn't duplicate them as a second list of links.
  // The tour is the page's one job, so it's the visual lead, not a button
  // competing for attention next to a card.
  content.innerHTML = '<div class="section-heading"><div class="eyebrow" style="color:#4f46e5">' + (isReviewerDemo ? "Demo walkthrough" : isOpenSciencePilot ? "Completed example" : "Analysis walkthrough") + '</div><h2>Where to look first</h2></div>' +
    '<div class="tour-hero"><div class="tour-hero-icon">▶</div><div class="tour-hero-body">' +
    '<h2>Take the guided tour</h2>' +
    '<p>I\'ll walk you through every tab above, one at a time, pointing at the real thing on each page and explaining what it shows.</p>' +
    '<button type="button" class="tour-hero-button" onclick="startTour()">▶ Start the tour</button>' +
    '<p class="tour-hero-note">Takes a few minutes. Good the first time you use this, and any time after — you can also skip ahead and browse the tabs directly.</p>' +
    '</div></div>' +
    secondaryCard;
}

// -------------------------------------------------------------------
// Guided tour: spotlights one real element per step across the actual
// views, so a first-time researcher learns where things live instead of
// just reading a list of links.
// -------------------------------------------------------------------

function waitForElement(selector, timeoutMs) {
  return new Promise(function(resolve) {
    const existing = document.querySelector(selector);
    if (existing) { resolve(existing); return; }
    const start = Date.now();
    const interval = setInterval(function() {
      const el = document.querySelector(selector);
      if (el) { clearInterval(interval); resolve(el); return; }
      if (Date.now() - start > timeoutMs) { clearInterval(interval); resolve(null); }
    }, 100);
  });
}

function ensureTourOverlay() {
  let highlight = document.getElementById("tourHighlight");
  let callout = document.getElementById("tourCallout");
  if (!highlight) {
    highlight = document.createElement("div");
    highlight.id = "tourHighlight";
    highlight.className = "tour-highlight";
    document.body.appendChild(highlight);
  }
  if (!callout) {
    callout = document.createElement("div");
    callout.id = "tourCallout";
    callout.className = "tour-callout";
    callout.setAttribute("role", "dialog");
    callout.setAttribute("aria-label", "Guided tour");
    document.body.appendChild(callout);
  }
  return { highlight: highlight, callout: callout };
}

function startTour() {
  tourStepIndex = 0;
  goToTourStep(0);
}

function endTour() {
  tourStepIndex = -1;
  const highlight = document.getElementById("tourHighlight");
  const callout = document.getElementById("tourCallout");
  if (highlight) highlight.remove();
  if (callout) callout.remove();
  if (tourRepositionHandler) {
    window.removeEventListener("resize", tourRepositionHandler);
    window.removeEventListener("scroll", tourRepositionHandler);
    tourRepositionHandler = null;
  }
}

function tourNext() {
  if (tourStepIndex < 0) return;
  if (tourStepIndex >= TOUR_STEPS.length - 1) { endTour(); return; }
  goToTourStep(tourStepIndex + 1);
}

function tourBack() {
  if (tourStepIndex <= 0) return;
  goToTourStep(tourStepIndex - 1);
}

async function goToTourStep(index) {
  const step = TOUR_STEPS[index];
  if (!step) { endTour(); return; }
  tourStepIndex = index;
  if (currentView !== step.view) {
    switchView(step.view);
  }
  const target = await waitForElement(step.selector, 4000);
  if (tourStepIndex !== index) return; // user moved on while we were waiting
  if (!target) {
    // This step's element isn't present for this project (e.g. an empty
    // view) — skip forward rather than spotlighting nothing.
    if (index < TOUR_STEPS.length - 1) { goToTourStep(index + 1); } else { endTour(); }
    return;
  }
  // A target taller than the viewport has no clean space above or below it
  // for a floating callout — scroll to its top edge instead of centering it,
  // so the callout can dock at the bottom without covering the heading and
  // first content the step is actually describing.
  const oversized = target.getBoundingClientRect().height > window.innerHeight - 160;
  target.scrollIntoView({ block: oversized ? "start" : "center", behavior: "smooth" });
  requestAnimationFrame(function() {
    setTimeout(function() { renderTourStep(step, target, index); }, 220);
  });
}

function renderTourStep(step, target, index) {
  const { highlight, callout } = ensureTourOverlay();
  const isLast = index === TOUR_STEPS.length - 1;
  callout.innerHTML =
    '<div class="tour-eyebrow">Step ' + (index + 1) + " of " + TOUR_STEPS.length + '</div>' +
    "<h3>" + escapeHtml(step.title) + "</h3>" +
    "<p>" + escapeHtml(step.body) + "</p>" +
    '<div class="tour-controls">' +
    '<button type="button" class="btn" data-tour="skip">Skip tour</button>' +
    '<span class="tour-controls-right">' +
    (index > 0 ? '<button type="button" class="btn" data-tour="back">Back</button>' : "") +
    '<button type="button" class="btn btn-primary" data-tour="next">' + (isLast ? "Finish" : "Next") + "</button>" +
    "</span></div>";
  callout.querySelector('[data-tour="skip"]').addEventListener("click", endTour);
  callout.querySelector('[data-tour="next"]').addEventListener("click", tourNext);
  const backButton = callout.querySelector('[data-tour="back"]');
  if (backButton) backButton.addEventListener("click", tourBack);

  function reposition() {
    const rect = target.getBoundingClientRect();
    const pad = 6;
    highlight.style.top = (rect.top - pad) + "px";
    highlight.style.left = (rect.left - pad) + "px";
    highlight.style.width = (rect.width + pad * 2) + "px";
    highlight.style.height = (rect.height + pad * 2) + "px";
    const calloutRect = callout.getBoundingClientRect();
    let top, left;
    if (rect.height + calloutRect.height + 28 > window.innerHeight) {
      // The highlighted area is taller than the viewport (often wider than
      // the callout too), so no edge of it is guaranteed clear. Dock the
      // callout at the bottom of the viewport instead of chasing an edge —
      // paired with the top-aligned scroll in goToTourStep, this leaves the
      // heading and first content of the step visible above it.
      top = window.innerHeight - calloutRect.height - 16;
      left = Math.max(12, Math.min((window.innerWidth - calloutRect.width) / 2, window.innerWidth - calloutRect.width - 12));
    } else {
      const spaceBelow = window.innerHeight - rect.bottom;
      top = spaceBelow > calloutRect.height + 24 ? rect.bottom + 14 : rect.top - calloutRect.height - 14;
      top = Math.max(12, Math.min(top, window.innerHeight - calloutRect.height - 12));
      left = Math.max(12, Math.min(rect.left, window.innerWidth - calloutRect.width - 12));
    }
    callout.style.top = top + "px";
    callout.style.left = left + "px";
  }
  reposition();
  if (tourRepositionHandler) {
    window.removeEventListener("resize", tourRepositionHandler);
    window.removeEventListener("scroll", tourRepositionHandler);
  }
  tourRepositionHandler = reposition;
  window.addEventListener("resize", tourRepositionHandler);
  window.addEventListener("scroll", tourRepositionHandler, { passive: true });
}

function renderSourcedWriteup() {
  const content = document.getElementById("matrixContent");
  if (!sourcedWriteup) {
    content.innerHTML = '<div class="matrix-error"><h2>Sourced write-up unavailable</h2><p>' +
      escapeHtml(loadErrors.sourcedWriteup || "No canonical synthesis propositions are available.") +
      "</p></div>";
    return;
  }
  const citationByMarker = {};
  sourcedWriteup.citations.forEach(function(citation) {
    citationByMarker[citation.marker] = citation;
  });
  const warningHtml = (sourcedWriteup.warnings || []).map(function(warning) {
    return '<div class="matrix-warning">' + escapeHtml(warning) + "</div>";
  }).join("");
  const sections = sourcedWriteup.sections.map(function(section) {
    const markers = section.citation_markers.map(function(marker) {
      return '<span class="writeup-citation">[' + escapeHtml(marker) + "]</span>";
    }).join(" ");
    const quotes = section.citation_groups.map(function(group) {
      const first = citationByMarker[group[0]];
      const speaker = first.speaker || "speaker not recorded";
      const markerTags = group.map(function(marker) {
        return '<span class="writeup-citation">[' + escapeHtml(marker) + "]</span>";
      }).join(" ");
      const codeTags = group.map(function(marker) {
        const citation = citationByMarker[marker];
        return escapeHtml(citation.code_name) + " [" + escapeHtml(marker) + "]";
      }).join("; ");
      const applicationIds = group.map(function(marker) {
        return escapeHtml(citationByMarker[marker].application_id);
      }).join(", ");
      return '<div class="writeup-quote"><blockquote>' +
        escapeHtml(first.quote_text) + '</blockquote><footer>' + markerTags + " " +
        escapeHtml(speaker) + " · " +
        escapeHtml(first.document_name) + " · chars " + first.start_char +
        "–" + first.end_char + " · " + codeTags +
        '<br><span class="code-id">' + applicationIds + "</span>" +
        verifyDetailsHtml(first.quote_hash) + "</footer></div>";
    }).join("");
    return '<article class="writeup-section"><h3>' + escapeHtml(section.heading) +
      '</h3><p>' + escapeHtml(section.text) + " " + markers +
      '</p><h4>Analytic quotations</h4>' + quotes + "</article>";
  }).join("");
  const unresolved = sourcedWriteup.unresolved.length
    ? '<section class="writeup-section"><h3>Needs evidence</h3><p>These canonical propositions are not presented as sourced findings.</p><ul>' +
      sourcedWriteup.unresolved.map(function(item) {
        return "<li>" + escapeHtml(item.text) + ' <span class="code-id">' +
          escapeHtml(item.proposition_id) + "</span></li>";
      }).join("") + "</ul></section>"
    : "";
  content.innerHTML = '<div class="writeup-shell"><div class="section-heading"><div class="eyebrow" style="color:#4f46e5">Sourced analytic write-up</div><h2>' +
    escapeHtml(sourcedWriteup.title) + '</h2><p>' +
    escapeHtml(sourcedWriteup.corpus_scope_statement) +
    '</p><p><button type="button" class="btn btn-primary" onclick="downloadSourcedWriteup()">Download Markdown</button></p></div>' +
    '<div class="matrix-warning"><strong>Claim boundary:</strong> ' +
    escapeHtml(sourcedWriteup.caution) + "</div>" + warningHtml +
    '<div class="metric-grid"><div class="metric"><strong>' +
    sourcedWriteup.counts.sourced_sections + '</strong><span>sourced sections</span></div><div class="metric"><strong>' +
    sourcedWriteup.counts.unique_citations + '</strong><span>unique exact quotations</span></div><div class="metric"><strong>' +
    sourcedWriteup.counts.unresolved_propositions + '</strong><span>needs evidence</span></div></div>' +
    (sections || '<div class="empty-state">No proposition currently has exact application support.</div>') +
    unresolved + "</div>";
}

function renderManuscript() {
  const content = document.getElementById("matrixContent");
  if (!analysisManuscript) {
    content.innerHTML = '<div class="matrix-error"><h2>Manuscript unavailable</h2><p>' +
      escapeHtml(loadErrors.analysisManuscript || "No precomputed manuscript is available for this project.") +
      "</p></div>";
    return;
  }
  const blocks = analysisManuscript.markdown.split(/\n\s*\n/).map(function(block) {
    const trimmed = block.trim();
    if (!trimmed) return "";
    const headingMatch = trimmed.match(/^(#{1,6})\s+([\s\S]*)/);
    if (headingMatch) {
      const level = Math.min(headingMatch[1].length + 1, 6);
      return "<h" + level + ">" + escapeHtml(headingMatch[2].trim()) + "</h" + level + ">";
    }
    return "<p>" + escapeHtml(trimmed).replace(/\n/g, "<br>") + "</p>";
  }).join("");
  content.innerHTML = '<div class="writeup-shell"><div class="section-heading"><div class="eyebrow" style="color:#4f46e5">Analysis manuscript</div><h2>' +
    escapeHtml(analysisManuscript.title) + "</h2></div>" + blocks + "</div>";
}

function renderHumanComparison() {
  const content = document.getElementById("matrixContent");
  if (!humanComparison) {
    content.innerHTML = '<div class="matrix-error"><h2>Human comparison unavailable</h2><p>' +
      escapeHtml(loadErrors.humanComparison || "No precomputed human-vs-system comparison is available for this project.") +
      "</p></div>";
    return;
  }
  const questions = humanComparison.research_questions.map(function(question) {
    return "<li>" + escapeHtml(question) + "</li>";
  }).join("");
  const scope = humanComparison.shared_scope.map(function(item) {
    return "<li>" + escapeHtml(item) + "</li>";
  }).join("");
  const judgeCards = humanComparison.judges.map(function(judge) {
    const dims = Object.keys(judge.dimension_results).map(function(dimension) {
      return "<tr><td>" + escapeHtml(dimension) + "</td><td>" + escapeHtml(judge.dimension_results[dimension]) + "</td></tr>";
    }).join("");
    return '<article class="writeup-section"><h3>' + escapeHtml(judge.judge_name) +
      " (" + escapeHtml(judge.model_name) + ")</h3><p>Overall: " + escapeHtml(judge.overall_result) + "</p>" +
      '<table class="matrix-table"><thead><tr><th>Dimension</th><th>Result</th></tr></thead><tbody>' + dims + "</tbody></table></article>";
  }).join("");
  content.innerHTML = '<div class="writeup-shell"><div class="section-heading"><div class="eyebrow" style="color:#4f46e5">Human comparison</div><h2>Blind judge comparison vs. human coding</h2></div>' +
    '<div class="matrix-warning"><strong>Bounded conclusion:</strong> ' + escapeHtml(humanComparison.bounded_conclusion) + "</div>" +
    "<h4>Research questions</h4><ul>" + questions + "</ul>" +
    "<h4>Shared scope</h4><ul>" + scope + "</ul>" +
    "<h4>Judges</h4>" + judgeCards + "</div>";
}

function downloadSourcedWriteup() {
  if (!sourcedWriteup) return;
  const blob = new Blob([sourcedWriteup.markdown], {type:"text/markdown;charset=utf-8"});
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = PROJECT_ID + "-sourced-analysis.md";
  link.click();
  URL.revokeObjectURL(url);
}

async function showCooccurrenceEvidence(leftCodeId, rightCodeId) {
  const drawer = document.getElementById("evidenceDrawer"); drawer.hidden = false; drawer.textContent = "Loading pair evidence…";
  focusEvidenceDrawer();
  try {
    const url = API_BASE + "/projects/" + PROJECT_ID + "/analysis/cooccurrence/evidence?left_code_id=" + encodeURIComponent(leftCodeId) + "&right_code_id=" + encodeURIComponent(rightCodeId);
    const response = await fetch(url); if (!response.ok) throw new Error((await response.json()).detail || "Pair evidence unavailable");
    const page = await response.json();
    let warnings = (page.warnings || []).map(function(warning) { return '<div class="matrix-warning">' + escapeHtml(warning) + "</div>"; }).join("");
    drawer.innerHTML = "<h2>Derived co-occurrence evidence</h2><p><strong>" + escapeHtml(codeName(page.left_code_id) + " ↔ " + codeName(page.right_code_id)) + "</strong> · " + page.total + " segment(s) of " + page.segment_denominator + ".</p>" + warnings + page.segments.map(function(segment) {
      return '<article class="evidence-item"><strong>' + escapeHtml(segment.segment_id) + "</strong><p>Document: " + escapeHtml(segment.document_id) + "; segment offsets: " + segment.start_char + "–" + segment.end_char + ".</p><h3>" + escapeHtml(codeName(page.left_code_id)) + "</h3>" + segment.left_applications.map(renderEvidenceRecord).join("") + "<h3>" + escapeHtml(codeName(page.right_code_id)) + "</h3>" + segment.right_applications.map(renderEvidenceRecord).join("") + "</article>";
    }).join("");
  } catch (error) { drawer.innerHTML = '<div class="matrix-error">' + escapeHtml(error.message) + "</div>"; }
}

async function showAssertedRelationshipEvidence(relationshipId) {
  const drawer = document.getElementById("evidenceDrawer"); drawer.hidden = false; drawer.textContent = "Loading asserted relationship evidence…";
  focusEvidenceDrawer();
  try {
    const response = await fetch(API_BASE + "/projects/" + PROJECT_ID + "/analysis/code-relationships/" + encodeURIComponent(relationshipId) + "/evidence");
    if (!response.ok) throw new Error((await response.json()).detail || "Asserted relationship evidence unavailable");
    const page = await response.json();
    const relationship = page.relationship;
    let html = "<h2>Asserted relationship evidence</h2><p><span class='badge'>asserted</span> <strong>" + escapeHtml(codeName(relationship.source_code_id) + " → " + codeName(relationship.target_code_id)) + "</strong> · " + escapeHtml(relationship.relationship_type) + ".</p>";
    page.warnings.forEach(function(warning) { html += '<div class="matrix-warning">' + escapeHtml(warning) + "</div>"; });
    if (!page.evidence.length) html += "<p>No verified source applications are explicitly linked.</p>";
    html += page.evidence.map(renderEvidenceRecord).join("");
    drawer.innerHTML = html;
  } catch (error) { drawer.innerHTML = '<div class="matrix-error">' + escapeHtml(error.message) + "</div>"; }
}

function renderEvidenceRecord(record) {
  return '<div class="evidence-item"><strong>' + escapeHtml(record.document_name) + '</strong> <span class="badge">' + escapeHtml(record.integrity) + '</span><div class="evidence-quote">“' + escapeHtml(record.quote_text) + '”</div><small>record: ' + escapeHtml(record.record_id) + '; speaker: ' + escapeHtml(record.speaker || "not recorded") + '; offsets: ' + escapeHtml(String(record.start_char)) + '–' + escapeHtml(String(record.end_char)) + '</small>' + verifyDetailsHtml(record.quote_hash) + '</div>';
}

function sourceSequenceOptions() {
  const documentId = sequenceQuery && sequenceQuery.documentId
    ? sequenceQuery.documentId
    : (matrixData && matrixData.documents[0] ? matrixData.documents[0].document_id : "");
  const layer = sequenceQuery ? sequenceQuery.layer : "model";
  const codeId = sequenceQuery ? sequenceQuery.codeId : "";
  const documents = (matrixData ? matrixData.documents : []).map(function(item) {
    return '<option value="' + escapeHtml(item.document_id) + '"' +
      (item.document_id === documentId ? " selected" : "") + ">" +
      escapeHtml(item.name) + "</option>";
  }).join("");
  const codes = (codeData ? codeData.nodes : []).map(function(item) {
    return '<option value="' + escapeHtml(item.id) + '"' +
      (item.id === codeId ? " selected" : "") + ">" +
      escapeHtml(item.name) + "</option>";
  }).join("");
  return {
    documentId: documentId,
    html:
      '<form id="sourceSequenceForm" class="sequence-controls">' +
      '<h3>Sequence selection</h3>' +
      '<label>Document<select name="document_id" required>' + documents + "</select></label>" +
      '<label>Coding layer<select name="layer"><option value="model"' +
      (layer === "model" ? " selected" : "") +
      '>Model</option><option value="human"' +
      (layer === "human" ? " selected" : "") +
      ">Human</option></select></label>" +
      '<label>Direct code filter<select name="code_id"><option value="">All applied codes</option>' +
      codes + '</select></label><button class="btn btn-primary" type="submit">Load sequence</button>' +
      '<p class="sequence-meta">Ordered by exact source character offsets. No elapsed-time or duration meaning is implied.</p></form>',
  };
}

function renderSourceSequence() {
  const content = document.getElementById("matrixContent");
  const options = sourceSequenceOptions();
  let result = '<div class="empty-state">Choose a document to load its applied coding sequence.</div>';
  if (!options.documentId) {
    result = '<div class="matrix-error">No source documents are available.</div>';
  } else if (loadErrors.sequence) {
    result = '<div class="matrix-error">' + escapeHtml(loadErrors.sequence) + "</div>";
  } else if (sequencePage) {
    if (sequencePage.availability === "no_canonical_segments") {
      result = '<div class="empty-state">This document has no canonical segments, so no source sequence is available.</div>';
    } else if (!sequencePage.events.length) {
      result = '<div class="empty-state">No applied records match this direct-code selection.</div>';
    } else {
      result = '<div class="sequence-list">' + sequencePage.events.map(function(item) {
        const codeBadges = item.applications.map(function(record) {
          return '<span class="badge">' + escapeHtml(codeName(record.code_id)) + "</span>";
        }).join(" ");
        return '<button type="button" class="sequence-event" data-sequence-segment="' +
          encodeURIComponent(item.segment_id) + '"><span class="sequence-meta">source characters ' +
          item.start_char + "–" + item.end_char + " of " +
          sequencePage.basis.document_char_count + " · segment index " +
          item.segment_index + " · " + escapeHtml(item.segment_id) + "</span><p>" +
          escapeHtml(item.text) + '</p><div class="sequence-meta">Speaker: ' +
          escapeHtml(item.speaker || "not recorded") + " · " +
          item.applications.length + " applied record(s)</div><div>" +
          codeBadges + "</div></button>";
      }).join("") + "</div>" +
        '<p class="sequence-meta">Showing ' + sequencePage.returned + " of " +
        sequencePage.matched_event_count + " matched event(s).</p>" +
        '<p><button type="button" class="btn" data-sequence-page="previous"' +
        (sequencePage.offset === 0 ? " disabled" : "") +
        '>Previous</button> <button type="button" class="btn" data-sequence-page="next"' +
        (sequencePage.offset + sequencePage.returned >= sequencePage.matched_event_count ? " disabled" : "") +
        ">Next</button></p>";
    }
  }
  document.getElementById("analysisControls").hidden = true;
  content.innerHTML =
    '<div class="section-heading"><div class="eyebrow" style="color:#4f46e5">Applied coding sequence</div>' +
    '<h2>Follow evidence through one source</h2><p>Each event is one canonical segment with at least one applied record. Position means source-character order only; it is not a media timeline.</p></div>' +
    '<div class="sequence-layout">' + options.html + '<section aria-live="polite">' +
    (sequencePage
      ? '<div class="metric-grid"><div class="metric"><strong>' +
        sequencePage.canonical_segment_count + '</strong><span>canonical segments</span></div><div class="metric"><strong>' +
        sequencePage.matched_event_count + '</strong><span>matched events</span></div><div class="metric"><strong>' +
        sequencePage.matched_record_count + '</strong><span>applied records</span></div><div class="metric"><strong>none</strong><span>time semantics</span></div></div>'
      : "") + result + "</section></div>";
}

async function loadSourceSequence(offset) {
  const form = document.getElementById("sourceSequenceForm");
  const defaults = sourceSequenceOptions();
  const documentId = form ? form.elements.document_id.value : defaults.documentId;
  const layer = form ? form.elements.layer.value : "model";
  const codeId = form ? form.elements.code_id.value : "";
  if (!documentId) return;
  sequenceQuery = {documentId: documentId, layer: layer, codeId: codeId, offset: offset || 0};
  sequencePage = null;
  sequenceLoading = true;
  delete loadErrors.sequence;
  renderSourceSequence();
  const content = document.querySelector("#matrixContent .sequence-layout > section");
  if (content) content.innerHTML = '<div class="empty-state">Loading source sequence…</div>';
  try {
    const url = API_BASE + "/projects/" + PROJECT_ID + "/analysis/sequence?document_id=" +
      encodeURIComponent(documentId) + "&layer=" + encodeURIComponent(layer) +
      (codeId ? "&code_id=" + encodeURIComponent(codeId) : "") +
      "&limit=100&offset=" + encodeURIComponent(sequenceQuery.offset);
    const response = await fetch(url);
    if (!response.ok) throw new Error(await responseError(response, "Source sequence unavailable"));
    sequencePage = await response.json();
  } catch (error) {
    loadErrors.sequence = error.message;
  }
  sequenceLoading = false;
  if (currentView === "sequence") renderSourceSequence();
}

function showSequenceEvidence(segmentId) {
  if (!sequencePage) return;
  const event = sequencePage.events.find(function(item) {
    return item.segment_id === segmentId;
  });
  if (!event) return;
  const drawer = document.getElementById("evidenceDrawer");
  drawer.hidden = false;
  drawer.innerHTML = '<h2>Sequence event evidence</h2><p><strong>' +
    escapeHtml(event.speaker || "Speaker not recorded") +
    '</strong> · source characters ' + event.start_char + "–" + event.end_char +
    ' · <span class="code-id">' + escapeHtml(event.segment_id) +
    '</span></p><div class="query-segment">' + escapeHtml(event.text) +
    '</div><h3>Applied records</h3>' +
    event.applications.map(renderEvidenceRecord).join("");
  focusEvidenceDrawer();
}

function focusEvidenceDrawer() {
  const drawer = document.getElementById("evidenceDrawer");
  requestAnimationFrame(function() {
    drawer.scrollIntoView({ behavior: "smooth", block: "start" });
    drawer.focus({ preventScroll: true });
  });
}

document.addEventListener("click", function(event) {
  const viewButton = event.target.closest("[data-open-view]");
  if (viewButton) {
    if (tourStepIndex >= 0) endTour();
    switchView(viewButton.dataset.openView);
    return;
  }
  if (event.target.id === "saveAnalysisSubjects") {
    saveAnalysisSubjects().catch(function(error) {
      const status = document.getElementById("analysisSubjectsStatus");
      status.innerHTML = '<div class="matrix-error">' +
        escapeHtml(error.message || "Configuration was not saved") +
        "</div>";
    });
    return;
  }
  const attributeGroupButton = event.target.closest("[data-attribute-group]");
  if (attributeGroupButton && !attributeGroupButton.disabled) {
    showAttributeEvidence(
      JSON.parse(decodeURIComponent(attributeGroupButton.dataset.attributeGroup)),
      0
    ).catch(function(error) {
      document.getElementById("attributeComparisonResult").insertAdjacentHTML(
        "beforeend",
        '<div class="matrix-error">' + escapeHtml(error.message) + "</div>"
      );
    });
    return;
  }
  const attributePageButton = event.target.closest(
    "[data-attribute-evidence-page]"
  );
  if (
    attributePageButton &&
    !attributePageButton.disabled &&
    attributeEvidencePage &&
    attributeEvidenceGroupKey
  ) {
    const nextOffset =
      attributePageButton.dataset.attributeEvidencePage === "next"
        ? attributeEvidencePage.offset + attributeEvidencePage.limit
        : Math.max(0, attributeEvidencePage.offset - attributeEvidencePage.limit);
    showAttributeEvidence(attributeEvidenceGroupKey, nextOffset).catch(
      function(error) {
        document.getElementById("attributeEvidenceResult").innerHTML =
          '<div class="matrix-error">' + escapeHtml(error.message) + "</div>";
      }
    );
    return;
  }
  const sequenceEvent = event.target.closest("[data-sequence-segment]");
  if (sequenceEvent) {
    showSequenceEvidence(
      decodeURIComponent(sequenceEvent.dataset.sequenceSegment)
    );
    return;
  }
  const sequencePageButton = event.target.closest("[data-sequence-page]");
  if (sequencePageButton && !sequencePageButton.disabled && sequencePage) {
    const nextOffset = sequencePageButton.dataset.sequencePage === "next"
      ? sequencePage.offset + sequencePage.limit
      : Math.max(0, sequencePage.offset - sequencePage.limit);
    loadSourceSequence(nextOffset);
    return;
  }
  const cell = event.target.closest(".matrix-cell");
  if (cell) {
    selectMatrixCell(decodeURIComponent(cell.dataset.codeId), decodeURIComponent(cell.dataset.documentId));
    return;
  }
  const profileButton = event.target.closest("[data-theme-profile-code-id]");
  if (profileButton) {
    showThemeProfile(decodeURIComponent(profileButton.dataset.themeProfileCodeId));
    return;
  }
  const saveButton = event.target.closest("[data-save-evidence-record-id]");
  if (saveButton) {
    saveEvidenceToCollection(decodeURIComponent(saveButton.dataset.saveEvidenceRecordId));
    return;
  }
  const cooccurrenceButton = event.target.closest("[data-cooccurrence-left]");
  if (cooccurrenceButton) { showCooccurrenceEvidence(decodeURIComponent(cooccurrenceButton.dataset.cooccurrenceLeft), decodeURIComponent(cooccurrenceButton.dataset.cooccurrenceRight)); return; }
  const assertedButton = event.target.closest("[data-asserted-relationship-id]");
  if (assertedButton) {
    const relationshipId = decodeURIComponent(assertedButton.dataset.assertedRelationshipId);
    if (currentView !== "cooccurrence") switchView("cooccurrence");
    showAssertedRelationshipEvidence(relationshipId);
    return;
  }
  const attentionButton = event.target.closest("[data-attention-page]");
  if (attentionButton && !attentionButton.disabled && attentionPage) {
    const nextOffset = attentionButton.dataset.attentionPage === "next"
      ? attentionPage.offset + attentionPage.limit
      : Math.max(0, attentionPage.offset - attentionPage.limit);
    renderAttention(nextOffset);
    return;
  }
  const runQueryButton = event.target.closest("[data-run-saved-query]");
  if (runQueryButton) {
    runSavedQuery(decodeURIComponent(runQueryButton.dataset.runSavedQuery), 0);
    return;
  }
  const deleteQueryButton = event.target.closest("[data-delete-saved-query]");
  if (deleteQueryButton) {
    deleteSavedQuery(
      decodeURIComponent(deleteQueryButton.dataset.deleteSavedQuery)
    ).catch(function(error) {
      window.alert(error.message || "Could not delete query");
    });
    return;
  }
  const queryPageButton = event.target.closest("[data-saved-query-page]");
  if (queryPageButton && !queryPageButton.disabled && savedQueryResult) {
    const nextOffset = queryPageButton.dataset.savedQueryPage === "next"
      ? savedQueryResult.offset + savedQueryResult.limit
      : Math.max(0, savedQueryResult.offset - savedQueryResult.limit);
    runSavedQuery(savedQueryResult.query.id, nextOffset);
    return;
  }
  const pageButton = event.target.closest("[data-evidence-page]");
  if (!pageButton || pageButton.disabled || !selectedEvidence) return;
  const nextOffset = pageButton.dataset.evidencePage === "next"
    ? selectedEvidence.offset + 50
    : Math.max(0, selectedEvidence.offset - 50);
  selectMatrixCell(selectedEvidence.codeId, selectedEvidence.documentId, nextOffset);
});

document.addEventListener("submit", function(event) {
  if (event.target.id === "sourceSequenceForm") {
    event.preventDefault();
    loadSourceSequence(0);
    return;
  }
  if (event.target.id === "addCaseForm") {
    event.preventDefault();
    const configuration = editableConfiguration();
    const caseId = opaqueId("case");
    configuration.cases.push({
      id: caseId,
      label: event.target.elements.label.value.trim(),
      kind: "participant",
      description: "",
      provenance: declarationProvenance(),
    });
    configuration.memberships.push({
      id: opaqueId("membership"),
      case_id: caseId,
      document_id: event.target.elements.document_id.value,
      scope: {kind:"whole_document"},
      provenance: declarationProvenance(),
    });
    renderCasesAttributes();
    return;
  }
  if (event.target.id === "addAttributeForm") {
    event.preventDefault();
    const configuration = editableConfiguration();
    const labels = event.target.elements.labels.value.split(",").map(function(item) {
      return item.trim();
    }).filter(Boolean);
    if (labels.length < 2) {
      window.alert("Provide at least two labels.");
      return;
    }
    const valueType = event.target.elements.value_type.value;
    const subjectKind = event.target.elements.subject_kind.value;
    const definition = {
      id: opaqueId("attribute"),
      name: event.target.elements.name.value.trim(),
      subject_kind: subjectKind,
      case_kind: subjectKind === "case" ? "participant" : null,
      sensitivity: "ordinary",
      comparison_allowed: true,
      source_description: "Researcher-authored in Cases & Attributes workspace",
      provenance: declarationProvenance(),
      value_type: valueType,
    };
    if (valueType === "boolean") {
      definition.false_label = labels[0];
      definition.true_label = labels[1];
    } else {
      const options = labels.map(function(label) {
        return {id:opaqueId("option"), label:label};
      });
      if (valueType === "categorical") definition.options = options;
      else definition.ordered_options = options;
    }
    configuration.attribute_definitions.push(definition);
    renderCasesAttributes();
    return;
  }
  if (event.target.id === "attributeComparisonForm") {
    event.preventDefault();
    runAttributeComparison(event.target).catch(function(error) {
      document.getElementById("attributeComparisonResult").innerHTML =
        '<div class="matrix-error">' +
        escapeHtml(error.message || "Comparison unavailable") + "</div>";
    });
    return;
  }
  if (event.target.id !== "savedQueryForm") return;
  event.preventDefault();
  createSavedQueryFromForm(event.target).catch(function(error) {
    const status = document.getElementById("savedQueryFormStatus");
    if (status) {
      status.innerHTML = '<div class="matrix-error">' +
        escapeHtml(error.message || "Could not save query") + "</div>";
    }
  });
});

document.addEventListener("change", function(event) {
  if (event.target.matches("[data-case-label]")) {
    const caseId = decodeURIComponent(event.target.dataset.caseLabel);
    const item = editableConfiguration().cases.find(function(candidate) {
      return candidate.id === caseId;
    });
    if (item) item.label = event.target.value.trim();
    return;
  }
  if (event.target.matches("[data-definition-name]")) {
    const definitionId = decodeURIComponent(event.target.dataset.definitionName);
    const item = editableConfiguration().attribute_definitions.find(function(candidate) {
      return candidate.id === definitionId;
    });
    if (item) item.name = event.target.value.trim();
    return;
  }
  if (event.target.matches("[data-assignment-attribute]")) {
    const configuration = editableConfiguration();
    const attributeId = decodeURIComponent(event.target.dataset.assignmentAttribute);
    const subjectId = decodeURIComponent(event.target.dataset.assignmentSubject);
    const definition = configuration.attribute_definitions.find(function(item) {
      return item.id === attributeId;
    });
    let assignment = assignmentFor(configuration, definition, subjectId);
    if (!event.target.value) return;
    const parts = event.target.value.split(":");
    const replacement = {
      attribute_id: attributeId,
      subject_kind: definition.subject_kind,
      subject_id: subjectId,
      provenance: assignment ? assignment.provenance : declarationProvenance(),
    };
    if (parts[0] === "missing") {
      replacement.state = "missing";
      replacement.reason = parts.slice(1).join(":");
    } else {
      replacement.state = "value";
      replacement.value = JSON.parse(parts.slice(1).join(":"));
    }
    if (assignment) {
      Object.keys(assignment).forEach(function(key) { delete assignment[key]; });
      Object.assign(assignment, replacement);
    } else {
      configuration.attribute_assignments.push(replacement);
    }
    return;
  }
  if (
    event.target.id === "savedQueryOperator" ||
    event.target.id === "savedQueryUseProximity"
  ) {
    updateSavedQueryControls();
  }
});

// -------------------------------------------------------------------
// Graph rendering
// -------------------------------------------------------------------
function initCytoscape(elements, layout) {
  if (cy) cy.destroy();
  const loading = document.getElementById("loadingMsg");
  if (loading) loading.style.display = "none";
  setEmptyNote("");

  cy = cytoscape({
    container: document.getElementById("cy"),
    elements: elements,
    style: [
      {
        selector: "node",
        style: {
          "label": "data(label)",
          "text-wrap": "wrap",
          "text-max-width": "120px",
          "font-size": "12px",
          "text-valign": "center",
          "text-halign": "center",
          "background-color": "data(color)",
          "width": "data(size)",
          "height": "data(size)",
          "border-width": 2,
          "border-color": "#fff",
          "color": "#1a1a1a",
        }
      },
      {
        selector: "node.highlighted",
        style: {
          "border-color": "#dc2626",
          "border-width": 4,
        }
      },
      {
        selector: "node.dimmed",
        style: {
          "opacity": 0.3,
        }
      },
      {
        selector: "edge",
        style: {
          "width": "data(width)",
          "line-color": "data(color)",
          "target-arrow-color": "data(color)",
          "target-arrow-shape": "triangle",
          "curve-style": "bezier",
          "opacity": 0.7,
          "label": "data(label)",
          "font-size": "10px",
          "text-rotation": "autorotate",
          "color": "#888",
        }
      },
      {
        selector: "edge.dimmed",
        style: {
          "opacity": 0.1,
        }
      },
    ],
    layout: layout,
    minZoom: 0.2,
    maxZoom: 1.5,
  });

  cy.on("tap", "node", function(evt) {
    showDetail(evt.target.data());
  });

  cy.on("tap", "edge", function(evt) {
    showDetail(evt.target.data());
  });

  cy.on("tap", function(evt) {
    if (evt.target === cy) closeDetail();
  });
}

function renderHierarchy() {
  if (!codeData) return renderGraphError("Code hierarchy", loadErrors.codes);
  var elements = [];

  for (var node of codeData.nodes) {
    var size = Math.max(46, Math.min(80, 36 + (node.mention_count || 0) * 3));
    var color = LEVEL_COLORS[node.level % LEVEL_COLORS.length];
    elements.push({
      data: {
        id: node.id,
        label: node.name,
        color: color,
        size: size,
        // Store full data for detail panel
        description: node.description || "",
        level: node.level,
        mention_count: node.mention_count || 0,
        confidence: node.confidence || 0,
        example_quotes: node.example_quotes || [],
        nodeType: "code",
      }
    });
  }

  for (var edge of (codeData.hierarchy_edges || [])) {
    elements.push({
      data: {
        id: "hierarchy:" + edge.source + ":" + edge.target,
        source: edge.source,
        target: edge.target,
        label: "",
        color: "#94a3b8",
        width: 2,
        edgeType: "hierarchy",
        rationale: "Parent-child codebook hierarchy link.",
      }
    });
  }

  var stats = codeData.nodes.length + " codes";
  if (codeData.hierarchy_edges) stats += ", " + codeData.hierarchy_edges.length + " parent-child links";
  document.getElementById("statsBar").textContent = stats;
  document.getElementById("graphHelp").innerHTML =
    "<strong>What this graph shows:</strong> Code Hierarchy shows parent-child codebook links. A flat codebook can have nodes but no parent-child edges.";

  initCytoscape(elements, {
    name: "breadthfirst",
    directed: true,
    spacingFactor: 1.4,
    padding: 30,
  });
  if ((codeData.hierarchy_edges || []).length === 0) {
    setEmptyNote("No parent-child hierarchy links in this view. This can be normal for a flat codebook; use Code Relationships for analytic links between codes.");
  }
}

function renderRelationships() {
  if (!codeData) return renderGraphError("Code network", loadErrors.codes);
  var elements = [];

  // Only include codes that have relationships
  var relatedIds = new Set();
  for (var edge of (codeData.relationship_edges || [])) {
    relatedIds.add(edge.source);
    relatedIds.add(edge.target);
  }

  // If no relationships, show all codes
  var showAll = relatedIds.size === 0;

  for (var node of codeData.nodes) {
    if (!showAll && !relatedIds.has(node.id)) continue;
    var size = Math.max(46, Math.min(80, 36 + (node.mention_count || 0) * 3));
    elements.push({
      data: {
        id: node.id,
        label: node.name,
        color: LEVEL_COLORS[node.level % LEVEL_COLORS.length],
        size: size,
        description: node.description || "",
        level: node.level,
        mention_count: node.mention_count || 0,
        confidence: node.confidence || 0,
        example_quotes: node.example_quotes || [],
        nodeType: "code",
      }
    });
  }

  for (var edge of (codeData.relationship_edges || [])) {
    var relColor = REL_COLORS[edge.type] || "#6b7280";
    var w = Math.max(1, Math.min(6, (edge.strength || 0.5) * 6));
    elements.push({
      data: {
        id: "code-rel:" + edge.id,
        source: edge.source,
        target: edge.target,
        label: edge.type || "",
        color: relColor,
        width: w,
        edgeType: "code_relationship",
        relationshipId: edge.id,
        relationshipType: edge.type || "",
        strength: edge.strength || 0,
        evidenceIntegrity: edge.evidence_integrity || "unanchored",
      }
    });
  }

  var shownCodes = elements.filter(function(e) { return !e.data.source; }).length;
  var hiddenCodes = Math.max(0, codeData.nodes.length - shownCodes);
  var stats = shownCodes + " related codes, " +
              (codeData.relationship_edges || []).length + " relationships";
  if (hiddenCodes > 0) stats += ", " + hiddenCodes + " unrelated codes hidden";
  document.getElementById("statsBar").textContent = stats;
  document.getElementById("graphHelp").innerHTML =
    "<strong>What this graph shows:</strong> Code Relationships shows analytic links between codes, such as tension, influence, or qualification.";

  initCytoscape(elements, {
    name: "circle",
    spacingFactor: 1.35,
    padding: 30,
  });
  if ((codeData.relationship_edges || []).length === 0) {
    setEmptyNote(codeData.empty_reason || "No code relationship edges are available for this project.");
  }
}

function renderEntities() {
  if (!entityData) return renderGraphError("Entity map", loadErrors.entities);
  var elements = [];

  var TYPE_COLORS = {
    "concept": "#2563eb",
    "person": "#059669",
    "organization": "#d97706",
    "tool": "#7c3aed",
    "technology": "#dc2626",
  };

  var relatedIds = new Set();
  for (var edge of (entityData.edges || [])) {
    relatedIds.add(edge.source);
    relatedIds.add(edge.target);
  }

  var showAll = relatedIds.size === 0;

  for (var node of entityData.nodes) {
    if (!showAll && !relatedIds.has(node.id)) continue;
    var color = TYPE_COLORS[node.type] || "#6b7280";
    elements.push({
      data: {
        id: node.id,
        label: node.name,
        color: color,
        size: 56,
        description: node.description || "",
        entityType: node.type || "concept",
        nodeType: "entity",
      }
    });
  }

  for (var edge of (entityData.edges || [])) {
    var w = Math.max(1, Math.min(6, (edge.strength || 0.5) * 6));
    elements.push({
      data: {
        id: "entity-rel:" + edge.source + ":" + edge.target + ":" + (edge.type || ""),
        source: edge.source,
        target: edge.target,
        label: edge.type || "",
        color: "#94a3b8",
        width: w,
        edgeType: "entity_relationship",
        relationshipType: edge.type || "",
        strength: edge.strength || 0,
      }
    });
  }

  var shownEntities = elements.filter(function(e) { return !e.data.source; }).length;
  var hiddenIsolated = Math.max(0, entityData.nodes.length - shownEntities);
  var stats = shownEntities + " linked entities, " + (entityData.edges || []).length + " relationships";
  if (hiddenIsolated > 0) stats += ", " + hiddenIsolated + " isolated hidden";
  document.getElementById("statsBar").textContent = stats;
  document.getElementById("graphHelp").innerHTML =
    "<strong>What this graph shows:</strong> Entity Map shows extracted entities and links between them. Isolated entities are hidden when linked structure exists.";

  initCytoscape(elements, {
    name: "circle",
    spacingFactor: 1.35,
    padding: 30,
  });
  if ((entityData.edges || []).length === 0) {
    setEmptyNote(entityData.empty_reason || "No entity relationship edges are available for this project.");
  }
}

function renderClaims() {
  if (!claimData) return renderGraphError("Claim graph", loadErrors.claims);
  var elements = [];

  const CLAIM_KIND_COLORS = {
    "perspective": "#2563eb",
    "cross_case": "#d97706",
    "synthesis_finding": "#059669",
    "relationship": "#7c3aed",
    "negative_case": "#dc2626",
    "code": "#6b7280",
    "code_application": "#64748b",
  };
  const CLAIM_REL_COLORS = {
    "elaborates": "#2563eb",
    "synthesizes": "#059669",
    "contrasts": "#dc2626",
  };

  for (var node of (claimData.nodes || [])) {
    const fullLabel = String(node.label || "");
    const graphLabel = fullLabel.length > 30
      ? fullLabel.slice(0, 27).trimEnd() + "…"
      : fullLabel;
    elements.push({
      data: {
        id: node.id,
        label: graphLabel,
        color: CLAIM_KIND_COLORS[node.kind] || "#6b7280",
        size: 74,
        claimText: node.claim_text || "",
        claimKind: node.kind || "claim",
        sourceStage: node.source_stage || "",
        supportStatus: node.support_status || "",
        participantNames: node.participant_names || [],
        originObjectType: node.origin_object_type || "",
        nodeType: "claim",
      }
    });
  }

  for (var edge of (claimData.edges || [])) {
    elements.push({
      data: {
        id: edge.id,
        source: edge.source,
        target: edge.target,
        label: edge.type || "",
        color: CLAIM_REL_COLORS[edge.type] || "#6b7280",
        width: 3,
        edgeType: "claim_relationship",
        relationshipType: edge.type || "",
        sourceLabel: edge.source_label || edge.source || "",
        targetLabel: edge.target_label || edge.target || "",
        sourceClaimText: edge.source_claim_text || "",
        targetClaimText: edge.target_claim_text || "",
        rationale: edge.rationale || "",
      }
    });
  }

  var stats = (claimData.nodes || []).length + " claims, " + (claimData.edges || []).length + " relationships";
  document.getElementById("statsBar").textContent = stats;
  document.getElementById("graphHelp").innerHTML =
    "<strong>What this graph shows:</strong> Claim Graph shows first-class claim nodes and deterministic links such as elaborates, synthesizes, and contrasts.";

  initCytoscape(elements, {
    name: "breadthfirst",
    directed: true,
    spacingFactor: 1.5,
    padding: 30,
  });
  if ((claimData.edges || []).length === 0) {
    setEmptyNote(claimData.empty_reason || "No claim relationship edges are available for this project.");
  }
}

function setEmptyNote(message) {
  const note = document.getElementById("emptyNote");
  if (!note) return;
  if (!message) {
    note.textContent = "";
    note.style.display = "none";
    return;
  }
  note.textContent = message;
  note.style.display = "block";
}

// -------------------------------------------------------------------
// View switching
// -------------------------------------------------------------------
function switchView(view) {
  currentView = view;
  let activeTab = null;
  document.querySelectorAll(".tab").forEach(function(t) {
    const selected = t.dataset.view === view;
    t.classList.toggle("active", selected);
    t.setAttribute("aria-selected", String(selected));
    t.tabIndex = selected ? 0 : -1;
    if (selected) activeTab = t;
  });
  // The tab bar can scroll further than the viewport shows (see the fade
  // affordance on .tabs-wrap); without this, switching to a tab past the
  // fold — including via the guided tour — highlights a tab the visitor
  // can't actually see light up.
  if (activeTab) activeTab.scrollIntoView({ inline: "nearest", block: "nearest", behavior: "smooth" });
  closeDetail();
  const evidenceDrawer = document.getElementById("evidenceDrawer");
  evidenceDrawer.hidden = true;
  evidenceDrawer.innerHTML = "";
  selectedEvidence = null;
  const analysisView = ["matrix", "attention", "cooccurrence", "walkthrough", "writeup", "manuscript", "human_comparison", "saved_queries", "cases", "sequence", "review_calibration", "review_abductive"].includes(view);
  document.getElementById("matrixPanel").hidden = !analysisView;
  document.getElementById("cy").style.display = analysisView ? "none" : "block";
  document.getElementById("graphToolbar").hidden = analysisView;
  document.getElementById("analysisControls").hidden = view !== "matrix";
  document.getElementById("graphHelp").hidden = analysisView;
  if (view === "walkthrough") renderWalkthrough();
  else if (view === "writeup") renderSourcedWriteup();
  else if (view === "manuscript") renderManuscript();
  else if (view === "human_comparison") renderHumanComparison();
  else if (view === "matrix") renderMatrix();
  else if (view === "attention") renderAttention();
  else if (view === "cooccurrence") renderCooccurrence();
  else if (view === "saved_queries") renderSavedQueries();
  else if (view === "cases") renderCasesAttributes();
  else if (view === "sequence") {
    renderSourceSequence();
    if (!sequencePage && !loadErrors.sequence && !sequenceLoading) {
      loadSourceSequence(0);
    }
  }
  else if (view === "hierarchy") renderHierarchy();
  else if (view === "relationships") renderRelationships();
  else if (view === "entities") renderEntities();
  else if (view === "claims") renderClaims();
}

document.querySelector(".tabs").addEventListener("click", function(event) {
  if (event.target.closest(".tab") && tourStepIndex >= 0) endTour();
}, true);

document.querySelector(".tabs").addEventListener("keydown", function(event) {
  if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
  const tabs = Array.from(document.querySelectorAll(".tab"));
  const index = tabs.indexOf(document.activeElement);
  if (index < 0) return;
  event.preventDefault();
  if (tourStepIndex >= 0) endTour();
  let next = event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1 :
    (index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
  tabs[next].focus();
  switchView(tabs[next].dataset.view);
});

// Show a fade at the right edge of the tab bar whenever it can still be
// scrolled further, so an overflowing tab list is visibly discoverable
// instead of just silently cut off at the viewport edge.
(function() {
  const wrap = document.getElementById("tabsWrap");
  const scroller = document.getElementById("tabsScroll");
  function updateFade() {
    const hasMore = scroller.scrollWidth - scroller.clientWidth - scroller.scrollLeft > 2;
    wrap.classList.toggle("has-more-tabs", hasMore);
  }
  scroller.addEventListener("scroll", updateFade, { passive: true });
  window.addEventListener("resize", updateFade);
  updateFade();
})();

document.addEventListener("keydown", function(event) {
  if (event.key !== "Escape") return;
  if (tourStepIndex >= 0) { endTour(); return; }
  const evidenceDrawer = document.getElementById("evidenceDrawer");
  if (evidenceDrawer.hidden) return;
  evidenceDrawer.hidden = true;
  evidenceDrawer.innerHTML = "";
  selectedEvidence = null;
});

function renderGraphError(title, message) {
  if (cy) { cy.destroy(); cy = null; }
  document.getElementById("statsBar").textContent = "Unavailable";
  document.getElementById("graphHelp").innerHTML =
    '<strong>' + escapeHtml(title) + ' unavailable.</strong> The rest of the workspace remains usable.';
  const loading = document.getElementById("loadingMsg");
  loading.style.display = "flex";
  loading.innerHTML = '<div class="matrix-error error-state"><h2>Could not load ' +
    escapeHtml(title.toLowerCase()) + "</h2><p>" +
    escapeHtml(message || "The required endpoint did not return data.") +
    '</p><p>Reload the page to retry.</p></div>';
}

// -------------------------------------------------------------------
// Search
// -------------------------------------------------------------------
function searchNodes(query) {
  if (!cy) return;
  if (!query) {
    cy.elements().removeClass("highlighted dimmed");
    return;
  }
  var q = query.toLowerCase();
  cy.nodes().forEach(function(node) {
    var label = (node.data("label") || "").toLowerCase();
    if (label.includes(q)) {
      node.addClass("highlighted").removeClass("dimmed");
    } else {
      node.addClass("dimmed").removeClass("highlighted");
    }
  });
  cy.edges().forEach(function(edge) {
    var src = edge.source();
    var tgt = edge.target();
    if (src.hasClass("highlighted") || tgt.hasClass("highlighted")) {
      edge.removeClass("dimmed");
    } else {
      edge.addClass("dimmed");
    }
  });
}

// -------------------------------------------------------------------
// Detail panel
// -------------------------------------------------------------------
function showDetail(data) {
  var html = "<h3>" + escapeHtml(data.label) + "</h3>";

  if (data.nodeType === "code") {
    html += '<div class="field"><span class="field-label">Level</span>';
    html += '<div class="field-value">' + data.level + '</div></div>';
    html += '<div class="field"><span class="field-label">Mentions</span>';
    html += '<div class="field-value">' + data.mention_count + '</div></div>';
    html += '<div class="field"><span class="field-label">Confidence</span>';
    html += '<div class="field-value">' + (data.confidence || 0).toFixed(2) + '</div></div>';
    if (data.description) {
      html += '<div class="field"><span class="field-label">Description</span>';
      html += '<div class="field-value">' + escapeHtml(data.description) + '</div></div>';
    }
    if (data.example_quotes && data.example_quotes.length > 0) {
      html += '<div class="field"><span class="field-label">Example Quotes</span>';
      html += '<div class="quotes">';
      data.example_quotes.slice(0, 3).forEach(function(q) {
        html += '<p>"' + escapeHtml(q.substring(0, 150)) + '"</p>';
      });
      html += '</div></div>';
    }
  } else if (data.nodeType === "entity") {
    html += '<div class="field"><span class="badge">' + escapeHtml(data.entityType || "concept") + '</span></div>';
    if (data.description) {
      html += '<div class="field"><span class="field-label">Description</span>';
      html += '<div class="field-value">' + escapeHtml(data.description) + '</div></div>';
    }
  } else if (data.nodeType === "claim") {
    html += '<div class="field"><span class="badge">' + escapeHtml(data.claimKind || "claim") + '</span></div>';
    html += '<div class="field"><span class="field-label">Stage</span>';
    html += '<div class="field-value">' + escapeHtml(data.sourceStage || "") + '</div></div>';
    html += '<div class="field"><span class="field-label">Support</span>';
    html += '<div class="field-value">' + escapeHtml(data.supportStatus || "") + '</div></div>';
    if (data.participantNames && data.participantNames.length > 0) {
      html += '<div class="field"><span class="field-label">Participants</span>';
      html += '<div class="field-value">' + escapeHtml(data.participantNames.join(", ")) + '</div></div>';
    }
    if (data.originObjectType) {
      html += '<div class="field"><span class="field-label">Origin</span>';
      html += '<div class="field-value">' + escapeHtml(data.originObjectType) + '</div></div>';
    }
    if (data.claimText) {
      html += '<div class="field"><span class="field-label">Claim text</span>';
      html += '<div class="field-value">' + escapeHtml(data.claimText) + '</div></div>';
    }
  } else if (data.edgeType) {
    html += '<div class="field"><span class="badge">' + escapeHtml(data.edgeType) + '</span></div>';
    html += '<div class="field"><span class="field-label">Source</span>';
    html += '<div class="field-value">' + escapeHtml(data.sourceLabel || data.source || "") + '</div></div>';
    if (data.sourceClaimText) {
      html += '<div class="field"><span class="field-label">Source claim text</span>';
      html += '<div class="field-value">' + escapeHtml(data.sourceClaimText) + '</div></div>';
    }
    html += '<div class="field"><span class="field-label">Target</span>';
    html += '<div class="field-value">' + escapeHtml(data.targetLabel || data.target || "") + '</div></div>';
    if (data.targetClaimText) {
      html += '<div class="field"><span class="field-label">Target claim text</span>';
      html += '<div class="field-value">' + escapeHtml(data.targetClaimText) + '</div></div>';
    }
    if (data.relationshipType) {
      html += '<div class="field"><span class="field-label">Relationship</span>';
      html += '<div class="field-value">' + escapeHtml(data.relationshipType) + '</div></div>';
    }
    if (data.strength !== undefined) {
      html += '<div class="field"><span class="field-label">Strength</span>';
      html += '<div class="field-value">' + escapeHtml(String(data.strength)) + '</div></div>';
    }
    if (data.relationshipId) {
      html += '<div class="field"><span class="field-label">Evidence</span>';
      html += '<div class="field-value">' + escapeHtml(data.evidenceIntegrity || "unanchored") + '</div></div>';
      html += '<button type="button" class="btn" data-asserted-relationship-id="' + encodeURIComponent(data.relationshipId) + '">Open asserted evidence</button>';
    }
    if (data.rationale) {
      html += '<div class="field"><span class="field-label">Rationale</span>';
      html += '<div class="field-value">' + escapeHtml(data.rationale) + '</div></div>';
    }
  }

  document.getElementById("detailContent").innerHTML = html;
  document.getElementById("detailPanel").style.display = "block";
}

function closeDetail() {
  document.getElementById("detailPanel").style.display = "none";
}

// -------------------------------------------------------------------
// Controls
// -------------------------------------------------------------------
function fitGraph() {
  if (cy) cy.fit(null, 30);
}

function downloadPNG() {
  if (!cy) return;
  var png = cy.png({ scale: 2, full: true, bg: "#fafafa" });
  var link = document.createElement("a");
  link.href = png;
  link.download = "graph-" + currentView + ".png";
  link.click();
}

// -------------------------------------------------------------------
// Helpers
// -------------------------------------------------------------------
function escapeHtml(s) {
  if (s === null || s === undefined) return "";
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

// A verification hash is real provenance (it's how a quote is checked
// against the source), but a raw 64-character hex string has no reading
// value inline — keep it one click away instead of always on screen.
function verifyDetailsHtml(hash) {
  if (!hash) return "";
  return '<details class="verify-details"><summary>Verification hash</summary><code>' + escapeHtml(hash) + "</code></details>";
}

async function responseError(response, fallback) {
  try {
    const payload = await response.json();
    return payload.detail || fallback;
  } catch (_) {
    return fallback + " (HTTP " + response.status + ")";
  }
}

function codeName(codeId) {
  const node = codeData && (codeData.nodes || []).find(function(item) { return item.id === codeId; });
  return node ? node.name : codeId;
}

function updateWorkspaceStatus() {
  const status = document.getElementById("workspaceStatus");
  if (!matrixData) {
    status.className = "workspace-status warning";
    status.textContent = loadErrors.matrix ? "Analysis basis unavailable: " + loadErrors.matrix : "Loading project basis…";
    return;
  }
  const stale = matrixData.basis.stale_recode_required || (codeData && codeData.stale_recode_required);
  status.className = "workspace-status" + (stale ? " warning" : "");
  status.textContent = stale
    ? "Stale coding basis · the codebook changed after coding; recode before treating results as current."
    : "Current coding basis · " + matrixData.basis.layer + " layer · codebook v" + matrixData.basis.codebook_version + " · " + matrixData.totals.verified_count + " verified anchors";
}

// -------------------------------------------------------------------
// Init
// -------------------------------------------------------------------
async function init() {
  await Promise.all([
    loadCodeData(),
    loadEntityData(),
    loadClaimData(),
    loadMatrixData(),
    loadAnalysisSubjects(),
    loadSourcedWriteup(),
    loadAnalysisManuscript(),
    loadHumanComparison(),
  ]);
  updateWorkspaceStatus();
  const requestedView = new URLSearchParams(window.location.search).get("view");
  const allowedViews = new Set([
    "walkthrough", "writeup", "manuscript", "human_comparison", "matrix", "attention", "cooccurrence",
    "saved_queries", "cases", "sequence", "hierarchy", "relationships",
    "entities", "claims"
  ]);
  switchView(allowedViews.has(requestedView) ? requestedView : "walkthrough");
}

init();
</script>
</body>
</html>
""")


def render_graph_page(project_id: str) -> str:
    """Return the graph HTML page with the project_id substituted in."""
    safe_project_id = escape(project_id, quote=True)
    review_title = "Approve, edit, or reject individual codes and claims"
    api_title = "Raw JSON for this project — for developers, not for reading"
    if project_id == "reviewer-demo":
        navigation_links = (
            '<a href="/workspace">All projects</a>'
            '<a href="/demo/open-science">Run Real Demo</a>'
            f'<a href="/review/{safe_project_id}" title="{review_title}">Review &amp; approve</a>'
            f'<a href="/projects/{safe_project_id}" title="{api_title}">Raw project data (JSON)</a>'
        )
    else:
        navigation_links = (
            '<a href="/workspace">All projects</a>'
            f'<a href="/review/{safe_project_id}" title="{review_title}">Review &amp; approve</a>'
            f'<a href="/projects/{safe_project_id}" title="{api_title}">Raw project data (JSON)</a>'
        )
    return _GRAPH_HTML.substitute(
        project_id=safe_project_id,
        navigation_links=navigation_links,
    )


def render_graph_error_page(project_id: str, message: str) -> str:
    """Render a human-readable project loading failure."""
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        "<title>Analysis workspace unavailable</title>"
        "<style>*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;"
        "place-items:center;padding:24px;background:#f4f6fa;color:#172033;"
        "font:15px/1.55 ui-sans-serif,system-ui,sans-serif}main{width:min(620px,100%);"
        "background:#fff;border:1px solid #dce2ec;border-top:5px solid #4f46e5;"
        "border-radius:14px;padding:28px;box-shadow:0 18px 50px rgba(23,32,51,.1)}"
        ".eyebrow{color:#4f46e5;font-size:11px;font-weight:800;letter-spacing:.12em;"
        "text-transform:uppercase}h1{margin:.25rem 0 .5rem;font-size:28px;line-height:1.2}"
        "p{margin:.5rem 0;color:#566176}.detail{padding:12px 14px;background:#fff0f0;"
        "color:#9f1d1d;border:1px solid #ffcaca;border-radius:10px}</style></head>"
        "<body><main><div class=\"eyebrow\">Qualitative Coding</div>"
        "<h1>Analysis workspace unavailable</h1>"
        f"<p><strong>{escape(project_id)}</strong> could not be opened.</p>"
        f"<p class=\"detail\">{escape(message)}</p>"
        "<p>Check the project identifier or return to the project list.</p>"
        "</main></body></html>"
    )
