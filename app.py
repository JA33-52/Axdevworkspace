#!/usr/bin/env python3
"""Agenda + Tâches façon Google Calendar / Google Tasks. Aucune dépendance (Python 3)."""
import base64, json, os, re, sqlite3, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", 8080))
DB = os.environ.get("DB_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.db"))
PASSWORD = os.environ.get("AGENDA_PASSWORD", "")  # vide = pas de mot de passe
lock = threading.Lock()
EV = ["title", "date", "time", "end", "allday", "color", "note"]
TD = ["title", "due", "done", "list", "note", "starred"]
COLS = {"events": EV, "todos": TD}
INTS = {"allday", "done", "starred"}

def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

with db() as c:  # création + migration automatique de l'ancienne version
    c.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, title TEXT, date TEXT, time TEXT, note TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS todos(id INTEGER PRIMARY KEY, title TEXT, due TEXT, done INTEGER DEFAULT 0)")
    for t, cols in COLS.items():
        have = {r[1] for r in c.execute(f"PRAGMA table_info({t})")}
        for k in cols:
            if k not in have:
                c.execute(f"ALTER TABLE {t} ADD COLUMN {k} " + ("INTEGER DEFAULT 0" if k in INTS else "TEXT DEFAULT ''"))

PAGE = r"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Agenda</title>
<style>
:root{--bg:#fff;--bg2:#f6f8fc;--txt:#1f1f1f;--mut:#70757a;--line:#dadce0;--acc:#1a73e8}
@media(prefers-color-scheme:dark){:root{--bg:#1b1c1f;--bg2:#131416;--txt:#e8eaed;--mut:#9aa0a6;--line:#3c4043;--acc:#4d8fe8}}
*{box-sizing:border-box}body{margin:0;font:14px system-ui,sans-serif;background:var(--bg2);color:var(--txt);height:100vh;display:flex;flex-direction:column}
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
</style></head><body>
<header><b class="logo">📅 Agenda</b><button onclick="nav(0)">Aujourd'hui</button><button class="ic" onclick="nav(-1)">‹</button><button class="ic" onclick="nav(1)">›</button>
<h1 id="ttl"></h1><span class="sp"></span>
<div class="seg"><button data-v="day" onclick="setView('day')">Jour</button><button data-v="week" onclick="setView('week')">Semaine</button><button data-v="month" onclick="setView('month')">Mois</button></div>
<button onclick="$('#app').classList.toggle('nt')">✓ Tâches</button></header>
<div id="app"><aside><button class="pri big" onclick="newEv(iso(new Date()))">+ Créer</button><div id="mini"></div></aside><section id="main"></section><aside id="tasks"></aside></div>
<div id="md" class="md hide" onmousedown="if(event.target==this)closeM()"><div class="box">
<input id="f_t" placeholder="Ajouter un titre">
<div class="r"><input id="f_d" type="date"><label><input type="checkbox" id="f_a" onchange="tm()"> Toute la journée</label></div>
<div class="r" id="f_tm"><input id="f_s" type="time"><span>–</span><input id="f_e" type="time"></div>
<div class="cols" id="f_c"></div><textarea id="f_n" rows="3" placeholder="Description"></textarea>
<div class="r"><button id="f_x" class="del" onclick="delEv()">Supprimer</button><span class="sp"></span><button onclick="closeM()">Annuler</button><button class="pri" onclick="save()">Enregistrer</button></div>
</div></div>
<script>
const $=s=>document.querySelector(s),pad=n=>String(n).padStart(2,"0");
const iso=d=>d.getFullYear()+"-"+pad(d.getMonth()+1)+"-"+pad(d.getDate());
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const api=async(m,u,b)=>(await fetch(u,{method:m,headers:{"Content-Type":"application/json"},body:b?JSON.stringify(b):undefined})).json();
const COL=["#039be5","#33b679","#e67c73","#f6bf26","#8e24aa","#616161"],DEF="Mes tâches";
let view=localStorage.v||"week",cur=new Date(),E=[],T=[],lst=DEF,xl=JSON.parse(localStorage.xl||"[]"),ed=null,fc=COL[0];
const add=(d,n)=>{const x=new Date(d);x.setDate(x.getDate()+n);return x},ws=d=>add(d,-((d.getDay()+6)%7));
const fr=(d,o)=>d.toLocaleDateString("fr-FR",o),D=k=>new Date(k+"T12:00");
const chip=e=>`<div class="chip" style="--c:${e.color||COL[0]}" onclick="event.stopPropagation();edit(${e.id})">${e.time&&!+e.allday?e.time+" ":""}${esc(e.title)}</div>`;
const tch=k=>T.filter(t=>t.due==k&&!+t.done).map(t=>`<div class="chip t" title="Marquer comme terminée" onclick="event.stopPropagation();tog(${t.id},1)">☐ ${esc(t.title)}</div>`).join("");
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
   return `<div class="ev" style="top:${(h+m/60)*48}px;height:${Math.max(22,(h2+m2/60-h-m/60)*48)}px;--c:${e.color||COL[0]}" onclick="edit(${e.id})"><b>${esc(e.title)}</b><br><small>${e.time}${e.end?" – "+e.end:""}</small></div>`}).join("");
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
 $("#f_s").value=e.time||"";$("#f_e").value=e.end||"";$("#f_n").value=e.note||"";colors();tm();$("#f_x").style.display=ed?"":"none";$("#md").classList.remove("hide");$("#f_t").focus()}
