import os,sys,tempfile,subprocess,time,json,urllib.request,urllib.error,http.cookiejar,hashlib
from pathlib import Path
base=Path.cwd();original=(base/"full-catalog.json").read_bytes();d=json.loads(original);p=d["products"][0];password="qa-"+os.urandom(24).hex()
with tempfile.TemporaryDirectory(dir=base) as td:
 env=dict(os.environ,ADMIN_PASSWORD=password,ADMIN_USERNAME="manager",LOCAL="1",PORT="8789",HOST="127.0.0.1",DB_PATH=td+"/qa.db",CATALOG_PATH=str(base/"full-catalog.json"),ENABLE_ORDER_INTAKE="0",PERSISTENT_STORAGE_CONFIRMED="0")
 proc=subprocess.Popen([sys.executable,"crm/server.py"],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
 try:
  baseurl="http://127.0.0.1:8789";jar=http.cookiejar.CookieJar();op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
  def call(path,b=None,browser=op,origin=None):
   h={"Content-Type":"application/json"}
   if origin:h["Origin"]=origin
   r=urllib.request.Request(baseurl+path,data=None if b is None else json.dumps(b).encode(),headers=h)
   try:
    with browser.open(r,timeout=8) as f:
     body=f.read();return f.status, json.loads(body) if "application/json" in f.headers.get("Content-Type","") else body,f.headers
   except urllib.error.HTTPError as e:return e.code,json.loads(e.read()),e.headers
  for i in range(30):
   try:
    if call("/health")[0]==200:break
   except:time.sleep(.15)
  assert call("/health")[1]=={"ok":True,"mode":"informational","orders_open":False}
  assert call("/admin")[0]==200 and "noindex" in call("/admin")[2]["X-Robots-Tag"]
  for pth in ["/api/products","/api/meta","/api/orders","/api/audit","/api/export"]:assert call(pth)[0]==401,pth
  assert call("/api/order",{"items":[]})[0]==403
  assert call("/api/login",{"username":"manager","password":"wrong"})[0]==401
  assert call("/api/login",{"username":"bad-user","password":password})[0]==401
  assert call("/api/login",{"password":password})[0]==401
  assert call("/api/login",{"username":"manager","password":password},origin="https://evil.example")[0]==403
  code,_,h=call("/api/login",{"username":"manager","password":password});assert code==200 and "HttpOnly" in h["Set-Cookie"] and "SameSite=Strict" in h["Set-Cookie"]
  assert call("/api/meta")[1]["product_count"]==5470
  assert call("/api/orders")[1]==[] and call("/api/meta")[1]["customers"]==[]
  old=call("/api/export")[1];assert old==d
  item=call("/api/products?q="+p["sku"])[1][0];assert item["sku"]==p["sku"]
  assert call("/api/settings",{"orders_open":"1"})[0]==403
  assert call("/api/product",{"sku":p["sku"],"price":"1.99","status":"available","hidden":False})[0]==400
  assert call("/api/product",{"sku":p["sku"],"price":"1.99","status":p["status"],"hidden":False},origin="https://evil.example")[0]==403
  assert call("/api/product",{"sku":p["sku"],"price":"1.99","status":p["status"],"hidden":False})[0]==200
  assert call("/api/products?q="+p["sku"])[1][0]["price"]==199
  exp=call("/api/export")[1];assert exp["count"]==d["count"] and exp["patrik_count"]==d["patrik_count"]
  assert exp["products"][0]["price_cents"]==199 and exp["products"][1:]==d["products"][1:]
  assert call("/api/bulk",{"category":p["category"],"percent":10})[0]==400
  assert call("/api/bulk",{"category":p["category"],"percent":10,"confirmed":True})[1]["changed"]>0
  assert len(call("/api/audit")[1])==2
  assert call("/api/logout",{})[0]==200 and call("/api/meta")[0]==401
  assert (Path("full-catalog.json").read_bytes())==original
  print("PASS: 5470 import, 5 unauth routes denied, password/rate origin rules, draft update/export unchanged other rows, bulk approval, audit, logout, orders locked, source untouched")
 finally:
  proc.terminate();proc.wait(timeout=5)
