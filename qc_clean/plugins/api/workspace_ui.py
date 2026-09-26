"""Server-rendered browser workspace for durable qualitative projects."""

from __future__ import annotations

from html import escape

from qc_clean.core.workspace import WorkspaceCorpusPreset, WorkspaceProjectRead
from qc_clean.plugins.api.public_demo_ui import _document


def _format_elapsed(seconds: int) -> str:
    minutes, remaining_seconds = divmod(seconds, 60)
    hours, remaining_minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}h {remaining_minutes}m"
    if minutes:
        return f"{minutes}m {remaining_seconds}s"
    return f"{remaining_seconds}s"


def _nav(current: str) -> str:
    links = (
        ("methodology", "/workspace/methodology", "Methodology"),
        ("projects", "/workspace#saved-projects", "Projects"),
    )
    rendered = "".join(
        '<a{} href="{}">{}</a>'.format(
            ' aria-current="page"' if key == current else "", href, label
        )
        for key, href, label in links
    )
    return (
        '<header class="site-header"><a class="brand" href="/workspace">'
        'Super Qualitative Analysis</a><nav aria-label="Primary">'
        f'{rendered}<a class="nav-cta" href="/workspace/new"'
        f'{" aria-current=\"page\"" if current == "start" else ""}>'
        "Analyze your documents</a>"
        "</nav></header>"
    )


def _tooltip(term: str, explanation: str, anchor: str) -> str:
    return (
        f'<span class="term"><a class="term-link" '
        f'href="/workspace/methodology#{escape(anchor, quote=True)}">{escape(term)}</a>'
        f'<button class="help term-help" type="button" '
        f'aria-label="What does {escape(term, quote=True)} mean?" '
        f'data-tip="{escape(explanation, quote=True)}">?</button></span>'
    )


def _help_button(term: str, explanation: str) -> str:
    return (
        f'<button class="help term-help" type="button" '
        f'aria-label="What does {escape(term, quote=True)} mean?" '
        f'data-tip="{escape(explanation, quote=True)}">?</button>'
    )


_SHELL_CSS = """
body{font-family:ui-sans-serif,system-ui,sans-serif;background:#f4f6fa;color:#172033;margin:0}body>main{max-width:none;margin:0;padding:0}a{color:#4338ca}.site-header{max-width:1440px;margin:auto;padding:22px 36px;display:flex;align-items:center;justify-content:space-between;gap:24px}.brand{font-weight:900;letter-spacing:.08em;text-transform:uppercase;text-decoration:none;font-size:.84rem}.site-header nav{display:flex;align-items:center;gap:22px}.site-header nav a{text-decoration:none;font-weight:750}.site-header nav a[aria-current=page]{text-decoration:underline;text-underline-offset:6px}.site-header .nav-cta,.button{display:inline-block;background:#4f46e5;color:#fff;border-radius:9px;padding:11px 16px;text-decoration:none;font-weight:850}.button.secondary{background:#fff;color:#4338ca;border:1px solid #a9a2f6}.page{max-width:1368px;margin:auto;padding:48px 36px 80px}.hero{background:transparent;border:0;border-radius:0;padding:0;margin:0}.eyebrow{color:#4f46e5;text-transform:uppercase;letter-spacing:.14em;font-size:.78rem;font-weight:900}.hero h1{max-width:1060px;font-size:clamp(3rem,5vw,5rem);line-height:1.01;letter-spacing:-.045em;margin:14px 0 20px}.lede{max-width:920px;font-size:1.18rem;line-height:1.6;color:#465268}.actions{display:flex;gap:12px;flex-wrap:wrap;margin-top:28px}.primary-grid,.secondary-grid{display:grid;gap:20px;margin-top:28px}.primary-grid{grid-template-columns:1fr 1fr}.secondary-grid{grid-template-columns:repeat(2,1fr)}.choice,.content-card{border:1px solid #d7deea;border-radius:15px;background:#fff;padding:28px}.choice.primary{border-top:5px solid #4f46e5}.choice h2,.content-card h2{font-size:1.6rem;margin:0 0 10px}.choice p,.content-card p,.content-card li{color:#465268;line-height:1.55}.choice .button{margin-top:10px}.section-title{margin:56px 0 0;font-size:2rem}.projects-list{padding-left:20px}.projects-list li{margin:10px 0}.projects-list span{color:#5e687a}.method-layout{display:grid;grid-template-columns:minmax(0,1fr) 280px;gap:34px;align-items:start}.method-main section{background:#fff;border:1px solid #d7deea;border-radius:15px;padding:28px;margin:0 0 22px;scroll-margin-top:20px}.method-main h2{margin-top:0}.method-nav{position:sticky;top:20px;background:#fff;border:1px solid #d7deea;border-radius:15px;padding:20px}.method-nav a{display:block;margin:10px 0}.steps{counter-reset:steps;display:grid;gap:18px}.step{counter-increment:steps;display:grid;grid-template-columns:52px 1fr;gap:16px;background:#fff;border:1px solid #d7deea;border-radius:15px;padding:24px}.step:before{content:counter(steps);display:grid;place-items:center;width:44px;height:44px;border-radius:50%;background:#eef2ff;color:#3730a3;font-weight:900}.step h2{margin:5px 0 8px}.term{white-space:nowrap;font-weight:700}.term-link{color:inherit;text-decoration-style:dotted;text-underline-offset:3px}.term-help{vertical-align:text-bottom}.callout{border-left:5px solid #4f46e5;background:#eef2ff;padding:18px 20px;border-radius:10px;margin:22px 0}.muted{color:#5e687a}@media(max-width:800px){.site-header{align-items:flex-start;padding:18px}.site-header nav{gap:10px;flex-wrap:wrap;justify-content:flex-end}.page{padding:30px 18px 60px}.primary-grid,.secondary-grid,.method-layout{grid-template-columns:1fr}.method-nav{position:static;order:-1}.hero h1{font-size:2.7rem}}
"""

