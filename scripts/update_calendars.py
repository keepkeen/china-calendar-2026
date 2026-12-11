"""Refresh reviewed current/future years; never silently use invalid data."""
import argparse
import requests
from _common import current_year, registered_years
from fetch_sources import refresh
from generate_calendar import generate
from validate_sources import validate_year
from validate_ics import validate_dist


def main():
    p=argparse.ArgumentParser(); p.add_argument("--offline",action="store_true"); a=p.parse_args()
    years=registered_years(); now=current_year()
    if now+1 not in years: print(f"[INFO] {now+1} 尚未登记正式通知，不生成该年假期")
    for y in years:
        if not a.offline and y>=now:
            try: refresh(y)
            except requests.RequestException as exc:
                print(f"[WARN] {y} 网络刷新失败，仅使用已审核且通过验证的快照: {exc}")
        validate_year(y)
    generate(); validate_dist()

if __name__=="__main__": main()
