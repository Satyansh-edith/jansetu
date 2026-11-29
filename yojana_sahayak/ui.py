"""Offline-first visual system for the Gradio interface (no external assets)."""

from base64 import b64encode
from pathlib import Path

_BACKGROUND_IMAGE = "data:image/png;base64," + b64encode(
    (Path(__file__).parent / "assets" / "landscape.png").read_bytes()).decode("ascii")

HEADER = """
<header class="ys-header">
  <div class="ys-brand"><div class="ys-mark" aria-hidden="true">ज</div>
    <div><div class="ys-brand-name">जनसेतु <span>JANSETU</span></div>
    <div class="ys-brand-sub">A little guidance. A world of opportunity.</div></div>
  </div>
  <div class="ys-header-tag">सरकारी योजनाएं, आसान भाषा में<span>Government schemes, made simple.</span></div>
</header>
<section class="ys-hero">
  <div><div class="ys-eyebrow">KNOW YOUR BENEFITS. FIND YOUR WAY.</div>
    <h1>सही जानकारी। <span>नई संभावनाएं।</span></h1>
    <p>Your guide to government schemes.<br>Ask, explore, and take the next step with confidence.</p>
  </div>
  <div class="ys-hero-note"><span class="ys-note-symbol" aria-hidden="true">✳</span>
    <div><b>Support starts with a question.</b><p>From healthcare to a home of your own,<br>discover the support that could be for you.</p>
    <span class="ys-mini-tag">Text &amp; voice</span><span class="ys-mini-tag">Hindi &amp; English</span></div>
  </div>
</section>
"""

PLACEHOLDER = """
<div class="ys-welcome">
  <div class="ys-welcome-symbol" aria-hidden="true">✳</div>
  <div class="ys-eyebrow">LET’S MAKE THINGS CLEAR</div>
  <h2>नमस्ते! कैसे मदद करूं?</h2>
  <p>Big questions. Simple answers.<br>Ask about benefits, eligibility, or how to apply.</p>
  <div class="ys-welcome-topics"><span>किसान / Farming</span><span>स्वास्थ्य / Healthcare</span><span>आवास / Housing</span></div>
</div>
"""


LOADER_SCRIPT = """
<script>
(() => {
  const mount = () => {
    if (document.getElementById("ys-loader")) return;
    const loader = document.createElement("div");
    loader.id = "ys-loader";
    loader.setAttribute("role", "status");
    loader.setAttribute("aria-label", "Loading JanSetu");
    loader.innerHTML = `<div class="ys-loader-card"><div class="ys-loader-orbit"><i></i><i></i><i></i><b>ज</b></div><div class="ys-loader-brand">जनसेतु</div><div class="ys-loader-caption">GOOD THINGS START WITH KNOWING</div><div class="ys-loader-track"><span></span></div><div class="ys-loader-foot">A little guidance. A world of opportunity.</div></div>`;
    document.body.appendChild(loader);
    const began = performance.now();
    let finished = false;
    const dismiss = () => {
      if (finished) return;
      finished = true;
      setTimeout(() => {
        loader.classList.add("ys-loader-done");
        setTimeout(() => loader.remove(), 800);
      }, Math.max(0, 1050 - (performance.now() - began)));
    };
    window.addEventListener("load", dismiss, {once:true});
    setTimeout(dismiss, 5000);
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount, {once:true});
  else mount();
})();
</script>
"""

