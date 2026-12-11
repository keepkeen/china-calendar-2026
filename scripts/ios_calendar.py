"""Independent, opt-in iOS feeds. Only reviewed snapshots are rendered."""
from __future__ import annotations
import datetime as dt
import hashlib
import html
import json
from collections import defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo

from icalendar import Calendar
from _common import DATA_DIR, DIST_DIR, atomic_write, fold_ics_line, ics_escape, load_json, registered_years, notice_for, uid_for, daterange, expand_holidays
from fetch_sources import build_traditional_festivals
from validate_sources import validate_year

UTC=dt.timezone.utc
CN=ZoneInfo("Asia/Shanghai")
DAY=dt.timedelta(days=1)
STAMP="20261211T000000Z"
BASE="https://keepkeen.github.io/china-calendar-2026/"
RAW="https://raw.githubusercontent.com/keepkeen/china-calendar-2026/main/dist/"
LAW="https://app.www.gov.cn/govdata/gov/202411/12/521605/article.html"
TERM_NAMES="小寒 大寒 立春 雨水 惊蛰 春分 清明 谷雨 立夏 小满 芒种 夏至 小暑 大暑 立秋 处暑 白露 秋分 寒露 霜降 立冬 小雪 大雪 冬至".split()
LUNAR_DAYS="初一 初二 初三 初四 初五 初六 初七 初八 初九 初十 十一 十二 十三 十四 十五 十六 十七 十八 十九 二十 廿一 廿二 廿三 廿四 廿五 廿六 廿七 廿八 廿九 三十".split()
MONTHS="正月 二月 三月 四月 五月 六月 七月 八月 九月 十月 十一月 十二月".split()
# Separate subscriptions are intentional. Keep all four original feeds unchanged.
FEEDS={
 "china-calendar-clean":("中国日历·简洁版","#2C7A7B","同日合并；只含已审核放假年度。与其他中国日历有重叠，勿同时订阅。"),
 "public-holidays":("中国·放假安排","#D92D20","国务院通知的实际放假区间；整段显示，不含普通周末。"),
 "makeup-workdays":("中国·调休补班","#E58B16","仅补班日期，无重复提醒。"),
 "days-off":("中国·实际休息日","#29965A","按标准双休制，放假与周末合并，排除补班。并非所有单位的个人排班。"),
 "ordinary-weekends":("中国·普通周末","#79A64B","排除放假期间与补班日期；配合放假安排订阅。"),
 "statutory-holidays":("中国·法定节假日","#C13C62","全体公民法定假日13天，区别于实际调休放假。"),
 "important-reminders":("中国·假期与补班提醒","#2563EB","中国时间：补班及恢复工作前晚20点，春节国庆出行准备提前14天及1天；提醒依赖客户端。"),
 "festival-reminders":("传统节日·前晚提醒","#C05A94","主要传统节日前晚20点（中国时间）；可选，勿重复添加提醒。"),
 "culture-festivals":("中国·传统节日（历法版）","#8B5CF6","按香港天文台历法，独立于实际放假公告。"),
 "solar-terms":("中国·二十四节气","#0891B2","香港天文台的公历节气日期，无默认提醒。"),
 "lunar-calendar":("中国·每日农历","#64748B","每日农历、干支、闰月；可选，iOS已有内建农历显示。"),
 "observances":("现代节日与纪念日","#DB2777","常见公历纪念日与母亲节父亲节；不等同放假。"),
 "japan-holidays":("日本·国民祝日","#DA477A","日本内阁府已公布的祝日和休日。"),
 "hong-kong-holidays":("香港·公众假期","#B53755","政府宪报公众假期（不重复列常规星期日；不同于雇员法定假日）。"),
 "moon-phases":("天文·月相","#5364A7","USNO的UTC时刻，客户端按所在时区显示。"),
 "astronomy":("天文·日月食与流星雨","#374D83","日月食为NASA公布的UTC日期；流星雨为IMO预报峰值夜晚选录，不保证当地可见。"),
}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def date(s): return dt.date.fromisoformat(s)
def year_days(y): return daterange(f"{y}-01-01",f"{y}-12-31")
def sha(b): return hashlib.sha256(b).hexdigest()
def timestamp(x):
    if isinstance(x,dt.datetime):
        require(x.tzinfo is not None,"naive datetime")
        return x.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    return x.strftime("%Y%m%d")
