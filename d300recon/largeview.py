"""Presentation for the large-file (upload + analyse) flow: the upload page with a
two-phase progress bar, and a renderer that turns a worker result dict into HTML.

The page uploads each file with `XMLHttpRequest` so it gets real `upload.onprogress`
events (phase 1), then polls `/api/status` for the worker's parse percentage (phase 2).
In production the only change is the upload target — the browser PUTs straight to object
storage instead of to `/api/upload` — and the status endpoint reads from KV; the markup and
the two-phase logic are identical.
"""

from __future__ import annotations

import html
from decimal import Decimal
from typing import Any

_CSS = """
body{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:2rem auto;max-width:900px;color:#1d2733}
h1{font-size:1.4rem} h2{font-size:1.05rem;margin-top:1.6rem;color:#274b6d}
table{border-collapse:collapse;margin:.4rem 0 1rem;width:100%}
th,td{border:1px solid #ccd4dd;padding:.35rem .6rem;text-align:left;font-variant-numeric:tabular-nums}
th{background:#274b6d;color:#fff} td.num{text-align:right}
tr.total td{font-weight:bold;background:#eef3f8}
.upload{background:#f5f7fa;border:1px solid #ccd4dd;border-radius:8px;padding:1.2rem}
.btn{background:#274b6d;color:#fff;border:0;padding:.5rem 1rem;border-radius:6px;cursor:pointer}
.btn[disabled]{opacity:.5;cursor:not-allowed}
.err{color:#b00020;background:#fde8ea;border:1px solid #f3b4bd;padding:.8rem;border-radius:6px}
.field{margin:.6rem 0} label{display:block;font-size:.85rem;color:#52606d;margin-bottom:.2rem}
.bar{height:18px;background:#e3e9f0;border-radius:9px;overflow:hidden;margin:.3rem 0}
.bar>div{height:100%;width:0;background:#274b6d;transition:width .2s}
.bar.analyze>div{background:#2e8b57}
.prog{margin:1rem 0;display:none} .prog .lbl{font-size:.85rem;color:#52606d;margin-bottom:.1rem}
"""

_SCRIPT = r"""
const $ = (id) => document.getElementById(id);
async function jpost(url){ const r = await fetch(url,{method:'POST'}); return r.json(); }

function putFile(url, file, onProg){
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('PUT', url);
    xhr.upload.onprogress = (e) => { if(e.lengthComputable) onProg(e.loaded, e.total); };
    xhr.onload = () => (xhr.status>=200 && xhr.status<300) ? resolve() : reject(new Error('upload '+xhr.status));
    xhr.onerror = () => reject(new Error('network error'));
    xhr.send(file);
  });
}

async function run(){
  const f1 = $('file1').files[0], f2 = $('file2').files[0];
  if(!f1 || !f2){ return; }
  $('go').disabled = true; $('err').style.display='none'; $('result').innerHTML='';
  const files = [f1, f2];
  const totals = files.map(f => f.size);
  const grand = totals.reduce((a,b)=>a+b, 0) || 1;
  const loaded = [0, 0];

  // Phase 1: upload, with a combined progress bar weighted by file size.
  $('upwrap').style.display='block';
  const { job } = await jpost('/api/create');
  try {
    for(let i=0;i<files.length;i++){
      await putFile(`/api/upload?job=${job}&slot=${i}&name=`+encodeURIComponent(files[i].name), files[i],
        (ld) => { loaded[i]=ld; const pct=Math.round((loaded[0]+loaded[1])*100/grand);
                  $('upbar').style.width=pct+'%'; $('uplbl').textContent=`Uploading ${pct}%`; });
    }
    $('upbar').style.width='100%'; $('uplbl').textContent='Uploading 100%';

    // Phase 2: analyse, polling the worker's progress.
    $('anwrap').style.display='block';
    await jpost('/api/analyze?job='+job);
    poll(job);
  } catch(e){ fail(e.message); }
}

async function poll(job){
  try{
    const r = await fetch('/api/status?job='+job); const s = await r.json();
    if(s.phase==='analyzing'){
      $('anbar').style.width=s.analyze_pct+'%'; $('anlbl').textContent=`Analyzing ${s.analyze_pct}%`;
    } else if(s.phase==='done'){
      $('anbar').style.width='100%'; $('anlbl').textContent='Analyzing 100%';
      $('result').innerHTML = s.result_html; $('go').disabled=false; return;
    } else if(s.phase==='error'){ fail(s.error); return; }
    setTimeout(()=>poll(job), 600);
  }catch(e){ fail(e.message); }
}

function fail(msg){ $('err').textContent = msg || 'Failed'; $('err').style.display='block'; $('go').disabled=false; }
window.addEventListener('DOMContentLoaded', () => { $('go').addEventListener('click', run); });
"""