CSS = """
/* Scoped tokens also provide a coherent surface in OS dark mode. */
#ys-loader { position:fixed; inset:0; z-index:100000; display:grid; place-items:center; overflow:hidden;
  color:#edf5e8; background:radial-gradient(ellipse at 50% 42%,#285943 0%,#123c30 44%,#0a2923 100%);
  opacity:1; transition:opacity .65s ease,visibility .65s ease; }
#ys-loader::before,#ys-loader::after { content:""; position:absolute; width:min(80vw,680px); aspect-ratio:1;
  border:1px solid #c5e3c51c; border-radius:50%; animation:ys-loader-breathe 3s ease-in-out infinite alternate; }
#ys-loader::after { width:min(61vw,500px); animation-delay:-1.3s; }
.ys-loader-card { z-index:1; text-align:center; animation:ys-loader-arrive .75s cubic-bezier(.2,.8,.2,1) both; }
.ys-loader-orbit { position:relative; width:116px; height:116px; margin:0 auto 32px; display:grid; place-items:center; }
.ys-loader-orbit i { position:absolute; inset:0; border:1px solid #d3edcc5c; border-radius:50%; animation:ys-loader-spin 3.3s linear infinite; }
.ys-loader-orbit i:nth-child(2) { inset:10px; border-color:#f0b95e88; animation-duration:2.7s; animation-direction:reverse; }
.ys-loader-orbit i:nth-child(3) { inset:20px; border-color:#d3edcc38; animation-duration:4.4s; }
.ys-loader-orbit b { width:54px; height:54px; display:grid; place-items:center; border:1px solid #cce2bf; color:#174b38;
  background:linear-gradient(145deg,#edf5df,#b9d3a9); font-size:34px; box-shadow:0 0 35px #d2efaa44,5px 5px 15px #081e1880; }
.ys-loader-brand { font-size:30px; font-weight:650; letter-spacing:1px; }
.ys-loader-caption { margin-top:10px; color:#c3d9bd; font-size:10px; font-weight:700; letter-spacing:2.6px; }
.ys-loader-track { width:180px; height:2px; margin:26px auto 15px; overflow:hidden; background:#d3edcc35; }
.ys-loader-track span { display:block; width:42%; height:100%; background:#efbf68; box-shadow:0 0 12px #f4c775; animation:ys-loader-progress 1.15s ease-in-out infinite; }
.ys-loader-foot { color:#bdd0c2; font-size:13px; }
#ys-loader.ys-loader-done { opacity:0; visibility:hidden; }
@keyframes ys-loader-spin { to { transform:rotate(360deg); } }
@keyframes ys-loader-progress { 0% {transform:translateX(-110%)} 100% {transform:translateX(350%)} }
@keyframes ys-loader-arrive { from {opacity:0;transform:translateY(14px) scale(.97)} to {opacity:1;transform:none} }
@keyframes ys-loader-breathe { from {transform:scale(.94);opacity:.55} to {transform:scale(1.04);opacity:1} }

.gradio-container {
  --ys-ink: #172e2b; --ys-muted: #526963; --ys-line: #c5d3cd;
  --body-background-fill: #e9efeb; --body-text-color: #172e2b;
  --block-background-fill: #f4f7f4; --block-border-color: #c5d3cd;
  --block-radius: 3px; --input-radius: 2px; --button-large-radius: 3px;
  --button-small-radius: 3px; --button-border-width: 1px;
  --input-background-fill: #edf2ee; --input-border-color: #bfcec6;
  --input-text-color: #172e2b; --input-placeholder-color: #61756c;
  --block-label-background-fill: #e7eee5; --block-label-text-color: #354f45; --block-title-text-color: #172e2b;
  --background-fill-primary: #f4f7f4; --background-fill-secondary: #e7eee8;
  --border-color-primary: #c5d3cd; --border-color-accent: #34765d;
  --body-text-color-subdued: #526963;
  --button-primary-background-fill: #174b3c; --button-primary-background-fill-hover: #103b2f;
  --button-primary-text-color: #fff; --button-primary-border-color: #174b3c;
  --button-secondary-background-fill: #edf2ee; --button-secondary-text-color: #254e3f;
  --button-secondary-background-fill-hover: #dbe8de; --button-secondary-border-color: #b9cbbf;
  --checkbox-background-color: #f4f7f4; --checkbox-background-color-selected: #1a5842;
  --checkbox-label-background-fill: #eff4ef; --checkbox-label-background-fill-selected: #dcece0;
  --checkbox-label-text-color: #284d3d; --checkbox-label-text-color-selected: #173f2d;
  --checkbox-label-border-color: #c5d3cd; --checkbox-label-border-color-selected: #427c59;
  /* Keep hover colors identical to rest; motion alone provides feedback. */
  --checkbox-label-background-fill-hover: #eff4ef;
  --checkbox-label-border-color-hover: #c5d3cd;
  --checkbox-label-shadow-hover: none;
  --checkbox-background-color-hover: #f4f7f4;
  --checkbox-background-color-focus: #dcece0;
  --checkbox-border-color: #9bb5a3;
  --checkbox-border-color-hover: #427c59;
  --checkbox-border-color-focus: #2b7353;
  --checkbox-border-color-selected: #1a5842;
  --input-background-fill-hover: #e4eee4;
  --input-background-fill-focus: #f4f8f1;
  --input-border-color-hover: #74957a;
  --input-border-color-focus: #2b7353;
  --button-primary-text-color-hover: #fff;
  --button-primary-border-color-hover: #103b2f;
  --button-secondary-text-color-hover: #173f2d;
  --button-secondary-border-color-hover: #74957a;
  max-width: 1440px !important; padding: 24px clamp(14px, 3vw, 42px) !important;
  font-family: ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif !important;
  background: radial-gradient(ellipse at 80% 10%, #d5e6d8 0%, transparent 45%),
              radial-gradient(ellipse at 10% 55%, #e0e8df 0%, transparent 50%), #edf1ed !important;
  color: var(--ys-ink) !important;
}
.gradio-container > .main { padding:0 !important; }
body { background: #edf1ed; }
.ys-header { display:flex; align-items:center; justify-content:space-between; gap:24px; padding:0 0 24px; border-bottom:1px solid #bfcfc4; }
.ys-brand { display:flex; align-items:center; gap:14px; }
.ys-mark { width:48px; height:48px; display:grid; place-items:center; font-size:29px; font-weight:700; background:#194c3d; color:#eff6de; border:1px solid #31624e; box-shadow:4px 4px 9px #bfcdc0,-3px -3px 8px #fff; }
.ys-brand-name { font-size:21px; font-weight:750; letter-spacing:-.5px; }
.ys-brand-name span { display:block; font-size:11px; letter-spacing:2.1px; margin-top:4px; }
.ys-brand-sub { font-size:13px; margin-top:7px; color:#526963; }
.ys-header-tag { font-size:14px; text-align:right; font-weight:600; }
.ys-header-tag span { display:block; font-size:13px; font-weight:400; margin-top:5px; color:#526963; }
.ys-hero { display:flex; justify-content:space-between; align-items:center; gap:40px; padding:38px 0 32px; }
.ys-eyebrow { display:block; font-size:11px; font-weight:750; letter-spacing:1.8px; color:#466850; }
.ys-hero h1 { font-size:clamp(28px,3.3vw,46px); line-height:1.45; letter-spacing:-1.5px; font-weight:650; margin:12px 0 8px; }
.ys-hero h1 span { color:#427456; }
.ys-hero p { color:#526963; font-size:16px; line-height:1.75; margin:0; }
.ys-hero-note { display:flex; align-items:flex-start; gap:18px; padding:24px; border:1px solid #c4d3c6; border-top:2px solid #6f9074; background:#ffffff60; backdrop-filter:blur(18px); box-shadow:8px 8px 24px #bbc9bf55,-5px -5px 20px #ffffff90; }
.ys-hero-note b { font-size:16px; }.ys-hero-note p { font-size:14px; margin:8px 0 15px; }
.ys-note-symbol { color:#426e4e; font-size:34px; line-height:1; }
.ys-mini-tag { display:inline-block; font-size:12px; border:1px solid #becfc0; padding:4px 8px; margin-right:6px; }
#ys-tabs { gap:20px; }
#ys-tabs > .tab-nav { border-bottom:1px solid #b7c9bc !important; gap:8px; padding-bottom:0; }
#ys-tabs > .tab-nav button { border-radius:2px 2px 0 0 !important; font-size:15px; padding:13px 24px; color:#4a6355; border:1px solid transparent; }
#ys-tabs > .tab-nav button.selected { background:#184b3c !important; color:#fff !important; border:1px solid #184b3c; }
#ys-tabs .tab-nav button:not(.selected):hover { background:#e0eddf !important; color:#173f2d !important; border-color:#74957a !important; }
#ys-tabs > .tabitem { padding:0 !important; border:0 !important; background:transparent !important; }
.ys-workspace { gap:24px !important; align-items:stretch; }
.ys-main-panel, .ys-side-panel { padding:20px !important; border:1px solid #bdcfc0 !important; border-radius:3px !important; background:linear-gradient(135deg,#ffffffb8,#f3f8f0a0) !important; backdrop-filter:blur(18px); box-shadow:8px 8px 22px #bdcbbf65,-5px -5px 18px #ffffffb0; gap:14px !important; }
.ys-panel-heading { display:flex; justify-content:space-between; gap:12px; font-size:15px; font-weight:650; padding:2px 0 16px; border-bottom:1px solid #cfdbd1; }
.ys-small { font-size:10px; letter-spacing:1.5px; color:#617567; align-self:center; }
.ys-chat-wrap { border:1px solid #d1ddd3 !important; border-radius:2px !important; background:#f5f8f3 !important; box-shadow:inset 3px 3px 10px #d3dfd866,inset -3px -3px 10px #fff; }
.ys-chat-wrap .message.user { background:#d8e8d8 !important; color:#173c2a !important; border:1px solid #adc5ad !important; }
.ys-chat-wrap .message.bot { background:#f6f9f3 !important; color:#243c2e !important; }
.ys-welcome { padding:30px 16px; text-align:center; color:#172e2b; }
.ys-welcome-symbol { width:56px; height:56px; margin:0 auto 22px; display:grid; place-items:center; font-size:36px; background:#e5ede2; color:#39664c; border:1px solid #becfba; box-shadow:5px 5px 12px #c6d2c5,-5px -5px 12px #fff; }
.ys-welcome h2 { font-size:26px; font-weight:600; margin:14px 0 12px; color:#203e2e; }
.ys-welcome p { font-size:16px; line-height:1.8; color:#526963; }
.ys-welcome-topics { display:flex; justify-content:center; flex-wrap:wrap; gap:12px; margin-top:20px; }
.ys-welcome-topics span { font-size:12px; color:#5c6e60; }
.ys-input-row { padding:5px !important; border:1px solid #9eb5a5 !important; border-radius:2px !important; background:#e9f0e9 !important; box-shadow:inset 3px 3px 7px #c7d5ca, inset -3px -3px 7px #fff; }
.ys-input-row textarea { background:transparent !important; font-size:16px !important; padding:14px !important; }
.ys-input-row:focus-within { outline:2px solid #387257; outline-offset:2px; }
.ys-input-hint { font-size:12px; color:#5b7060; margin:0; }
#ys-suggestions { border:0 !important; background:transparent !important; }
#ys-suggestions .samples { gap:8px !important; }
#ys-suggestions .sample { border:1px solid #c4d3c6 !important; border-radius:2px !important; background:#f0f5ed !important; color:#2c503b !important; font-size:14px !important; padding:10px 12px !important; white-space:normal !important; transition:background .15s; }
#ys-suggestions .sample:hover { background:#f0f5ed !important; border-color:#c4d3c6 !important; }
/* Dataset renders native buttons in Gradio 6; do not rely on a .sample class. */
#ys-suggestions button,
#ys-suggestions button:hover,
#ys-suggestions button:focus,
#ys-suggestions button:active {
  background:#f0f5ed !important;
  color:#2c503b !important;
  border:1px solid #c4d3c6 !important;
  box-shadow:none !important;
  filter:none !important;
  transition:transform .18s ease !important;
}
@media (hover:hover) and (pointer:fine) {
  #ys-suggestions button:hover { transform:translateY(-3px) !important; }
  #ys-suggestions button:active { transform:translateY(0) !important; }
}
@media (prefers-reduced-motion:reduce) {
  #ys-suggestions button:hover { transform:none !important; }
}
.ys-section-heading h3 { font-size:21px; font-weight:600; color:#244731; margin:9px 0 4px; }
.ys-section-heading p { font-size:14px; line-height:1.65; color:#526963; margin:0; }
.ys-voice-heading { padding-top:18px; border-top:1px solid #c8d7ca; }
.ys-side-panel .block { border-radius:2px !important; }
.ys-side-panel label { font-size:14px !important; }
.ys-language label { box-shadow:2px 2px 4px #d2ddd2,-2px -2px 4px #fff; }
.ys-tip { padding:16px; background:#dfeadd80; border-left:2px solid #71936d; font-size:14px; color:#3f5c46; }
.ys-tip p { font-size:14px; line-height:1.7; margin:6px 0 0; }
.ys-clear-btn { align-self:flex-start; flex-grow:0 !important; box-shadow:3px 3px 7px #c9d6cb,-3px -3px 7px #fff; min-height:42px; }
.ys-note { font-size:13px; line-height:1.8; color:#526963; padding:8px; }
.ys-discover-intro, .ys-about-card { padding:28px; background:#ffffff85; border:1px solid #bdcfc0; box-shadow:6px 6px 20px #bccabe55,-5px -5px 16px #ffffffaa; color:#294735; font-size:16px; line-height:1.8; }
.ys-discover-intro h2,.ys-about-card h2 { font-size:30px; line-height:1.5; font-weight:600; margin:10px 0; color:#193f2e; }
.ys-stats { display:grid; grid-template-columns:repeat(3,1fr); gap:18px; margin:28px 0; }
.ys-stats > div { padding:24px; background:#eaf1e7; border:1px solid #bdcfb9; box-shadow:inset 3px 3px 7px #cedbc9,inset -3px -3px 7px #fff; }
.ys-stats strong { display:block; font-size:32px; color:#285438; }.ys-stats span { font-size:14px; }
.ys-disclaimer { padding:18px; margin-top:24px; border:1px solid #c9c7a5; background:#f2f0dc; font-size:14px; color:#585733; }
.ys-footer { display:flex; justify-content:space-between; gap:16px; border-top:1px solid #bfcec2; margin-top:24px; padding:20px 0 4px; font-size:12px; color:#5d7062; }
.ys-footer b { color:#668667; padding:0 7px; }
.gradio-container button:focus-visible, .gradio-container a:focus-visible { outline:2px solid #2b7353 !important; outline-offset:3px; }
.gradio-container button { transition:background .15s, border-color .15s; }
/* Lift individual options without shifting the surrounding layout. */
.ys-choice-group label:has(input), .ys-language label:has(input),
#ys-suggestions .sample, #ys-tabs .tab-nav button {
  transition:transform .18s ease !important;
}
@media (hover:hover) and (pointer:fine) {
  .ys-choice-group label:has(input):hover, .ys-language label:has(input):hover,
  #ys-suggestions .sample:hover {
    transform:translateY(-3px);
    box-shadow:none !important;
  }
  #ys-tabs .tab-nav button:hover { transform:translateY(-2px); box-shadow:0 4px 9px #234d3820; }
  .ys-choice-group label:has(input):active, .ys-language label:has(input):active,
  #ys-suggestions .sample:active, #ys-tabs .tab-nav button:active {
    transform:translateY(0); box-shadow:none !important;
  }
}
@media (prefers-reduced-motion:reduce) {
  .ys-choice-group label:has(input), .ys-language label:has(input),
  #ys-suggestions .sample, #ys-tabs .tab-nav button { transform:none !important; }
}
@media (max-width:900px) { .gradio-container { padding:20px !important; }.ys-hero-note { display:none; }.ys-hero { padding:28px 0; }.ys-workspace { gap:16px !important; }.ys-main-panel { min-width:min(100%,320px) !important; } }
@media (max-width:600px) { .gradio-container { padding:14px !important; }.ys-header-tag { display:none; }.ys-header { padding-bottom:18px; }.ys-brand-sub { font-size:12px; }.ys-hero h1 { font-size:29px; letter-spacing:-.7px; }.ys-hero p { font-size:15px; }#ys-tabs > .tab-nav { gap:0; }#ys-tabs > .tab-nav button { padding:12px 9px; font-size:13px; }.ys-main-panel,.ys-side-panel { padding:14px !important; min-width:0 !important; }.ys-workspace { flex-direction:column; }.ys-small { display:none; }.ys-chat-wrap .message.user { background:#d8e8d8 !important; color:#173c2a !important; border:1px solid #adc5ad !important; }
.ys-chat-wrap .message.bot { background:#f6f9f3 !important; color:#243c2e !important; }
.ys-welcome { padding:22px 8px; }.ys-welcome h2 { font-size:23px; }.ys-welcome-topics { gap:8px; }.ys-footer { flex-direction:column; }.ys-stats { grid-template-columns:1fr; }.ys-discover-intro,.ys-about-card { padding:20px; } }
@media (prefers-reduced-motion:reduce) { #ys-loader *,#ys-loader::before,#ys-loader::after { animation-duration:.01ms !important; animation-iteration-count:1 !important; } .gradio-container *, .gradio-container *::before, .gradio-container *::after { transition:none !important; animation:none !important; scroll-behavior:auto !important; } }
"""

CSS += """
/* Decorative scenery stays behind the interface, never in a content card. */
.gradio-container {
 background:linear-gradient(180deg,rgba(240,245,239,.62),rgba(237,243,236,.78)),
 url('__BACKGROUND__') center bottom / cover no-repeat fixed !important;
 min-height:100vh;
}
.ys-header { background:transparent; }
.ys-hero { position:relative; padding:42px 0; animation:js-reveal .7s ease-out both; }
.ys-main-panel,.ys-side-panel { background:rgba(246,249,244,.94) !important; backdrop-filter:blur(10px); }
.ys-discover-intro,.ys-about-card { background:rgba(246,249,244,.95); }
@keyframes js-reveal { from {opacity:0;transform:translateY(8px)} to {opacity:1;transform:none} }
@media(max-width:600px) {
 .gradio-container { background-position:60% top !important; background-size:auto 100vh !important; background-color:#edf3ec !important; }
 .ys-hero { padding:28px 0; }
}
@media(prefers-reduced-motion:reduce) { .ys-hero { animation:none !important; } }
""".replace("__BACKGROUND__", _BACKGROUND_IMAGE)
