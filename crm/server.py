"""Susiddushka CRM: isolated, password-protected draft workspace.
Orders are locked unless explicitly enabled with persistent storage.
Run behind HTTPS; never commit shop.db, credentials or personal data.
"""
import contextlib, decimal, hashlib, base64, hmac, json, os, re, secrets, sqlite3, threading, time, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from http.cookies import SimpleCookie, CookieError
from pathlib import Path

HERE=Path(__file__).resolve().parent
CATALOG=Path(os.environ.get("CATALOG_PATH",str(HERE.parent/"full-catalog.json")))
DB=Path(os.environ.get("DB_PATH",str(HERE/"shop.db")))
USERNAME=os.environ.get("ADMIN_USERNAME","admin")
PASSWORD=os.environ.get("ADMIN_PASSWORD","")
LOCAL=os.environ.get("LOCAL")=="1"
ORDERS_ENABLED=os.environ.get("ENABLE_ORDER_INTAKE")=="1" and os.environ.get("PERSISTENT_STORAGE_CONFIRMED")=="1"
ORIGIN=os.environ.get("PUBLIC_ORIGIN","").rstrip("/")
SITE="https://oficeit-pixel.github.io/susiddushka-ua/"
STATUS=["supplier_available","unavailable","review","unknown"]
ORDER_STATUS=["new","confirmed","packed","shipped","delivered","cancelled"]
SKURE=re.compile(r"SD-[A-Z]+-\d+")
SESSIONS={}; HITS={}; LOCK=threading.Lock()

@contextlib.contextmanager
def db():
    c=sqlite3.connect(DB,timeout=10)
    c.row_factory=sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        with c: yield c
    finally: c.close()

def init():
    if not CATALOG.is_file(): raise RuntimeError("Catalog missing")
    d=json.loads(CATALOG.read_text(encoding="utf-8"))
    products=d["products"]
    if len({p["sku"] for p in products})!=len(products): raise RuntimeError("Duplicate SKU")
    DB.parent.mkdir(parents=True,exist_ok=True)
    with db() as c:
        c.executescript("""
        create table if not exists products(sku text primary key,title text not null,category text not null,price int not null,status text not null,hidden int not null default 0,data text not null);
        create table if not exists orders(id integer primary key,created text default current_timestamp,name text,phone text,delivery text,address text,status text default 'new',ttn text default '',total int,items text);
        create table if not exists notes(id integer primary key,order_id int references orders(id),created text default current_timestamp,channel text,text text);
        create table if not exists settings(key text primary key,value text);
        create table if not exists audit(id integer primary key,created text default current_timestamp,action text,object text,detail text);
        """)
        for p in products:
            c.execute("insert or ignore into products(sku,title,category,price,status,data) values(?,?,?,?,?,?)",(p["sku"],p["title"],p["category"],int(p["price_cents"]),p["status"],json.dumps(p,ensure_ascii=False)))
        c.execute("insert or ignore into settings values('orders_open','0')")
        if not ORDERS_ENABLED:c.execute("update settings set value='0' where key='orders_open'")

def rows(sql,args=()):
    with db() as c:return [dict(r) for r in c.execute(sql,args)]
def settings():
    s={x["key"]:x["value"] for x in rows("select * from settings")}
    s["orders_open"]="1" if ORDERS_ENABLED and s.get("orders_open")=="1" else "0"
    return s
def audit(c,action,obj,detail):
    c.execute("insert into audit(action,object,detail) values(?,?,?)",(action,str(obj)[:180],json.dumps(detail,ensure_ascii=False)[:2000]))

def cents(x):
    try:
        v=decimal.Decimal(str(x))
        if not v.is_finite() or not decimal.Decimal("0.01")<=v<=decimal.Decimal("10000000"): raise ValueError()
        return int((v*100).quantize(decimal.Decimal("1"),rounding=decimal.ROUND_HALF_UP))
    except (decimal.InvalidOperation,ValueError):raise ValueError("Некоректна ціна")
def require_text(x,n):
    if not isinstance(x,str) or not (1<=len(x.strip())<=n):raise ValueError("Перевірте введені дані")
    return x.strip()
