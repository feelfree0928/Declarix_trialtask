"""Shared web presentation layer: HTML rendering + multipart parsing + request handling.

Both the local stdlib server (`webapp.py`) and the Vercel serverless function
(`api/index.py`) import from here, so the upload UI behaves identically in either host.
Returns plain (status_code, html_bytes) tuples so it is host-agnostic.
"""

from __future__ import annotations

import html
from decimal import Decimal

from .reconcile import ReconResult, reconcile

# Reject oversized uploads before reading/parsing them (defensive when public).
MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB total request body

_PAGE_CSS = """
body{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:2rem auto;max-width:900px;color:#1d2733}
h1{font-size:1.4rem} h2{font-size:1.05rem;margin-top:1.6rem;color:#274b6d}
table{border-collapse:collapse;margin:.4rem 0 1rem;width:100%}
th,td{border:1px solid #ccd4dd;padding:.35rem .6rem;text-align:left;font-variant-numeric:tabular-nums}
th{background:#274b6d;color:#fff} td.num{text-align:right}
tr.total td{font-weight:bold;background:#eef3f8}
.upload{background:#f5f7fa;border:1px solid #ccd4dd;border-radius:8px;padding:1.2rem}
.btn{background:#274b6d;color:#fff;border:0;padding:.5rem 1rem;border-radius:6px;cursor:pointer}
.err{color:#b00020;background:#fde8ea;border:1px solid #f3b4bd;padding:.8rem;border-radius:6px}
.field{margin:.6rem 0} label{display:block;font-size:.85rem;color:#52606d;margin-bottom:.2rem}
.bar{height:18px;background:#e3e9f0;border-radius:9px;overflow:hidden;margin:.3rem 0}
.bar>div{height:100%;width:0;background:#274b6d;transition:width .2s}
.bar.analyze>div{background:#2e8b57}
.bar>div.indet{width:40%;animation:slide 1.1s infinite ease-in-out}
@keyframes slide{0%{margin-left:-40%}100%{margin-left:100%}}
.prog{margin:1rem 0;display:none}.prog .lbl{font-size:.85rem;color:#52606d;margin-bottom:.1rem}
"""

UPLOAD_FORM = """
<form class="upload" id="recform" method="post" enctype="multipart/form-data">
  <div class="field">
    <label>Document 1 (SAF-T XML or D300 PDF)</label>
    <input type="file" name="file1" id="file1" required>
  </div>
  <div class="field">
    <label>Document 2 (the other one)</label>
    <input type="file" name="file2" id="file2" required>
  </div>
  <button class="btn" type="submit" id="go">Reconcile Row 5.1</button>
</form>
<p style="color:#52606d;font-size:.85rem">Order does not matter &mdash; document roles are detected from content.</p>
<p class="err" id="err" style="display:none"></p>
<div class="prog" id="upwrap"><div class="lbl" id="uplbl">Uploading 0%</div>
  <div class="bar"><div id="upbar"></div></div></div>
<div class="prog" id="anwrap"><div class="lbl" id="anlbl">Analyzing&hellip;</div>
  <div class="bar analyze"><div id="anbar"></div></div></div>
<div id="result"></div>
<script>
(function(){
  var $ = function(id){ return document.getElementById(id); };
  function fail(status, text){
    var msg = (text && text.indexOf('<') >= 0) ? text :
      (status === 413
        ? 'File too large for the hosted version (~4.5 MB request limit). Larger files need the worker pipeline.'
        : 'Upload failed' + (status ? ' (status ' + status + ')' : '') + '.');
    $('anwrap').style.display = 'none';
    $('err').innerHTML = msg; $('err').style.display = 'block';
  }
  function reconcile(){
    var f1 = $('file1').files[0], f2 = $('file2').files[0];
    if(!f1 || !f2){ fail(0, 'Please choose two files.'); return; }
    $('go').disabled = true; $('err').style.display = 'none'; $('result').innerHTML = '';
    $('upbar').style.width = '0%'; $('uplbl').textContent = 'Uploading 0%';
    $('upwrap').style.display = 'block'; $('anwrap').style.display = 'none';
    var anbar = $('anbar'); anbar.className = ''; anbar.style.width = '0%';

    var fd = new FormData(); fd.append('file1', f1); fd.append('file2', f2);
    var xhr = new XMLHttpRequest();
    xhr.open('POST', '/?xhr=1');
    xhr.setRequestHeader('X-Requested-With', 'XMLHttpRequest');  // robust XHR detection
    xhr.upload.onprogress = function(e){
      if(e.lengthComputable){
        var p = Math.round(e.loaded * 100 / e.total);
        $('upbar').style.width = p + '%'; $('uplbl').textContent = 'Uploading ' + p + '%';
      }
    };
    xhr.upload.onload = function(){
      $('upbar').style.width = '100%'; $('uplbl').textContent = 'Uploading 100%';
      $('anwrap').style.display = 'block'; anbar.className = 'indet';  // server is now parsing
    };
    xhr.onload = function(){
      $('go').disabled = false; anbar.className = '';
      if(xhr.status === 200){ anbar.style.width = '100%'; $('result').innerHTML = xhr.responseText; }
      else { fail(xhr.status, xhr.responseText); }
    };
    xhr.onerror = function(){ $('go').disabled = false; fail(0, ''); };
    xhr.send(fd);
  }
  // Progressive enhancement: JS handles submit with progress; no-JS falls back to a plain POST.
  var form = $('recform');
  if(form){ form.addEventListener('submit', function(e){ e.preventDefault(); reconcile(); }); }
})();
</script>
"""


