"""Local labeling page for an eval pool. One paper at a time; labels are saved to pool.csv immediately.

    backend\\.venv\\Scripts\\python eval\\label.py            # worm pool, opens the browser
    backend\\.venv\\Scripts\\python eval\\label.py worm --no-browser
    backend\\.venv\\Scripts\\python eval\\label.py search     # blind search results (search/plan.md)

Keys: 0 / 1 / 2 label and move on, Enter accepts Claude's guess, left/right move, Backspace clears.
Only the `label` column is changed. Stop with Ctrl+C.

--compare [K]  blind mode for judging a ranking change: shows only the unlabeled papers in the top K
               (default 15) of EITHER the stage-1 or the Claude ranking, shuffled, with no guess,
               score or filter decision, so the labels cannot be steered by what is being tested.
"""

import argparse
import hashlib
import json
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import common

PAGE = """<!doctype html>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Label papers</title>
<style>
 :root{color-scheme:light dark}
 body{font:17px/1.6 system-ui,sans-serif;max-width:46rem;margin:0 auto;padding:1.5rem}
 h1{font-size:1.4rem;line-height:1.35}
 button{font:inherit;padding:.5rem 1rem;margin:0 .4rem .5rem 0;border:1px solid gray;border-radius:6px;cursor:pointer}
 button[aria-pressed=true]{background:#1d6f5f;color:#fff}
 .muted{opacity:.7;font-size:.9rem}
 #error{color:#c0392b}
</style>
<p class="muted" id="progress"></p>
<p id="question" style="font-weight:600"></p>
<h1 id="title"></h1>
<p id="abstract"></p>
<p class="muted" id="info"></p>
<div>
 <button data-v="2">2 &middot; Relevant</button>
 <button data-v="1">1 &middot; Related</button>
 <button data-v="0">0 &middot; Not relevant</button>
</div>
<div><button id="prev">&larr; Back</button><button id="next">Next &rarr;</button></div>
<p id="error" role="alert"></p>
<p class="muted" id="rubric"><b>2</b>: C. elegans odor, volatile, olfactory or chemosensory behavior or neurons, odorant chemistry with worms,
chemotaxis assay methods. <b>1</b>: C. elegans sensory behavior or memory where odor is probably not the focus, pheromone
biochemistry, VOC exposure effects. <b>0</b>: everything else.<br>Keys: 0 1 2, Enter = accept Claude's guess, arrows = move, Backspace = clear.</p>
<script>
let rows = [], i = 0, busy = false
const $ = id => document.getElementById(id)
function show() {
  const r = rows[i]
  const done = rows.filter(x => x.label !== '').length
  $('progress').textContent = `Paper ${i + 1} of ${rows.length} · ${done} labeled` + (done === rows.length ? ' · all done' : '')
  $('title').textContent = r.title
  if (r.question) {
    $('question').textContent = 'Question: ' + r.question
    $('rubric').innerHTML = '<b>2</b>: answers or is directly about the question. <b>1</b>: related. <b>0</b>: not relevant. Judge only from this title and abstract.<br>Keys: 0 1 2, arrows = move, Backspace = clear.'
  }
  $('abstract').textContent = r.abstract || '(no abstract)'
  $('info').textContent = r.question ? '' : r.blind ? r.id
    : `Claude's guess: ${r.claude_guess || 'none'} · filter: ${r.filter_decision} · ${r.id}` + (r.notes ? ` · ${r.notes}` : '')
  document.querySelectorAll('[data-v]').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === r.label))
  scrollTo(0, 0)
}
function move(d) { i = Math.min(rows.length - 1, Math.max(0, i + d)); show() }
async function save(label, advance) {
  if (busy) return
  busy = true
  try {
    const res = await fetch('/label', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                       body: JSON.stringify({id: rows[i].id, label})})
    if (!res.ok) throw new Error(await res.text())
    rows[i].label = label
    $('error').textContent = ''
    advance ? move(1) : show()
  } catch (e) { $('error').textContent = 'NOT SAVED: ' + e.message }
  busy = false
}
document.querySelectorAll('[data-v]').forEach(b => b.onclick = () => { b.blur(); save(b.dataset.v, true) })
$('prev').onclick = () => move(-1)
$('next').onclick = () => move(1)
addEventListener('keydown', e => {
  if (e.ctrlKey || e.metaKey || e.altKey || e.repeat) return
  if (['0', '1', '2'].includes(e.key)) save(e.key, true)
  else if (e.key === 'Enter' && e.target.tagName !== 'BUTTON' && rows[i].claude_guess !== '') save(rows[i].claude_guess, true)
  else if (e.key === 'ArrowLeft') move(-1)
  else if (e.key === 'ArrowRight') move(1)
  else if (e.key === 'Backspace') save('', false)
})
fetch('/rows').then(r => r.json()).then(data => {
  rows = data
  i = Math.max(0, rows.findIndex(r => r.label === ''))
  show()
})
</script>
"""


