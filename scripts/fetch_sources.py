from __future__ import annotations

import argparse
import csv
import datetime as dt
import re
from html.parser import HTMLParser

import requests

from _common import DATA_DIR, current_year, load_json, save_json, notice_for

HKO_CSV_URL_TEMPLATE = "https://data.weather.gov.hk/weatherAPI/hko_data/calendar/nongli_calendar_{year}.csv"
HKO_TEXT_URL_TEMPLATE = "https://www.hko.gov.hk/tc/gts/time/calendar/text/files/T{year}c.txt"
HOLIDAY_NAMES = ("元旦", "春节", "清明节", "劳动节", "端午节", "中秋节", "国庆节")
LUNAR_FESTIVAL_RULES = {
    ("十二月", "初八"): "腊八节", ("十二月", "廿三"): "北方小年",
    ("正月", "初一"): "春节", ("正月", "十五"): "元宵节",
    ("二月", "初二"): "龙抬头", ("三月", "初三"): "上巳节",
    ("五月", "初五"): "端午节", ("七月", "初七"): "七夕",
    ("七月", "十五"): "中元节", ("八月", "十五"): "中秋节",
    ("九月", "初九"): "重阳节", ("十月", "初一"): "寒衣节",
    ("十月", "十五"): "下元节",
}
# Only characters needed by the notice grammar, not a general-purpose converter.
SIMPLIFY = str.maketrans("國務辦廳關於節勞動慶調發電號曆週閏", "国务办厅关于节劳动庆调发电号历周闰")
MONTHS = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}


class HTMLTextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.ignored = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.ignored += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.ignored:
            self.ignored -= 1

    def handle_data(self, data):
        if not self.ignored:
            self.parts.append(data)


def parse_notice_ranges(year: int, html: str) -> tuple[list[dict], list[dict]]:
    parser = HTMLTextExtractor()
    parser.feed(html)
    text = re.sub(r"\s+", "", "".join(parser.parts)).translate(SIMPLIFY)
    text = text.replace("(", "（").replace(")", "）").replace(",", "，").replace(":", "：")
    title = f"国务院办公厅关于{year}年部分节假日安排的通知"
    # Some official reposts omit 办公厅 in a metadata field, but the title must match.
    if title not in text:
        raise ValueError(f"通知标题与 {year} 不符")
    name_pattern = "(?:" + "|".join(HOLIDAY_NAMES) + ")"
    headings = list(re.finditer(r"[一二三四五六七]、(" + name_pattern + r"(?:[、，]" + name_pattern + r")*)：", text))
    groups=[re.split(r"[、，]",m.group(1)) for m in headings]
    flat=[n for g in groups for n in g]
    if len(flat)!=7 or set(flat)!=set(HOLIDAY_NAMES):
        raise ValueError("通知必须完整且唯一覆盖七个节日（支持合并条目）")
    if any(len(g)>1 and set(g)!={"国庆节","中秋节"} for g in groups):
        raise ValueError("未知合并节日格式")
    holiday_ranges, makeup_workdays = [], []
    # Both '1月1日至3日' and '6月9日' (with or without weekday parentheses).
    md = r"(\d{1,2})月(\d{1,2})日"
    paren = r"(?:（[^）]*）)?"
    pattern = re.compile(md + paren + r"(?:至(?:(\d{1,2})月)?(\d{1,2})日" + paren + r")?放假(?:调休)?(?:，共)?(\d+)天")
    for i, m in enumerate(headings):
        detail = text[m.end():headings[i+1].start() if i+1 < len(headings) else len(text)]
        match = pattern.match(detail)
        if not match:
            raise ValueError(f"无法解析 {m.group(1)} 放假区间")
        sm, sd, em, ed, count = match.groups()
        start = dt.date(year, int(sm), int(sd))
        end = dt.date(year, int(em or sm), int(ed or sd))
        if (end-start).days+1 != int(count):
            raise ValueError(f"{m.group(1)} 天数不匹配")
        holiday_ranges.append(dict(name="、".join(groups[i]), start=start.isoformat(), end=end.isoformat()))
        # Only consume a following explicit '上班' sentence; do not collect arbitrary dates.
        tail = detail[match.end():].lstrip("。；")
        work_pattern = re.compile(r"^((?:" + md + paren + r"[、，]?)+)上班")
        while (work := work_pattern.match(tail)):
            for month, day in re.findall(md, work.group(1)):
                makeup_workdays.append(dict(date=dt.date(year, int(month), int(day)).isoformat(), name="调休补班"))
            tail = tail[work.end():].lstrip("。；")
    return holiday_ranges, makeup_workdays


