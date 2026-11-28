"""Local read-only resource browser; no remote execution or write endpoints."""
import argparse
import json
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from resourcehub.database.unified import safe_path

HTML="""<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Pokemon Resource Explorer</title>
<style>body{font:15px system-ui;margin:24px;background:#f7f8fa;color:#192334}header{display:flex;gap:10px;align-items:center;flex-wrap:wrap}input,select,button{font:inherit;padding:8px;border:1px solid #b7c1ce;border-radius:5px;background:white}#grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:12px;margin:16px 0}article{background:white;padding:12px;border:1px solid #d5dce4;border-radius:8px;overflow-wrap:anywhere}img{width:100%;height:112px;object-fit:contain;background:#eef1f5}small{color:#526175}#detail{white-space:pre-wrap;overflow-wrap:anywhere}</style>
<h1>Pokemon Resource Explorer</h1><header><select id="game"><option value="">全部来源</option></select><input id="category" placeholder="分类 (pokemon / item)"><input id="q" placeholder="原版路径 / 文件名 / SHA256"><button id="go">查询</button><button id="prev">上一页</button><button id="next">下一页</button><span id="total"></span></header><div id="grid"></div><pre id="detail"></pre>
<script>
let offset=0;const $=x=>document.getElementById(x);async function sources(){const r=await fetch('/sources');for(const s of await r.json()){const o=document.createElement('option');o.value=s.id;o.textContent=s.id+' '+s.version;$('game').append(o)}}async function load(){const p=new URLSearchParams({game:$('game').value,category:$('category').value,q:$('q').value,offset});const r=await fetch('/search?'+p);if(!r.ok){$('total').textContent='查询失败';return}const d=await r.json();$('total').textContent=d.total+' 项 / 第 '+(Math.floor(offset/60)+1)+' 页';$('grid').replaceChildren();for(const a of d.rows){const el=document.createElement('article'),im=document.createElement('img'),name=document.createElement('div'),meta=document.createElement('small');im.loading='lazy';im.src='/image?id='+a.id;name.textContent=a.source_path;meta.textContent=a.source_id+' · '+a.category+' · '+a.status;el.append(im,name,meta);el.onclick=async()=>{$('detail').textContent=JSON.stringify(await (await fetch('/detail?id='+a.id)).json(),null,2)};$('grid').append(el)}$('prev').disabled=offset===0;$('next').disabled=offset+60>=d.total}$('go').onclick=()=>{offset=0;load()};$('prev').onclick=()=>{offset=Math.max(0,offset-60);load()};$('next').onclick=()=>{offset+=60;load()};$('game').onchange=$('go').onclick;sources().then(load);
</script></html>"""

def connect(db):
    c=sqlite3.connect(Path(db).resolve().as_uri()+"?mode=ro",uri=True)
    c.row_factory=sqlite3.Row
    return closing(c)

def search(db,game="",category="",q="",offset=0):
    clauses=[];args=[]
    if game:clauses.append("f.source_id=?");args.append(game)
    if category:clauses.append("f.category=?");args.append(category)
    if q:
        clauses.append("(instr(lower(f.source_path),lower(?))>0 OR instr(f.sha256,?)>0 OR EXISTS (SELECT 1 FROM resource_lookup l WHERE l.file_id=f.id AND l.business_key=?))")
        args.extend([q,q,q])
    where=" WHERE "+" AND ".join(clauses) if clauses else ""
    count=db.execute("SELECT COUNT(*) FROM asset_file f"+where,args).fetchone()[0]
    rows=db.execute("SELECT f.id,f.source_id,f.source_path,f.category,f.usage,f.status,f.sha256 FROM asset_file f"+where+" ORDER BY f.id LIMIT 60 OFFSET ?",[*args,max(0,offset)])
    return {"total":count,"rows":[dict(x) for x in rows]}

def handler(database,root):
    class H(BaseHTTPRequestHandler):
        def send(self,data,mime="application/json"):
            if isinstance(data,(list,dict)):data=json.dumps(data,ensure_ascii=False).encode()
            if isinstance(data,str):data=data.encode()
            self.send_response(200);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(data)));self.send_header("X-Content-Type-Options","nosniff");self.end_headers();self.wfile.write(data)
        def do_GET(self):
            url=urlparse(self.path);q=parse_qs(url.query)
            get=lambda k,d="":q.get(k,[d])[0]
            try:
                if url.path=="/":return self.send(HTML,"text/html; charset=utf-8")
                with connect(database) as db:
                    if url.path=="/sources":return self.send([dict(x) for x in db.execute("SELECT * FROM catalog_source ORDER BY id")])
                    if url.path=="/search":return self.send(search(db,get("game"),get("category"),get("q"),int(get("offset","0"))))
                    if url.path in ("/image","/detail"):
                        row=db.execute("SELECT * FROM asset_file WHERE id=?",(int(get("id")),)).fetchone()
                        if row is None:return self.send_error(404)
                        if url.path=="/detail":
                            return self.send({"asset":dict(row),"mappings":[dict(x) for x in db.execute("SELECT namespace,kind,business_key,variant,status,evidence,metadata FROM resource_lookup WHERE file_id=? ORDER BY id",(row["id"],))]})
                        p=safe_path(root,row["relative_path"])
                        types={".png":"image/png",".gif":"image/gif",".jpg":"image/jpeg",".jpeg":"image/jpeg",".bmp":"image/bmp",".webp":"image/webp",".ico":"image/x-icon"}
                        if p.suffix.lower() not in types or not p.is_file():return self.send_error(404)
                        return self.send(p.read_bytes(),types[p.suffix.lower()])
                self.send_error(404)
            except (ValueError,TypeError,FileNotFoundError):self.send_error(400)
    return H
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--db",required=True,type=Path);p.add_argument("--assets",required=True,type=Path);p.add_argument("--port",type=int,default=8765)
    a=p.parse_args()
    with connect(a.db) as db:assert db.execute("PRAGMA user_version").fetchone()[0]==2
    print("Resource Explorer: http://127.0.0.1:"+str(a.port),flush=True)
    ThreadingHTTPServer(("127.0.0.1",a.port),handler(a.db,a.assets.resolve())).serve_forever()
if __name__=="__main__":main()
