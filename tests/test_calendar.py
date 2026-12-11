import copy
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from _common import DATA_DIR, load_json, notice_for, fold_ics_line
from fetch_sources import parse_notice_ranges, parse_solar_terms, build_traditional_festivals, fetch_notice_holidays, refresh
from generate_calendar import generate
from validate_ics import validate_dist, parse_ics
from validate_sources import validate_data, validate_year

# A compact synthetic HTML fixture reproducing the officially verified dates and
# punctuation variants; not a claim to be the live website HTML.
NOTICE='''<h1>國務院辦公廳關於2027年部分節假日安排的通知</h1><p>國辦發明電〔2026〕10號</p>
<p><strong>一、元旦：</strong>1月1日（週五）至3日（週日）放假，共3天。</p>
<p><strong>二、春節：</strong>2月5日（農曆除夕、週五）至13日（農曆正月初八、週六）放假調休，共9天。1月31日（週日）、2月14日（週日）上班。</p>
<p>三、清明節：4月3日（週六）至5日（週一）放假，共3天。</p>
<p>四、勞動節：5月1日（週六）至5日（週三）放假調休，共5天。5月8日（週六）上班。</p>
<p>五、端午節：6月9日（週三）放假，共1天。</p>
<p>六、中秋節：9月15日（週三）放假，共1天。</p>
<p>七、國慶節：10月1日（週五）至7日（週四）放假調休，共7天。9月26日（週日）、10月9日（週六）上班。</p>'''

# Official 2027 HKO month starts from CSV, compact representation for offline
# regression; generated rows are a fixture, not raw network data.
STARTS=[('2026-12-09','十一月'),('2027-01-08','十二月'),('2027-02-06','正月'),('2027-03-08','二月'),('2027-04-07','三月'),('2027-05-06','四月'),('2027-06-05','五月'),('2027-07-04','六月'),('2027-08-02','七月'),('2027-09-01','八月'),('2027-09-30','九月'),('2027-10-29','十月'),('2027-11-28','十一月'),('2027-12-28','十二月')]
DAY_NAMES='初一 初二 初三 初四 初五 初六 初七 初八 初九 初十 十一 十二 十三 十四 十五 十六 十七 十八 十九 二十 廿一 廿二 廿三 廿四 廿五 廿六 廿七 廿八 廿九 三十'.split()


def lunar_fixture(starts=STARTS):
    starts=[(dt.date.fromisoformat(d),m) for d,m in starts]; rows=[]
    for i in range(365):
        d=dt.date(2027,1,1)+dt.timedelta(days=i)
        start,month=max((s,m) for s,m in starts if s<=d)
        rows.append({'Gregorian Date':d.isoformat(),'Lunar month':month,'Lunar Date':DAY_NAMES[(d-start).days]})
    return rows


