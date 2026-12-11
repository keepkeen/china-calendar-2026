# China Calendar 中国订阅日历

适用于 Apple Calendar / iPhone / iPad 和支持 iCalendar (`.ics`) 的客户端。包括国务院办公厅公布的全国放假与调休补班、排除补班的周末及传统节日。

## 长期订阅（跨年 URL 不变）

GitHub Pages 部署后使用以下路径（仓库名保留，以免破坏旧订阅）：

- `https://keepkeen.github.io/china-calendar-2026/china-calendar.ics` 综合版
- `https://keepkeen.github.io/china-calendar-2026/holidays.ics` 放假和补班
- `https://keepkeen.github.io/china-calendar-2026/weekends.ics` 周末
- `https://keepkeen.github.io/china-calendar-2026/traditional-festivals.ics` 传统节日

Pages 地址在部署成功后更新。若 Pages 路由或博客域名发生冲突，可改订阅仓库 raw 文件（不依赖 Pages 或博客，客户端须支持该地址）：

- `https://raw.githubusercontent.com/keepkeen/china-calendar-2026/main/dist/china-calendar.ics` 综合版
- `https://raw.githubusercontent.com/keepkeen/china-calendar-2026/main/dist/holidays.ics` 放假和补班
- `https://raw.githubusercontent.com/keepkeen/china-calendar-2026/main/dist/weekends.ics` 周末
- `https://raw.githubusercontent.com/keepkeen/china-calendar-2026/main/dist/traditional-festivals.ics` 传统节日

所有已审核年度均累计保留，新增年度自动进入长期订阅。原有四个 `*-2026.ics` 根路径改为长期订阅的**内容别名**（直接返回 ICS，不用重定向），原订阅无需换地址；历史 UID 计算规则保持不变。需要纯 2026 文件请改用 `archive/2026/<类型>-2026.ics`。2027 及以后根目录带年份文件为纯年度快照，也可使用 `archive/<年份>/<类型>-<年份>.ics`。不要同时订阅综合版与拆分版或新旧别名，否则客户端可能重复显示。同日同时属于假期、周末和传统节日的事件仍有意分别保留。

在 iPhone / iPad 的日历 App 中选“日历 → 添加日历 → 添加订阅日历”；Mac 选择“文件 → 新建日历订阅”。订阅保存到 iCloud 可同步至其他设备。

## 数据源与审核

- 2026 年通知：国办发明电〔2025〕7号；原有年度快照保留。
- 2027 年通知：国办发明电〔2026〕10号，2026-11-05 发布。中国政府网：https://big5.www.gov.cn/gate/big5/www.gov.cn/zhengce/content/202611/content_7085101.htm 。中国就业网转载：https://chinajob.mohrss.gov.cn/h5/c/2026-11-09/635850.shtml 。2027 放假区间 29 天、补班 5 天。
- 香港天文台农历 CSV：https://data.weather.gov.hk/weatherAPI/hko_data/calendar/nongli_calendar_2027.csv ，节气文本：https://www.hko.gov.hk/tc/gts/time/calendar/text/files/T2027c.txt 。2027 年快照由上述官方资料核对录入，`fetched_from_network: false` 表示不是脚本直接抓取的原始数据。
- `data/official_notices.json` 是按公历年份登记的已审核通知清单：URL、文号、确认的起止日与补班日、固定 UTC 修订时间。未登记年份不发布放假或假定补班数据；工作流会提示下一年度尚未登记。每年官方通知公布后，先人工登记并审查，不能靠猜测链接、旧数据改年份或第三方预测。若官方调整日期，更新清单、对应快照及 `revision_stamp`，并重新测试。
- 网络刷新先抓取并校验完整候选数据，再写入缺失的快照；已有快照若日期变化则失败，要求人工审核。仅网络不可用时允许使用已校验的缓存；不吞掉解析或校验错误。闰月不触发普通农历节日；除夕按春节前一天计算。

## 本地运行（不会推送或部署）

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
python scripts/validate_sources.py
python scripts/generate_calendar.py --year 2027
python scripts/validate_ics.py
# 或一次完成离线校验与生成：
python scripts/update_calendars.py --offline
# 网络刷新当前及已登记的未来年份，然后生成全部已登记年度：
python scripts/update_calendars.py
# 单年联网抓取（无官方清单则失败）：
python scripts/fetch_sources.py --year 2027
```

`generate_calendar.py --year YEAR` 确认目标年度已登记，但仍生成全部已登记年度，防止长期订阅因单年重建而缩短。固定修订时间与 UTF-8 按字节折行使内容稳定、避免每次调度无意义变化。推送 main 只触发离线校验（只读权限，不自动部署）；原有每周定时与手动运行流程仍负责抓取、提交和 Pages 部署。日历仅发布到 `/china-calendar-2026/` 项目站点，不改博客仓库、自定义域名或 DNS。若需立刻上线，请在日历仓库手动运行工作流。
