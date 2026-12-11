"""Conservative candidate discovery. Never publishes dates from a search result."""
import argparse
import json
import re
from html.parser import HTMLParser
from urllib.parse import urljoin,urlparse
import requests
from _common import current_year,registered_years
from fetch_sources import parse_notice_ranges, get_text, SIMPLIFY

INDEXES=("https://www.gov.cn/zhengce/zuixin/index.htm","https://www.gov.cn/zhengce/zhengceku/")
SEARCH="https://sousuo.www.gov.cn/sousuo/search.shtml"

class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.items=[]; self.href=None; self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            self.href=dict(attrs).get("href"); self.parts=[dict(attrs).get("title","")]
    def handle_data(self,data):
        if self.href: self.parts.append(data)
    def handle_endtag(self,tag):
        if tag=="a" and self.href:
            self.items.append((self.href,"".join(self.parts))); self.href=None

def official(url):
    u=urlparse(url)
    return u.scheme=="https" and (u.hostname=="gov.cn" or (u.hostname or "").endswith(".gov.cn"))

def discover(year):
    title=f"国务院办公厅关于{year}年部分节假日安排的通知"
    candidates=set(); ok=0
    for url in (*INDEXES,SEARCH):
        try:
            r=requests.get(url,params={"searchword":title} if url==SEARCH else None,timeout=25)
            r.raise_for_status(); p=Links();p.feed(r.content.decode("utf-8-sig"));ok+=1
            for href,txt in p.items:
                u=urljoin(r.url,href)
                if official(u) and title in re.sub(r"\s+","",txt).translate(SIMPLIFY): candidates.add(u)
        except Exception as exc:
            print(f"::warning::Discovery source unavailable: {url}: {exc}")
    results=[]
    for u in sorted(candidates):
        try:
            txt=get_text(u)
            h,m=parse_notice_ranges(year,txt)
            normalized=txt.translate(SIMPLIFY)
            nums=re.findall(r"国办发明电〔\d{4}〕\d+号",normalized)
            if not nums: raise ValueError("notice number missing")
            results.append({"source":u,"notice_number":nums[0],"holiday_ranges":h,"makeup_workdays":m})
        except Exception as exc: print(f"::warning::Candidate needs manual inspection: {u}: {exc}")
    if not results:
        print(f"::warning::No verified candidate for {year}; not proof of nonpublication (search pages may be dynamic).")
        if not ok: raise SystemExit("No discovery source reachable")
    return results

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--year",type=int);p.add_argument("--output",default="notice-candidates.json");a=p.parse_args()
    y=a.year or current_year()+1
    result=[] if y in registered_years() else discover(y)
    with open(a.output,"w",encoding="utf-8") as f:json.dump({"year":y,"candidates":result},f,ensure_ascii=False,indent=2)
    print(f"review candidates: {len(result)}; never auto-published")