def compare_ids(lens: str, k: int) -> list[str]:
    """Unlabeled pool papers in the top k of either ranking, in an order unrelated to rank."""
    rows = common.read_pool(lens)
    ids: set[str] = set()
    for use_llm in (False, True):
        scored = [(common.rank_score(lens, r["id"], use_llm=use_llm), r["id"]) for r in rows]
        ids.update(i for _, i in sorted((x for x in scored if x[0] is not None), key=lambda x: -x[0])[:k])
    labeled = {r["id"] for r in rows if r["label"].strip()}
    return sorted(ids - labeled, key=lambda i: hashlib.sha256(i.encode()).hexdigest())


def make_handler(lens: str, only: list[str] | None = None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status: int, body: str, kind: str = "text/plain"):
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/":
                self.send(200, PAGE, "text/html")
            elif self.path == "/rows":
                # "Claude unsure" rows first; the sort is stable, so the rest keep pool order.
                rows = sorted(common.read_pool(lens), key=lambda r: "unsure" not in (r.get("notes") or ""))
                if lens == "search":  # blind, grouped by question; the question is stored in `notes`
                    rows = [{**{f: r[f] for f in ("id", "title", "abstract", "label")}, "question": r["notes"],
                             "claude_guess": "", "blind": True} for r in common.read_pool(lens)]
                elif only is not None:  # blind: send nothing that hints at either ranking
                    by_id = {r["id"]: r for r in rows}
                    rows = [{**{f: by_id[i][f] for f in ("id", "title", "abstract", "label")},
                             "claude_guess": "", "blind": True} for i in only]
                self.send(200, json.dumps(rows), "application/json")
            else:
                self.send(404, "not found")

        def do_POST(self):
            # Requiring JSON stops other websites from posting here (it forces a CORS preflight).
            if self.path != "/label" or self.headers.get("Content-Type") != "application/json":
                return self.send(404, "not found")
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if body.get("label") not in ("", "0", "1", "2"):
                return self.send(400, "label must be 0, 1, 2 or empty")
            rows = common.read_pool(lens)  # re-read so outside edits are not overwritten
            row = next((r for r in rows if r["id"] == body.get("id")), None)
            if row is None:
                return self.send(404, "paper is not in the pool")
            row["label"] = body["label"]
            try:
                common.write_pool(lens, rows)
            except PermissionError:
                return self.send(500, "pool.csv is locked. Close it in Excel and try again.")
            self.send(200, "ok")

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lens", nargs="?", default="worm")
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--compare", type=int, nargs="?", const=15, metavar="K")
    args = ap.parse_args()
    if not common.read_pool(args.lens):
        raise SystemExit(f"no pool at {common.lens_pool_path(args.lens)}")
    only = None
    if args.compare:
        only = compare_ids(args.lens, args.compare)
        if not only:
            raise SystemExit("every paper in either top list is already labeled")
        print(f"blind compare: {len(only)} papers to label")
    server = HTTPServer(("127.0.0.1", args.port), make_handler(args.lens, only))
    url = f"http://127.0.0.1:{args.port}"
    print(f"Labeling {args.lens}: {url}   (Ctrl+C to stop)")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopped")


if __name__ == "__main__":
    main()
