import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path
from icalendar import Calendar
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from _common import DATA_DIR, load_json
from generate_calendar import generate
from ios_calendar import build, almanac_rows, FEEDS, validate_extras, date
from fetch_sources import parse_notice_ranges

class IOSCalendarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.dist=Path(cls.temp.name)
        generate(dist=cls.dist)
    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()
    def events(self,f):
        return Calendar.from_ical((self.dist/(f+".ics")).read_bytes()).walk("VEVENT")
    def test_catalog_and_determinism(self):
        validate_extras(self.dist)
        before={p.relative_to(self.dist):p.read_bytes() for p in self.dist.rglob("*") if p.is_file()}
        generate(dist=self.dist)
        self.assertEqual(before,{p.relative_to(self.dist):p.read_bytes() for p in self.dist.rglob("*") if p.is_file()})
        self.assertEqual(len(FEEDS),16)
    def test_no_guess_and_dedup(self):
        for f in ("china-calendar-clean","days-off","makeup-workdays","ordinary-weekends"):
            dates=[e.decoded("DTSTART") for e in self.events(f)]
            self.assertEqual(len(set(dates)),len(dates))
            self.assertTrue(all(d.year in (2026,2027) for d in dates))
        self.assertEqual(len(self.events("makeup-workdays")),11)
        self.assertEqual(len(self.events("public-holidays")),14)
        self.assertEqual(len(self.events("statutory-holidays")),26)
        self.assertNotIn(dt.date(2027,1,31),[e.decoded("DTSTART") for e in self.events("days-off")])
        self.assertEqual(len(self.events("solar-terms")),72)
        self.assertEqual(len(self.events("lunar-calendar")),1096)
    def test_alarms_in_utc(self):
        found=[e for e in self.events("important-reminders") if str(e["SUMMARY"])=="明天调休补班"]
        self.assertEqual(len(found),11)
        self.assertIn(dt.datetime(2027,1,30,12,tzinfo=dt.timezone.utc),[e.decoded("DTSTART") for e in found])
        self.assertTrue(all(len(e.walk("VALARM"))==1 for e in found))
        self.assertEqual(len(self.events("moon-phases")),49)
        self.assertTrue(all(not e.walk("VALARM") for e in self.events("lunar-calendar")))
    def test_leap_month_and_2028_independent(self):
        rows,_,fest=almanac_rows(2028,load_json(DATA_DIR/"almanacs.json")["2028"])
        self.assertEqual(len(rows),366)
        self.assertEqual(next(r for r in rows if r["Gregorian Date"]=="2028-06-23")["Lunar month"],"闰五月")
        self.assertEqual([f["date"] for f in fest if f["name"]=="端午节"],["2028-05-28"])
        self.assertEqual([f["date"] for f in fest if f["name"]=="春节"],["2028-01-26"])
    def test_official_2025_combined_notice(self):
        # Dates and punctuation from State Forestry Administration's official repost.
        html="""国务院办公厅关于2025年部分节假日安排的通知
一、元旦：1月1日（周三）放假1天，不调休。
二、春节：1月28日（农历除夕、周二）至2月4日（农历正月初七、周二）放假调休，共8天。1月26日（周日）、2月8日（周六）上班。
三、清明节：4月4日（周五）至6日（周日）放假，共3天。
四、劳动节：5月1日（周四）至5日（周一）放假调休，共5天。4月27日（周日）上班。
五、端午节：5月31日（周六）至6月2日（周一）放假，共3天。
六、国庆节、中秋节：10月1日（周三）至8日（周三）放假调休，共8天。9月28日（周日）、10月11日（周六）上班。"""
        h,m=parse_notice_ranges(2025,html)
        self.assertEqual(len(h),6)
        self.assertEqual(h[-1],{"name":"国庆节、中秋节","start":"2025-10-01","end":"2025-10-08"})
        self.assertEqual(len(m),5)
    def test_regions(self):
        self.assertEqual(len(self.events("japan-holidays")),35)
        self.assertEqual(len(self.events("hong-kong-holidays")),34)