def at(d,h):
    return dt.datetime.combine(d,dt.time(h),CN).astimezone(UTC)

def event(feed, key, start, summary, description, source, *, end=None, alarm=False, stamp=STAMP):
    timed=isinstance(start,dt.datetime)
    end=end if end is not None else start+(dt.timedelta(minutes=5) if timed else DAY)
    require(type(start)==type(end) and end>start,"invalid event interval")
    require(not alarm or timed,"alarms must have explicit time")
    uid=uid_for(f"ios-v2:{feed}:{key}")
    tag="" if timed else ";VALUE=DATE"
    lines=["BEGIN:VEVENT","UID:"+uid,"DTSTAMP:"+stamp,"LAST-MODIFIED:"+stamp,
           "SEQUENCE:"+str(int(stamp[:8])),
           "DTSTART"+tag+":"+timestamp(start),"DTEND"+tag+":"+timestamp(end),
           "SUMMARY:"+ics_escape(summary),"DESCRIPTION:"+ics_escape(description),
           "STATUS:CONFIRMED","TRANSP:TRANSPARENT","CATEGORIES:"+feed]
    if source:
        require(source.startswith("https://"),"non HTTPS source")
        lines.append("URL:"+source)
    if alarm:
        lines+=["BEGIN:VALARM","ACTION:DISPLAY","TRIGGER:PT0S","DESCRIPTION:"+ics_escape(summary),"END:VALARM"]
    return (timestamp(start),uid,"\r\n".join(lines+["END:VEVENT"]))

def render(feed, events):
    name,color,desc=FEEDS[feed]
    lines=["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//Keepkeen//Calendar v2.3//CN",
           "CALSCALE:GREGORIAN","METHOD:PUBLISH","X-WR-CALNAME:"+ics_escape(name),
           "X-WR-CALDESC:"+ics_escape(desc),"X-WR-TIMEZONE:Asia/Shanghai",
           "X-APPLE-CALENDAR-COLOR:"+color,"X-PUBLISHED-TTL:PT6H",
           "REFRESH-INTERVAL;VALUE=DURATION:PT6H","URL:"+BASE+feed+".ics"]
    lines += [e[2] for e in sorted(events)]+["END:VCALENDAR",""]
    return "\r\n".join(fold_ics_line(line) for line in "\r\n".join(lines).split("\r\n")).encode("utf-8")