# Shared guided-tour spotlight styling, reused by any page that ships its
# own tour engine (see the workspace-start script for the "start a new
# analysis" tour, and qc_clean/plugins/api/graph_ui.py for the results tour).
_TOUR_CSS = """
.tour-hero{max-width:1000px;margin:20px 0;padding:32px clamp(20px,4vw,40px);background:linear-gradient(120deg,#4338ca,#4f46e5 65%,#3730a3);border-radius:20px;box-shadow:0 14px 34px rgba(55,48,163,.3);display:flex;gap:22px;align-items:flex-start}.tour-hero-icon{flex:0 0 auto;width:52px;height:52px;border-radius:14px;background:rgba(255,255,255,.16);display:grid;place-items:center;font-size:20px;color:#fff}.tour-hero-body h2{font-size:clamp(22px,2.6vw,28px);color:#fff;margin-bottom:8px}.tour-hero-body p{color:#e0e7ff;font-size:14px;line-height:1.55;max-width:640px;margin-bottom:18px}.tour-hero-button{display:inline-flex;align-items:center;gap:8px;width:auto;background:#fff;color:#3730a3;border:0;border-radius:12px;padding:14px 28px;font-size:16px;font-weight:800;cursor:pointer;box-shadow:0 8px 18px rgba(0,0,0,.18);margin-top:0}.tour-hero-note{color:#c7d2fe!important;font-size:12px!important;margin:14px 0 0!important}
.tour-highlight{position:fixed;z-index:200;border-radius:10px;box-shadow:0 0 0 9999px rgba(15,23,42,.6);pointer-events:none;transition:top .2s,left .2s,width .2s,height .2s}.tour-callout{position:fixed;z-index:201;width:320px;max-width:calc(100vw - 24px);background:#fff;border-radius:14px;padding:18px;box-shadow:0 12px 32px rgba(15,23,42,.35);transition:top .2s,left .2s}.tour-callout .tour-eyebrow{font-size:11px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#4f46e5;margin-bottom:6px}.tour-callout h3{font-size:16px;margin-bottom:8px}.tour-callout p{font-size:13px;color:#465268;line-height:1.5;margin:0}.tour-controls{display:flex;align-items:center;justify-content:space-between;margin-top:14px}.tour-controls-right{display:flex;gap:8px}.tour-controls button{width:auto;margin-top:0;padding:9px 14px;font-size:13px;font-weight:700;border-radius:8px;cursor:pointer}.tour-controls .tour-skip,.tour-controls .tour-back{background:#fff;color:#344054;border:1px solid #cbd3df}.tour-controls .tour-next{background:#4f46e5;color:#fff;border:0}
"""


def _project_rows(projects: list[WorkspaceProjectRead]) -> str:
    return "".join(
        '<li><a href="/workspace/{}">{}</a> <span>{} · {} documents · {}/{} stages</span></li>'.format(
            escape(project.project_id),
            escape(project.name),
            escape(project.pipeline_status.replace("_", " ").title()),
            project.document_count,
            project.completed_phase_count,
            project.total_phase_count,
        )
        for project in projects
    ) or "<li>No saved projects yet.</li>"