_UPLOAD = """
<div class="upload">
  <div class="field"><label>Document 1 (SAF-T XML or D300 PDF)</label>
    <input type="file" id="file1"></div>
  <div class="field"><label>Document 2 (the other one)</label>
    <input type="file" id="file2"></div>
  <button class="btn" id="go" type="button">Reconcile Row 5.1</button>
</div>
<p style="color:#52606d;font-size:.85rem">Order does not matter &mdash; roles are detected from content.
Large SAF-T files are streamed and parsed without loading the whole document into memory.</p>
<p class="err" id="err"></p>
<div class="prog" id="upwrap"><div class="lbl" id="uplbl">Uploading 0%</div>
  <div class="bar"><div id="upbar"></div></div></div>
<div class="prog" id="anwrap"><div class="lbl" id="anlbl">Analyzing 0%</div>
  <div class="bar analyze"><div id="anbar"></div></div></div>
<div id="result"></div>
"""


def page() -> bytes:
    doc = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>D300 Rd 5.1 vs SAF-T (large files)</title>"
        f"<style>{_CSS}</style></head><body>"
        "<h1>D300 Row 5.1 &harr; SAF-T Reconciliation</h1>"
        f"{_UPLOAD}<script>{_SCRIPT}</script></body></html>"
    )
    return doc.encode("utf-8")


def _money(value: str) -> str:
    q = Decimal(value).quantize(Decimal("0.01"))
    return f"{int(q):,}" if q == q.to_integral_value() else f"{q:,.2f}"


def render_result_from_dict(r: dict[str, Any]) -> str:
    """Render a worker result dict (all amounts are decimal strings) as result HTML."""
    meta_rows = "".join(
        f"<tr><td>{html.escape(d['document_type'])}</td>"
        f"<td>{html.escape(d['period'] or '-')}</td>"
        f"<td>{html.escape(d['file_type'])}</td>"
        f"<td>{html.escape(d['size'])}</td>"
        f"<td>{html.escape(d['name'] or '-')}</td></tr>"
        for d in r["docs"]
    )
    meta = (
        "<h2>Document metadata</h2><table>"
        "<tr><th>Document type</th><th>Period</th><th>File type</th><th>Size</th><th>Source name</th></tr>"
        f"{meta_rows}</table>"
    )

    rec = (
        "<h2>Reconciliation &mdash; Row 5.1 (Intra-Community acquisitions, reverse charge)</h2>"
        "<table><tr><th>Source</th><th>Base</th><th>VAT</th></tr>"
        f"<tr><td>D300 (extracted)</td><td class='num'>{_money(r['d300_base'])}</td>"
        f"<td class='num'>{_money(r['d300_vat'])}</td></tr>"
        f"<tr><td>SAF-T (calculated)</td><td class='num'>{_money(r['saft_total_base'])}</td>"
        f"<td class='num'>{_money(r['saft_total_vat'])}</td></tr>"
        f"<tr class='total'><td>Difference (absolute)</td><td class='num'>{_money(r['base_difference'])}</td>"
        f"<td class='num'>{_money(r['vat_difference'])}</td></tr></table>"
    )

    code_rows = "".join(
        f"<tr><td>{html.escape(code)}</td>"
        f"<td class='num'>{_money(r['per_taxcode'][code]['base'])}</td>"
        f"<td class='num'>{_money(r['per_taxcode'][code]['vat'])}</td></tr>"
        for code in sorted(r["per_taxcode"])
    )
    breakdown = (
        "<h2>SAF-T per-TaxCode breakdown (PurchaseInvoices)</h2>"
        "<table><tr><th>TaxCode</th><th>Base</th><th>VAT</th></tr>"
        f"{code_rows}"
        f"<tr class='total'><td>TOTAL</td><td class='num'>{_money(r['saft_total_base'])}</td>"
        f"<td class='num'>{_money(r['saft_total_vat'])}</td></tr></table>"
    )
    return meta + rec + breakdown
