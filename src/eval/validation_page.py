"""Gera uma página HTML local para validar à mão o gabarito dos conjuntos reais.

Uso: python -m src.eval.validation_page
Saída: data/validacao/validar_gabarito.html (abre no navegador; nada é enviado para fora).
A página guarda o progresso no próprio navegador e exporta as correções em JSON, que
`python -m src.eval.validation_page --aplicar correcoes.json` aplica nos gold.json.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

SETS = [
    ("real", "Nubank — desenvolvimento (40)"),
    ("real2", "Nubank — teste cego (40)"),
    ("real4", "Itaú Pix (40)"),
    ("real5", "Itaú Pix — teste cego da combinação (40)"),
    ("real_bb", "Banco do Brasil (1)"),
]
FIELDS = [
    ("valor", "Valor (reais, ponto decimal)"),
    ("data_hora", "Data e hora (AAAA-MM-DDTHH:MM[:SS])"),
    ("e2e_id", "ID da transação"),
    ("pagador_nome", "Pagador — nome"),
    ("pagador_doc", "Pagador — documento"),
    ("pagador_instituicao", "Pagador — instituição"),
    ("recebedor_nome", "Recebedor — nome"),
    ("recebedor_doc", "Recebedor — documento"),
    ("recebedor_instituicao", "Recebedor — instituição"),
    ("chave_pix", "Chave Pix"),
]
OUT = Path("data/validacao/validar_gabarito.html")


def build():
    items = []
    for name, label in SETS:
        gold_p = Path("data") / name / "gold.json"
        man_p = Path("data") / name / "manifest.jsonl"
        if not gold_p.exists():
            continue
        gold = json.loads(gold_p.read_text(encoding="utf-8"))
        man = {json.loads(l)["id"]: json.loads(l) for l in man_p.read_text(encoding="utf-8").splitlines() if l.strip()}
        for sid, g in gold.items():
            items.append({"set": name, "setLabel": label, "id": sid, "page": man[sid].get("page"),
                          "img": f"../{name}/{man[sid]['image']}", "fields": g["fields"]})
    html = TEMPLATE.replace("/*DATA*/", json.dumps({"items": items, "fields": FIELDS}, ensure_ascii=False))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"{len(items)} comprovantes -> {OUT.resolve()}")


def aplicar(path):
    corr = json.loads(Path(path).read_text(encoding="utf-8"))
    n = 0
    for name, ids in corr.items():
        gp = Path("data") / name / "gold.json"
        gold = json.loads(gp.read_text(encoding="utf-8"))
        for sid, c in ids.items():
            for f, v in (c.get("fields") or {}).items():
                gold[sid]["fields"][f] = v if v not in ("", None) else None
                n += 1
        gp.write_text(json.dumps(gold, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{n} campos corrigidos")


TEMPLATE = r"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Validação do gabarito</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--ink:#1d2129;--muted:#5d6470;--line:#dde1e6;--ok:#1f8a4c;--okbg:#e7f5ec;--fix:#b4590d;--fixbg:#fdf0e3;--acc:#2f6fd6;--field:#fff}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#15171b;--card:#1d2026;--ink:#e8eaed;--muted:#a3a9b3;--line:#323741;--ok:#4cc27e;--okbg:#17301f;--fix:#f0a35b;--fixbg:#352514;--acc:#7aa7ff;--field:#15171b}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif}
header{position:sticky;top:0;z-index:5;background:var(--card);border-bottom:1px solid var(--line);padding:10px 16px;display:flex;flex-wrap:wrap;gap:10px;align-items:center}
h1{font-size:16px;margin:0 12px 0 0}.bar{flex:1;min-width:160px;height:8px;background:var(--line);border-radius:4px;overflow:hidden}.bar i{display:block;height:100%;background:var(--ok)}
select,button,input,textarea{font:inherit;color:var(--ink)}select,input,textarea{background:var(--field);border:1px solid var(--line);border-radius:6px;padding:5px 8px}
button{border:1px solid var(--line);background:var(--card);border-radius:6px;padding:6px 12px;cursor:pointer}button.pri{background:var(--acc);border-color:var(--acc);color:#fff}
main{max-width:1280px;margin:0 auto;padding:16px}.help{color:var(--muted);margin:0 0 14px}
.card{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px}
@media (max-width:820px){.card{grid-template-columns:1fr}}
.imgbox{max-height:78vh;overflow:auto;border:1px solid var(--line);border-radius:8px;background:#fff;cursor:zoom-in}.imgbox img{width:100%;display:block}.imgbox.zoom{cursor:zoom-out}.imgbox.zoom img{width:auto;max-width:none}
.meta{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px}.pill{font-size:12px;padding:2px 8px;border-radius:10px;border:1px solid var(--line);color:var(--muted)}
.pill.ok{background:var(--okbg);color:var(--ok);border-color:transparent}.pill.fix{background:var(--fixbg);color:var(--fix);border-color:transparent}
label{display:block;font-size:12px;color:var(--muted);margin-top:8px}.f input{width:100%;font-family:ui-monospace,Consolas,monospace;font-size:13px}.f input.changed{border-color:var(--fix);background:var(--fixbg)}
.orig{font-size:11px;color:var(--fix)}textarea{width:100%;min-height:48px;margin-top:4px}
.actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}.nav{display:flex;gap:8px;align-items:center;justify-content:space-between;margin:12px 0}
.kbd{font-size:12px;color:var(--muted)}
</style></head><body>
<header><h1>Validação do gabarito</h1>
<select id="setSel"></select><select id="stSel"><option value="all">Todos</option><option value="pend">Pendentes</option><option value="ok">Confere</option><option value="fix">Corrigidos</option></select>
<div class="bar"><i id="barI"></i></div><span id="prog"></span>
<button id="exp" class="pri">Exportar correções</button></header>
<main><p class="help">Compare a imagem com os campos. Se estiver tudo certo, clique em <b>Confere</b>. Se algo estiver errado, edite o campo (vazio = o comprovante não tem esse campo) e clique em <b>Salvar correção</b>. O progresso fica salvo neste navegador. No fim, use <b>Exportar correções</b> e me mande o arquivo. Clique na imagem para ampliar.</p>
<div class="nav"><button id="prev">← Anterior</button><span id="pos"></span><button id="next">Próximo →</button></div>
<div id="card"></div>
<p class="kbd">Atalhos: ← e → navegam; Ctrl+Enter marca "Confere".</p></main>
<script>
const D=/*DATA*/;const KEY='validacao-gabarito-v1';let st={};try{st=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){}
const save=()=>{try{localStorage.setItem(KEY,JSON.stringify(st))}catch(e){}};
const k=it=>it.set+'/'+it.id;const sets=[...new Map(D.items.map(i=>[i.set,i.setLabel])).entries()];
const setSel=document.getElementById('setSel');setSel.innerHTML='<option value="all">Todos os lotes</option>'+sets.map(([s,l])=>`<option value="${s}">${l}</option>`).join('');
let idx=0;const list=()=>D.items.filter(i=>(setSel.value==='all'||i.set===setSel.value)&&(stSel.value==='all'||(stSel.value==='pend'?!st[k(i)]:st[k(i)]&&st[k(i)].status===stSel.value)));
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function render(){const L=list();idx=Math.max(0,Math.min(idx,L.length-1));const done=D.items.filter(i=>st[k(i)]).length;
document.getElementById('prog').textContent=`${done} de ${D.items.length} validados`;document.getElementById('barI').style.width=(100*done/D.items.length)+'%';
document.getElementById('pos').textContent=L.length?`${idx+1} de ${L.length}`:'nenhum';const c=document.getElementById('card');if(!L.length){c.innerHTML='';return}
const it=L[idx],s=st[k(it)]||{},cur=Object.assign({},it.fields,s.fields||{});
const pill=s.status==='ok'?'<span class="pill ok">Confere</span>':s.status==='fix'?'<span class="pill fix">Corrigido</span>':'<span class="pill">Pendente</span>';
c.innerHTML=`<div class="card"><div><div class="meta"><b>${esc(it.setLabel)} · ${esc(it.id)}${it.page!=null?' · página '+it.page:''}</b>${pill}</div>
<div class="imgbox" id="ib"><img src="${esc(it.img)}" alt="comprovante ${esc(it.id)}"></div></div>
<div><div class="f">${D.fields.map(([f,l])=>{const o=it.fields[f],v=cur[f],ch=(v??'')!==(o??'');return `<label>${esc(l)}</label><input data-f="${f}" value="${esc(v??'')}" class="${ch?'changed':''}">${ch?`<div class="orig">original: ${esc(o??'(vazio)')}</div>`:''}`}).join('')}</div>
<label>Observação</label><textarea id="nota">${esc(s.nota||'')}</textarea>
<div class="actions"><button class="pri" id="ok">Confere</button><button id="fix">Salvar correção</button><button id="undo">Desfazer</button></div></div></div>`;
document.getElementById('ib').onclick=e=>e.currentTarget.classList.toggle('zoom');
document.getElementById('ok').onclick=()=>mark('ok');document.getElementById('fix').onclick=()=>mark('fix');
document.getElementById('undo').onclick=()=>{delete st[k(it)];save();render()};
c.querySelectorAll('input[data-f]').forEach(inp=>inp.oninput=()=>inp.classList.toggle('changed',inp.value!==(it.fields[inp.dataset.f]??'')));}
function mark(status){const L=list(),it=L[idx];const fields={};document.querySelectorAll('input[data-f]').forEach(inp=>{const f=inp.dataset.f,o=it.fields[f]??'';if(inp.value!==o)fields[f]=inp.value===''?null:inp.value});
if(status==='ok'&&Object.keys(fields).length)status='fix';st[k(it)]={status,fields,nota:document.getElementById('nota').value};save();
if(stSel.value==='pend')render();else{idx++;render()}}
document.getElementById('prev').onclick=()=>{idx--;render()};document.getElementById('next').onclick=()=>{idx++;render()};
setSel.onchange=stSel.onchange=()=>{idx=0;render()};
document.addEventListener('keydown',e=>{if(e.target.tagName==='INPUT'||e.target.tagName==='TEXTAREA'){if(e.ctrlKey&&e.key==='Enter')mark('ok');return}if(e.key==='ArrowRight'){idx++;render()}if(e.key==='ArrowLeft'){idx--;render()}});
document.getElementById('exp').onclick=()=>{const out={};D.items.forEach(i=>{const s=st[k(i)];if(!s)return;(out[i.set]=out[i.set]||{})[i.id]=s});
const b=new Blob([JSON.stringify(out,null,1)],{type:'application/json'});const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='correcoes_gabarito.json';a.click()};
render();
</script></body></html>"""


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--aplicar", help="arquivo JSON exportado pela página")
    a = ap.parse_args()
    aplicar(a.aplicar) if a.aplicar else build()