def _money(value: Decimal) -> str:
    q = value.quantize(Decimal("0.01"))
    return f"{int(q):,}" if q == q.to_integral_value() else f"{q:,.2f}"


def page(body: str) -> bytes:
    doc = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>D300 Rd 5.1 vs SAF-T</title>"
        f"<style>{_PAGE_CSS}</style></head><body>"
        "<h1>D300 Row 5.1 &harr; SAF-T Reconciliation</h1>"
        f"{body}</body></html>"
    )
    return doc.encode("utf-8")


def render_result_html(result: ReconResult) -> str:
    meta_rows = "".join(
        f"<tr><td>{html.escape(d.meta.document_type)}</td>"
        f"<td>{html.escape(d.meta.period or '-')}</td>"
        f"<td>{html.escape(d.meta.file_type)}</td>"
        f"<td>{html.escape(d.meta.size)}</td>"
        f"<td>{html.escape(d.name)}</td></tr>"
        for d in result.docs
    )
    meta = (
        "<h2>Document metadata</h2><table>"
        "<tr><th>Document type</th><th>Period</th><th>File type</th><th>Size</th><th>Source name</th></tr>"
        f"{meta_rows}</table>"
    )

    rec = (
        "<h2>Reconciliation &mdash; Row 5.1 (Intra-Community acquisitions, reverse charge)</h2>"
        "<table><tr><th>Source</th><th>Base</th><th>VAT</th></tr>"
        f"<tr><td>D300 (extracted)</td><td class='num'>{_money(result.d300_base)}</td>"
        f"<td class='num'>{_money(result.d300_vat)}</td></tr>"
        f"<tr><td>SAF-T (calculated)</td><td class='num'>{_money(result.saft.total_base)}</td>"
        f"<td class='num'>{_money(result.saft.total_vat)}</td></tr>"
        f"<tr class='total'><td>Difference (absolute)</td><td class='num'>{_money(result.base_difference)}</td>"
        f"<td class='num'>{_money(result.vat_difference)}</td></tr></table>"
    )

    code_rows = "".join(
        f"<tr><td>{code}</td>"
        f"<td class='num'>{_money(result.saft.per_taxcode[code]['base'])}</td>"
        f"<td class='num'>{_money(result.saft.per_taxcode[code]['vat'])}</td></tr>"
        for code in sorted(result.saft.per_taxcode)
    )
    breakdown = (
        "<h2>SAF-T per-TaxCode breakdown (PurchaseInvoices)</h2>"
        "<table><tr><th>TaxCode</th><th>Base</th><th>VAT</th></tr>"
        f"{code_rows}"
        f"<tr class='total'><td>TOTAL</td><td class='num'>{_money(result.saft.total_base)}</td>"
        f"<td class='num'>{_money(result.saft.total_vat)}</td></tr></table>"
    )

    return meta + rec + breakdown + "<p><a href='/'>&larr; Reconcile another pair</a></p>"


def parse_multipart(body: bytes, content_type: str) -> list[tuple[str, bytes]]:
    """Parse multipart/form-data into a list of (filename, file_bytes) for file parts."""
    marker = "boundary="
    idx = content_type.find(marker)
    if idx < 0:
        return []
    boundary = content_type[idx + len(marker):].strip().strip('"')
    delimiter = b"--" + boundary.encode("latin-1")

    files: list[tuple[str, bytes]] = []
    for part in body.split(delimiter):
        if not part or part in (b"--\r\n", b"--", b"\r\n"):
            continue
        if b"\r\n\r\n" not in part:
            continue
        raw_headers, _, content = part.partition(b"\r\n\r\n")
        headers = raw_headers.decode("latin-1", "replace")
        if "filename=" not in headers:
            continue
        fn = ""
        for token in headers.split(";"):
            token = token.strip()
            if token.startswith("filename="):
                fn = token[len("filename="):].strip().strip('"')
        content = content.rstrip(b"\r\n")
        if fn:
            files.append((fn, content))
    return files


# --------------------------------------------------------------------------- request entry points
def handle_get(path: str) -> tuple[int, bytes]:
    if path.split("?", 1)[0] not in ("/", "/index.html", "/api/index"):
        return 404, page("<p class='err'>Not found.</p>")
    return 200, page(UPLOAD_FORM)


def handle_post(body: bytes, content_type: str, xhr: bool = False) -> tuple[int, bytes]:
    # For XHR requests the JS injects the returned result fragment into the page (keeping the
    # progress bars visible); for a plain no-JS POST we render a full page as before.
    def respond(status: int, fragment: str) -> tuple[int, bytes]:
        if xhr:
            return status, fragment.encode("utf-8")
        return status, page(fragment + UPLOAD_FORM if status != 200 else fragment)

    if len(body) > MAX_UPLOAD_BYTES:
        msg = f"Upload too large (limit {MAX_UPLOAD_BYTES // (1024 * 1024)} MB)."
        return respond(413, f"<p class='err'>{html.escape(msg)}</p>")

    files = [(n, b) for n, b in parse_multipart(body, content_type) if b]
    if len(files) != 2:
        msg = f"Please upload exactly two files (got {len(files)})."
        return respond(400, f"<p class='err'>{html.escape(msg)}</p>")

    try:
        result = reconcile(files)
    except Exception as exc:  # surface parse/identify errors to the user
        return respond(400, f"<p class='err'>{html.escape(str(exc))}</p>")

    return respond(200, render_result_html(result))