def create_order(b):
    if not ORDERS_ENABLED or settings()["orders_open"]!="1":raise ValueError("Замовлення ще не приймаються")
    if b.get("consent") is not True:raise ValueError("Підтвердьте згоду")
    name=require_text(b.get("name"),120);phone=require_text(b.get("phone"),25);address=require_text(b.get("address"),200)
    if not re.fullmatch(r"\+?[\d ()-]{9,25}",phone) or not 9<=len(re.sub(r"\D","",phone))<=15:raise ValueError("Перевірте телефон")
    delivery=b.get("delivery")
    if delivery not in ("nova_poshta","ukrposhta","courier","pickup"):raise ValueError("Оберіть доставку")
    raw=b.get("items")
    if not isinstance(raw,list) or not 1<=len(raw)<=100:raise ValueError("Кошик порожній або завеликий")
    items=[];total=0;seen=set()
    with db() as c:
        for z in raw:
            if not isinstance(z,dict) or not isinstance(z.get("sku"),str) or not SKURE.fullmatch(z["sku"]) or type(z.get("qty")) is not int or not 1<=z["qty"]<=99 or z["sku"] in seen:raise ValueError("Перевірте товари й кількість")
            seen.add(z["sku"]);r=c.execute("select sku,title,price from products where sku=? and hidden=0 and status='available'",(z["sku"],)).fetchone()
            if not r:raise ValueError("Товар недоступний")
            items.append({**dict(r),"qty":z["qty"]});total+=r["price"]*z["qty"]
        # No automatic external message or payment.
        oid=c.execute("insert into orders(name,phone,delivery,address,total,items) values(?,?,?,?,?,?)",(name,phone,delivery,address,total,json.dumps(items,ensure_ascii=False))).lastrowid
        audit(c,"order_created",oid,{"count":len(items)})
    return {"id":oid,"total":total}

