"""Build deterministic map.json and a local, dependency-free catalogue viewer."""
from __future__ import annotations

import html, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs"
STAGES = ["plan", "design", "build", "test", "deploy", "maintain", "anytime"]

def main():
    nodes = []
    for p in sorted((ROOT / "catalog").glob("**/metadata.json")):
        d = json.loads(p.read_text(encoding="utf-8")); d["path"] = p.parent.relative_to(ROOT).as_posix(); nodes.append(d)
    model = {"version": (ROOT / "VERSION").read_text().strip(), "stages": STAGES, "nodes": nodes}
    serialized = json.dumps(model, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    (OUT / "map.json").write_text(json.dumps(model, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    safe = serialized.replace("</", "<\\/")
    page = f'''<!doctype html><meta charset="utf-8"><title>DEStack map</title>
<style>body{{font:16px system-ui;margin:2rem;background:#101726;color:#edf2ff}} input{{width:100%;padding:.7rem}} section{{margin:1rem 0;padding:1rem;background:#18233a;border-radius:.5rem}} button{{margin:.25rem;padding:.4rem;background:#324b76;color:white;border:0;border-radius:.3rem}} .draft{{opacity:.7}} dialog{{max-width:44rem}} code{{font-size:.85em}}</style>
<h1>DEStack <small>v{html.escape(model['version'])}</small></h1><p>Generated catalogue map. Stages orient work; they do not impose a linear lifecycle.</p><input id=q placeholder="Search node, type, stage or category"><main id=map></main><dialog id=d><article id=detail></article><button onclick="d.close()">Close</button></dialog>
<script>const MAP={safe}, q=document.querySelector('#q'), main=document.querySelector('#map'), d=document.querySelector('#d'), detail=document.querySelector('#detail');
function esc(x){{return String(x).replace(/[&<>]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;'}}[c]))}}
function show(n){{
  const relations=['depends_on','related','principles','implements'].flatMap(kind=>
    (n[kind]||[]).map(id=>'<li>'+esc(kind)+': <code>'+esc(id)+'</code></li>')).join('');
  detail.innerHTML='<h2>'+esc(n.title||n.id)+'</h2><p><code>'+esc(n.id)+' · '+esc(n.version)+' · '+esc(n.status)+'</code></p><p>Scope: '+esc(n.scope)+' · Category: '+esc(n.category)+'</p><p>Path: <code>'+esc(n.path)+'</code></p>'+
    (relations?'<h3>Relationships</h3><ul>'+relations+'</ul>':'')+'<h3>Sources</h3><pre>'+esc(JSON.stringify(n.sources,null,2))+'</pre>';
  d.showModal();
}}
function draw(){{let term=q.value.toLowerCase();main.innerHTML='';MAP.stages.forEach(stage=>{{let ns=MAP.nodes.filter(n=>n.stage===stage&&JSON.stringify(n).toLowerCase().includes(term));let s=document.createElement('section');s.innerHTML='<h2>'+esc(stage)+' <small>('+ns.length+')</small></h2>';ns.forEach(n=>{{let b=document.createElement('button');b.className=n.status;b.textContent=n.type+' · '+(n.title||n.id);b.onclick=()=>show(n);s.append(b)}});main.append(s)}})}}q.oninput=draw;draw();</script>'''
    (OUT / "index.html").write_text(page + "\n", encoding="utf-8", newline="\n")
    print(f"BUILT docs/map.json and docs/index.html from {len(nodes)} nodes")
if __name__ == "__main__": main()
