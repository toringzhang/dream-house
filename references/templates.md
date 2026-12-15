# 输出模板

## 一、对话中的推荐卡片模板

每个候选输出格式：

```markdown
### {序号}. {小区/楼盘名} —— {总分}/100 {置信度图标} {风险灯}

> 一句话推荐理由（直接对接用户核心诉求，例如："三个候选里唯一同时满足你地铁 40 分钟通勤和两卫硬条件的"）

- **价格**：{挂牌/成交价，注明口径} [来源, 日期]
- **位置**：[{区域/板块}，距 {地铁站} {距离}](https://uri.amap.com/search?keyword=…) ｜ [高德](…) [百度](…)
- **主力户型**：{户型名} {面积}㎡ {几房几卫} ｜ 得房率 {该户型自身得房率}（{如含不计产权部分，括号说明}）
- **基础信息**：{建成年份} / {容积率} / {物业公司与物业费}
- **户型图 / 样板间 / 小区图**：{Markdown 图片或本地路径}
- **优点**：{2-4 条，每条带来源或依据}
- **缺点**：{1-3 条，坦诚、具体，不淡化}
- **风险排查**：{开发商/物业/纠纷结论各一句}
- **信息时效**：价格数据 {日期}，政策数据 {日期}
```

**位置行必须能直接跳地图**，但**不要放两个「高德 / 百度」按钮**。做法是把地名短句本身做成入口：

```
位置   📍惠济区 · 贾鲁河北岸，地铁 2 号线金达路站约 800 米
       └──────────────┘
       有下划线的地名可点，点开弹出「高德地图 / 百度地图」二选一
```

样式是**无框纯文字**（不加边框、不加底色），图标在文字左侧，可点性靠淡蓝下划线传达。

- 只有逗号前的**地名短句**（≤18 字）可点，逗号后的交通补充是纯文本。切分由 `_split_location()` 完成。
- 地图按 **`map_keyword`（楼盘名+城市）** 搜，不是按地名短句搜——「贾鲁河北岸」搜不出小区，「纬地泊萃」才行。

链接规则：

| 场景 | URL |
|------|-----|
| 高德（默认） | `https://uri.amap.com/search?keyword=<小区名+城市>&city=<城市>&src=dreamhouse&callnative=1` |
| 高德（有经纬度 GCJ-02） | `https://uri.amap.com/marker?position=<lng>,<lat>&name=<小区名>&coordinate=gaode&callnative=1` |
| 百度（次选，有经纬度） | `https://api.map.baidu.com/marker?location=<lat>,<lng>&title=<小区名>&coord_type=gcj02&output=html` |
| 百度（无经纬度兜底） | `https://api.map.baidu.com/geocoder?address=<小区名+城市>&output=html&src=dreamhouse` |

> 中文关键词必须 URL 编码，否则部分客户端会把链接截断。渲染器 `amap_link()` / `baidu_link()` 已处理，手写时注意。
> `callnative=1` 让手机拉起高德 App；百度要用 `api.map.baidu.com/*` 才会唤起 App（`map.baidu.com/search` 只开网页），且 `location` 是**纬度在前**。
> 高德给的是 GCJ-02，传给百度必须带 `coord_type=gcj02`，否则偏移几百米。

**得房率写法示例**：`得房率 <X>%（含不计产权庭院 <Y>㎡，产权面积 <A>㎡ 实得 <B>㎡）` —— 必须把"账面得房率"和"产权面积"拆开讲，否则用户会误以为 A㎡ 的房子能卖 B㎡ 的价。数字按本次调研填，不要照抄任何文档里的旧值。

风险灯：🟢 无重大风险 ｜ 🟡 有瑕疵需知悉 ｜ 🔴 高风险慎入 ｜ ⛔ 淘汰（一票否决）
置信度：✅ 高（多源交叉验证）｜ ⚠️ 中 ｜ ❓ 低（有无法核实的信息，需说明）

## 二、评分卡表格模板（对话中）

```markdown
| 维度 | 满分 | {小区A} | {小区B} | {小区C} |
|------|------|--------|--------|--------|
| 地段与通勤 | 15 | 12 | … | … |
| 价格与性价比 | 15 | 11 | | |
| 小区品质 | 20 | 16 | | |
| 生活配套 | 15 | 12 | | |
| 板块前景 | 5 | 4 | | |
| 开发商与物业口碑 | 15 | 12 | | |
| 纠纷与交付风险 | 15 | 13 | | |
| **总分** | **100** | **80** | | |
| 置信度 | — | ✅ 高 | | |
```

## 三、推荐报告头部模板（.dream-house/research.md 与报告通用）

```markdown
# {城市}购房推荐报告
- 信息核查时间：{YYYY-MM-DD HH:mm}
- 数据覆盖：价格数据截至 {日期}；政策数据截至 {日期}；口碑数据截至 {日期}
- 用户核心诉求：{一句话}
- 硬性条件：{列表}
```

## 四、score.json 结构（render_report.py 输入）

