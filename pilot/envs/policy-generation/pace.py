"""Local, paced pass-through for Google's public Maven Central mirror: at most a few requests a second, and a pause
after HTTP 429 as the server asks. Files are passed on unchanged and kept in a cache folder."""
import http.server,urllib.request,urllib.error,threading,time,sys,os,hashlib
ROOT="https://maven-central.storage-download.googleapis.com/maven2"; CACHE=sys.argv[1]; GAP=float(sys.argv[2]); lock=threading.Lock(); last=[0.0]; n=[0,0]
os.makedirs(CACHE,exist_ok=True)
class H(http.server.BaseHTTPRequestHandler):
    def do_HEAD(s): s.do_GET(True)
    def do_GET(s,head=False):
        f=os.path.join(CACHE,hashlib.sha256(s.path.encode()).hexdigest()); code,body=None,b""
        if os.path.exists(f): code,body=200,open(f,"rb").read()
        elif os.path.exists(f+".404"): code=404
        elif s.path.endswith(".md5"): code=404  # the SHA-1 file is used for the check; saves a request
        while code is None:
            with lock:
                w=last[0]+GAP-time.time()
                if w>0: time.sleep(w)
                last[0]=time.time()
            try:
                body=urllib.request.urlopen(ROOT+s.path,timeout=120).read(); code=200; n[0]+=1
                open(f+".p","wb").write(body); os.replace(f+".p",f)
            except urllib.error.HTTPError as e:
                if e.code==429:
                    n[1]+=1; wait=int(e.headers.get("Retry-After") or 60); print("429 wait",wait,n,flush=True)
                    with lock: time.sleep(min(wait,120))
                else:
                    code=e.code
                    if code==404: open(f+".404","w")
            except Exception as e: print("err",e,flush=True); time.sleep(3)
        s.send_response(code); s.send_header("Content-Length",str(len(body))); s.end_headers()
        if not head: s.wfile.write(body)
        pass
    def log_message(s,*a): pass
http.server.ThreadingHTTPServer(("127.0.0.1",8099),H).serve_forever()
