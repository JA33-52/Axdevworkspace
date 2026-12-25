#!/usr/bin/env python3
"""Agenda + Tâches façon Google Calendar / Google Tasks. Aucune dépendance (Python 3)."""
import base64, html, json, mimetypes, os, re, shutil, sqlite3, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", 8080))
DB = os.environ.get("DB_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.db"))
PASSWORD = os.environ.get("AGENDA_PASSWORD", "")  # vide = pas de mot de passe
FILES = os.environ.get("FILES_DIR", os.path.join(os.path.dirname(os.path.abspath(DB)), "files"))
lock = threading.Lock()
EV = ["title", "date", "time", "end", "allday", "color", "note", "place", "remind"]
TD = ["title", "due", "done", "list", "note", "starred", "status", "prio", "remind"]
COLS = {"answers": ["form", "data", "date"], "events": EV, "todos": TD, "docs": ["title", "kind", "body", "updated"], "contacts": ["name", "email", "phone", "org", "note"]}
INTS = {"allday", "done", "starred", "prio"}

def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

with db() as c:  # création + migration automatique de l'ancienne version
    c.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, title TEXT, date TEXT, time TEXT, note TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS todos(id INTEGER PRIMARY KEY, title TEXT, due TEXT, done INTEGER DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY)")
    c.execute("CREATE TABLE IF NOT EXISTS contacts(id INTEGER PRIMARY KEY)")
    c.execute("CREATE TABLE IF NOT EXISTS answers(id INTEGER PRIMARY KEY)")
    for t, cols in COLS.items():
        have = {r[1] for r in c.execute(f"PRAGMA table_info({t})")}
        for k in cols:
            if k not in have:
                c.execute(f"ALTER TABLE {t} ADD COLUMN {k} " + ("INTEGER DEFAULT 0" if k in INTS else "TEXT DEFAULT ''"))