def almanac_rows(year, entry):
    starts=[(date(d),m,g) for d,m,g in entry["month_starts"]]
    require(starts==sorted(starts) and starts[0][0]<=dt.date(year,1,1),"month start ordering")
    require(all((b[0]-a[0]).days in (29,30) for a,b in zip(starts,starts[1:])),"lunar month length")
    require(all(m.removeprefix("闰") in MONTHS for _,m,_ in starts),"unknown lunar month")
    for (_,m,g),(_,n,h) in zip(starts,starts[1:]):
        require((n=="闰"+m) or n==MONTHS[(MONTHS.index(m.removeprefix("闰"))+1)%12],"lunar month progression")
        require((h!=g)==(n=="正月"),"Gan-Zhi boundary")
    require([n for _,n in entry["terms"]]==TERM_NAMES,"missing/duplicate solar terms")
    require(all(date(d).year==year and date(d).month==i//2+1 for i,(d,_) in enumerate(entry["terms"])),"solar term date")
    rows=[]; ganzhi={}
    for d in year_days(year):
        s,m,g=max(x for x in starts if x[0]<=d)
        delta=(d-s).days
        require(0<=delta<30,"day outside lunar month")
        rows.append({"Gregorian Date":d.isoformat(),"Lunar month":m,"Lunar Date":LUNAR_DAYS[delta]})
        ganzhi[d]=g
    solar={"solar_term_festivals":[{"date":d,"name":"清明节" if n=="清明" else n,"basis":"二十四节气"} for d,n in entry["terms"] if n in ("清明","冬至")]}
    festivals=build_traditional_festivals(year,rows,solar)["traditional_festivals"]
    if year in registered_years():
        known=validate_year(year)[1]["traditional_festivals"]
        key=lambda x:(x["date"],x["name"])
        require(sorted(festivals,key=key)==sorted(known,key=key),f"{year}: lunar snapshot differs from reviewed festivals")
    return rows,ganzhi,festivals

def build():
    feeds=defaultdict(list); coverage=defaultdict(set)
    def add(f,k,s,n,d,src,*,end=None,alarm=False,stamp=STAMP,year=None):
        feeds[f].append(event(f,k,s,n,d,src,end=end,alarm=alarm,stamp=stamp))
        coverage[f].add(year if year is not None else s.year)
    almanacs=load_json(DATA_DIR/"almanacs.json")
    traditions={}
    for y,entry in sorted(almanacs.items()):
        y=int(y); src=entry["source"]; stamp=entry["revision_stamp"]
        require(src==f"https://www.hko.gov.hk/tc/gts/time/calendar/text/files/T{y}c.txt","unreviewed almanac source")
        rows,ganzhi,fest=almanac_rows(y,entry); traditions[y]=fest
        for r in rows:
            d=date(r["Gregorian Date"]); title=ganzhi[d]+"年"+r["Lunar month"]+r["Lunar Date"]
            add("lunar-calendar",d.isoformat(),d,title,"香港天文台公历农历对照；干支按农历新年换年。",src,stamp=stamp)
        for d,n in entry["terms"]:
            add("solar-terms",d,date(d),n,"香港天文台公布的公历节气日期（香港时间）。",src,stamp=stamp)
        for r in fest:
            d=date(r["date"]); n=r["name"]
            add("culture-festivals",f"{d}:{n}",d,n,r["basis"]+"；不代表放假安排。",src,stamp=stamp)
            if n in {"除夕","春节","元宵节","清明节","端午节","七夕","中秋节","重阳节","冬至"}:
                add("festival-reminders",f"{d}:{n}",at(d-DAY,20),"明天："+n,f"{d} {n}；中国时间前晚20:00。",src,alarm=True,stamp=stamp,year=y)
        for month,day,n in [(2,14,"情人节"),(3,8,"国际妇女节"),(3,12,"植树节"),(4,1,"愚人节"),(5,4,"青年节"),(5,12,"国际护士节"),(6,1,"儿童节"),(7,1,"建党纪念日"),(8,1,"建军节"),(9,10,"教师节"),(10,31,"万圣夜"),(12,24,"平安夜"),(12,25,"圣诞节")]:
            d=dt.date(y,month,day); add("observances",f"{y}:{n}",d,n,"常见公历纪念日；不代表全国放假或个人假期。",None)
        for month,which,n in [(5,2,"母亲节"),(6,3,"父亲节")]:
            first=dt.date(y,month,1); d=first+DAY*((6-first.weekday())%7+7*(which-1))
            add("observances",f"{y}:{n}",d,n,"采用5月第二个、6月第三个星期日的常见习俗。",None)
    confirmed={}
    for y in registered_years():
        holidays,trad=validate_year(y); src=holidays["source"]["url"]; stamp=notice_for(y)["revision_stamp"]
        hd=expand_holidays(holidays)
        md={date(r["date"]) for r in holidays["makeup_workdays"]}
        off={d for d in year_days(y) if d in hd or (d.weekday()>=5 and d not in md)}
        confirmed[y]=(hd,md,off)
        festivals=defaultdict(list)
        for r in trad["traditional_festivals"]: festivals[date(r["date"])].append(r["name"])
        for r in holidays["holiday_ranges"]:
            a,b=date(r["start"]),date(r["end"]); n=r["name"]; duration=(b-a).days+1
            add("public-holidays",f"{y}:{n}",a,n+"放假",f"{a} 至 {b}（含首尾），共{duration}天。国务院通知。",src,end=b+DAY,stamp=stamp)
            if duration>=7:
                for lead,h in [(14,9),(1,20)]:
                    add("important-reminders",f"{y}:{n}:prepare:{lead}",at(a-DAY*lead,h),
                        f"{n}假期还有{lead}天",f"{a} 至 {b} 放假，共{duration}天。出行准备提醒，不是购票发售日期。",src,alarm=True,stamp=stamp,year=y)
            # First scheduled workday after the rest block, not merely range end.
            ret=b+DAY
            while ret.year==y and ret in off: ret+=DAY
            if ret.year==y:
                add("important-reminders",f"{y}:{n}:return",at(ret-DAY,20),
                    f"明天恢复工作：{n}假期结束",f"{ret} 按标准工作制度为工作日，请确认单位实际排班。",src,alarm=True,stamp=stamp,year=y)
        for d in sorted(md):
            add("makeup-workdays",d.isoformat(),d,"调休补班","国务院公布的周末补班。",src,stamp=stamp)
            # If the same date already has a return-to-work alert, keep just one alert.
            add("important-reminders",f"makeup:{d}",at(d-DAY,20),"明天调休补班",f"{d} 为国务院公布的调休补班日。",src,alarm=True,stamp=stamp,year=y)
        for d in year_days(y):
            if d in off:
                add("days-off",str(d),d,(hd[d]+"放假") if d in hd else "双休", "标准双休制下的休息日，已排除补班；以实际单位安排为准。",src,stamp=stamp)
            if d.weekday()>=5 and d not in hd and d not in md:
                add("ordinary-weekends",str(d),d,"周末休息","普通周末，不重复显示法定放假安排或补班。",src,stamp=stamp)
            labels=[]
            if d in hd: labels.append(hd[d]+"放假")
            elif d in md: labels.append("调休补班")
            elif d in off: labels.append("双休")
            labels += [f for f in festivals[d] if f not in (hd.get(d),)]
            if labels: add("china-calendar-clean",str(d),d," · ".join(labels),"同日合并显示；中国官方放假调休及传统节日。",src,stamp=stamp)
        td={r["name"]:date(r["date"]) for r in trad["traditional_festivals"]}
        statutory=[(dt.date(y,1,1),"元旦"),(td["除夕"],"除夕"),*[(td["春节"]+DAY*i,"春节") for i in range(3)],(td["清明节"],"清明节"),(dt.date(y,5,1),"劳动节"),(dt.date(y,5,2),"劳动节"),(td["端午节"],"端午节"),(td["中秋节"],"中秋节"),*[(dt.date(y,10,i),"国庆节") for i in (1,2,3)]]
        require(len({d for d,n in statutory})==13 or len(statutory)==13,"statutory holiday count")
        for d,n in statutory: add("statutory-holidays",f"{d}:{n}",d,n+"（法定）","全体公民的法定假日；实际休假调休以当年通知为准。",LAW,stamp=stamp)
    # Suppress redundant return alarm when the very same evening already warns of makeup.
    rem=feeds["important-reminders"]
    makeup_starts={e[0] for e in rem if "SUMMARY:明天调休补班" in e[2]}
    feeds["important-reminders"]=[e for e in rem if not ("SUMMARY:明天恢复工作" in e[2] and e[0] in makeup_starts)]
    regions=load_json(DATA_DIR/"region_holidays.json")
    for f,years in regions.items():
        require(f in ("japan-holidays","hong-kong-holidays"),"unknown region")
        for y,entry in years.items():
            require(len({d for d,n in entry["dates"]})==len(entry["dates"]) and 15<=len(entry["dates"])<=20,"invalid region dates")
            for d,n in entry["dates"]:
                require(date(d).year==int(y),"region year mismatch")
                add(f,d,date(d),n,FEEDS[f][2],entry["source"])
    astro=load_json(DATA_DIR/"astronomy.json")
    for y,entry in astro["moon"].items():
        require(48<=len(entry["dates"])<=51,"moon phase count")
        times=[dt.datetime.fromisoformat(d.replace("Z","+00:00")) for d,n in entry["dates"]]
        require(times==sorted(set(times)) and all(t.year==int(y) for t in times),"invalid phase date")
        seq=["新月","上弦月","满月","下弦月"]
        for (d,n),(e,m) in zip(entry["dates"],entry["dates"][1:]):
            require(seq[(seq.index(n)+1)%4]==m,"moon phase sequence")
        for (d,n),t in zip(entry["dates"],times):
            add("moon-phases",d,t,n,"USNO公布的UTC月相时刻，自动显示为设备时区。",entry["source"])
    for y,entry in astro["eclipses"].items():
        for d,n in entry["dates"]:
            require(date(d).year==int(y),"eclipse year")
            add("astronomy",f"eclipse:{d}",date(d),n+"（UTC日期）","全球食象日期；不代表当地可见或当地发生时间。",entry["source"])
    entry=astro["meteors"]
    for a,b,n in entry["dates"]:
        add("astronomy",f"meteor:{a}:{n}",date(a),n+"峰值夜（预报）","IMO公布的峰值夜；受天气、光污染、地域及月光影响。",entry["source"],end=date(b)+DAY)
    require(set(feeds)==set(FEEDS),"empty or unexpected feed")
    return feeds,coverage

def parse_and_check(raw, feed):
    require(raw.endswith(b"\r\n") and b"\n" not in raw.replace(b"\r\n",b""),"line endings")
    require(all(0<len(x)<=75 for x in raw[:-2].split(b"\r\n")),"RFC line folding")
    cal=Calendar.from_ical(raw)
    events=cal.walk("VEVENT")
    ids=set()
    require(str(cal["VERSION"])=="2.0" and events,"bad ICS")
    for e in events:
        uid=str(e["UID"]); require(uid not in ids,"duplicate UID"); ids.add(uid)
        start=e.decoded("DTSTART"); end=e.decoded("DTEND")
        require(end>start and type(start)==type(end) and e.get("TRANSP")=="TRANSPARENT","invalid interval/transparency")
        alarms=e.walk("VALARM")
        require(bool(alarms)==(feed in ("important-reminders","festival-reminders")),"unexpected alarm")
        if alarms:
            require(len(alarms)==1 and isinstance(start,dt.datetime) and alarms[0].decoded("TRIGGER")==dt.timedelta(0),"invalid alarm")
    return events

def landing(catalog):
    head='''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>中国日历订阅中心 · v2.3</title><style>
body{font:16px/1.55 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;max-width:860px;margin:28px auto;padding:0 16px;color:CanvasText;background:Canvas}h1{font-size:26px}h2{font-size:19px}.intro{opacity:.85}article{border:1px solid #8885;border-radius:14px;padding:14px;margin:12px 0;overflow-wrap:anywhere}.actions{display:flex;gap:10px;flex-wrap:wrap}button,a.action{font:inherit;padding:9px 13px;border-radius:9px;background:#2563eb;color:white;border:0;text-decoration:none;cursor:pointer}button.alt{background:transparent;border:1px solid #888;color:CanvasText}small{opacity:.8}summary{cursor:pointer}code{font-size:12px}a{color:#3977d7}.dot{display:inline-block;width:11px;height:11px;border-radius:50%;margin-right:8px}</style></head><body>
<h1>中国日历订阅中心 <small>v2.3</small></h1><p class="intro">iPhone / iPad / Mac · 长期 HTTPS 订阅。建议选择简洁版，或者选择放假、补班、普通周末等拆分版。不要重复订阅综合版和拆分版。重要提醒单独订阅；通知是否弹出取决于 Apple 日历设置。</p>
<p><b>订阅失败？</b>优先复制 HTTPS 地址，打开日历 → 添加订阅日历 → 查找，选择 iCloud。若 Pages 不通，复制 Raw 备用地址。普通下载文件不是持续订阅。</p>'''
    cards=[]
    for p in FEEDS:
        item=catalog["feeds"][p]; n,co,desc=FEEDS[p]
        url=BASE+p+".ics"; raw=RAW+p+".ics"
        cards.append(f'<article><h2><span class="dot" style="background:{co}"></span>{html.escape(n)}</h2><p>{html.escape(desc)}</p><small>已覆盖：{", ".join(map(str,item["years"]))} · {item["count"]} 个事件</small><p class="actions"><button data-copy="{url}">复制 HTTPS 订阅</button><a class="action" href="webcal://{url[8:]}">一键订阅</a><button class="alt" data-copy="{raw}">复制 Raw 备用</button></p><details><summary>查看地址 / 下载</summary><p><code>{url}</code></p><p><code>{raw}</code></p><a href="{p}.ics" download>下载 ICS</a></details></article>')
    archive='<h2>兼容旧版及年度归档</h2><p>旧版四个长期入口和2026别名保持原有事件 UID；原订阅无需换地址。</p><ul>'
    for p in ("china-calendar","holidays","weekends","traditional-festivals"):
        archive+=f'<li><a href="{p}.ics">{p}.ics</a> · <a href="{p}-2026.ics">旧2026地址</a></li>'
    archive+="</ul>"
    for y in registered_years():
        archive+=f"<h3>{y}</h3><ul>"+"".join(f'<li><a href="archive/{y}/{p}-{y}.ics">{p}</a></li>' for p in ("china-calendar","holidays","weekends","traditional-festivals"))+"</ul>"
    foot='''<p><a href="catalog.json">数据版本与覆盖年度</a> · <a href="https://github.com/keepkeen/china-calendar-2026">项目源码</a></p><script>
document.querySelectorAll("[data-copy]").forEach(b=>b.addEventListener("click",async()=>{try{await navigator.clipboard.writeText(b.dataset.copy);const old=b.textContent;b.textContent="已复制";setTimeout(()=>b.textContent=old,1600)}catch(e){prompt("复制此 HTTPS 订阅地址",b.dataset.copy)}}));
</script></body></html>'''
    return (head+"".join(cards)+archive+foot+"\n").encode("utf-8")

def generate_extras(dist=DIST_DIR):
    feeds,coverage=build()
    files={}; catalog={"version":"2.3.0","reviewed_holiday_years":registered_years(),"feeds":{}}
    for f in FEEDS:
        raw=render(f,feeds[f]); ev=parse_and_check(raw,f)
        require(len(ev)==len(feeds[f]),"parser event count")
        files[f+".ics"]=raw
        catalog["feeds"][f]={"name":FEEDS[f][0],"years":sorted(coverage[f]),"count":len(ev),"sha256":sha(raw),"url":BASE+f+".ics","raw_url":RAW+f+".ics"}
    # Also verify all historical feeds with a third-party standards parser.
    for f in ("china-calendar","holidays","weekends","traditional-festivals"):
        raw=(dist/(f+".ics")).read_bytes()
        events=Calendar.from_ical(raw).walk("VEVENT")
        require(bool(events),"legacy feed failed third-party parse")
        catalog["feeds"][f]={"name":str(Calendar.from_ical(raw)["X-WR-CALNAME"]),"years":registered_years(),"count":len(events),"sha256":sha(raw),"url":BASE+f+".ics","raw_url":RAW+f+".ics"}
    files["catalog.json"]=(json.dumps(catalog,ensure_ascii=False,indent=2)+"\n").encode()
    files["index.html"]=landing(catalog)
    for path,raw in files.items(): atomic_write(dist/path,raw)
    print(f"[OK] v2.3: {len(FEEDS)} new feeds; {sum(c['count'] for f,c in catalog['feeds'].items() if f in FEEDS)} new-feed events")

def validate_extras(dist=DIST_DIR):
    catalog=load_json(dist/"catalog.json")
    require(catalog["version"]=="2.3.0","catalog version")
    require(set(catalog["feeds"])==set(FEEDS)|{"china-calendar","holidays","weekends","traditional-festivals"},"catalog coverage")
    for f,entry in catalog["feeds"].items():
        raw=(dist/(f+".ics")).read_bytes()
        require(sha(raw)==entry["sha256"],"catalog hash mismatch "+f)
        events=parse_and_check(raw,f) if f in FEEDS else Calendar.from_ical(raw).walk("VEVENT")
        require(len(events)==entry["count"],"catalog count mismatch "+f)

if __name__=="__main__":
    generate_extras()
    validate_extras()
