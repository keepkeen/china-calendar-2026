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

`generate_calendar.py --year YEAR` 确认目标年度已登记，但仍生成全部已登记年度，防止长期订阅因单年重建而缩短。固定修订时间与 UTF-8 按字节折行使内容稳定、避免每次调度无意义变化。推送 main 会离线校验并部署已经审核的快照。定时任务独立复核网络数据；网络故障不会阻断已审核版本的发布。日历仅发布到 `/china-calendar-2026/` 项目站点，不修改博客仓库、自定义域名或 DNS。

## v2.3：iOS 订阅中心

在 https://keepkeen.github.io/china-calendar-2026/ 选择想要的日历。推荐只订阅 china-calendar-clean.ics（简洁综合版），或者用 public-holidays.ics + makeup-workdays.ics + ordinary-weekends.ics + culture-festivals.ics 组成拆分视图，不要重复订阅 days-off.ics、综合版、拆分版和旧别名。需要提醒时额外订阅 important-reminders.ics；festival-reminders.ics 可选。提醒时刻以北京时间转换为 UTC；iOS 订阅提醒、网络刷新和通知受系统设置限制，并非实时推送，不保证准时通知。iOS 内建农历更简洁，lunar-calendar.ics 供需要完整农历事件的人使用。

新增长期订阅文件（均使用站点根目录的文件名，Raw 备用使用仓库 main/dist 同名文件）：
- china-calendar-clean.ics：同日去重；public-holidays.ics：整段放假；makeup-workdays.ics：补班；days-off.ics：按标准双休制的休息日；ordinary-weekends.ics：不与假期重叠的周末；statutory-holidays.ics：13天全体公民法定假日。
- important-reminders.ics：补班、复工与春节国庆准备提醒；festival-reminders.ics：主要传统节日前晚提醒；culture-festivals.ics：传统节日历法版；solar-terms.ics：二十四节气；lunar-calendar.ics：每日农历、干支、闰月。
- observances.ics：现代节日；japan-holidays.ics：日本内阁府祝日；hong-kong-holidays.ics：香港政府公布公众假期（不含常规星期日）；moon-phases.ics：USNO月相；astronomy.ics：NASA日月食、IMO选录流星雨峰值夜。
- catalog.json 列出每个订阅文件独立的实际覆盖年度、事件数量与 SHA-256。2028 年香港天文台历法已确认，独立历法日历覆盖 2026–2028，但中国实际放假、补班、休息日只发布已登记官方年度。日本/香港覆盖 2026–2027，月相目前仅 2027，天文食象与选录流星雨覆盖 2026–2027；没有预报未来调休。每种新数据按独立 JSON 快照更新，不能把旧日期直接移植到新年。
- 法定假日依据 https://app.www.gov.cn/govdata/gov/202411/12/521605/article.html ，其他官方来源见 data/almanacs.json、data/region_holidays.json、data/astronomy.json。农历数据是从 HKO 公布的年度对照表核对的紧凑月首/节气快照，而非脚本直接下载的原始文件。
- GitHub Actions 主分支推送/手动运行离线生成、双重 ICS 校验、提交生成文件到 Raw、部署 Pages、检查实际 HTTPS 响应和哈希。每日独立维护工作流验证 Pages、Raw、旧 URL，尝试发现下一年度官方通知并生成审核 issue（搜索页可能为动态页面，未找到不等于未公布），同时复核既有数据。发现候选或异常不自动覆盖已审核数据。新增年份仍须维护者确认官方通知、独立历法及地区/天文数据。
- 2025年单日放假和国庆中秋合并格式作为回归测试，不对外发布未登记年份的假期。历史四个文件保持旧 UID 和原内容范围。若需回滚，将更新提交 revert 后再运行发布流程。
- 所有地址使用 HTTPS；不要改博客域名、仓库名称或 DNS。线上验证成功也不能替代 iPhone 实机测试。