def render_workspace_home(
    projects: list[WorkspaceProjectRead], *, walkthrough_available: bool
) -> str:
    example = (
        '<a class="button" href="/workspace/walkthrough/completed">Explore the completed analysis</a>'
        if walkthrough_available
        else '<p class="muted">The completed example is temporarily unavailable.</p>'
    )
    body = f"""{_nav("home")}<main class="page"><section class="hero">
<p class="eyebrow">Super Qualitative Analysis</p><h1>Turn qualitative evidence into inspectable analysis.</h1>
<p class="lede">Analyze interviews, field notes, and reports while keeping every code, finding, challenge, and conclusion connected to its source.</p>
</section><div class="primary-grid"><article class="choice primary"><p class="eyebrow">See it first</p><h2>Explore a completed analysis</h2><p>Follow a guided example from its research question through codes and negative cases to exact source passages and a sourced write-up.</p>{example}</article>
<article class="choice primary"><p class="eyebrow">Use your corpus</p><h2>Analyze your documents</h2><p>Upload research documents or begin with a released sample. Guidance is included at each step, and your project is saved while the analysis runs.</p><a class="button" href="/workspace/new">Analyze your documents</a></article></div>
<section class="content-card"><p class="eyebrow">Understand the method</p><h2>Methodology</h2><p>Read the executive summary, compare analysis approaches, and understand how evidence and researcher judgment are preserved.</p><a href="/workspace/methodology">Read the methodology →</a></section>
<section class="content-card" id="saved-projects"><h2>Continue a saved project</h2><ul class="projects-list">{_project_rows(projects)}</ul></section></main>"""
    return _document("Super Qualitative Analysis", body, extra_css=_SHELL_CSS)


def render_workspace_methodology() -> str:
    body = f"""{_nav("methodology")}<main class="page"><section class="hero"><p class="eyebrow">Methodology</p><h1>How the analysis works—and what it can establish.</h1><p class="lede">Super Qualitative Analysis helps a researcher examine a corpus systematically without separating conclusions from the evidence and choices behind them.</p></section>
<div class="method-layout"><div class="method-main"><section id="executive-summary"><h2>Executive summary</h2><p>The system organizes research documents into reviewable codes, patterns, findings, challenges, and claims. Language models make semantic proposals; deterministic checks preserve document identity and verify quoted source spans. The researcher remains responsible for the research question, interpretive choices, and final conclusions.</p><div class="callout"><strong>Central limitation:</strong> a completed analysis is evidence-linked and auditable, but it is not automatically methodologically valid, representative, causal, or equivalent to independent human agreement.</div></section>
<section id="approaches"><h2>Choose an analysis approach</h2><h3>Qualitative content analysis</h3><p>Systematically organizes the corpus into categories and compares where they appear.</p><h3>Thematic framework</h3><p>Identifies and interprets recurring patterns across documents while retaining their evidence.</p><h3>Grounded-theory-inspired</h3><p>Develops categories and relationships iteratively. This is inspired by grounded-theory practices; a fixed corpus and automated run do not establish theoretical saturation or full grounded-theory fidelity.</p></section>
<section id="pipeline"><h2>From source to result</h2><ol><li>Ingest and preserve document identity.</li><li>Examine source segments against the research question.</li><li>Develop and apply codes.</li><li>Synthesize patterns, findings, contrary evidence, and claims.</li><li>Expose results through an evidence matrix and sourced write-up.</li></ol></section>
<section id="evidence"><h2>Evidence and researcher control</h2><p>A {_tooltip("source anchor", "A verified link from an analytic statement to the exact characters in a source document.", "evidence")} keeps an application or claim connected to the text that supports it. A {_tooltip("negative case", "Evidence that challenges, qualifies, or does not fit an emerging interpretation.", "evidence")} makes disagreement and exceptions inspectable rather than silently smoothing them away.</p></section>
<section id="outputs"><h2>What the outputs mean</h2><p>The {_tooltip("evidence matrix", "A cross-document view of where codes appear, with links back to the underlying passages.", "outputs")} supports corpus-wide comparison. The sourced write-up presents findings with their evidence and qualifications. Counts describe the analyzed records; they do not by themselves measure importance, prevalence, or causal strength.</p></section>
<section id="limits"><h2>Limits and non-claims</h2><ul><li>Model output remains a proposal open to review.</li><li>Fixed-corpus adequacy is not theoretical saturation.</li><li>Code counts are not participant prevalence or population estimates.</li><li>Relationships are not automatically causal.</li><li>Evidence linkage does not replace expert methodological judgment.</li></ul></section></div>
<aside class="method-nav" aria-label="On this page"><strong>On this page</strong><a href="#executive-summary">Executive summary</a><a href="#approaches">Analysis approaches</a><a href="#pipeline">Analysis pipeline</a><a href="#evidence">Evidence and control</a><a href="#outputs">Outputs</a><a href="#limits">Limits</a></aside></div></main>"""
    return _document("Methodology — Super Qualitative Analysis", body, extra_css=_SHELL_CSS)