```json
{
  "meta": {
    "report_title": "郑州400万四代宅",
    "city": "郑州",
    "generated_at": "2026-12-13 14:30",
    "buyer_summary": "预算 400 万，新房，四代宅高得房率，三房两卫，郑东新区通勤",
    "data_coverage": "价格截至 2026-12-10；政策截至 2026-11-25"
  },
  "properties": [
    {
      "name": "XX 小区",
      "subtitle": "金水区 · 北龙湖 | 2027 年 6 月交付 | 新房",
      "total_score": 82,
      "confidence": "高",
      "risk_level": "green",
      "one_liner": "一句话推荐理由",
      "price": "均价 1.85 万/㎡，总价 407 万起",
      "location": "郑东新区 · 龙子湖板块，距 1 号线 XX 站 800m",
      "map_keyword": "XX小区 郑州",
      "lng": 113.7421,
      "lat": 34.7682,
      "main_unit": {
        "name": "B2 户型 118㎡ 三房两卫",
        "desc": "南向四开间，6.2m 悬挑庭院",
        "ratio": "128%（含不计产权庭院 26㎡）"
      },
      "images": [
        { "path": "images/XX小区/unit-b2.jpg", "caption": "B2 户型图 118㎡", "source": "贝壳新盘", "kind": "户型" },
        { "path": "images/XX小区/showroom.jpg", "caption": "118㎡ 样板间实拍", "source": "售楼处", "kind": "样板间" },
        { "path": "images/XX小区/site.jpg", "caption": "小区实景（在建）", "source": "郑好房", "kind": "小区" }
      ],
      "dimensions": {
        "location":  { "score": 12, "max": 15, "reason": "…" },
        "price":     { "score": 11, "max": 15, "reason": "…" },
        "quality":   { "score": 16, "max": 20, "reason": "…" },
        "amenities": { "score": 12, "max": 15, "reason": "…" },
        "potential": { "score": 4,  "max": 5,  "reason": "…" },
        "reputation":{ "score": 12, "max": 15, "reason": "…" },
        "risk":      { "score": 13, "max": 15, "reason": "…" }
      },
      "pros": ["优点1", "优点2"],
      "cons": ["缺点1"],
      "risk_notes": ["开发商近 3 年无违约记录 [来源, 日期]"],
      "eliminated": false,
      "eliminate_reason": "",
      "sources": [
        { "title": "贝壳小区页", "url": "https://…", "date": "2026-10-20" }
      ]
    }
  ]
}
```

字段约束：

**meta**

| 字段 | 必填 | 说明 |
|------|------|------|
| `report_title` | ✅ | **需求标题，≤10 汉字**，由需求画像提炼（如 `郑州400万四代宅`）。渲染器据此生成文件名，缺失则退化为 `{city}购房候选对比`。禁止写 `report` / `评分报告` 这类泛化词。 |
| `city` | ✅ | 用于地图链接的 city 参数与兜底标题 |
| `generated_at` | 建议 | 不传则渲染时补当前时间 |
| `buyer_summary` | ✅ | 一句话需求画像，来自需求确认卡 |
| `data_coverage` | ✅ | 各口径数据截止日期 |

**properties 单项**

| 字段 | 必填 | 说明 |
|------|------|------|
| `name` / `subtitle` / `total_score` / `one_liner` / `price` | ✅ | 同旧版 |
| `location` | ✅ | **文字位置**，逗号前是地名短句（渲染为可点地图入口），逗号后是地铁/道路锚点（纯文本） |
| `map_keyword` | 建议 | 地图搜索关键词，建议 `小区名 + 城市` 以避免同名。缺省用 `name` |
| `lng` / `lat` | 可选 | GCJ-02（高德）经纬度。**有则走高德标记点**，无则退化为关键字搜索 |
| `amap_url` / `baidu_url` | 可选 | 完整链接覆盖项，一般不用填，渲染器自动拼 |
| `main_unit` | ✅ | 主力户型。对象形式 `{name, desc, ratio, ratio_checked_at}`，或直接字符串。**`ratio` 必须写清该户型自身的得房率**，不能拿项目最高值套到主力户型上；若含不计产权部分必须在括号里说明。**必须带 `ratio_checked_at`**，否则渲染时按「未核验」处理 |
| `ratios` | 建议 | 逐户型得房率 `{"<面积>": {"v": "<得房率>", "src": "<来源>", "date": "<日期>"}}`。**得房率只存这里，不许写进脚本**，见 SKILL.md「得房率数据规范」 |
| `ratio_checked_at` | 建议 | 整盘统一的得房率核验日期，供 `ratios` 内未单独标日期的项兜底 |
| `images` | 建议 | 图片数组，见下 |
| `confidence` | ✅ | 高 / 中 / 低 |
| `risk_level` | ✅ | green / yellow / red / eliminated |
| `dimensions` | ✅ | key 固定 7 个：location / price / quality / amenities / potential / reputation / risk |
| `eliminated` | ✅ | true 时 `total_score` 填 null，`eliminate_reason` 必填 |

**images 单项**