class CalendarTest(unittest.TestCase):
    def test_official_notice_and_single_day(self):
        h,m=parse_notice_ranges(2027,NOTICE); expected=notice_for(2027)
        self.assertEqual(h,expected['holiday_ranges']); self.assertEqual([x['date'] for x in m],expected['makeup_dates'])
        self.assertEqual(h[4]['start'],h[4]['end']); self.assertEqual(h[5]['start'],h[5]['end'])
        self.assertEqual(len(m),5)

    def test_notice_wrong_year_missing_and_bad_count(self):
        for html in (NOTICE.replace('2027','2026'),NOTICE.replace('五、端午節：','五、其他：'),NOTICE.replace('共9天','共8天')):
            with self.assertRaises(ValueError): parse_notice_ranges(2027,html)

    def test_network_wrong_dates_rejected(self):
        with patch('fetch_sources.get_text',return_value=NOTICE.replace('5月8日','5月15日')):
            with self.assertRaises(ValueError): fetch_notice_holidays(2027)

    def test_notice_number_required(self):
        with patch('fetch_sources.get_text',return_value=NOTICE):
            self.assertEqual(fetch_notice_holidays(2027)['source']['notice_number'],'国办发明电〔2026〕10号')
        for html in (NOTICE.replace('國辦發明電〔2026〕10號',''),NOTICE.replace('〔2026〕10號','〔2025〕7號')):
            with patch('fetch_sources.get_text',return_value=html):
                with self.assertRaises(ValueError): fetch_notice_holidays(2027)

    def test_no_unpublished_year(self):
        with self.assertRaises(ValueError): notice_for(2099)
        with self.assertRaises(ValueError): generate(2099)

    def test_lunar_fixture_matches_curated_dates(self):
        solar=parse_solar_terms(2027,'2027年4月5日          廿九        星期一      清明\n2027年12月22日        廿五        星期三      冬至')
        t=build_traditional_festivals(2027,lunar_fixture(),solar)
        expected=load_json(DATA_DIR/'traditional_festivals_2027.json')['traditional_festivals']
        self.assertEqual(t['traditional_festivals'],expected)
        self.assertEqual(len(expected),16)

    def test_eve_thirtieth_and_leap_month(self):
        rows=lunar_fixture()
        # Synthetic alternate lunar-year boundary with a 30th day, not a 2027 date claim.
        next(r for r in rows if r['Gregorian Date']=='2027-02-05')['Lunar Date']='三十'
        # A leap-month lookalike must not create a second Dragon Boat Festival.
        r=next(r for r in rows if r['Gregorian Date']=='2027-07-08'); r.update({'Lunar month':'閏五月','Lunar Date':'初五'})
        t=build_traditional_festivals(2027,rows)
        self.assertEqual(next(x for x in t['traditional_festivals'] if x['name']=='除夕')['basis'],'农历十二月三十')
        self.assertEqual(sum(x['name']=='端午节' for x in t['traditional_festivals']),1)
        with self.assertRaises(ValueError): build_traditional_festivals(2027,rows[:-1])

    def test_validation_rejects_bad_snapshots(self):
        h,t=validate_year(2027); s=load_json(DATA_DIR/'solar_term_festivals_2027.json')
        bad=copy.deepcopy(h); bad['makeup_workdays'].append(bad['makeup_workdays'][0])
        with self.assertRaises(ValueError): validate_data(2027,bad,t,s)
        bad=copy.deepcopy(t); bad['traditional_festivals']=[x for x in bad['traditional_festivals'] if x['name']!='冬至']
        with self.assertRaises(ValueError): validate_data(2027,h,bad,s)
        bad=copy.deepcopy(h); bad['holiday_ranges'][0]['end']='2026-01-03'
        with self.assertRaises(ValueError): validate_data(2027,bad,t,s)

    def test_failed_refresh_keeps_existing_files(self):
        paths=list(DATA_DIR.glob('*.json')); before={p:p.read_bytes() for p in paths}
        with patch('fetch_sources.fetch_notice_holidays',return_value=load_json(DATA_DIR/'holidays_2027.json')), patch('fetch_sources.fetch_hko_csv',side_effect=ValueError('bad CSV')):
            with self.assertRaises(ValueError): refresh(2027)
        self.assertEqual(before,{p:p.read_bytes() for p in paths})

    def test_ics_and_reproducibility(self):
        with tempfile.TemporaryDirectory() as td:
            dist=Path(td); generate(2027,dist); validate_dist(dist)
            before={p.relative_to(dist):p.read_bytes() for p in dist.rglob('*') if p.is_file()}
            generate(2026,dist); self.assertEqual(before,{p.relative_to(dist):p.read_bytes() for p in dist.rglob('*') if p.is_file()})
            self.assertEqual(len(parse_ics(dist/'china-calendar-2027.ics')),149)
            self.assertEqual(len(parse_ics(dist/'holidays-2027.ics')),34)
            self.assertEqual(len(parse_ics(dist/'weekends-2027.ics')),99)
            self.assertEqual(len(parse_ics(dist/'traditional-festivals-2027.ics')),16)

    def test_utf8_folding(self):
        s='SUMMARY:'+'节'*60
        lines=fold_ics_line(s).split('\r\n')
        self.assertTrue(all(len(x.encode())<=75 for x in lines)); self.assertEqual(lines[0]+''.join(x[1:] for x in lines[1:]),s)

if __name__=='__main__': unittest.main()