def get_text(url: str) -> str:
    response = requests.get(url, timeout=30, headers={"User-Agent": "ChinaCalendar/2.0"})
    response.raise_for_status()
    for encoding in ("utf-8-sig", "big5", "gb18030"):
        try:
            return response.content.decode(encoding)
        except UnicodeDecodeError:
            pass
    raise ValueError(f"无法解码: {url}")


def fetch_notice_holidays(year: int) -> dict:
    entry = notice_for(year)
    errors = []
    for url in entry["notice_urls"]:
        try:
            html = get_text(url)
            ranges, makeup = parse_notice_ranges(year, html)
            extractor = HTMLTextExtractor(); extractor.feed(html)
            normalized = re.sub(r"\s+", "", "".join(extractor.parts)).translate(SIMPLIFY)
            numbers = set(re.findall(r"国办发明电〔\d{4}〕\d+号", normalized))
            if entry["notice_number"] not in numbers:
                raise ValueError(f"{year} 通知文号与已审核清单不符")
            # Reviewed annual manifest is the trust boundary. Changed dates require review.
            if ranges != entry["holiday_ranges"] or sorted(x["date"] for x in makeup) != sorted(entry["makeup_dates"]):
                raise ValueError(f"{year} 通知解析结果与已审核清单不符")
            return {"year": year, "source": {"name": f"国务院办公厅关于{year}年部分节假日安排的通知",
                    "url": url, "notice_number": entry["notice_number"]},
                    "holiday_ranges": ranges, "makeup_workdays": makeup, "fetched_from_network": True}
        except (requests.RequestException, ValueError) as exc:
            errors.append(exc)
    if any(isinstance(e, ValueError) for e in errors):
        raise ValueError(f"所有通知来源均未通过校验: {errors}")
    raise requests.RequestException(f"所有通知来源均不可用: {errors}")


def normalize_hko_gregorian_date(value: str) -> str:
    value = value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return dt.date.fromisoformat(value).isoformat()
    day, month, year = value.split("-")
    return dt.date(2000+int(year) if len(year)==2 else int(year), MONTHS[month], int(day)).isoformat()


def fetch_hko_csv(year: int) -> dict:
    url = HKO_CSV_URL_TEMPLATE.format(year=year)
    rows = list(csv.DictReader(get_text(url).splitlines()))
    return {"year": year, "source": {"name": "香港天文台 / DATA.GOV.HK 公历与农历对照表", "csv_url": url},
            "rows": rows, "fetched_from_network": True}


def parse_solar_terms(year: int, text: str) -> dict:
    terms = []
    for line in text.splitlines():
        match = re.match(rf"^\s*{year}年(\d{{1,2}})月(\d{{1,2}})日\s+.*?\s+(清明|冬至)\s*$", line)
        if match:
            month, day, term = match.groups()
            terms.append(dict(date=dt.date(year,int(month),int(day)).isoformat(),name="清明节" if term=="清明" else term,basis="二十四节气"))
    if len(terms)!=2 or {x["name"] for x in terms}!={"清明节","冬至"}:
        raise ValueError("香港天文台节气表缺失或重复")
    return {"year":year,"source":{"name":f"香港天文台 {year} 公历与农历日期对照表（节气）","url":HKO_TEXT_URL_TEMPLATE.format(year=year)},"solar_term_festivals":terms}


