from __future__ import annotations

import argparse
import datetime as dt
from collections import defaultdict

from _common import DIST_DIR, atomic_write, build_calendar, build_event, expand_holidays, notice_for, registered_years, weekend_map
from validate_sources import validate_year

FEEDS = {"china-calendar":"中国节假日·双休·传统节日", "holidays":"中国节假日与调休", "weekends":"中国双休日", "traditional-festivals":"中国传统节日"}
# Existing 2026 subscriptions must keep working without a URL change.
LEGACY_YEAR = 2026


def events_for(year):
    holidays, trad=validate_year(year)
    stamp=notice_for(year)["revision_stamp"]
    def event(d,summary,description,category):
        return (d,build_event(d,summary,description,category,stamp))
    hd=expand_holidays(holidays)
    md={dt.date.fromisoformat(x["date"]):x["name"] for x in holidays["makeup_workdays"]}
    he=[event(d,f"{name}（放假）",f"{d.isoformat()} {name} 放假安排。","Holiday") for d,name in hd.items()]
    he += [event(d,name,f"{d.isoformat()} 调休补班。","Workday Override") for d,name in md.items()]
    we=[event(d,summary,f"{d.isoformat()} 为双休日。","Weekend") for d,summary in weekend_map(year,set(md)).items()]
    te=[]
    for x in trad["traditional_festivals"]:
        d=dt.date.fromisoformat(x["date"])
        te.append(event(d,x["name"],f"{d.isoformat()} {x['name']}（{x['basis']}）。","Traditional Festival"))
    return {"holidays":he,"weekends":we,"traditional-festivals":te,"china-calendar":he+we+te}


def render(prefix, events, year=None):
    name=(f"{year} " if year else "")+FEEDS[prefix]
    desc=name+("（已排除调休补班）" if prefix=="weekends" else "")
    return build_calendar(name,desc,[s for _,s in sorted(events)]).encode("utf-8")


def generate(year=None, dist=DIST_DIR):
    years=registered_years()
    if not years or (year is not None and year not in years):
        raise ValueError("没有已审核年度数据；禁止发布猜测日历")
    # Always rebuild from ALL registered years; --year never truncates stable feeds.
    by_year={y:events_for(y) for y in years}
    outputs={}
    for prefix in FEEDS:
        stable=render(prefix,[e for y in years for e in by_year[y][prefix]])
        outputs[f"{prefix}.ics"]=stable
        for y in years:
            annual=render(prefix,by_year[y][prefix],y)
            outputs[f"archive/{y}/{prefix}-{y}.ics"]=annual
            outputs[f"{prefix}-{y}.ics"]=stable if y==LEGACY_YEAR else annual
    links="".join(f'<li><a href="{p}.ics">{FEEDS[p]}（长期订阅）</a></li>' for p in FEEDS)
    archives="".join(f'<h3>{y}</h3><ul>'+"".join(f'<li><a href="archive/{y}/{p}-{y}.ics">{FEEDS[p]}</a></li>' for p in FEEDS)+"</ul>" for y in years)
    outputs["index.html"]=(f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>中国订阅日历</title></head><body><h1>中国订阅日历</h1><p>已审核年度：{", ".join(map(str,years))}。长期订阅地址跨年不变；2026 原地址继续提供全部已审核年度。只需订阅综合版或所需拆分版，不要重复订阅。</p><ul>{links}</ul><h2>纯年度归档</h2>{archives}</body></html>\n').encode()
    outputs[".nojekyll"]=b""
    # All input validation and rendering occur before replacing any file.
    for path,data in outputs.items(): atomic_write(dist/path,data)
    from ios_calendar import generate_extras
    generate_extras(dist)
    print(f"[OK] generated calendars for {years}")


def main():
    p=argparse.ArgumentParser(); p.add_argument("--year",type=int,default=None); a=p.parse_args(); generate(a.year)

if __name__=="__main__": main()