PAGE = r"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Mon espace</title>
<style>
:root{--bg:#fff;--bg2:#f6f8fc;--txt:#1f1f1f;--mut:#70757a;--line:#dadce0;--acc:#1a73e8}
@media(prefers-color-scheme:dark){:root{--bg:#1b1c1f;--bg2:#131416;--txt:#e8eaed;--mut:#9aa0a6;--line:#3c4043;--acc:#4d8fe8}}
*{box-sizing:border-box}body{margin:0;font:14px system-ui,sans-serif;background:var(--bg2);color:var(--txt);height:100vh;display:flex}
button{font:inherit;cursor:pointer;color:var(--txt);background:none;border:1px solid var(--line);border-radius:18px;padding:6px 14px}
button:hover{background:var(--line)}button.pri{background:var(--acc);border-color:var(--acc);color:#fff}
header{display:flex;align-items:center;gap:8px;padding:8px 16px;flex-wrap:wrap}
header h1{font-size:20px;font-weight:400;margin:0 8px;text-transform:capitalize}.logo{font-size:18px;margin-right:12px}.sp{flex:1}.ic{padding:6px 10px;border:0}
.seg{display:flex}.seg button{border-radius:0}.seg button:first-child{border-radius:18px 0 0 18px}.seg button:last-child{border-radius:0 18px 18px 0}.seg .on{background:var(--acc);color:#fff;border-color:var(--acc)}
#app{flex:1;display:flex;min-height:0;gap:8px;padding:0 8px 8px}
aside{width:240px;flex-shrink:0;padding:8px}
#tasks{width:310px;background:var(--bg);border-radius:12px;overflow-y:auto;padding:12px}
#main{flex:1;background:var(--bg);border-radius:12px;display:flex;flex-direction:column;min-width:0;overflow:hidden}
#app.nt #tasks{display:none}
.big{padding:12px 22px;font-size:15px;border-radius:24px;box-shadow:0 1px 4px #0004;margin-bottom:16px}
.mini{display:grid;grid-template-columns:repeat(7,1fr);text-align:center;font-size:12px;gap:2px}.mini i{font-style:normal;color:var(--mut)}
.mini span{padding:6px 0;border-radius:50%;cursor:pointer}.mini span:hover{background:var(--line)}.mini .o{color:var(--mut)}.mini .td{background:var(--acc);color:#fff}.mini .sl:not(.td){outline:1px solid var(--acc)}
.mt{margin-bottom:6px;text-transform:capitalize}
.gh{display:grid;grid-template-columns:56px repeat(var(--n),1fr);text-align:center;border-bottom:1px solid var(--line);padding-right:8px}
.gh>div{padding:6px 2px}.gh b{display:inline-block;width:36px;height:36px;line-height:36px;border-radius:50%;font-size:20px;font-weight:400;cursor:pointer}
.gh small{display:block;color:var(--mut);text-transform:uppercase;font-size:11px}.gh .td b{background:var(--acc);color:#fff}.gh .td small{color:var(--acc)}
.ad{text-align:left}.adc{border-left:1px solid var(--line);min-height:26px;cursor:pointer}.ad small{font-size:10px;text-transform:none}
.gs{flex:1;overflow-y:auto}.gb{display:grid;grid-template-columns:56px repeat(var(--n),1fr)}
.hrs div{height:48px;font-size:10px;color:var(--mut);text-align:right;padding-right:6px}.hrs span{position:relative;top:-6px}
.c{position:relative;height:1152px;border-left:1px solid var(--line);background:linear-gradient(var(--line) 1px,transparent 1px) 0 0/100% 48px}
.ev{position:absolute;left:2px;right:6px;background:var(--c);color:#fff;border-radius:6px;padding:2px 6px;font-size:12px;overflow:hidden;cursor:pointer;border:1px solid var(--bg)}.ev small{opacity:.9}
.now{position:absolute;left:0;right:0;height:2px;background:#ea4335}
.chip{background:var(--c);color:#fff;border-radius:4px;padding:1px 6px;margin:1px 2px;font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;cursor:pointer}
.chip.t{background:none;color:var(--txt);border:1px solid var(--line)}
.mh{display:grid;grid-template-columns:repeat(7,1fr);text-align:center;color:var(--mut);font-size:12px;padding:6px 0;border-bottom:1px solid var(--line)}
.mg{flex:1;display:grid;grid-template-columns:repeat(7,1fr);grid-auto-rows:1fr;min-height:0}
.mc{border-right:1px solid var(--line);border-bottom:1px solid var(--line);overflow:hidden;padding:2px;cursor:pointer;min-width:0}.mc.o{background:var(--bg2)}
.mc>b{display:inline-block;min-width:24px;height:24px;line-height:24px;text-align:center;border-radius:12px;font-weight:400}.mc>b.td{background:var(--acc);color:#fff}.mc small{color:var(--mut);padding-left:4px}
.tabs{display:flex;flex-wrap:wrap;gap:4px;margin-bottom:10px}.tabs button{padding:3px 10px;font-size:12px}.tabs .on{background:var(--acc);color:#fff;border-color:var(--acc)}
.addt{display:flex;gap:4px;margin-bottom:8px}.addt input:first-child{flex:1;min-width:0}.addt input[type=date]{width:125px}
input,textarea{background:var(--bg);color:var(--txt);border:1px solid var(--line);border-radius:8px;padding:7px 9px;font:inherit}
.tk{display:flex;align-items:flex-start;gap:8px;padding:8px 0;border-bottom:1px solid var(--line)}.tt{flex:1;cursor:text}
.tt em{display:block;font-style:normal;font-size:12px;color:var(--acc)}.tt em.late{color:#d93025}.dn .tt span{text-decoration:line-through;color:var(--mut)}
.x{border:0;padding:0 4px;color:var(--mut)}.x.st{color:#f6bf26}.mut{color:var(--mut)}details{margin-top:10px}
.md{position:fixed;inset:0;background:#0006;display:flex;align-items:center;justify-content:center;z-index:9}.hide{display:none!important}
.box{background:var(--bg);border-radius:12px;padding:18px;width:min(440px,94vw);display:flex;flex-direction:column;gap:10px}
#f_t{font-size:18px}.r{display:flex;gap:8px;align-items:center}.r input[type=date]{flex:1}
.cols{display:flex;gap:8px}.cols i{width:22px;height:22px;border-radius:50%;cursor:pointer}.cols i.on{outline:2px solid var(--txt);outline-offset:2px}.del{color:#d93025}
@media(max-width:900px){aside:first-of-type{display:none}#tasks{position:fixed;right:8px;top:56px;bottom:8px;z-index:5;box-shadow:0 2px 12px #0006}}
.sr{position:relative}.sr input{width:220px;border-radius:18px}
#res{position:absolute;right:0;top:38px;width:300px;max-height:320px;overflow:auto;background:var(--bg);border:1px solid var(--line);border-radius:10px;box-shadow:0 4px 16px #0004;z-index:8}
#res div{padding:8px 12px;cursor:pointer}#res div:hover{background:var(--bg2)}#res small{display:block;color:var(--mut)}
#toasts{position:fixed;top:12px;right:12px;z-index:20;display:flex;flex-direction:column;gap:8px}
.toast{background:var(--bg);border:1px solid var(--line);border-left:5px solid var(--acc);border-radius:10px;padding:10px 12px;box-shadow:0 4px 16px #0005;display:flex;flex-direction:column;gap:4px;max-width:300px}.toast button{align-self:flex-end;padding:2px 12px}
.sb{width:26px;height:26px;border-radius:50%;padding:0;flex-shrink:0}.s_doing{color:var(--acc);border-color:var(--acc)}.s_done{background:var(--acc);color:#fff;border-color:var(--acc)}
.pd{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px}
select{background:var(--bg);color:var(--txt);border:1px solid var(--line);border-radius:8px;padding:7px 9px;font:inherit}.r select{flex:1}
@media(max-width:900px){.sr input{width:120px}}
#rail{width:64px;background:var(--bg2);display:flex;flex-direction:column;gap:4px;padding:8px 4px;border-right:1px solid var(--line);flex-shrink:0}
#rail button{border:0;border-radius:12px;padding:8px 0;font-size:20px;display:flex;flex-direction:column;align-items:center}#rail small{font-size:10px;color:var(--mut)}#rail .on{background:var(--line)}
.mod{flex:1;display:flex;flex-direction:column;min-width:0}
.two{flex:1;display:flex;gap:8px;padding:8px;min-height:0}
.lst{width:260px;flex-shrink:0;background:var(--bg);border-radius:12px;padding:10px;overflow:auto}
.pane{flex:1;background:var(--bg);border-radius:12px;display:flex;flex-direction:column;min-width:0;overflow:hidden}
.li{padding:8px 10px;border-radius:8px;cursor:pointer}.li:hover{background:var(--bg2)}.li.on{background:var(--line)}.li small{display:block;color:var(--mut)}
.tb{padding:8px;border-bottom:1px solid var(--line);flex-wrap:wrap}.tb button{padding:4px 10px}
.ed{flex:1;overflow:auto;padding:24px 32px;outline:none;line-height:1.6}.ed h1{font-size:26px}.ed h2{font-size:20px}
.gw{flex:1;overflow:auto}.gw table{border-collapse:collapse}.gw th{background:var(--bg2);font-weight:400;color:var(--mut);position:sticky;top:0;min-width:30px;font-size:12px}
.gw td,.gw th{border:1px solid var(--line);padding:0}.gw td input{border:0;border-radius:0;width:90px;padding:4px 6px;background:transparent}.gw td input:focus{outline:2px solid var(--acc)}.gw th:first-child{left:0;z-index:1}
.ft{width:100%;border-collapse:collapse}.ft th,.ft td{text-align:left;padding:8px;border-bottom:1px solid var(--line)}.ft a{color:var(--acc)}
.btn,.lk{border:1px solid var(--line);border-radius:18px;padding:6px 14px;cursor:pointer;text-decoration:none;color:var(--txt)}.btn.pri{background:var(--acc);border-color:var(--acc);color:#fff}
@media(max-width:900px){body{flex-direction:column-reverse}#rail{width:auto;flex-direction:row;justify-content:space-around;border-right:0;border-top:1px solid var(--line)}.two{flex-direction:column}.lst{width:auto;max-height:28vh}.ed{padding:14px}}
@media print{#rail,.lst,.tb{display:none!important}body{background:#fff;height:auto;display:block}.ed{color:#000;overflow:visible}.pane{overflow:visible}}
#rail{overflow:auto}#rail button{flex-shrink:0;min-width:56px}
.grid2{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px;align-content:start}
.note{border:1px solid var(--line);border-top:5px solid;border-radius:10px;padding:8px;display:flex;flex-direction:column;gap:4px}.note input,.note textarea{border:0}.note textarea{min-height:110px;resize:vertical}
.slide{aspect-ratio:16/9;width:min(100%,640px);margin:0 auto;border:1px solid var(--line);border-radius:8px;padding:4%;overflow:hidden;white-space:pre-wrap;text-align:center;display:flex;flex-direction:column;justify-content:center;flex-shrink:0}
#show{position:fixed;inset:0;z-index:30;background:#111;color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;white-space:pre-wrap;text-align:center;padding:6vw;font-size:3vw;cursor:pointer}#show h2{font-size:6vw;margin:0}
/* ===== thème Liquid Glass ===== */
:root{--bg:rgba(255,255,255,.45);--bg2:rgba(255,255,255,.18);--solid:rgba(250,251,255,.86);--base:#dfe7ff;--txt:#111428;--mut:#535a75;--line:rgba(60,70,120,.14);--acc:#3b6cff;--edge:rgba(255,255,255,.75);--glow:0 10px 40px rgba(40,50,110,.18)}
@media(prefers-color-scheme:dark){:root{--bg:rgba(30,34,58,.45);--bg2:rgba(255,255,255,.05);--solid:rgba(28,31,52,.88);--base:#0a0b18;--txt:#f1f3ff;--mut:#a9aecb;--line:rgba(255,255,255,.11);--acc:#6d8dff;--edge:rgba(255,255,255,.16);--glow:0 14px 50px rgba(0,0,0,.45)}}
body{background:var(--base);font-family:-apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",system-ui,sans-serif}
body::before{content:"";position:fixed;inset:-25%;z-index:-1;background:radial-gradient(circle at 25% 30%,#5b8cff99,transparent 32%),radial-gradient(circle at 75% 25%,#c86bff88,transparent 30%),radial-gradient(circle at 65% 75%,#ff7ab877,transparent 32%),radial-gradient(circle at 25% 75%,#2ee6c977,transparent 30%);animation:drift 24s ease-in-out infinite alternate}
@keyframes drift{to{transform:translate(6%,-4%) rotate(12deg)}}
@media(prefers-reduced-motion:reduce){body::before{animation:none}}
#rail,#main,#tasks,.lst,.pane{background:var(--bg);backdrop-filter:blur(26px) saturate(180%);-webkit-backdrop-filter:blur(26px) saturate(180%);border:1px solid var(--edge);border-radius:24px;box-shadow:inset 0 1px 0 var(--edge),var(--glow)}
#rail{margin:8px 0 8px 8px;width:72px}
#rail button{border-radius:18px;transition:transform .2s,background .2s}#rail button:hover{transform:scale(1.08)}
#rail .on{background:linear-gradient(145deg,var(--edge),transparent);box-shadow:inset 0 1px 0 var(--edge),0 4px 14px #0002}
button,.btn,.lk{background:linear-gradient(180deg,var(--edge),rgba(255,255,255,.04));border-color:var(--edge);box-shadow:0 2px 8px #0000001a;transition:transform .15s,filter .15s}
button:hover,.btn:hover,.lk:hover{background:linear-gradient(180deg,var(--edge),var(--line));filter:brightness(1.06)}button:active{transform:scale(.95)}
button.pri,.btn.pri,.seg .on,.tabs .on{background:linear-gradient(135deg,var(--acc),#a259ff);color:#fff;border-color:#ffffff55;box-shadow:inset 0 1px 0 #fff6,0 6px 18px #6a5cff55}
.x,.ic,#rail button{box-shadow:none;background:none}.x:hover{background:var(--line)}
input,textarea,select{background:var(--bg2);border-color:var(--edge);border-radius:14px}input:focus,textarea:focus,select:focus{outline:2px solid var(--acc)}
option{background:var(--solid);color:var(--txt)}
.md{background:#0a0c2055;backdrop-filter:blur(8px)}
.box,#res,.toast{background:var(--solid);backdrop-filter:blur(30px) saturate(180%);border:1px solid var(--edge);border-radius:26px;box-shadow:inset 0 1px 0 var(--edge),0 24px 70px #0005}
.li,.tk,.note{border-radius:16px}.note,.slide{background:var(--bg2);box-shadow:inset 0 1px 0 var(--edge),0 6px 18px #0000001f}
.ev,.chip{border-radius:10px;box-shadow:inset 0 1px 0 #ffffff66,0 3px 10px #0002}.chip.t{box-shadow:none}
.gw th{background:var(--solid)}
header h1{font-weight:600;letter-spacing:-.02em}
@media(max-width:900px){#rail{margin:0 8px 8px;width:auto}#tasks{background:var(--solid);top:110px;bottom:84px}}
@media print{body::before{display:none}.pane{backdrop-filter:none;border:0;box-shadow:none}}
</style></head><body>
<nav id="rail"><button id="r_cal" onclick="mod('cal')">📅<small>Agenda</small></button><button id="r_docs" onclick="mod('docs')">📝<small>Docs</small></button><button id="r_sheet" onclick="mod('sheet')">📊<small>Tableur</small></button><button id="r_ct" onclick="mod('ct')">👤<small>Contacts</small></button><button id="r_fl" onclick="mod('fl')">📁<small>Fichiers</small></button><button id="r_notes" onclick="mod('notes')">🗒️<small>Notes</small></button><button id="r_pres" onclick="mod('pres')">🖥️<small>Diapos</small></button><button id="r_forms" onclick="mod('forms')">📋<small>Forms</small></button></nav>
<div id="m_cal" class="mod">
<header><b class="logo">📅 Agenda</b><button onclick="nav(0)">Aujourd'hui</button><button class="ic" onclick="nav(-1)">‹</button><button class="ic" onclick="nav(1)">›</button>
<h1 id="ttl"></h1><span class="sp"></span><button id="bell" class="hide" onclick="askN()" title="Activer les notifications">🔔</button><div class="sr"><input id="q" placeholder="Rechercher…" oninput="search()" autocomplete="off"><div id="res" class="hide"></div></div>
<div class="seg"><button data-v="day" onclick="setView('day')">Jour</button><button data-v="week" onclick="setView('week')">Semaine</button><button data-v="month" onclick="setView('month')">Mois</button></div>
<button onclick="$('#app').classList.toggle('nt')">✓ Tâches</button></header>
<div id="app"><aside><button class="pri big" onclick="newEv(iso(new Date()))">+ Créer</button><div id="mini"></div></aside><section id="main"></section><aside id="tasks"></aside></div>
</div>
<div id="m_docs" class="mod hide"><div class="two"><div class="lst" id="dl"></div>
<div class="pane hide" id="dp"><div class="r tb"><input id="dt" placeholder="Titre" oninput="saveDoc()" style="flex:1;font-size:16px;min-width:120px">
<button onmousedown="event.preventDefault();fx('bold')"><b>B</b></button><button onmousedown="event.preventDefault();fx('italic')"><i>I</i></button><button onmousedown="event.preventDefault();fx('underline')"><u>U</u></button>
<button onmousedown="event.preventDefault();fx('formatBlock','h1')">H1</button><button onmousedown="event.preventDefault();fx('formatBlock','h2')">H2</button><button onmousedown="event.preventDefault();fx('formatBlock','p')">¶</button>
<button onmousedown="event.preventDefault();fx('insertUnorderedList')">• Liste</button><button onmousedown="event.preventDefault();fx('insertOrderedList')">1. Liste</button>
<button onclick="window.print()" title="Imprimer / PDF">⎙</button><button class="del" onclick="delDoc()">🗑</button></div>
<div class="ed" id="de" contenteditable oninput="saveDoc()" onpaste="event.preventDefault();document.execCommand('insertText',false,event.clipboardData.getData('text/plain'))"></div></div></div></div>
<div id="m_sheet" class="mod hide"><div class="two"><div class="lst" id="sl"></div>
<div class="pane hide" id="sp"><div class="r tb"><input id="st" placeholder="Titre" oninput="saveSh()" style="flex:1;font-size:16px;min-width:120px"><span class="mut">=A1+B1 · =SUM(A1:A9) · AVERAGE · MIN · MAX · COUNT</span><button onclick="csv()">⇩ CSV</button><button class="del" onclick="delSh()">🗑</button></div>
<div class="gw" id="grid"></div></div></div></div>
<div id="m_ct" class="mod hide"><div class="two"><div class="lst"><div class="r" style="margin-bottom:8px"><input id="cq" placeholder="Rechercher" oninput="drawCt()" style="flex:1;min-width:0"><button class="pri" onclick="newCt()">+</button></div><div id="cl"></div></div>
<div class="pane hide" id="cp" style="padding:16px;gap:10px;overflow:auto"><input id="k_name" placeholder="Nom"><input id="k_email" placeholder="E-mail" type="email"><input id="k_phone" placeholder="Téléphone" type="tel"><input id="k_org" placeholder="Société"><textarea id="k_note" rows="4" placeholder="Note"></textarea>
<div class="r"><button id="k_x" class="del" onclick="delCt()">Supprimer</button><span class="sp"></span><a id="k_m" class="lk" href="#">✉ Écrire</a><a id="k_t" class="lk" href="#">📞 Appeler</a><button class="pri" onclick="saveCt()">Enregistrer</button></div></div></div></div>
<div id="m_fl" class="mod hide" ondragover="event.preventDefault()" ondrop="event.preventDefault();upF(event.dataTransfer.files)"><div class="pane" style="margin:8px;padding:16px;overflow:auto"><div class="r" style="margin-bottom:12px"><h3 style="margin:0;flex:1">📁 Fichiers</h3><label class="btn pri">Envoyer<input id="fu" type="file" multiple hidden onchange="upF(this.files)"></label></div><div id="fl"></div></div></div>
<div id="m_notes" class="mod hide"><div class="pane" style="margin:8px;padding:12px;overflow:auto"><div class="r" style="margin-bottom:12px"><input id="nq" placeholder="Rechercher une note" oninput="drawNotes()" style="flex:1;min-width:0"><button class="pri" onclick="newNote()">+ Note</button></div><div class="grid2" id="notes"></div></div></div>
<div id="m_pres" class="mod hide"><div class="two"><div class="lst" id="pl"></div>
<div class="pane hide" id="pp" style="overflow:auto;padding:10px;gap:8px"><div class="r"><input id="pt" placeholder="Nom" oninput="savePres()" style="flex:1;min-width:0"><button class="pri" onclick="play(0)">▶ Présenter</button><button class="del" onclick="delPres()">🗑</button></div>
<div class="tabs" id="th"></div><div class="slide" id="pv"></div><input id="pht" placeholder="Titre de la diapo" oninput="editSlide()"><textarea id="phb" rows="5" placeholder="Contenu" oninput="editSlide()"></textarea><button onclick="delSlide()">Supprimer cette diapo</button></div></div></div>
<div id="m_forms" class="mod hide"><div class="two"><div class="lst" id="ql_"></div>
<div class="pane hide" id="qp" style="overflow:auto;padding:12px;gap:8px"><div class="r"><input id="qt" placeholder="Titre" oninput="saveForm()" style="flex:1;min-width:0"><button class="del" onclick="delForm()">🗑</button></div>
<label>Questions (une par ligne)</label><textarea id="qq" rows="5" oninput="saveForm()"></textarea><div>Lien à partager : <a id="qlink" target="_blank" style="color:var(--acc)"></a></div>
<div class="r"><h3 style="flex:1;margin:0">Réponses</h3><button onclick="answers()">Actualiser</button></div><div id="qa"></div></div></div></div>
<div id="show" class="hide" onclick="nextS()"></div>
<div id="md" class="md hide" onmousedown="if(event.target==this)closeM()"><div class="box">
<input id="f_t" placeholder="Ajouter un titre">
<div class="r"><input id="f_d" type="date"><label><input type="checkbox" id="f_a" onchange="tm()"> Toute la journée</label></div>
<div class="r" id="f_tm"><input id="f_s" type="time"><span>–</span><input id="f_e" type="time"></div>
<input id="f_p" placeholder="Lieu"><select id="f_r"><option value="">Pas de rappel</option><option value="5">Rappel 5 min avant</option><option value="10">Rappel 10 min avant</option><option value="30">Rappel 30 min avant</option><option value="60">Rappel 1 h avant</option><option value="1440">Rappel 1 jour avant</option></select><div class="cols" id="f_c"></div><textarea id="f_n" rows="3" placeholder="Description"></textarea>
<div class="r"><button id="f_x" class="del" onclick="delEv()">Supprimer</button><span class="sp"></span><button onclick="closeM()">Annuler</button><button class="pri" onclick="save()">Enregistrer</button></div>
</div></div>
<div id="toasts"></div>
<div id="tm" class="md hide" onmousedown="if(event.target==this)closeT()"><div class="box">
<input id="g_t" placeholder="Titre de la tâche">
<div class="r"><input id="g_d" type="date"><select id="g_p"><option value="-1">Priorité basse</option><option value="0">Priorité normale</option><option value="1">Priorité haute</option></select></div>
<div class="r"><select id="g_s"><option value="todo">À faire</option><option value="doing">En cours</option><option value="done">Terminée</option></select><label><input type="checkbox" id="g_r"> Rappel le jour J</label></div>
<textarea id="g_n" rows="2" placeholder="Note"></textarea>
<div class="r"><button id="g_x" class="del" onclick="delTk()">Supprimer</button><span class="sp"></span><button onclick="closeT()">Annuler</button><button class="pri" onclick="saveT()">Enregistrer</button></div>
</div></div>
<script>
const $=s=>document.querySelector(s),pad=n=>String(n).padStart(2,"0");
const iso=d=>d.getFullYear()+"-"+pad(d.getMonth()+1)+"-"+pad(d.getDate());
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const api=async(m,u,b)=>(await fetch(u,{method:m,headers:{"Content-Type":"application/json"},body:b?JSON.stringify(b):undefined})).json();
const COL=["#039be5","#33b679","#e67c73","#f6bf26","#8e24aa","#616161"],DEF="Mes tâches";
let view=localStorage.v||(innerWidth<900?"day":"week"),cur=new Date(),E=[],T=[],edT=null,ed=null,fc=COL[0];
const add=(d,n)=>{const x=new Date(d);x.setDate(x.getDate()+n);return x},ws=d=>add(d,-((d.getDay()+6)%7));
const fr=(d,o)=>d.toLocaleDateString("fr-FR",o),D=k=>new Date(k+"T12:00");
const chip=e=>`<div class="chip" style="--c:${e.color||COL[0]}" onclick="event.stopPropagation();edit(${e.id})">${e.time&&!+e.allday?e.time+" ":""}${esc(e.title)}</div>`;
const tch=k=>T.filter(t=>t.due==k&&st(t)!="done").map(t=>`<div class="chip t" onclick="event.stopPropagation();editTk(${t.id})">☐ ${esc(t.title)}</div>`).join("");
function title(){if(view=="month")return fr(cur,{month:"long",year:"numeric"});
 if(view=="day")return fr(cur,{weekday:"long",day:"numeric",month:"long",year:"numeric"});
 return fr(ws(cur),{day:"numeric",month:"short"})+" – "+fr(add(ws(cur),6),{day:"numeric",month:"short",year:"numeric"})}
function nav(n){if(!n)cur=new Date();else if(view=="month")cur=new Date(cur.getFullYear(),cur.getMonth()+n,1);else cur=add(cur,n*(view=="day"?1:7));render()}
function setView(v){view=v;localStorage.v=v;render()}
function go(k,v){cur=D(k);if(v)view=v;render()}
function render(){$("#ttl").textContent=title();document.querySelectorAll(".seg button").forEach(b=>b.classList.toggle("on",b.dataset.v==view));drawMini();drawMain();drawTasks()}
function drawMini(){const s=ws(new Date(cur.getFullYear(),cur.getMonth(),1)),td=iso(new Date()),k0=iso(cur);
 let h=`<div class="mt"><b>${fr(cur,{month:"long",year:"numeric"})}</b></div><div class="mini">`+[..."LMMJVSD"].map(x=>`<i>${x}</i>`).join("");
 for(let i=0;i<42;i++){const d=add(s,i),k=iso(d);h+=`<span class="${d.getMonth()!=cur.getMonth()?"o ":""}${k==td?"td ":""}${k==k0?"sl":""}" onclick="go('${k}')">${d.getDate()}</span>`}
 $("#mini").innerHTML=h+"</div>"}
function drawMain(){if(view=="month")return month();
 grid(view=="day"?[cur]:Array.from({length:7},(_,i)=>add(ws(cur),i)))}
function grid(days){const td=iso(new Date()),n=days.length,keep=$("#gs")?$("#gs").scrollTop:336,now=new Date();
 const hd=days.map(d=>{const k=iso(d);return `<div class="${k==td?"td":""}"><small>${fr(d,{weekday:"short"})}</small><b onclick="go('${k}','day')">${d.getDate()}</b></div>`}).join("");
 const ad=days.map(d=>{const k=iso(d);return `<div class="adc" onclick="newEv('${k}')">${E.filter(e=>e.date==k&&(+e.allday||!e.time)).map(chip).join("")}${tch(k)}</div>`}).join("");
 const hrs=Array.from({length:24},(_,h)=>`<div><span>${h?pad(h)+":00":""}</span></div>`).join("");
 const cols=days.map(d=>{const k=iso(d);
  const ev=E.filter(e=>e.date==k&&e.time&&!+e.allday).map(e=>{const [h,m]=e.time.split(":").map(Number),[h2,m2]=(e.end||"").includes(":")?e.end.split(":").map(Number):[h+1,m];
   return `<div class="ev" style="top:${(h+m/60)*48}px;height:${Math.max(22,(h2+m2/60-h-m/60)*48)}px;--c:${e.color||COL[0]}" onclick="edit(${e.id})"><b>${esc(e.title)}</b><br><small>${e.time}${e.end?" – "+e.end:""}${e.place?" · "+esc(e.place):""}</small></div>`}).join("");
  return `<div class="c" onclick="slot(event,'${k}')">${ev}${k==iso(now)?`<div class="now" style="top:${(now.getHours()+now.getMinutes()/60)*48}px"></div>`:""}</div>`}).join("");
 $("#main").innerHTML=`<div class="gh" style="--n:${n}"><div></div>${hd}</div><div class="gh ad" style="--n:${n}"><div><small>Journée</small></div>${ad}</div><div class="gs" id="gs"><div class="gb" style="--n:${n}"><div class="hrs">${hrs}</div>${cols}</div></div>`;
 $("#gs").scrollTop=keep}
function slot(e,k){if(e.target.closest(".ev"))return;const h=Math.floor((e.clientY-e.currentTarget.getBoundingClientRect().top)/48);newEv(k,pad(h)+":00",pad(Math.min(h+1,23))+":00")}
function month(){const s=ws(new Date(cur.getFullYear(),cur.getMonth(),1)),td=iso(new Date());
 let h=`<div class="mh">`+["lun.","mar.","mer.","jeu.","ven.","sam.","dim."].map(x=>`<div>${x}</div>`).join("")+`</div><div class="mg">`;
 for(let i=0;i<42;i++){const d=add(s,i),k=iso(d),ev=E.filter(e=>e.date==k).sort((a,b)=>(a.time||"").localeCompare(b.time||""));
  h+=`<div class="mc ${d.getMonth()!=cur.getMonth()?"o":""}" onclick="newEv('${k}')"><b class="${k==td?"td":""}">${d.getDate()}</b>${ev.slice(0,3).map(chip).join("")}${ev.length>3?`<small>+${ev.length-3} autres</small>`:""}${ev.length<3?tch(k):""}</div>`}
 $("#main").innerHTML=h+"</div>"}
/* ---- évènements ---- */
const newEv=(k,s,e)=>openM({date:k,time:s||"09:00",end:e||"10:00"}),edit=id=>openM(E.find(e=>e.id==id));
function colors(){$("#f_c").innerHTML=COL.map(c=>`<i style="background:${c}" class="${c==fc?"on":""}" onclick="fc='${c}';colors()"></i>`).join("")}
function tm(){$("#f_tm").style.display=$("#f_a").checked?"none":"flex"}
function openM(e){ed=e.id||null;fc=e.color||COL[0];$("#f_t").value=e.title||"";$("#f_d").value=e.date;$("#f_a").checked=!!+e.allday;
 $("#f_s").value=e.time||"";$("#f_e").value=e.end||"";$("#f_n").value=e.note||"";$("#f_p").value=e.place||"";$("#f_r").value=ed?(e.remind||""):"10";colors();tm();$("#f_x").style.display=ed?"":"none";$("#md").classList.remove("hide");$("#f_t").focus()}
const closeM=()=>$("#md").classList.add("hide");
async function save(){const a=$("#f_a").checked?1:0,b={title:$("#f_t").value.trim()||"(Sans titre)",date:$("#f_d").value,time:a?"":$("#f_s").value,end:a?"":$("#f_e").value,allday:a,color:fc,note:$("#f_n").value,place:$("#f_p").value.trim(),remind:$("#f_r").value};
 if(!b.date)return;await api(ed?"PUT":"POST","/api/events"+(ed?"/"+ed:""),b);closeM();load()}
async function delEv(){await api("DELETE","/api/events/"+ed);closeM();load()}
/* ---- tâches ---- */
const st=t=>t.status||(+t.done?"done":"todo"),SL={todo:"À faire",doing:"En cours",done:"Terminée"},PC=["#9aa0a6","#f6bf26","#d93025"];
let flt="act";
function drawTasks(){const td=iso(new Date()),
 all=T.filter(t=>flt=="all"||(flt=="done")==(st(t)=="done")).sort((a,b)=>(a.due||"9").localeCompare(b.due||"9")||(+b.prio)-(+a.prio)||a.id-b.id);
 const row=t=>`<div class="tk ${st(t)=="done"?"dn":""}"><button class="sb s_${st(t)}" onclick="cyc(${t.id})" title="Changer le statut">${st(t)=="done"?"✓":st(t)=="doing"?"◐":"○"}</button><div class="tt" onclick="editTk(${t.id})"><span><i class="pd" style="background:${PC[(+t.prio||0)+1]}"></i>${esc(t.title)}</span><em class="${t.due&&st(t)!="done"&&t.due<td?"late":""}">${t.due?fr(D(t.due),{day:"numeric",month:"short"})+" · ":""}${SL[st(t)]}</em></div></div>`;
 $("#tasks").innerHTML=`<div class="r" style="margin-bottom:8px"><h3 style="margin:0;flex:1">Tâches</h3><button class="pri" onclick="newTk()">+ Tâche</button></div><div class="tabs">`+[["act","À faire"],["done","Terminées"],["all","Toutes"]].map(([k,l])=>`<button class="${k==flt?"on":""}" onclick="flt='${k}';drawTasks()">${l}</button>`).join("")+`</div>`+(all.map(row).join("")||"<p class='mut'>Aucune tâche</p>")}
const newTk=k=>openT({due:k||"",prio:0,status:"todo",remind:"1"}),editTk=id=>openT(T.find(t=>t.id==id));
function openT(t){edT=t.id||null;$("#g_t").value=t.title||"";$("#g_d").value=t.due||"";$("#g_p").value=+t.prio||0;$("#g_s").value=st(t);$("#g_r").checked=!!t.remind;$("#g_n").value=t.note||"";$("#g_x").style.display=edT?"":"none";$("#tm").classList.remove("hide");$("#g_t").focus()}
const closeT=()=>$("#tm").classList.add("hide");
async function saveT(){const s=$("#g_s").value,b={title:$("#g_t").value.trim(),due:$("#g_d").value,prio:+$("#g_p").value,status:s,done:s=="done"?1:0,remind:$("#g_r").checked?"1":"",note:$("#g_n").value};
 if(!b.title)return;await api(edT?"PUT":"POST","/api/todos"+(edT?"/"+edT:""),b);closeT();load()}
async function delTk(){await api("DELETE","/api/todos/"+edT);closeT();load()}
async function cyc(i){const n={todo:"doing",doing:"done",done:"todo"}[st(T.find(x=>x.id==i))];await api("PUT","/api/todos/"+i,{status:n,done:n=="done"?1:0});load()}
/* ---- recherche ---- */
function search(){const q=$("#q").value.trim().toLowerCase(),r=$("#res");if(!q){r.classList.add("hide");return}
 const m=x=>[x.title,x.place,x.note].some(v=>(v||"").toLowerCase().includes(q));
 const a=E.filter(m).slice(0,8).map(e=>`<div onclick="pick('e',${e.id})">📅 ${esc(e.title)}<small>${fr(D(e.date),{day:"numeric",month:"short"})}${e.time?" "+e.time:""}${e.place?" · "+esc(e.place):""}</small></div>`),
  b=T.filter(m).slice(0,8).map(t=>`<div onclick="pick('t',${t.id})">☑ ${esc(t.title)}<small>${t.due?fr(D(t.due),{day:"numeric",month:"short"})+" · ":""}${SL[st(t)]}</small></div>`);
 r.innerHTML=[...a,...b].join("")||"<div class='mut'>Aucun résultat</div>";r.classList.remove("hide")}
function pick(k,id){$("#res").classList.add("hide");$("#q").value="";if(k=="e"){cur=D(E.find(x=>x.id==id).date);render();edit(id)}else editTk(id)}
/* ---- rappels (pendant que la page est ouverte) ---- */
const fired=new Set(JSON.parse(localStorage.fired||"[]"));
function toast(h,sub,key){fired.add(key);localStorage.fired=JSON.stringify([...fired].slice(-300));
 const d=document.createElement("div");d.className="toast";d.innerHTML=`<b>🔔 ${esc(h)}</b><span>${esc(sub)}</span><button onclick="this.parentNode.remove()">OK</button>`;$("#toasts").append(d);
 try{if(window.Notification&&Notification.permission=="granted")new Notification(h,{body:sub});const a=new AudioContext(),o=a.createOscillator();o.connect(a.destination);o.frequency.value=880;o.start();o.stop(a.currentTime+.25)}catch(e){}}
function check(){const n=Date.now(),td=iso(new Date());
 E.forEach(e=>{if(e.remind===""||e.remind==null||!e.date)return;const s=new Date(e.date+"T"+(e.time||"09:00")).getTime(),k="e"+e.id+e.date+e.time+e.remind;
  if(!fired.has(k)&&n>=s-e.remind*6e4&&n<=s+3e5)toast(e.title,(e.time||"Toute la journée")+(e.place?" · "+e.place:""),k)});
 T.forEach(t=>{if(!t.remind||!t.due||st(t)=="done")return;const k="t"+t.id+td;
  if(!fired.has(k)&&t.due<=td&&new Date().getHours()>=9)toast("Tâche à faire",t.title+(t.due<td?" (en retard)":" – aujourd'hui"),k)})}
const askN=()=>Notification.requestPermission().then(()=>$("#bell").classList.add("hide"));
async function load(){E=await api("GET","/api/events");T=await api("GET","/api/todos");render();check()}
/* ---- suite : navigation ---- */
const MODS=["cal","docs","sheet","ct","fl","notes","pres","forms"];
function mod(k){localStorage.m=k;MODS.forEach(x=>{$("#m_"+x).classList.toggle("hide",x!=k);$("#r_"+x).classList.toggle("on",x==k)});
 ({docs:loadDocs,sheet:loadSheets,ct:loadCt,fl:loadFl,notes:loadNotes,pres:loadPres,forms:loadForms})[k]?.()}
const stamp=()=>new Date().toISOString(),maxId=a=>a.reduce((m,x)=>Math.max(m,x.id),0);
const J=(s,d)=>{try{return JSON.parse(s)||d}catch(e){return d}};
const byKind=async k=>(await api("GET","/api/docs")).filter(d=>d.kind==k);
const create=(kind,title,body)=>api("POST","/api/docs",{title,kind,body,updated:stamp()});
const newBtn=(t,f)=>`<button class="pri" style="width:100%;margin-bottom:8px" onclick="${f}()">+ ${t}</button>`;
/* ---- notes ---- */
let NT=[];
async function loadNotes(){NT=(await byKind("note")).map(d=>({...d,n:J(d.body,{})}));drawNotes()}
function drawNotes(){const q=$("#nq").value.toLowerCase();
 $("#notes").innerHTML=NT.filter(x=>(x.title+" "+(x.n.text||"")).toLowerCase().includes(q)).sort((a,b)=>(!!b.n.pin)-(!!a.n.pin)||b.id-a.id).map(x=>`<div class="note" style="border-top-color:${COL[x.n.color||0]}"><input value="${esc(x.title)}" placeholder="Titre" onchange="setNote(${x.id},'title',this.value)"><textarea placeholder="Écrire une note…" onchange="setNote(${x.id},'text',this.value)">${esc(x.n.text)}</textarea><div class="r"><button class="x" title="Épingler" onclick="setNote(${x.id},'pin')">${x.n.pin?"📌":"📍"}</button><button class="x" title="Couleur" onclick="setNote(${x.id},'color')">🎨</button><span class="sp"></span><button class="x" onclick="delNote(${x.id})">🗑</button></div></div>`).join("")||"<p class='mut'>Aucune note</p>"}
async function newNote(){await create("note","","{}");loadNotes()}
async function setNote(id,k,v){const x=NT.find(n=>n.id==id);if(k=="title")x.title=v;else if(k=="text")x.n.text=v;else if(k=="pin")x.n.pin=!x.n.pin;else x.n.color=((x.n.color||0)+1)%COL.length;
 await api("PUT","/api/docs/"+id,{title:x.title,body:JSON.stringify(x.n),updated:stamp()});if(k=="pin"||k=="color")drawNotes()}
async function delNote(id){if(confirm("Supprimer cette note ?")){await api("DELETE","/api/docs/"+id);loadNotes()}}
/* ---- présentations ---- */
let PR=[],pr=null,DK=[],si=0,pT;
async function loadPres(){PR=await byKind("slides");drawPres()}
function drawPres(){$("#pl").innerHTML=newBtn("Nouvelle présentation","newPres")+PR.map(d=>li(d,pr).replace("OPEN","openPres")).join("")}
async function newPres(){await create("slides","Sans titre",'[{"t":"Titre","b":""}]');await loadPres();openPres(maxId(PR))}
function openPres(id){pr=id;const d=PR.find(x=>x.id==id);$("#pt").value=d.title;DK=J(d.body,[{t:"",b:""}]);si=0;$("#pp").classList.remove("hide");drawSlide();drawPres()}
const slideH=s=>`<h2>${esc(s.t)}</h2><p>${esc(s.b)}</p>`;
function drawSlide(){$("#th").innerHTML=DK.map((s,i)=>`<button class="${i==si?"on":""}" onclick="si=${i};drawSlide()">${i+1}</button>`).join("")+`<button onclick="addSlide()">+</button>`;
 $("#pht").value=DK[si].t;$("#phb").value=DK[si].b;$("#pv").innerHTML=slideH(DK[si])}
function editSlide(){DK[si]={t:$("#pht").value,b:$("#phb").value};$("#pv").innerHTML=slideH(DK[si]);savePres()}
function addSlide(){DK.splice(++si,0,{t:"",b:""});drawSlide();savePres()}
function delSlide(){if(DK.length<2)return;DK.splice(si,1);si=Math.max(0,si-1);drawSlide();savePres()}
function savePres(){clearTimeout(pT);const id=pr,t=$("#pt").value,b=JSON.stringify(DK);pT=setTimeout(async()=>{const d=PR.find(x=>x.id==id);d.title=t;d.body=b;d.updated=stamp();await api("PUT","/api/docs/"+id,{title:t,body:b,updated:d.updated});drawPres()},700)}
async function delPres(){if(!confirm("Supprimer cette présentation ?"))return;await api("DELETE","/api/docs/"+pr);pr=null;$("#pp").classList.add("hide");loadPres()}
function play(i){si=Math.max(0,Math.min(i,DK.length-1));$("#show").innerHTML=slideH(DK[si]);$("#show").classList.remove("hide")}
function stop(){$("#show").classList.add("hide");drawSlide()}
function nextS(){si<DK.length-1?play(si+1):stop()}
document.addEventListener("keydown",e=>{if($("#show").classList.contains("hide"))return;if(e.key=="Escape")stop();if(e.key=="ArrowRight"||e.key==" "){e.preventDefault();nextS()}if(e.key=="ArrowLeft")play(si-1)});
/* ---- formulaires ---- */
let FM=[],fm=null,fT;
async function loadForms(){FM=await byKind("form");drawForms()}
function drawForms(){$("#ql_").innerHTML=newBtn("Nouveau formulaire","newForm")+FM.map(d=>li(d,fm).replace("OPEN","openForm")).join("")}
async function newForm(){await create("form","Sans titre",JSON.stringify({q:"Ton nom\nTon message"}));await loadForms();openForm(maxId(FM))}
function openForm(id){fm=id;const d=FM.find(x=>x.id==id);$("#qt").value=d.title;$("#qq").value=J(d.body,{}).q||"";$("#qlink").href=$("#qlink").textContent=location.origin+"/f/"+id;$("#qp").classList.remove("hide");answers();drawForms()}
function saveForm(){clearTimeout(fT);const id=fm,t=$("#qt").value,b=JSON.stringify({q:$("#qq").value});fT=setTimeout(async()=>{const d=FM.find(x=>x.id==id);d.title=t;d.body=b;d.updated=stamp();await api("PUT","/api/docs/"+id,{title:t,body:b,updated:d.updated});drawForms()},700)}
const myAnswers=async()=>(await api("GET","/api/answers")).filter(x=>x.form==fm);
async function answers(){const a=await myAnswers();$("#qa").innerHTML=a.reverse().map(x=>`<div class="li on" style="margin-bottom:6px"><small>${esc(x.date)}</small>${J(x.data,[]).map(([q,r])=>`<div><b>${esc(q)}</b> : ${esc(r)}</div>`).join("")}</div>`).join("")||"<p class='mut'>Pas encore de réponse</p>"}
async function delForm(){if(!confirm("Supprimer ce formulaire et ses réponses ?"))return;for(const a of await myAnswers())await api("DELETE","/api/answers/"+a.id);await api("DELETE","/api/docs/"+fm);fm=null;$("#qp").classList.add("hide");loadForms()}
/* ---- documents ---- */
let DC=[],dc=null,dT;
async function loadDocs(){DC=(await api("GET","/api/docs")).filter(d=>d.kind=="doc");drawDocs()}
const li=(d,f)=>`<div class="li ${d.id==f?"on":""}" onclick="OPEN(${d.id})"><b>${esc(d.title||"Sans titre")}</b><small>${(d.updated||"").slice(0,10)}</small></div>`;
function drawDocs(){$("#dl").innerHTML=`<button class="pri" style="width:100%;margin-bottom:8px" onclick="newDoc()">+ Nouveau document</button>`+DC.sort((a,b)=>(b.updated||"").localeCompare(a.updated||"")).map(d=>li(d,dc).replace("OPEN","openDoc")).join("")}
async function newDoc(){await api("POST","/api/docs",{title:"Sans titre",kind:"doc",body:"",updated:stamp()});await loadDocs();openDoc(maxId(DC))}
function openDoc(id){dc=id;const d=DC.find(x=>x.id==id);$("#dt").value=d.title;$("#de").innerHTML=d.body||"";$("#dp").classList.remove("hide");drawDocs()}
function saveDoc(){clearTimeout(dT);const id=dc,t=$("#dt").value,b=$("#de").innerHTML;dT=setTimeout(async()=>{const d=DC.find(x=>x.id==id);d.title=t;d.body=b;d.updated=stamp();await api("PUT","/api/docs/"+id,{title:t,body:b,updated:d.updated});drawDocs()},700)}
const fx=(c,v)=>{document.execCommand(c,false,v);saveDoc()};
async function delDoc(){if(!confirm("Supprimer ce document ?"))return;await api("DELETE","/api/docs/"+dc);dc=null;$("#dp").classList.add("hide");loadDocs()}
/* ---- tableur ---- */
const CL="ABCDEFGHIJKLMNO",F={SUM:a=>a.reduce((s,x)=>s+x,0),AVERAGE:a=>a.length?F.SUM(a)/a.length:0,MIN:a=>Math.min(...a),MAX:a=>Math.max(...a),COUNT:a=>a.length};
let SH=[],sh=null,S={},sT;
function val(id,seen){const v=S[id];if(v==null||v==="")return "";if(v[0]!="=")return v.trim()!==""&&!isNaN(v)?+v:v;
 if(seen.includes(id))return "#CYCLE";seen=[...seen,id];
 const e=v.slice(1).toUpperCase().replace(/(SUM|AVERAGE|MIN|MAX|COUNT)\(([A-O])(\d+):([A-O])(\d+)\)/g,(_,f,a,b,c,d)=>{const x=[];for(let i=CL.indexOf(a);i<=CL.indexOf(c);i++)for(let r=+b;r<=+d;r++){const q=val(CL[i]+r,seen);if(typeof q=="number")x.push(q)}return "F."+f+"(["+x+"])"})
  .replace(/\b([A-O])(\d+)\b/g,(m,c,r)=>{const q=val(c+r,seen);return typeof q=="number"?q:0});
 if(!/^[0-9+\-*\/().,\[\]\sFA-Z]*$/.test(e))return "#ERR";
 try{const x=new Function("F","return "+e)(F);return typeof x=="number"&&isFinite(x)?Math.round(x*1e9)/1e9:"#ERR"}catch(_){return "#ERR"}}
function calc(){document.querySelectorAll("#grid input").forEach(i=>{if(i!==document.activeElement)i.value=val(i.id.slice(2),[])})}
async function loadSheets(){SH=(await api("GET","/api/docs")).filter(d=>d.kind=="sheet");drawSheets()}
function drawSheets(){$("#sl").innerHTML=`<button class="pri" style="width:100%;margin-bottom:8px" onclick="newSheet()">+ Nouveau tableur</button>`+SH.map(d=>li(d,sh).replace("OPEN","openSheet")).join("")}
async function newSheet(){await api("POST","/api/docs",{title:"Sans titre",kind:"sheet",body:"{}",updated:stamp()});await loadSheets();openSheet(maxId(SH))}
function openSheet(id){sh=id;const d=SH.find(x=>x.id==id);$("#st").value=d.title;try{S=JSON.parse(d.body||"{}")}catch(e){S={}}
 let h="<table><tr><th></th>"+[...CL].map(c=>`<th>${c}</th>`).join("")+"</tr>";
 for(let r=1;r<=100;r++)h+=`<tr><th>${r}</th>`+[...CL].map(c=>`<td><input id="c_${c}${r}" onfocus="this.value=S['${c}${r}']||''" onblur="cell('${c}${r}',this.value)" onkeydown="if(event.key=='Enter'){const n=$('#c_${c}${r+1}');n&&n.focus()}"></td>`).join("")+"</tr>";
 $("#grid").innerHTML=h+"</table>";$("#sp").classList.remove("hide");calc();drawSheets()}
function cell(id,v){if(v)S[id]=v;else delete S[id];calc();saveSh()}
function saveSh(){clearTimeout(sT);const id=sh,t=$("#st").value,b=JSON.stringify(S);sT=setTimeout(async()=>{const d=SH.find(x=>x.id==id);d.title=t;d.body=b;d.updated=stamp();await api("PUT","/api/docs/"+id,{title:t,body:b,updated:d.updated});drawSheets()},700)}
async function delSh(){if(!confirm("Supprimer ce tableur ?"))return;await api("DELETE","/api/docs/"+sh);sh=null;$("#sp").classList.add("hide");loadSheets()}
function csv(){const rows=[];for(let r=1;r<=100;r++){const row=[...CL].map(c=>val(c+r,[]));if(row.some(x=>x!==""))rows.push(row.map(x=>'"'+String(x).replace(/"/g,'""')+'"').join(";"))}
 const a=document.createElement("a");a.href=URL.createObjectURL(new Blob(["\ufeff"+rows.join("\n")],{type:"text/csv"}));a.download=($("#st").value||"tableur")+".csv";a.click()}
/* ---- contacts ---- */
let CT=[],ct=null;const KF=["name","email","phone","org","note"];
async function loadCt(){CT=await api("GET","/api/contacts");drawCt()}
function drawCt(){const q=$("#cq").value.toLowerCase();$("#cl").innerHTML=CT.filter(c=>[c.name,c.email,c.phone,c.org].join(" ").toLowerCase().includes(q)).sort((a,b)=>(a.name||"").localeCompare(b.name||"")).map(c=>`<div class="li ${c.id==ct?"on":""}" onclick="openCt(${c.id})"><b>${esc(c.name||"(sans nom)")}</b><small>${esc(c.email||c.phone||c.org||"")}</small></div>`).join("")||"<p class='mut'>Aucun contact</p>"}
const newCt=()=>{ct=null;fillCt({})},openCt=id=>{ct=id;fillCt(CT.find(c=>c.id==id));drawCt()};
function fillCt(c){KF.forEach(k=>$("#k_"+k).value=c[k]||"");$("#cp").classList.remove("hide");$("#k_x").style.display=ct?"":"none";
 $("#k_m").style.display=c.email?"":"none";$("#k_m").href="mailto:"+(c.email||"");$("#k_t").style.display=c.phone?"":"none";$("#k_t").href="tel:"+(c.phone||"");$("#k_name").focus()}
async function saveCt(){const b={};KF.forEach(k=>b[k]=$("#k_"+k).value.trim());if(!b.name&&!b.email)return;const n=!ct;await api(n?"POST":"PUT","/api/contacts"+(n?"":"/"+ct),b);await loadCt();if(n){ct=maxId(CT);drawCt()}}
async function delCt(){if(!confirm("Supprimer ce contact ?"))return;await api("DELETE","/api/contacts/"+ct);ct=null;$("#cp").classList.add("hide");loadCt()}
/* ---- fichiers ---- */
const sz=n=>n>1e6?(n/1e6).toFixed(1)+" Mo":Math.ceil(n/1e3)+" Ko";
async function loadFl(){const f=await api("GET","/api/files");$("#fl").innerHTML=f.length?"<table class='ft'><tr><th>Nom</th><th>Taille</th><th>Modifié</th><th></th></tr>"+f.map(x=>`<tr><td><a href="/files/${encodeURIComponent(x.name)}">${esc(x.name)}</a></td><td>${sz(x.size)}</td><td>${new Date(x.mtime*1000).toLocaleDateString("fr-FR")}</td><td><button class="x" data-n="${esc(x.name)}" onclick="delF(this.dataset.n)">✕</button></td></tr>`).join("")+"</table>":"<p class='mut'>Aucun fichier. Glisse-en ici ou clique sur Envoyer.</p>"}
async function upF(fs){for(const f of fs)await fetch("/api/files/"+encodeURIComponent(f.name),{method:"PUT",body:f});$("#fu").value="";loadFl()}
async function delF(n){if(confirm("Supprimer "+n+" ?")){await api("DELETE","/api/files/"+encodeURIComponent(n));loadFl()}}
document.addEventListener("keydown",e=>{if(e.key=="Escape"){closeM();closeT();$("#res").classList.add("hide")}if(e.key=="Enter"){if(e.target.id=="f_t")save();if(e.target.id=="g_t")saveT()}});
if(innerWidth<900)$("#app").classList.add("nt");
if(window.Notification&&Notification.permission=="default")$("#bell").classList.remove("hide");
load();setInterval(check,20000);setInterval(load,60000);mod(localStorage.m||"cal");
</script></body></html>"""

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def authed(self):
        if not PASSWORD: return True
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                return base64.b64decode(h[6:]).decode().split(":", 1)[1] == PASSWORD
            except Exception: pass
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Agenda"')
        self.end_headers()
        return False

    def out(self, data, code=200, ctype="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_any(self, m):
        f = re.fullmatch(r"/f/(\d+)", self.path)
        if f and m in ("GET", "POST"): return self.form(m, f.group(1))
        if not self.authed(): return
        if m == "GET" and self.path in ("/", "/index.html"):
            return self.out(PAGE.encode(), ctype="text/html")
        if self.path.startswith(("/api/files", "/files/")): return self.files(m)
        r = re.fullmatch(r"/api/(events|todos|docs|contacts|answers)(?:/(\d+))?", self.path)
        if not r: return self.out({"error": "not found"}, 404)
        tbl, i = r.group(1), r.group(2)
        n = int(self.headers.get("Content-Length") or 0)
        b = json.loads(self.rfile.read(n) or b"{}") if n else {}
        d = {k: b[k] for k in COLS[tbl] if k in b}
        with lock, db() as c:
            if m == "GET" and not i:
                return self.out([dict(x) for x in c.execute(f"SELECT * FROM {tbl} ORDER BY id")])
            if m == "POST" and d:
                c.execute(f"INSERT INTO {tbl}({','.join(d)}) VALUES({','.join('?' * len(d))})", list(d.values()))
            elif m in ("PUT", "PATCH") and i and d:
                c.execute(f"UPDATE {tbl} SET {','.join(k + '=?' for k in d)} WHERE id=?", [*d.values(), i])
            elif m == "DELETE" and i:
                c.execute(f"DELETE FROM {tbl} WHERE id=?", (i,))
            else:
                return self.out({"error": "bad request"}, 400)
        self.out({"ok": True})

    def files(self, m):
        os.makedirs(FILES, exist_ok=True)
        if self.path == "/api/files" and m == "GET":
            fp = lambda f: os.path.join(FILES, f)
            return self.out([{"name": f, "size": os.path.getsize(fp(f)), "mtime": int(os.path.getmtime(fp(f)))}
                             for f in sorted(os.listdir(FILES)) if os.path.isfile(fp(f))])
        name = os.path.basename(urllib.parse.unquote(self.path.split("?")[0].split("/")[-1]))
        if not name or name.startswith("."): return self.out({"error": "bad name"}, 400)
        fp = os.path.join(FILES, name)
        if m == "GET" and os.path.isfile(fp):
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(os.path.getsize(fp)))
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(name))
            self.end_headers()
            with open(fp, "rb") as f: shutil.copyfileobj(f, self.wfile)
            return
        if m == "PUT":
            left = int(self.headers.get("Content-Length") or 0)
            with open(fp, "wb") as f:
                while left > 0:
                    chunk = self.rfile.read(min(65536, left))
                    if not chunk: break
                    f.write(chunk); left -= len(chunk)
            return self.out({"ok": True})
        if m == "DELETE" and os.path.isfile(fp):
            os.remove(fp)
            return self.out({"ok": True})
        self.out({"error": "not found"}, 404)

    def form(self, m, fid):  # page publique : seule partie accessible sans mot de passe
        with lock, db() as c:
            row = c.execute("SELECT title, body FROM docs WHERE id=? AND kind='form'", (fid,)).fetchone()
        if not row: return self.out(b"Formulaire introuvable", 404, "text/html")
        qs = [q.strip() for q in json.loads(row["body"] or "{}").get("q", "").split("\n") if q.strip()]
        e = html.escape
        inner = "".join(f"<p><label>{e(q)}<br><textarea name='q{i}' rows='2'></textarea></label></p>" for i, q in enumerate(qs))
        inner = f"<form method='post'>{inner}<button>Envoyer</button></form>"
        if m == "POST":
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 < n <= 20000: return self.out(b"Reponse trop longue", 413, "text/html")
            v = urllib.parse.parse_qs(self.rfile.read(n).decode("utf-8", "replace"))
            data = [[q, v.get(f"q{i}", [""])[0]] for i, q in enumerate(qs)]
            with lock, db() as c:
                full = c.execute("SELECT COUNT(*) FROM answers WHERE form=?", (fid,)).fetchone()[0] >= 1000
                if not full:
                    c.execute("INSERT INTO answers(form,data,date) VALUES(?,?,?)", (fid, json.dumps(data), time.strftime("%Y-%m-%d %H:%M")))
            inner = "<p>Formulaire complet.</p>" if full else "<p>Merci, ta réponse est enregistrée.</p>"
        page = ("<!doctype html><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
                "<style>body{font:16px system-ui;max-width:520px;margin:30px auto;padding:0 16px}textarea{width:100%}button{padding:8px 20px}</style>"
                f"<h1>{e(row['title'] or 'Formulaire')}</h1>{inner}")
        self.out(page.encode(), ctype="text/html")

    def do_GET(self): self.handle_any("GET")
    def do_POST(self): self.handle_any("POST")
    def do_PUT(self): self.handle_any("PUT")
    def do_PATCH(self): self.handle_any("PATCH")
    def do_DELETE(self): self.handle_any("DELETE")

if __name__ == "__main__":
    print(f"Agenda dispo sur http://0.0.0.0:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