def render_workspace_start(
    projects: list[WorkspaceProjectRead],
    *,
    presets: tuple[WorkspaceCorpusPreset, ...],
) -> str:
    project_rows = "".join(
        "<li><a href=\"/workspace/{}\">{}</a> <span>{} · {} documents · {}/{} stages</span></li>".format(
            escape(project.project_id),
            escape(project.name),
            escape(project.pipeline_status.replace("_", " ").title()),
            project.document_count,
            project.completed_phase_count,
            project.total_phase_count,
        )
        for project in projects
    ) or "<li>No saved projects yet.</li>"
    preset_cards = "".join(
        "<article class=\"preset\"><h3>{}</h3><p>{}</p><p class=\"hint\">{} interviews · {}</p>"
        "<button class=\"preset-button\" type=\"button\" data-preset-id=\"{}\" "
        "data-preset-name=\"{}\" data-preset-question=\"{}\">Use this sample</button></article>".format(
            escape(preset.title),
            escape(preset.description),
            preset.document_count,
            escape(preset.license_label),
            escape(preset.preset_id),
            escape(preset.default_name, quote=True),
            escape(preset.default_question, quote=True),
        )
        for preset in presets
    )
    body = """{}<main class=\"page\"><section class=\"hero\"><p class=\"eyebrow\">Analyze your documents</p>
<h1>From your corpus to evidence you can inspect.</h1>
<p class=\"lede\">Choose documents, frame the analysis, and start a saved project. Practical guidance is included here at the point where you need it.</p></section>
<div class=\"tour-hero\"><div class=\"tour-hero-icon\">▶</div><div class=\"tour-hero-body\">
<h2>Take the guided tour</h2>
<p>I'll walk you through choosing documents, framing your question, and starting the analysis, pointing at each field as we go.</p>
<button type=\"button\" class=\"tour-hero-button\" onclick=\"startTour()\">▶ Start the tour</button>
<p class=\"tour-hero-note\">Takes about a minute. You can also skip ahead and fill out the form directly.</p>
</div></div>
<ol class=\"flow\" aria-label=\"Analysis setup steps\"><li><strong>1. Choose documents</strong><span>Upload your corpus or select a sample</span></li><li><strong>2. Frame the analysis</strong><span>Name the question and choose an approach</span></li><li><strong>3. Review and start</strong><span>Confirm the setup, then follow saved progress</span></li></ol>
<section class=\"before-start\" id=\"before-you-start\"><h2>Before you start</h2><p class=\"hint\">You do not need to master the methodology first. These three checks are enough to begin.</p><div class=\"guide-grid\"><article><strong>Use a coherent corpus</strong><p>Gather text-rich interviews, field notes, or reports that belong together analytically.</p></article><article><strong>Ask an answerable question</strong><p>State a phenomenon or comparison that the supplied documents can address.</p></article><article><strong>Plan to inspect the result</strong><p>Treat generated codes and findings as proposals; review their exact source passages and contrary evidence.</p></article></div></section>
<section class=\"samples\"><h2>Start with a sample corpus</h2><p class=\"hint\">Choose a released corpus to prefill the project details below, then start its analysis in this browser.</p><div class=\"preset-grid\">{}</div></section>
<form id=\"workspace-form\"><section class=\"start\" id=\"start-analysis\"><h2>Start a new analysis</h2><p class=\"hint\">No command line is required. You can leave this page and reopen the saved project while it runs.</p>
<div class=\"field-grid\"><div><label for=\"name\">Project name</label><input id=\"name\" value=\"Untitled qualitative analysis\" required></div>
<div><div class=\"label-row\"><label for=\"approach\">Analysis approach</label>{}</div><select id=\"approach\" aria-describedby=\"approach-help\"><option value=\"qualitative_content_analysis\">Qualitative content analysis</option><option value=\"thematic_framework\">Thematic framework</option><option value=\"grounded_theory_inspired\">Grounded theory inspired</option></select><p class=\"hint\" id=\"approach-help\" aria-live=\"polite\"></p></div></div>
<div class=\"field-grid input-grid\"><div><label for=\"documents\">Research documents</label><input id=\"documents\" type=\"file\" aria-describedby=\"documents-help file-summary\" accept=\".txt,.md,.docx,.pdf,.rtf,text/plain,text/markdown,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/pdf,application/rtf\" multiple>
<p class=\"hint\" id=\"documents-help\">Supported: TXT, Markdown, DOCX, text-based PDF, and RTF. Scanned PDFs need OCR before upload.</p><p class=\"file-summary\" id=\"file-summary\" aria-live=\"polite\">No files selected.</p>
</div><div><div class=\"label-row\"><label for=\"question\">Research question</label>{}</div><textarea id=\"question\" aria-describedby=\"question-help\" required placeholder=\"For example: What barriers and sources of support do participants describe?\"></textarea><p class=\"hint\" id=\"question-help\">Keep the population, setting, and phenomenon explicit enough to guide interpretation.</p></div></div>
<details><summary>Optional: add an interpretive focus</summary><label class=\"sr-only\" for=\"focus\">Interpretive focus</label><textarea id=\"focus\" placeholder=\"For example: Preserve differences between participant roles.\"></textarea></details>
<aside class=\"next-step\"><h3>What happens next?</h3><p>Your project is saved before processing begins. When it finishes, start with the evidence matrix, open exact source passages, look for negative cases, and then read the sourced write-up.</p></aside>
<button id=\"submit\" type=\"submit\">Upload documents and start analysis</button><p id=\"error\" role=\"alert\"></p></section></form>
<section class=\"faq\"><h2>Questions before starting</h2><details><summary>Which document formats can I use?</summary><p>TXT, Markdown, DOCX, text-based PDF, and RTF are supported. Scanned PDFs need OCR first.</p></details><details><summary>Can I leave while the analysis runs?</summary><p>Yes. The project is saved first and appears under saved projects. Processing time varies with corpus size and the selected approach.</p></details><details><summary>How should I review the results?</summary><p>Use the evidence matrix to compare the corpus, open exact source passages, examine negative cases and qualifications, and treat the sourced write-up as an inspectable proposal rather than an automatic verdict.</p></details><p><a href=\"/workspace/methodology\">Read the detailed methodology and limitations →</a></p></section>
<section class=\"projects\"><h2>Continue a saved project</h2><ul>{}</ul></section></main>""".format(
        _nav("start"),
        preset_cards,
        _help_button(
            "analysis approach",
            "The methodological frame used to organize and interpret the corpus.",
        ),
        _help_button(
            "research question",
            "A focused question the selected documents can address through qualitative interpretation.",
        ),
        project_rows,
    )
    css = _SHELL_CSS + ".flow{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;list-style:none;padding:0;margin:28px 0}.flow li{background:#eef2ff;border:1px solid #d7d2fe;border-radius:10px;padding:18px}.flow strong,.flow span{display:block}.flow span{color:#536078;font-size:.92rem;margin-top:4px}.page>section{border:1px solid #dce2ec;border-radius:14px;padding:28px;margin:24px 0;background:#fff}.page>.hero{border:0;padding:0;background:transparent}.guide-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:18px}.guide-grid article{border-left:4px solid #6366f1;background:#f8faff;padding:16px}.guide-grid p{color:#465268;line-height:1.5;margin-bottom:0}.start{border-color:#a9a2f6!important;box-shadow:0 10px 28px #3730a314}.preset-grid,.field-grid{display:grid;grid-template-columns:1fr 1fr;gap:24px}.preset{border:1px solid #d7d2fe;border-radius:10px;padding:20px;background:#fafaff}.preset h3{margin:0}.preset p{line-height:1.4}.preset-button{margin-top:6px}.label-row{display:flex;align-items:center;margin:15px 0 6px}.label-row label{margin:0}label{display:block;font-weight:700;margin:15px 0 6px}input,textarea,select,button{box-sizing:border-box;font:inherit;width:100%;padding:10px;border:1px solid #aab5c5;border-radius:8px}textarea{min-height:72px}.hint{color:#536078;font-size:.92rem;line-height:1.4;margin:7px 0}.file-summary{font-weight:700;margin:7px 0 14px}details{margin-top:14px}details textarea{margin-top:8px}button{margin-top:18px;background:#4f46e5;color:#fff;border:0;font-weight:800;cursor:pointer}button:disabled{background:#718096}.term-help{display:inline-grid;width:19px;height:19px;padding:0;margin:0 0 0 5px;border-radius:50%;background:#e0e7ff;color:#3730a3;font-size:12px}.next-step{border-left:5px solid #4f46e5;background:#eef2ff;padding:14px 18px;margin-top:22px}.next-step h3,.next-step p{margin:0}.next-step p{margin-top:6px}.faq details{border-top:1px solid #dce2ec;padding:12px 0}.faq summary{font-weight:800}.faq details p{color:#465268}.projects li{margin:8px 0}.projects li span{color:#536078}#error{color:#b42318;font-weight:700}.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}@media(max-width:680px){.flow,.preset-grid,.field-grid,.guide-grid{grid-template-columns:1fr}.flow{gap:8px}.page>section{padding:18px}.page>.hero{padding:0}.preset{padding:14px}}" + _TOUR_CSS
    script = """<script>
const form=document.getElementById('workspace-form');const error=document.getElementById('error');const button=document.getElementById('submit');const input=document.getElementById('documents');const fileSummary=document.getElementById('file-summary');const approach=document.getElementById('approach');const approachHelp=document.getElementById('approach-help');
let selectedPreset=null;
const approachDescriptions={qualitative_content_analysis:'Systematically organize the corpus into categories and compare where they appear.',thematic_framework:'Identify and interpret recurring patterns across documents.',grounded_theory_inspired:'Develop categories and relationships iteratively. Failed grounded-theory runs cannot yet be retried.'};
function describeApproach(){approachHelp.textContent=approachDescriptions[approach.value]}function describeFiles(){const files=[...input.files];if(!files.length){fileSummary.textContent='No files selected.';return}const formats=[...new Set(files.map(file=>(file.name.split('.').pop()||'file').toUpperCase()))];fileSummary.textContent=`${files.length} ${files.length===1?'document':'documents'} selected · ${formats.join(', ')}`}
approach.addEventListener('change',describeApproach);input.addEventListener('change',()=>{if(input.files.length){selectedPreset=null;button.textContent='Upload documents and start analysis'}describeFiles()});describeApproach();
document.querySelectorAll('.preset-button').forEach(presetButton=>presetButton.addEventListener('click',()=>{selectedPreset=presetButton.dataset.presetId;document.getElementById('name').value=presetButton.dataset.presetName;document.getElementById('question').value=presetButton.dataset.presetQuestion;input.value='';fileSummary.textContent='Sample corpus selected. You can still edit the project name and question.';button.textContent='Start selected sample analysis';document.getElementById('question').focus()}));
form.addEventListener('submit',async event=>{event.preventDefault();error.textContent='';const files=[...document.getElementById('documents').files];if(!files.length&&!selectedPreset){error.textContent='Upload at least one supported document or choose a sample corpus.';return}button.disabled=true;button.textContent='Creating project…';const configuration={name:document.getElementById('name').value.trim(),analytic_goal:{analytic_profile:document.getElementById('approach').value,category_development:'hybrid',research_questions:[document.getElementById('question').value.trim()],intended_use:'descriptive_mapping',requested_outputs:['codebook','themes','claims','negative_cases','case_comparison','sourced_writeup'],interpretive_focus:document.getElementById('focus').value.trim(),non_claims:[]},corpus_scope:{}};try{let response;if(selectedPreset){response=await fetch('/workspace/projects/preset',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({preset_id:selectedPreset,configuration})})}else{const data=new FormData();data.append('configuration',JSON.stringify(configuration));files.forEach(file=>data.append('documents',file,file.name));response=await fetch('/workspace/projects/upload',{method:'POST',body:data})}const body=await response.json();if(!response.ok)throw new Error(body.detail||'Project could not be created.');window.location.assign(`/workspace/${encodeURIComponent(body.project_id)}`)}catch(problem){error.textContent=problem.message;button.disabled=false;button.textContent=selectedPreset?'Start selected sample analysis':'Upload documents and start analysis'}});

// Guided tour: one step per part of this form, in order, so a first-time
// visitor learns how to start an analysis instead of guessing at fields.
const TOUR_STEPS=[
{selector:'.samples',title:'Start with a sample, or use your own',body:'If you just want to see how this works, pick a sample corpus below — it fills in the project details for you. Otherwise, skip ahead and upload your own documents.'},
{selector:'#documents',title:'Upload your documents',body:'TXT, Markdown, DOCX, text-based PDF, or RTF. Add every document that belongs to this analysis — together they become your corpus for this project.'},
{selector:'#name',title:'Name your project',body:'Anything that helps you find it later on the home page. You can change this any time.'},
{selector:'#question',title:'Your research question',body:'Be specific about who, where, and what you want to understand. This shapes how the analysis reads your documents, so it’s worth a moment of thought.'},
{selector:'#approach',title:'Choose an approach',body:'Not sure? The default works well for most analyses — you can read what each option means on the methodology page any time.'},
{selector:'#submit',title:'Start the analysis',body:'Your project is saved right away, before anything runs. You can close this tab — the analysis keeps going, and you’ll find it later under “Continue a saved project.”'},
];
let tourStepIndex=-1;
let tourTarget=null;
function ensureTourOverlay(){let highlight=document.getElementById('tourHighlight');let callout=document.getElementById('tourCallout');if(!highlight){highlight=document.createElement('div');highlight.id='tourHighlight';highlight.className='tour-highlight';document.body.appendChild(highlight)}if(!callout){callout=document.createElement('div');callout.id='tourCallout';callout.className='tour-callout';callout.setAttribute('role','dialog');callout.setAttribute('aria-label','Guided tour');document.body.appendChild(callout)}return{highlight,callout}}
function startTour(){renderTourStep(0)}
function endTour(){tourStepIndex=-1;tourTarget=null;const highlight=document.getElementById('tourHighlight');const callout=document.getElementById('tourCallout');if(highlight)highlight.remove();if(callout)callout.remove();window.removeEventListener('resize',repositionTour);window.removeEventListener('scroll',repositionTour)}
function tourNext(){if(tourStepIndex<0)return;if(tourStepIndex>=TOUR_STEPS.length-1){endTour();return}renderTourStep(tourStepIndex+1)}
function tourBack(){if(tourStepIndex<=0)return;renderTourStep(tourStepIndex-1)}
function repositionTour(){if(!tourTarget)return;const highlight=document.getElementById('tourHighlight');const callout=document.getElementById('tourCallout');if(!highlight||!callout)return;const rect=tourTarget.getBoundingClientRect();const pad=6;highlight.style.top=(rect.top-pad)+'px';highlight.style.left=(rect.left-pad)+'px';highlight.style.width=(rect.width+pad*2)+'px';highlight.style.height=(rect.height+pad*2)+'px';const calloutRect=callout.getBoundingClientRect();let top,left;if(rect.height+calloutRect.height+28>window.innerHeight){top=window.innerHeight-calloutRect.height-16;left=Math.max(12,Math.min((window.innerWidth-calloutRect.width)/2,window.innerWidth-calloutRect.width-12))}else{const spaceBelow=window.innerHeight-rect.bottom;top=spaceBelow>calloutRect.height+24?rect.bottom+14:rect.top-calloutRect.height-14;top=Math.max(12,Math.min(top,window.innerHeight-calloutRect.height-12));left=Math.max(12,Math.min(rect.left,window.innerWidth-calloutRect.width-12))}callout.style.top=top+'px';callout.style.left=left+'px'}
function renderTourStep(index){const step=TOUR_STEPS[index];if(!step){endTour();return}const target=document.querySelector(step.selector);if(!target){if(index<TOUR_STEPS.length-1){renderTourStep(index+1)}else{endTour()}return}tourStepIndex=index;tourTarget=target;const oversized=target.getBoundingClientRect().height>window.innerHeight-160;target.scrollIntoView({block:oversized?'start':'center',behavior:'smooth'});const isLast=index===TOUR_STEPS.length-1;const{callout}=ensureTourOverlay();callout.innerHTML='<div class="tour-eyebrow">Step '+(index+1)+' of '+TOUR_STEPS.length+'</div><h3>'+step.title+'</h3><p>'+step.body+'</p><div class="tour-controls"><button type="button" class="tour-skip" data-tour="skip">Skip tour</button><span class="tour-controls-right">'+(index>0?'<button type="button" class="tour-back" data-tour="back">Back</button>':'')+'<button type="button" class="tour-next" data-tour="next">'+(isLast?'Finish':'Next')+'</button></span></div>';callout.querySelector('[data-tour="skip"]').addEventListener('click',endTour);callout.querySelector('[data-tour="next"]').addEventListener('click',tourNext);const backButton=callout.querySelector('[data-tour="back"]');if(backButton)backButton.addEventListener('click',tourBack);window.removeEventListener('resize',repositionTour);window.removeEventListener('scroll',repositionTour);window.addEventListener('resize',repositionTour);window.addEventListener('scroll',repositionTour,{passive:true});setTimeout(repositionTour,220)}
document.addEventListener('keydown',event=>{if(event.key==='Escape'&&tourStepIndex>=0)endTour()});
</script>"""
    return _document("Qualitative Coding Workspace", body, extra_css=css, script=script)


