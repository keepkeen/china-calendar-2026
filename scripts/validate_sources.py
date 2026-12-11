from __future__ import annotations

import argparse
import datetime as dt
from collections import Counter

from _common import DATA_DIR, current_year, daterange, load_json, notice_for, registered_years

REQUIRED_HOLIDAYS = {"元旦", "春节", "清明节", "劳动节", "端午节", "中秋节", "国庆节"}
REQUIRED_FESTIVALS = {"除夕","春节","元宵节","龙抬头","上巳节","端午节","七夕","中元节","中秋节","重阳节","寒衣节","下元节","清明节","冬至"}
OPTIONAL_FESTIVALS = {"腊八节","北方小年"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def date_in_year(value, year):
    d = dt.date.fromisoformat(value)
    require(d.year==year and d.isoformat()==value, f"{value} 不属于 {year} 或非标准日期")
    return d


def validate_data(year, holidays, trad, solar):
    entry=notice_for(year)
    dt.datetime.strptime(entry["revision_stamp"], "%Y%m%dT%H%M%SZ")
    require(all(x["year"]==year for x in (holidays,trad,solar)), "数据年度不一致")
    require(holidays["source"]["url"] in entry["notice_urls"], "未批准的通知来源")
    if "notice_number" in holidays["source"]:
        require(holidays["source"]["notice_number"]==entry["notice_number"], "通知文号不一致")
    ranges=holidays["holiday_ranges"]
    groups=[x["name"].split("、") for x in ranges]
    names=[n for group in groups for n in group]
    require(len(names)==7 and set(names)==REQUIRED_HOLIDAYS, "节日条目必须完整且唯一")
    require(all(len(g)==1 or set(g)=={"国庆节","中秋节"} for g in groups), "未知合并节日")
    require(ranges==entry["holiday_ranges"], "放假日期与已审核官方清单不符")
    holiday_dates=set()
    periods={}
    for item in ranges:
        start,end=(date_in_year(item[k],year) for k in ("start","end"))
        require(start<=end, "放假区间倒置")
        dates=set(daterange(item["start"],item["end"]))
        require(not holiday_dates & dates, "放假区间重叠")
        holiday_dates.update(dates)
        for name in item["name"].split("、"): periods[name]=dates
    makeup=holidays["makeup_workdays"]
    dates=[date_in_year(x["date"],year) for x in makeup]
    require(all(x["name"]=="调休补班" for x in makeup), "补班名称不一致")
    require(sorted(x["date"] for x in makeup)==sorted(entry["makeup_dates"]), "补班日期与已审核官方清单不符")
    require(len(dates)==len(set(dates)) and all(d.weekday()>=5 for d in dates), "补班重复或非周末")
    require(not holiday_dates & set(dates), "放假与补班冲突")
    festivals=trad["traditional_festivals"]
    counts=Counter(x["name"] for x in festivals)
    require(set(counts)<=REQUIRED_FESTIVALS|OPTIONAL_FESTIVALS and all(counts[n]==1 for n in REQUIRED_FESTIVALS), "传统节日不完整或重复")
    require(all(counts[n]<=2 for n in OPTIONAL_FESTIVALS), "腊八或小年次数异常")
    require(len({(x["date"],x["name"]) for x in festivals})==len(festivals), "传统节日日期重复")
    for f in festivals:
        date_in_year(f["date"],year)
        require(bool(f["basis"]), "传统节日缺依据")
    lookup={x["name"]:dt.date.fromisoformat(x["date"]) for x in festivals}
    require(lookup["春节"]-lookup["除夕"]==dt.timedelta(days=1), "除夕不是春节前一天")
    require(next(x["basis"] for x in festivals if x["name"]=="除夕") in {"农历十二月廿九","农历十二月三十"}, "除夕农历依据错误")
    for name in ("春节","清明节","端午节","中秋节"):
        require(lookup[name] in periods[name], f"{name} 与放假区间不一致")
    require(lookup["除夕"] in periods["春节"], "除夕不在春节假期内")
    terms=solar["solar_term_festivals"]
    require(len(terms)==2 and {x["name"] for x in terms}=={"清明节","冬至"}, "节气数据不完整")
    require(all(x in festivals for x in terms), "节气与传统节日数据不一致")
    require(lookup["清明节"].month==4 and lookup["冬至"].month==12, "节气月份异常")
    return holidays,trad


def validate_year(year):
    holidays,trad,solar=(load_json(DATA_DIR/f"{name}_{year}.json") for name in ("holidays","traditional_festivals","solar_term_festivals"))
    result=validate_data(year,holidays,trad,solar)
    lunar_path=DATA_DIR/f"hko_lunar_{year}.json"
    if lunar_path.exists():
        from fetch_sources import build_traditional_festivals
        raw=load_json(lunar_path)
        require(raw["year"]==year, "农历缓存年度错误")
        actual=build_traditional_festivals(year,raw["rows"],solar)["traditional_festivals"]
        key=lambda x:(x["date"],x["name"])
        require(sorted(actual,key=key)==sorted(trad["traditional_festivals"],key=key), "农历缓存与传统节日快照不一致")
    return result


def main():
    p=argparse.ArgumentParser(); p.add_argument("--year",type=int,default=None); a=p.parse_args()
    for year in ([a.year] if a.year is not None else registered_years()):
        validate_year(year); print(f"[OK] validation passed for {year}")

if __name__=="__main__": main()