| 字段 | 说明 |
|------|------|
| `path` | 相对 HTML 的路径（如 `images/XX小区/unit-b2.jpg`）或绝对 URL；必填，空则跳过 |
| `caption` | 图注，写清「户型名 + 面积」或「小区实景（在建）」 |
| `source` | 图片来源，如 `贝壳新盘` / `郑好房` / `售楼处` / `开发商公众号` |
| `kind` | `户型` / `样板间` / `小区`。`样板间` 会自动追加免责声明「样板间为展示效果，交付以合同为准」 |

图片顺序约定：**户型图 → 样板间 → 小区图**，每个项目 3 张户型图 + 1-3 张实景/样板间为宜，不堆图。图统一存到 `.dream-house/images/<楼盘名>/`，文件名用英文（`huxing-1.jpg` / `sample-4.jpg` / `render-6.jpg`），避免中文路径在部分浏览器下失效。

**取图完整链路**：

```bash
python <skill_dir>/scripts/fetch_images.py --out .dream-house/images "楼盘名=<详情页URL>/"
python <skill_dir>/scripts/attach_images.py .dream-house/score.json .dream-house/images/manifest.json
python <skill_dir>/scripts/render_report.py .dream-house/score.json
```

`attach_images.py` 会做两件容易漏的事：

1. **把 manifest 的站名和 score.json 的楼盘名做模糊匹配**（`纬地·泊萃` ↔ `纬地泊萃`），避免手工对不上；
2. **给每张户型图补「该户型自身的得房率」**，数据取自 `score.json` 的 `ratios` 字段（**脚本内不含任何得房率数据**）。这是四代宅的核心决策信息——项目宣传的「最高得房率」常常只对应最大户型，主力小户型差得远（差距多少必须现查，不要引用文档里的旧案例）。

> **为什么不放在脚本里**：得房率会因政策口径调整、户型重新报建、销售阶段话术变化而失效，写死在代码里就变成"无声的过期"——报告展示着早就作废的数字，却看起来和今天查的一样新。正确做法是连同来源与核验日期一起写进 `score.json`，由脚本按 90 天窗口校验，过期自动标注。详见 SKILL.md「得房率数据规范」。
>
> **两道校验都要有**：`attach_images.py` 在拼图注时判断一次，`render_report.py` 在渲染时按当前日期再判断一次。图注是写进 `score.json` 的字符串，只做第一道的话，三个月后重新渲染出来的报告仍会显示「刚查过」。

得房率的三种写法（优先级从高到低）：

```json
"ratio_checked_at": "<本次核验日期>",
"ratios": {
  "<面积>": {"v": "<得房率>", "src": "<来源>", "date": "<取得日期>"}
},
"ratio_by_area": {"<面积>": "<得房率，字符串简写>"},
"main_unit": {"name": "<主力户型>", "ratio": "<得房率>", "ratio_checked_at": "<日期>"}
```

`main_unit.ratio` 只在**面积与主力户型一致**时才会被采用，防止把大户型的高得房率错标到小户型上。

渲染器会把图片 **base64 内联**成单文件（超过 460KB 的单图退回相对路径）。这样 HTML 单独发给别人也不会图裂。57 张图约 9MB，属可接受范围；点图放大走内置灯箱（`dhZoom`），不额外存副本。

## 五、渲染命令与交付（WorkBuddy）

```bash
# Windows —— 不传 -o，自动命名为 .dream-house/<需求标题>.html
python <skill_dir>/scripts/render_report.py .dream-house/score.json

# macOS / Linux
python3 <skill_dir>/scripts/render_report.py .dream-house/score.json

# 需要显式指定时
python <skill_dir>/scripts/render_report.py .dream-house/score.json -o ".dream-house/郑州400万四代宅.html"
```

1. **文件名 = 需求标题**（≤10 汉字）。不要叫 `report.html`。同一需求多批次迭代用 `-v2` / `-v3` 后缀；需求变了就生成新标题，不覆盖旧报告。
2. 渲染成功后调用 **`present_files`**，传入 HTML 的**绝对路径**打开预览（这一步必须做，否则用户看不到报告）。
3. 对话内再补一张 **`show_widget`** 可视化（先 `widget_guidelines` 加载规范）：候选横评的维度对比条形图或单个候选的雷达图。浅色主题、浅底深字，颜色语义与风险灯一致（🟢 绿 / 🟡 黄 / 🔴 红）。
4. 收尾一句："报告已生成，这个 HTML 可以直接保存或分享。"

## 六、对话内可视化建议（show_widget）

| 场景 | 画什么 |
|------|--------|
| Top 3-5 候选横评 | 分组条形图：7 个维度的得分对比，或总分 + 风险灯 |
| 单个候选深度解读 | 7 维雷达图（与 HTML 报告里的雷达图口径一致） |
| 预算/通勤取舍 | 双轴散点：横轴通勤时长、纵轴总价，气泡大小=评分 |
| 决策路径 | 流程图：硬条件筛选 → 排雷 → 评分 → 推荐 |

图表里不堆砌数字，只保留影响判断的维度；每个图配一句话结论。
