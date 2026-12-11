"""Independent strict checks for this project's all-day RFC 5545 ICS subset."""
from __future__ import annotations

import datetime as dt
import hashlib
import re
from collections import Counter
from pathlib import Path

from _common import DATA_DIR, DIST_DIR, load_json, notice_for, registered_years

PREFIXES = ("china-calendar","holidays","weekends","traditional-festivals")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse_ics(path: Path):
    raw=path.read_bytes()
    require(raw.endswith(b"\r\n") and b"\n" not in raw.replace(b"\r\n",b"") and b"\r" not in raw.replace(b"\r\n",b""),f"{path}: CRLF 不正确")
    require(not raw.startswith(b"\xef\xbb\xbf"),f"{path}: unexpected BOM")
    physical=raw[:-2].split(b"\r\n")
    require(all(0<len(line)<=75 for line in physical), f"{path}: physical line length")
    lines=[]
    for line in physical:
        # All physical lines must independently decode, including multibyte characters.
        s=line.decode("utf-8")
        if s.startswith((" ","\t")):
            require(bool(lines), "first line cannot be a continuation")
            lines[-1]+=s[1:]
        else:
            lines.append(s)
    require(lines[0]=="BEGIN:VCALENDAR" and lines[-1]=="END:VCALENDAR",f"{path}: calendar envelope")
    events={}; header={}; event=None
    required={"UID","DTSTAMP","DTSTART;VALUE=DATE","DTEND;VALUE=DATE","SUMMARY","DESCRIPTION","STATUS","TRANSP","CATEGORIES"}
    for line in lines[1:-1]:
        if line=="BEGIN:VEVENT":
            require(event is None,"nested VEVENT"); event={}; continue
        if line=="END:VEVENT":
            require(event is not None and set(event)==required,"incomplete or extra VEVENT properties")
            uid=event["UID"]
            require(uid not in events,"duplicate UID")
            ds=dt.datetime.strptime(event["DTSTART;VALUE=DATE"],"%Y%m%d").date()
            de=dt.datetime.strptime(event["DTEND;VALUE=DATE"],"%Y%m%d").date()
            require(de==ds+dt.timedelta(days=1),"DTEND must be exclusive next day")
            dt.datetime.strptime(event["DTSTAMP"],"%Y%m%dT%H%M%SZ")
            require(event["STATUS"]=="CONFIRMED" and event["TRANSP"]=="TRANSPARENT","event properties")
            for field in ("SUMMARY","DESCRIPTION","CATEGORIES"):
                # This project uses only the RFC TEXT escapes \n, \\, \; and \,.
                require(not re.search(r"\\(?![nN\\;,])|(?<!\\)[;,]",event[field]),f"invalid escape in {field}")
            expect=hashlib.sha1(f'{event["SUMMARY"]}-{ds:%Y%m%d}-{event["CATEGORIES"]}'.encode()).hexdigest()+"@china-calendar"
            require(uid==expect,"UID changed from original algorithm")
            events[uid]=event; event=None; continue
        require(":" in line,"malformed property")
        key,value=line.split(":",1)
        obj=header if event is None else event
        require(key not in obj,"duplicate property")
        obj[key]=value
    require(event is None and header.get("VERSION")=="2.0" and bool(header.get("PRODID")),"calendar metadata")
    return events


def expected_events(year):
    holiday=load_json(DATA_DIR/f"holidays_{year}.json")
    trad=load_json(DATA_DIR/f"traditional_festivals_{year}.json")
    # Build expectations independently of generation and common date helpers.
    h=set(); w=set(); t=set(); makeup=set()
    for r in holiday["holiday_ranges"]:
        start,end=map(dt.date.fromisoformat,(r["start"],r["end"]))
        for i in range((end-start).days+1):
            d=start+dt.timedelta(days=i); h.add((d,r["name"]+"（放假）","Holiday"))
    for r in holiday["makeup_workdays"]:
        d=dt.date.fromisoformat(r["date"]); makeup.add(d); h.add((d,"调休补班","Workday Override"))
    d=dt.date(year,1,1)
    while d.year==year:
        if d.weekday() in (5,6) and d not in makeup:
            w.add((d,"双休（周六）" if d.weekday()==5 else "双休（周日）","Weekend"))
        d+=dt.timedelta(days=1)
    for r in trad["traditional_festivals"]: t.add((dt.date.fromisoformat(r["date"]),r["name"],"Traditional Festival"))
    return {"holidays":h,"weekends":w,"traditional-festivals":t,"china-calendar":h|w|t}


def event_tuples(events):
    return {(dt.datetime.strptime(e["DTSTART;VALUE=DATE"],"%Y%m%d").date(),e["SUMMARY"],e["CATEGORIES"]) for e in events.values()}


def validate_dist(dist=DIST_DIR):
    years=registered_years(); union={p:{} for p in PREFIXES}
    for y in years:
        expected=expected_events(y)
        for p in PREFIXES:
            path=dist/f"archive/{y}/{p}-{y}.ics"
            events=parse_ics(path)
            require(event_tuples(events)==expected[p] and len(events)==len(expected[p]),f"{path}: incorrect events")
            require(all(e["DTSTAMP"]==notice_for(y)["revision_stamp"] for e in events.values()),"revision stamp")
            require(not union[p].keys() & events.keys(),"UID collision across years")
            union[p].update(events)
            if y!=2026:
                require((dist/f"{p}-{y}.ics").read_bytes()==path.read_bytes(),"annual root mismatch")
        counts=Counter(c for _,_,c in expected["china-calendar"])
        print(f"[OK] {y}: {len(expected['china-calendar'])} events; {dict(counts)}")
    for p in PREFIXES:
        path=dist/f"{p}.ics"
        require(parse_ics(path)==union[p],f"{path}: stable feed not the exact union")
        if 2026 in years: require((dist/f"{p}-2026.ics").read_bytes()==path.read_bytes(),"legacy alias mismatch")
    from ios_calendar import validate_extras
    validate_extras(dist)
    print(f"[OK] validated {len(years)*len(PREFIXES)*2+len(PREFIXES)} legacy ICS files and v2.3 catalog")


if __name__=="__main__": validate_dist()
