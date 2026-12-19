#!/usr/bin/env python3
"""Agenda + To-do list web. Aucune dépendance (Python 3 standard)."""
import base64, json, os, re, sqlite3, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", 8080))
DB = os.environ.get("DB_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.db"))
PASSWORD = os.environ.get("AGENDA_PASSWORD", "")  # vide = pas de mot de passe
lock = threading.Lock()

def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

with db() as c:
    c.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, title TEXT, date TEXT, time TEXT, note TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS todos(id INTEGER PRIMARY KEY, title TEXT, due TEXT, done INTEGER DEFAULT 0)")

PAGE = r"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Agenda & To-do</title>
<style>
:root{--bg:#0f1419;--card:#1a212b;--line:#2a3441;--txt:#e6edf3;--mut:#8b98a8;--acc:#e57000}
*{box-sizing:border-box}body{margin:0;font:15px system-ui,sans-serif;background:var(--bg);color:var(--txt)}
header{display:flex;gap:8px;align-items:center;padding:12px 16px;border-bottom:1px solid var(--line)}
header h1{font-size:17px;margin:0 auto 0 0}
.tab{background:none;border:1px solid var(--line);color:var(--mut);padding:6px 14px;border-radius:8px;cursor:pointer}
.tab.on{background:var(--acc);border-color:var(--acc);color:#fff}
main{max-width:980px;margin:0 auto;padding:16px;display:grid;gap:16px;grid-template-columns:1fr 1fr}
@media(max-width:760px){main{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px}
.nav{display:flex;align-items:center;justify-content:space-between;margin-bottom:10px}
.nav button,.add button{background:var(--acc);color:#fff;border:0;border-radius:8px;padding:6px 12px;cursor:pointer}
.grid{display:grid;grid-template-columns:repeat(7,1fr);gap:4px;text-align:center}
.dow{color:var(--mut);font-size:12px}
.d{padding:8px 0;border-radius:8px;cursor:pointer;position:relative}
.d:hover{background:var(--line)}.d.sel{outline:2px solid var(--acc)}.d.today{color:var(--acc);font-weight:700}
.d.has::after{content:"";position:absolute;bottom:3px;left:50%;width:5px;height:5px;margin-left:-2px;border-radius:50%;background:var(--acc)}
.add{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0}
input{background:var(--bg);border:1px solid var(--line);color:var(--txt);padding:7px 9px;border-radius:8px;flex:1;min-width:90px}
.it{display:flex;align-items:center;gap:8px;padding:8px 0;border-bottom:1px solid var(--line)}
.it span{flex:1}.it small{color:var(--mut)}.it.done span{text-decoration:line-through;color:var(--mut)}
.x{background:none;border:0;color:var(--mut);cursor:pointer;font-size:16px}.x:hover{color:#f55}
h2{font-size:15px;margin:0 0 6px}.late{color:#f55}
.hide{display:none}
</style></head><body>
<header><h1>📅 Agenda & To-do</h1>
<button class="tab on" data-t="all" onclick="tab(this)">Tout</button>
<button class="tab" data-t="ag" onclick="tab(this)">Agenda</button>
<button class="tab" data-t="td" onclick="tab(this)">Tâches</button></header>
<main>
<section class="card" id="ag">
 <div class="nav"><button onclick="mv(-1)">‹</button><b id="mon"></b><button onclick="mv(1)">›</button></div>
 <div class="grid" id="cal"></div>
 <h2 id="seltxt" style="margin-top:14px"></h2>
 <div class="add"><input id="et" placeholder="Nouvel évènement"><input id="eh" type="time" style="max-width:110px"><button onclick="addE()">Ajouter</button></div>
 <div id="ev"></div>
</section>
<section class="card" id="td">
 <h2>Liste de tâches</h2>
 <div class="add"><input id="tt" placeholder="Nouvelle tâche" onkeydown="if(event.key=='Enter')addT()"><input id="td_" type="date" style="max-width:150px"><button onclick="addT()">Ajouter</button></div>
 <div id="tl"></div>
</section>
</main>
<script>
const $=id=>document.getElementById(id);
const iso=d=>d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");
const api=async(m,u,b)=>{const r=await fetch(u,{method:m,headers:{"Content-Type":"application/json"},body:b?JSON.stringify(b):undefined});return r.json()};
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let cur=new Date(),sel=iso(new Date()),E=[],T=[];
cur.setDate(1);
function tab(b){document.querySelectorAll(".tab").forEach(x=>x.classList.toggle("on",x==b));
 const t=b.dataset.t;$("ag").classList.toggle("hide",t=="td");$("td").classList.toggle("hide",t=="ag");}
function mv(n){cur.setMonth(cur.getMonth()+n);drawCal()}
function drawCal(){
 $("mon").textContent=cur.toLocaleDateString("fr-FR",{month:"long",year:"numeric"});
 let h=["L","M","M","J","V","S","D"].map(x=>`<div class="dow">${x}</div>`).join("");
 const off=(cur.getDay()+6)%7,n=new Date(cur.getFullYear(),cur.getMonth()+1,0).getDate();
 for(let i=0;i<off;i++)h+="<div></div>";
 for(let d=1;d<=n;d++){const k=iso(new Date(cur.getFullYear(),cur.getMonth(),d));
  h+=`<div class="d ${k==sel?"sel":""} ${k==iso(new Date())?"today":""} ${E.some(e=>e.date==k)?"has":""}" onclick="sel='${k}';draw()">${d}</div>`}
 $("cal").innerHTML=h;
 $("seltxt").textContent=new Date(sel+"T12:00").toLocaleDateString("fr-FR",{weekday:"long",day:"numeric",month:"long"});
 const L=E.filter(e=>e.date==sel).sort((a,b)=>(a.time||"").localeCompare(b.time||""));
 $("ev").innerHTML=L.length?L.map(e=>`<div class="it"><small>${e.time||"--:--"}</small><span>${esc(e.title)}</span><button class="x" onclick="delE(${e.id})">✕</button></div>`).join(""):"<small>Rien de prévu.</small>";
}
function drawT(){const today=iso(new Date());
 $("tl").innerHTML=T.length?T.map(t=>`<div class="it ${t.done?"done":""}"><input type="checkbox" style="flex:0" ${t.done?"checked":""} onchange="tog(${t.id},this.checked)"><span>${esc(t.title)}</span>${t.due?`<small class="${!t.done&&t.due<today?"late":""}">${t.due}</small>`:""}<button class="x" onclick="delT(${t.id})">✕</button></div>`).join(""):"<small>Aucune tâche.</small>"}
function draw(){drawCal();drawT()}
async function load(){E=await api("GET","/api/events");T=await api("GET","/api/todos");draw()}
async function addE(){const t=$("et").value.trim();if(!t)return;await api("POST","/api/events",{title:t,date:sel,time:$("eh").value});$("et").value="";load()}
async function delE(i){await api("DELETE","/api/events/"+i);load()}
async function addT(){const t=$("tt").value.trim();if(!t)return;await api("POST","/api/todos",{title:t,due:$("td_").value});$("tt").value="";$("td_").value="";load()}
async function tog(i,v){await api("PATCH","/api/todos/"+i,{done:v?1:0});load()}
async function delT(i){await api("DELETE","/api/todos/"+i);load()}
$("et").addEventListener("keydown",e=>{if(e.key=="Enter")addE()});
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
        with lock, db() as c:
            if m == "GET" and not i:
                return self.out([dict(x) for x in c.execute(f"SELECT * FROM {tbl} ORDER BY id")])
            if m == "POST" and tbl == "events":
                c.execute("INSERT INTO events(title,date,time,note) VALUES(?,?,?,?)",
                          (b.get("title", ""), b.get("date", ""), b.get("time", ""), b.get("note", "")))
            elif m == "POST":
                c.execute("INSERT INTO todos(title,due) VALUES(?,?)", (b.get("title", ""), b.get("due", "")))
            elif m == "PATCH" and tbl == "todos" and i:
                c.execute("UPDATE todos SET done=? WHERE id=?", (int(b.get("done", 0)), i))
            elif m == "DELETE" and i:
                c.execute(f"DELETE FROM {tbl} WHERE id=?", (i,))
            else:
                return self.out({"error": "bad request"}, 400)
        self.out({"ok": True})

    def do_GET(self): self.handle_any("GET")
    def do_POST(self): self.handle_any("POST")
    def do_PATCH(self): self.handle_any("PATCH")
    def do_DELETE(self): self.handle_any("DELETE")

if __name__ == "__main__":
    print(f"Agenda dispo sur http://0.0.0.0:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