const closeM=()=>$("#md").classList.add("hide");
async function save(){const a=$("#f_a").checked?1:0,b={title:$("#f_t").value.trim()||"(Sans titre)",date:$("#f_d").value,time:a?"":$("#f_s").value,end:a?"":$("#f_e").value,allday:a,color:fc,note:$("#f_n").value};
 if(!b.date)return;await api(ed?"PUT":"POST","/api/events"+(ed?"/"+ed:""),b);closeM();load()}
async function delEv(){await api("DELETE","/api/events/"+ed);closeM();load()}
/* ---- tâches ---- */
const lists=()=>[...new Set([DEF,...xl,...T.map(t=>t.list||DEF)])];
function drawTasks(){const td=iso(new Date()),all=T.filter(t=>lst=="★"?+t.starred:(t.list||DEF)==lst),
 open=all.filter(t=>!+t.done).sort((x,y)=>(x.due||"9").localeCompare(y.due||"9")||x.id-y.id),done=all.filter(t=>+t.done);
 const row=t=>`<div class="tk ${+t.done?"dn":""}"><input type="checkbox" ${+t.done?"checked":""} onchange="tog(${t.id},this.checked?1:0)"><div class="tt" ondblclick="ren(${t.id})" title="Double-clic : renommer"><span>${esc(t.title)}</span>${t.due?`<em class="${!+t.done&&t.due<td?"late":""}">${fr(D(t.due),{day:"numeric",month:"short"})}</em>`:""}</div><button class="x ${+t.starred?"st":""}" onclick="star(${t.id},${+t.starred?0:1})">★</button><button class="x" onclick="delT(${t.id})">✕</button></div>`;
 const keep=$("#nt")?$("#nt").value:"";
 $("#tasks").innerHTML=`<h3 style="margin:0 0 8px">Tâches</h3><div class="tabs">`+["★",...lists()].map(l=>`<button class="${l==lst?"on":""}" data-l="${esc(l)}" onclick="lst=this.dataset.l;drawTasks()">${l=="★"?"★ Favoris":esc(l)}</button>`).join("")+`<button onclick="newL()">+</button></div>
 <div class="addt"><input id="nt" placeholder="Ajouter une tâche" onkeydown="if(event.key=='Enter')addT()"><input id="nd" type="date"></div>`+(open.map(row).join("")||"<p class='mut'>Aucune tâche</p>")+(done.length?`<details><summary>Terminées (${done.length})</summary>${done.map(row).join("")}</details>`:"");
 $("#nt").value=keep}
async function addT(){const t=$("#nt").value.trim();if(!t)return;await api("POST","/api/todos",{title:t,due:$("#nd").value,list:lst=="★"?DEF:lst,starred:lst=="★"?1:0});$("#nt").value="";load()}
const tog=async(i,v)=>{await api("PUT","/api/todos/"+i,{done:v});load()},star=async(i,v)=>{await api("PUT","/api/todos/"+i,{starred:v});load()},delT=async i=>{await api("DELETE","/api/todos/"+i);load()};
async function ren(i){const n=prompt("Renommer la tâche",T.find(x=>x.id==i).title);if(n){await api("PUT","/api/todos/"+i,{title:n});load()}}
function newL(){const n=(prompt("Nom de la nouvelle liste")||"").trim();if(n){xl.push(n);localStorage.xl=JSON.stringify(xl);lst=n;drawTasks()}}
async function load(){E=await api("GET","/api/events");T=await api("GET","/api/todos");render()}
document.addEventListener("keydown",e=>{if(e.key=="Escape")closeM();if(e.key=="Enter"&&e.target.id=="f_t")save()});
if(innerWidth<900)$("#app").classList.add("nt");
load();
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
        if not self.authed(): return
        if m == "GET" and self.path in ("/", "/index.html"):
            return self.out(PAGE.encode(), ctype="text/html")
        r = re.fullmatch(r"/api/(events|todos)(?:/(\d+))?", self.path)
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

    def do_GET(self): self.handle_any("GET")
    def do_POST(self): self.handle_any("POST")
    def do_PUT(self): self.handle_any("PUT")
    def do_PATCH(self): self.handle_any("PATCH")
    def do_DELETE(self): self.handle_any("DELETE")

if __name__ == "__main__":
    print(f"Agenda dispo sur http://0.0.0.0:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