class H(BaseHTTPRequestHandler):
    def log_message(self,fmt,*args): return # no PII/query/body logging
    def send(self,data,code=200,ctype="application/json",cookie=None,extra=None):
        body=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type",ctype+"; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Robots-Tag","noindex, nofollow")
        if ctype=="text/html":
            scripts=re.findall(rb"<script>(.*?)</script>",body,re.S)
            hashes=" ".join("'sha256-"+base64.b64encode(hashlib.sha256(x).digest()).decode()+"'" for x in scripts)
            self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; script-src "+hashes+"; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        if cookie:self.send_header("Set-Cookie",cookie)
        for k,v in (extra or {}).items():self.send_header(k,v)
        self.end_headers();self.wfile.write(body)
    def sid(self):
        try:m=SimpleCookie(self.headers.get("Cookie","")).get("sid");return m.value if m else None
        except CookieError:return None
    def authed(self):
        with LOCK:return SESSIONS.get(self.sid(),0)>time.time()
    def limited(self,kind,n):
        # no trust in spoofable X-Forwarded-For; deploy behind proxy with its own rate limits
        key=(kind,self.client_address[0]);now=time.time()
        with LOCK:
            for k in list(HITS):
                HITS[k]=[t for t in HITS[k] if now-t<600]
                if not HITS[k]:del HITS[k]
            hits=HITS.setdefault(key,[])
            if len(hits)>=n:return True
            hits.append(now);return False
    def originok(self):
        origin=self.headers.get("Origin")
        if not origin:return self.headers.get("Sec-Fetch-Site") not in ("cross-site",)
        allowed=[ORIGIN] if ORIGIN else []
        if LOCAL:allowed+=["http://localhost:"+str(self.server.server_port),"http://127.0.0.1:"+str(self.server.server_port)]
        return origin in allowed or origin=="https://"+self.headers.get("Host","")
    def cookie(self,sid,maxage=43200):
        return f"sid={sid}; Max-Age={maxage}; HttpOnly; SameSite=Strict; Path=/"+("" if LOCAL else "; Secure")
    def do_GET(self):
        u=urllib.parse.urlparse(self.path);q=dict(urllib.parse.parse_qsl(u.query))
        if u.path in ("/admin","/admin/"):return self.send((HERE/"admin.html").read_bytes(),ctype="text/html")
        if u.path=="/health":return self.send({"ok":True,"mode":"informational" if not ORDERS_ENABLED else "configured","orders_open":settings()["orders_open"]=="1"})
        if u.path=="/":
            if ORDERS_ENABLED and settings()["orders_open"]=="1":return self.send((HERE/"order.html").read_bytes(),ctype="text/html")
            return self.send(b"",302,extra={"Location":SITE})
        if u.path=="/api/products" and not self.authed() and ORDERS_ENABLED and settings()["orders_open"]=="1":
            like="%"+q.get("q","")[:120]+"%"
            return self.send(rows("select sku,title,category,price from products where hidden=0 and status='available' and (title like ? or sku like ?) order by title limit 50",(like,like)))
        if not self.authed():return self.send({"error":"Потрібен вхід"},401)
        if u.path=="/api/products":
            like="%"+q.get("q","")[:120]+"%"
            return self.send(rows("select sku,title,category,price,status,hidden from products where (title like ? or sku like ?) order by title limit 50",(like,like)))
        if u.path=="/api/orders":
            orders=rows("select * from orders order by id desc limit 200")
            for x in orders:x["items"]=json.loads(x["items"]);x["notes"]=rows("select * from notes where order_id=? order by id",(x["id"],))
            return self.send(orders)
        if u.path=="/api/meta":
            return self.send({"categories":[r["category"] for r in rows("select distinct category from products order by category")],"settings":settings(),"orders_enabled":ORDERS_ENABLED,"product_count":rows("select count(*) n from products")[0]["n"],"customers":rows("select phone,max(name) name,count(*) orders,sum(case when status='delivered' then total else 0 end) paid from orders group by phone order by orders desc limit 200")})
        if u.path=="/api/audit":return self.send(rows("select * from audit order by id desc limit 100"))
        if u.path=="/api/export":
            source=json.loads(CATALOG.read_text(encoding="utf-8"))
            by={r["sku"]:r for r in rows("select * from products")}
            out=[]
            for p in source["products"]:
                r=by.get(p["sku"])
                if r:
                    p=dict(p,title=r["title"],price_cents=r["price"],status=("supplier_available" if r["status"]=="available" else r["status"]))
                    if r["hidden"]:p["hidden_draft"]=True
                out.append(p)
            source["products"]=out
            source["count"]=len(out)
            # preserve asof and patrik_count; export only as draft for manual review, never live.
            return self.send(source,extra={"Content-Disposition":"attachment; filename=full-catalog.draft.json"})
        self.send({"error":"Не знайдено"},404)
    def do_POST(self):
        try:
            if not self.originok():return self.send({"error":"Недозволене джерело"},403)
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=50000 or not self.headers.get("Content-Type","").startswith("application/json"):return self.send({"error":"Некоректний запит"},400)
            b=json.loads(self.rfile.read(n))
            if not isinstance(b,dict):raise ValueError("Некоректний запит")
            p=urllib.parse.urlparse(self.path).path
            if p=="/api/login":
                if self.limited("login",10):return self.send({"error":"Забагато спроб"},429)
                user_ok=hmac.compare_digest(str(b.get("username","")).encode(),USERNAME.encode())
                pass_ok=hmac.compare_digest(str(b.get("password","")).encode(),PASSWORD.encode())
                if not (user_ok and pass_ok):return self.send({"error":"Невірний логін або пароль"},401)
                sid=secrets.token_urlsafe(32)
                with LOCK:
                    now=time.time()
                    for k in list(SESSIONS):
                        if SESSIONS[k]<=now:del SESSIONS[k]
                    SESSIONS[sid]=now+43200
                return self.send({"ok":True},cookie=self.cookie(sid))
            if p=="/api/order":
                if not ORDERS_ENABLED:return self.send({"error":"Замовлення ще не приймаються"},403)
                if self.limited("order",5):return self.send({"error":"Зачекайте кілька хвилин"},429)
                return self.send(create_order(b))
            if not self.authed():return self.send({"error":"Потрібен вхід"},401)
            if p=="/api/logout":
                with LOCK:SESSIONS.pop(self.sid(),None)
                return self.send({"ok":True},cookie=self.cookie("",0))
            with db() as c:
                if p=="/api/product":
                    sku=require_text(b.get("sku"),40);price=cents(b.get("price"));status=b.get("status");hidden=b.get("hidden")
                    if status not in STATUS+(["available"] if ORDERS_ENABLED else []) or type(hidden) is not bool:raise ValueError("Невірний статус")
                    r=c.execute("select price,status,hidden from products where sku=?",(sku,)).fetchone()
                    if not r:return self.send({"error":"SKU не знайдено"},404)
                    c.execute("update products set price=?,status=?,hidden=? where sku=?",(price,status,int(hidden),sku))
                    audit(c,"product_draft",sku,{"before":dict(r),"after":{"price":price,"status":status,"hidden":hidden}})
                elif p=="/api/bulk":
                    cat=require_text(b.get("category"),140)
                    try:pct=decimal.Decimal(str(b.get("percent")))
                    except decimal.InvalidOperation:raise ValueError("Некоректний відсоток")
                    if not pct.is_finite() or not -50<=pct<=100:raise ValueError("Відсоток від -50 до 100")
                    if b.get("confirmed") is not True:raise ValueError("Підтвердьте зміну категорії")
                    goods=c.execute("select sku,price from products where category=?",(cat,)).fetchall()
                    if not goods:raise ValueError("Категорію не знайдено")
                    for x in goods:
                        v=max(1,int((decimal.Decimal(x["price"])*(1+pct/100)).quantize(decimal.Decimal("1"),rounding=decimal.ROUND_HALF_UP)))
                        if v>1000000000:raise ValueError("Ціна перевищує допустиму межу")
                        c.execute("update products set price=? where sku=?",(v,x["sku"]))
                    audit(c,"bulk_draft",cat,{"percent":str(pct),"count":len(goods)})
                    return self.send({"changed":len(goods)})
                elif p=="/api/status":
                    if b.get("status") not in ORDER_STATUS or type(b.get("id")) is not int:raise ValueError("Невірний статус")
                    n=c.execute("update orders set status=?,ttn=? where id=?",(b["status"],str(b.get("ttn",""))[:40],b["id"])).rowcount
                    if not n:return self.send({"error":"Замовлення не знайдено"},404)
                    c.execute("insert into notes(order_id,channel,text) values(?,'система',?)",(b["id"],"Статус: "+b["status"]))
                    audit(c,"order_status",b["id"],{"status":b["status"]})
                elif p=="/api/note":
                    if type(b.get("id")) is not int or not c.execute("select 1 from orders where id=?",(b["id"],)).fetchone():return self.send({"error":"Замовлення не знайдено"},404)
                    channel=require_text(b.get("channel"),20);note=require_text(b.get("text"),1000)
                    c.execute("insert into notes(order_id,channel,text) values(?,?,?)",(b["id"],channel,note));audit(c,"order_note",b["id"],{"channel":channel})
                elif p=="/api/settings":
                    if b.get("orders_open")=="1" and not ORDERS_ENABLED:return self.send({"error":"Прийом замовлень заблоковано до окремого запуску"},403)
                    for k in ("orders_open","banner"):
                        if k in b:
                            val=str(b[k])[:300]
                            if k=="orders_open" and val not in ("0","1"):raise ValueError("Невірні налаштування")
                            c.execute("insert or replace into settings values(?,?)",(k,val))
                    audit(c,"settings_draft","settings",{"orders_open":b.get("orders_open")})
                else:return self.send({"error":"Не знайдено"},404)
            return self.send({"ok":True})
        except (ValueError,KeyError,TypeError,decimal.InvalidOperation,OverflowError):return self.send({"error":"Перевірте введені дані"},400)
        except sqlite3.Error:return self.send({"error":"Помилка сховища"},500)

if __name__=="__main__":
    if not USERNAME.strip() or len(USERNAME)>120:raise SystemExit("Задайте коректний ADMIN_USERNAME")
    if len(PASSWORD)<16:raise SystemExit("Задайте ADMIN_PASSWORD (мінімум 16 символів)")
    if not LOCAL and not ORIGIN.startswith("https://"):raise SystemExit("Задайте PUBLIC_ORIGIN HTTPS")
    if ORDERS_ENABLED and not os.environ.get("DB_PATH"):raise SystemExit("Для замовлень потрібен окремий постійний DB_PATH")
    init()
    ThreadingHTTPServer((os.environ.get("HOST","127.0.0.1"),int(os.environ.get("PORT","8000"))),H).serve_forever()