def render_workspace_project(project: WorkspaceProjectRead) -> str:
    phase_rows = "".join(
        "<li><strong>{}</strong>: {}{}</li>".format(
            escape(phase.phase.replace("_", " ")),
            escape(phase.status.replace("_", " ")),
            " — " + escape(phase.error_message) if phase.error_message else "",
        )
        for phase in project.phases
    ) or "<li>Preparing analysis.</li>"
    results = ""
    if project.pipeline_status == "completed":
        results = (
            "<div class=\"results\"><strong>Analysis ready</strong>"
            "<p>Review patterns in a readable workspace and open every result "
            "back to its source evidence.</p>"
            "<a class=\"result-link primary\" href=\"/graph/{}?view=matrix\">"
            "Review evidence matrix</a>"
            "<a class=\"result-link\" href=\"/graph/{}?view=writeup\">"
            "Read sourced write-up</a></div>"
        ).format(escape(project.project_id), escape(project.project_id))
    recovery = ""
    recovery_script = ""
    if project.pipeline_status == "failed":
        if project.retry_available:
            recovery = (
                "<div class=\"recovery\"><strong>Analysis stopped</strong>"
                "<p>The saved project and completed work are intact. Retry from the "
                "last safe point.</p><button id=\"retry\" type=\"button\">"
                "Retry failed analysis</button><p id=\"retry-error\" role=\"alert\"></p>"
                "</div>"
            )
            recovery_script = """<script>
const retryButton=document.getElementById('retry');const retryError=document.getElementById('retry-error');
retryButton.addEventListener('click',async()=>{retryError.textContent='';retryButton.disabled=true;retryButton.textContent='Retrying analysis…';try{const response=await fetch('/workspace/projects/%s/retry',{method:'POST'});const body=await response.json();if(!response.ok)throw new Error(body.detail||'Analysis could not be retried.');window.location.reload()}catch(problem){retryError.textContent=problem.message;retryButton.disabled=false;retryButton.textContent='Retry failed analysis'}});
</script>""" % escape(project.project_id)
        else:
            recovery = (
                "<div class=\"recovery\"><strong>Analysis stopped</strong><p>{}</p>"
                "</div>"
            ).format(
                escape(
                    project.retry_unavailable_reason
                    or "This failed analysis cannot be retried from the browser."
                )
            )
    refresh = (
        "<meta http-equiv=\"refresh\" content=\"3\">"
        if project.pipeline_status in {"pending", "running"}
        else ""
    )
    current_phase = project.current_phase or (
        "Complete"
        if project.pipeline_status == "completed"
        else (
            "Starting analysis"
            if project.pipeline_status == "pending"
            else "Waiting"
        )
    )
    display_status = (
        "Preparing" if project.pipeline_status == "pending" else project.pipeline_status
    )
    body = _nav("projects") + """<main class=\"page project-page\"><h1>{}</h1><p class=\"status\">{}</p><section><dl><dt>Documents</dt><dd>{}</dd><dt>Characters</dt><dd>{:,}</dd><dt>Current phase</dt><dd>{}</dd><dt>Progress</dt><dd>{} of {} stages complete</dd><dt>Elapsed</dt><dd>{}</dd><dt>Last phase update</dt><dd>{}</dd><dt>Codes</dt><dd>{}</dd><dt>Evidence applications</dt><dd>{}</dd><dt>Claims</dt><dd>{}</dd></dl>{}{}</section><section><h2>Analysis progress</h2><ul>{}</ul></section></main>""".format(escape(project.name), escape(display_status.replace("_", " ").title()), project.document_count, project.total_characters, escape(current_phase.replace("_", " ")), project.completed_phase_count, project.total_phase_count, escape(_format_elapsed(project.elapsed_seconds)), escape(project.last_progress_at), project.code_count, project.application_count, project.claim_count, results, recovery, phase_rows)
    css = _SHELL_CSS + ".project-page{max-width:900px}.project-page>section{background:#fff;border:1px solid #dce2ec;border-radius:12px;padding:20px;margin:20px 0}.status{text-transform:capitalize;background:#eef2ff;border-radius:999px;display:inline-block;padding:6px 12px;font-weight:800}dl{display:grid;grid-template-columns:max-content 1fr;gap:10px 20px}dt{font-weight:800}dd{margin:0;overflow-wrap:anywhere}li{margin:10px 0}.results,.recovery{margin-top:22px;padding:18px;border-radius:10px}.results{background:#f5f3ff;border:1px solid #c7d2fe}.recovery{background:#fff7db;border:1px solid #f4d37a}.results p,.recovery p{margin:6px 0 14px}.result-link{display:inline-block;margin:0 12px 8px 0;padding:10px 14px;border:1px solid #4f46e5;border-radius:8px;text-decoration:none}.result-link.primary,button{background:#4f46e5;color:#fff}button{box-sizing:border-box;font:inherit;padding:10px 14px;border:0;border-radius:8px;font-weight:800;cursor:pointer}button:disabled{background:#718096}#retry-error{color:#b42318;font-weight:700}@media(max-width:600px){.project-page>section{padding:16px}dl{grid-template-columns:1fr;gap:4px}dd{margin-bottom:8px}}"
    return _document(
        "Workspace project",
        body,
        extra_css=css,
        head=refresh,
        script=recovery_script,
    )
