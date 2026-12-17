"""ai-readiness-audit helper: inline CSS for the HTML report (banner palette, clean print styles)."""

CSS = """
:root{--navy:#0b1220;--navy2:#13243b;--accent:#5980e6;--light:#7c9cf0;--ink:#1a2233;--muted:#5b6578;
--line:#e3e8f2;--bg:#f5f7fb;--green:#1f9d55;--amber:#d98b06;--red:#d64545}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",
"Helvetica Neue",Helvetica,Arial,sans-serif}
.wrap{max-width:1040px;margin:0 auto;padding:0 24px}
header.hero{background:linear-gradient(135deg,var(--navy),#101b2e 60%,var(--navy2));color:#fff;padding:28px 0 30px}
.hero .tag{display:inline-block;font:13px ui-monospace,Menlo,Consolas,monospace;letter-spacing:1px;color:#a9c0f5;
border:1px solid rgba(89,128,230,.55);background:rgba(89,128,230,.14);border-radius:14px;padding:3px 12px}
.hero h1{margin:14px 0 4px;font-size:34px;letter-spacing:-.6px}
.hero h1 span{color:var(--light)}
.hero .meta{color:#b8c4dc;font-size:13px}
.hero .trust{margin-top:12px;color:#dfe7f7;font-weight:600}
.hero .top{display:flex;justify-content:space-between;align-items:flex-start;gap:16px}
button.print{background:var(--accent);color:#fff;border:0;border-radius:8px;padding:9px 16px;font-weight:600;cursor:pointer}
button.print:hover{background:var(--light)}
section{background:#fff;border:1px solid var(--line);border-radius:14px;margin:20px 0;padding:22px 26px}
h2{margin:0 0 4px;font-size:21px;color:var(--navy2)}
h3{margin:18px 0 6px;font-size:16px;color:var(--navy2)}
.sub{color:var(--muted);margin:0 0 14px;font-size:14px}
.onepager{display:grid;grid-template-columns:230px 1fr;gap:26px;align-items:start}
.dial{text-align:center}
.dial svg{width:200px;height:200px}
.dial .enf{margin-top:6px;font-size:14px;color:var(--muted)}
.dial .enf b{color:var(--ink);font-size:18px}
.verdict{font-size:17px;font-weight:600;margin:0 0 12px}
.q{display:flex;gap:12px;align-items:flex-start;padding:10px 0;border-top:1px solid var(--line)}
.q:first-of-type{border-top:0}
.pill{flex:0 0 76px;text-align:center;border-radius:12px;padding:3px 0;font-size:12px;font-weight:700;
text-transform:uppercase;color:#fff}
.green{background:var(--green)}.amber{background:var(--amber)}.red{background:var(--red)}
.q b{display:block}
.q small{color:var(--muted)}
.risks{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:6px}
.risk{border:1px solid var(--line);border-left:4px solid var(--red);border-radius:10px;padding:12px 14px;font-size:14px}
.risk h4{margin:0 0 6px;font-size:15px}
.risk p{margin:4px 0}
.risk .lbl{font-weight:700;color:var(--navy2)}
.first{margin:14px 0 0;padding-left:20px}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{background:#f0f3fa;color:var(--navy2);font-weight:700}
td.score{white-space:nowrap;font-weight:700}
.bar{display:inline-block;height:8px;width:60px;background:#e8ecf5;border-radius:4px;vertical-align:middle;margin-left:6px;overflow:hidden}
.bar i{display:block;height:100%;background:var(--accent)}
.kind{font-size:12px;color:var(--muted)}
.compare .row{display:grid;grid-template-columns:260px 1fr 60px;gap:12px;align-items:center;margin:8px 0;font-size:14px}
.compare .track{background:#e8ecf5;border-radius:6px;height:14px;overflow:hidden}
.compare .fill{height:100%;background:#9fb3df}
.compare .me .fill{background:var(--accent)}
.compare .me{font-weight:700}
.compare .note{font-size:12px;color:var(--muted)}
details{border:1px solid var(--line);border-radius:10px;margin:10px 0;padding:0 14px}
details summary{cursor:pointer;padding:11px 0;font-weight:600}
details summary .cid{font:12px ui-monospace,Menlo,monospace;color:var(--muted);margin-left:6px}
pre{background:var(--navy);color:#e6ecf8;border-radius:8px;padding:12px 14px;overflow-x:auto;font:12.5px/1.5 ui-monospace,
Menlo,Consolas,monospace;white-space:pre}
.file{font:12px ui-monospace,Menlo,monospace;color:var(--muted)}
.met{color:var(--green);font-weight:700}.unmet{color:var(--red);font-weight:700}
.claude{background:#f0f4ff;border-left:3px solid var(--light);padding:8px 12px;border-radius:6px;font-size:14px;margin:8px 0}
.claude .who{font-size:12px;color:var(--muted);display:block}
ul.nm{color:var(--muted);font-size:13.5px}
footer{background:linear-gradient(135deg,var(--navy),var(--navy2));color:#dfe7f7;padding:26px 0;margin-top:26px}
footer a{color:var(--light);font-weight:600}
footer .cta{font-size:18px;font-weight:700;color:#fff;margin-bottom:6px}
@media (max-width:760px){.onepager{grid-template-columns:1fr}.risks{grid-template-columns:1fr}.compare .row{grid-template-columns:1fr}}
@media print{
  @page{size:A4;margin:14mm}
  body{background:#fff;font-size:11.5pt}
  button.print{display:none}
  header.hero,footer{-webkit-print-color-adjust:exact;print-color-adjust:exact}
  section{border:0;padding:6px 0;margin:10px 0;break-inside:auto}
  .onepager-section{break-after:page}
  .risk,.q,details,tr,.compare .row{break-inside:avoid}
  pre{white-space:pre-wrap;-webkit-print-color-adjust:exact;print-color-adjust:exact}
  a{color:inherit}
}
"""