def build_traditional_festivals(year: int, lunar_rows: list[dict], solar_data: dict | None = None) -> dict:
    lookup = {}
    for row in lunar_rows:
        d = dt.date.fromisoformat(normalize_hko_gregorian_date(row["Gregorian Date"]))
        month, day = row["Lunar month"].strip().translate(SIMPLIFY), row["Lunar Date"].strip()
        if d.year != year or d in lookup or not month or not day:
            raise ValueError("农历 CSV 日期错误、重复或缺字段")
        lookup[d] = (month, day)
    days = (dt.date(year+1,1,1)-dt.date(year,1,1)).days
    if set(lookup) != {dt.date(year,1,1)+dt.timedelta(days=i) for i in range(days)}:
        raise ValueError("农历 CSV 未完整覆盖目标公历年")
    festivals = []
    for d,(month,day) in sorted(lookup.items()):
        # Exact month matching excludes leap months; keep multiple real occurrences.
        if (name := LUNAR_FESTIVAL_RULES.get((month,day))):
            festivals.append(dict(date=d.isoformat(),name=name,basis=f"农历{month}{day}"))
        if (month,day)==("正月","初一"):
            eve = d-dt.timedelta(days=1)
            eve_month,eve_day = lookup[eve]
            if eve_month!="十二月" or eve_day not in {"廿九","三十"}:
                raise ValueError("除夕与正月初一的农历数据不一致")
            festivals.append(dict(date=eve.isoformat(),name="除夕",basis=f"农历{eve_month}{eve_day}"))
    if solar_data is None:
        solar_data = load_json(DATA_DIR / f"solar_term_festivals_{year}.json")
    festivals.extend(solar_data["solar_term_festivals"])
    return {"year":year,"source":{"name":"香港天文台 / DATA.GOV.HK 公历与农历对照表",
            "csv_url":HKO_CSV_URL_TEMPLATE.format(year=year),"solar_term_url":HKO_TEXT_URL_TEMPLATE.format(year=year)},
            "traditional_festivals":sorted(festivals,key=lambda x:(x["date"],x["name"])),"fetched_from_network":True}


def refresh(year: int) -> None:
    from validate_sources import validate_data
    # Retrieve and validate ALL candidate data before touching cached snapshots.
    holidays = fetch_notice_holidays(year)
    lunar = fetch_hko_csv(year)
    solar = parse_solar_terms(year,get_text(HKO_TEXT_URL_TEMPLATE.format(year=year)))
    trad = build_traditional_festivals(year,lunar["rows"],solar)
    validate_data(year,holidays,trad,solar)
    # Keep approved historical/festival snapshots unchanged on identical event data.
    # Changed events must be explicitly reviewed, including the revision stamp.
    for name, data, field in (("holidays",holidays,"holiday_ranges"),("traditional_festivals",trad,"traditional_festivals"),("solar_term_festivals",solar,"solar_term_festivals")):
        path=DATA_DIR/f"{name}_{year}.json"
        if path.exists() and sorted(load_json(path)[field],key=lambda x:(x.get("date",x.get("start")),x["name"])) != sorted(data[field],key=lambda x:(x.get("date",x.get("start")),x["name"])):
            raise ValueError(f"{path.name} 数据变化，需要人工复核后更新快照和 revision_stamp")
    # Preserve existing reviewed metadata; do not churn commits on successful re-fetches.
    for name,data in (("holidays",holidays),("traditional_festivals",trad),("solar_term_festivals",solar),("hko_lunar",lunar)):
        path=DATA_DIR/f"{name}_{year}.json"
        if not path.exists():
            save_json(path,data)
    print(f"[OK] refreshed and verified network sources for {year}")


def main() -> None:
    parser=argparse.ArgumentParser()
    parser.add_argument("--year",type=int,default=current_year())
    refresh(parser.parse_args().year)


if __name__ == "__main__":
    main()
