"""Check the real HTTPS subscription URLs, not merely the deployed home page."""
import argparse
import hashlib
import time
import requests
from _common import DIST_DIR, load_json
from icalendar import Calendar

def check(retries=3):
    catalog=load_json(DIST_DIR/"catalog.json")
    # Include the four pre-existing 2026 URLs as well as every stable feed.
    urls=[]
    for f,x in catalog["feeds"].items():
        for u in (x["url"],x["raw_url"]):
            urls.append((u,x["sha256"],x["count"]))
            if f in ("china-calendar","holidays","weekends","traditional-festivals"):
                urls.append((u.replace(".ics","-2026.ics"),x["sha256"],x["count"]))
    def one(u,hash_,count):
        r=requests.get(u,timeout=25,headers={"Accept":"text/calendar,*/*;q=0.5","Cache-Control":"no-cache"})
        r.raise_for_status()
        if not r.url.startswith("https://") or hashlib.sha256(r.content).hexdigest()!=hash_:
            raise ValueError("wrong body or version")
        if len(Calendar.from_ical(r.content).walk("VEVENT"))!=count:
            raise ValueError("unexpected event count")
        ct=r.headers.get("Content-Type","")
        if "text/html" in ct: raise ValueError("HTML instead of calendar")
        return ct
    from concurrent.futures import ThreadPoolExecutor
    pending=urls
    for attempt in range(retries):
        errors=[]
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures={pool.submit(one,*x):x for x in pending}
            for fut,x in futures.items():
                try: print("[OK]",x[0],fut.result())
                except Exception as exc: print("[FAIL]",x[0],str(exc)); errors.append(x)
        if not errors: return
        pending=errors
        if attempt+1<retries: time.sleep(10)
    raise SystemExit(f"{len(pending)} public subscription URLs failed verification")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--retries",type=int,default=3);check(p.parse_args().retries)
