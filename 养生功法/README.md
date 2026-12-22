# 养生功法 + 食补 对症知识库（v5 · 2026-12-22 定档）

给「中医辨证问诊 skill」的**第八件套**：辨证后，在方药之外同时给出**食补 + 养生功法**两套对症方案，形成「方药 + 食补 + 功法」三位一体。

**v5 交付口径**：不再单独产出功法/食补离线手册。药材、食材、食疗实拍图与功法全长有声跟练视频/招式抽帧已按证型与功法名**直接填充**进 `病例档案/*_问诊交付.html`（由 `../scripts/build_final_delivery.py` v5 生成），零外链、本地相对路径、`preload=none` 点击加载。

## 数据规模

| 库 | 规模 | 说明 |
|---|---|---|
| 功法库 | **108 部功法 / 185 个版本 / 1381 个招式 / 33 类证型** | 同名功法多流派版本全收（八段锦 13 版、六字诀 8 版…） |
| 食补库 | **18 证型 / 247 食材 / 117 食疗方 / 448 条本草原文引文** | 448 条引文 100% 逐字命中本草经典原文 |
| 功法实拍（精简后） | **29 条全长有声高清 / 290 张抽帧** | 八段锦 1、八部金刚功内外 2、06 自我按摩与穴位保健 18、10 站桩与桩功 9、鑫成八极拳完整演练 1；详见 `media/视频采集交付说明.md` 第十二节 |
| 食补实拍 | **食材 58 张 / 食疗成品 101 张** | `media/food_manifest.json`，18 证型食疗方 100% 命中 |
| 药材实拍 | **604 味（ok 602）** | `../100本愺照片/herb_manifest.json`，交付时做别名归一 |

## 目录结构

```
养生功法/
├── README.md                    本说明
├── raw/*.json                   14 份一手收集原始数据（功法）
├── data/gongfa_kb.json          功法统一知识库（合并去重+证型归一）
├── data/功法全表_含武术拳种.md    全量功法速查表
├── scripts/                     知识库构建、推荐与采集脚本
│   ├── build_kb.py              raw → 功法KB
│   └── recommend.py             ★ 对症检索主入口（功法+食补）
├── media/
│   ├── v3_manifest.json         ★ 29 条实拍视频清单（当前唯一有效清单）
│   ├── v3_video/                29 条全长有声 H.264+AAC mp4（3.48GB）
│   ├── v3_frames/               290 张抽帧（每条 10 帧）
│   ├── food_manifest.json       食材 58 + 食疗 101 图清单
│   ├── food_images/             食材实拍图
│   ├── food_recipe_images/      食疗成品图
│   ├── 视频采集交付说明.md       全采集过程+终态（十三节）
│   └── 食补图片质检报告.md       食补图名一致性终审记录
├── 视频爬取计划.md / 视频采集与转码计划.md   采集期计划留档
└── 视频终审_新会话交接.md        视觉终审新会话交接说明
食补方案/
├── raw/*.json                   18 证型一手食补数据
├── data/shibu_kb.json           食补统一知识库
└── scripts/build_shibu_kb.py    raw → 食补KB
```

## 怎么用（接入 SKILL 的 L4 第八件套）

```bash
# 一次检索出「功法 + 食补」两套对症方案
python3 养生功法/scripts/recommend.py --zheng 脾虚,肾精亏 --top 3

# 看某部功法的完整招式分解
python3 养生功法/scripts/recommend.py --zheng 脾虚 --detail gongfa_001

# 功法 + 食补全文输出
python3 养生功法/scripts/recommend.py --zheng 阴虚火动,失眠 --full

# 机器可读 JSON / 列出全部可检索证型
python3 养生功法/scripts/recommend.py --zheng 脾虚 --json
python3 养生功法/scripts/recommend.py --list-zheng
```

证型参数支持别名与口语（如 肾虚→肾精亏、阴虚火旺→阴虚火动、失眠→心肾不交、气郁→肝郁气滞），繁简自动归一。

## 生成最终交付（v5）

知识库更新与最终交付生成：

```bash
python3 养生功法/scripts/build_kb.py                 # 重建功法KB
python3 食补方案/scripts/build_shibu_kb.py           # 重建食补KB
python3 scripts/build_final_delivery.py <病例.delivery.json>   # 生成填充全部本地媒体的问诊交付HTML
```

`build_final_delivery.py` 按证型读 `食补方案/data/shibu_kb.json` + `养生功法/media/food_manifest.json` + `100本愺照片/herb_manifest.json`，按功法名读 `养生功法/data/gongfa_kb.json` + `养生功法/media/v3_manifest.json`，把药材/食材/食疗实拍图和跟练视频/10 帧抽帧直接填充进交付 HTML。别名归一与渲染细节见 `../scripts/最终交付媒体填充_执行步骤.md`；验收与总口径见 `../输出规范.md` 第十节、`../交付说明_v5.md`。

**覆盖范围诚实标注**：KB 108 部 / 185 版本为学术知识全量；实拍视频仅精简后 29 条，未命中实拍的功法（六字诀、太极拳、易筋经等）在交付 HTML 中如实标注「本地功法库暂无该功法实拍视频」，绝不假填充。唯一短边<720P 为 seq75 五脏养生桩 544×960（源站上限）。

## 数据来源与溯源

- **功法**：八段锦/五禽戏/易筋经/六字诀/金刚长寿功/站桩/太极拳/导引古籍（《诸病源候论》《老老恒言》《遵生八笺》《寿世青编》）/健身气功官方套路/抖音B站高频养生操/自我按摩/呼吸吐纳/妇幼老人功，共 14 路检索，标注 `source_level`（classical_text / modern_official / folk_oral / modern_derivation）与来源 URL。
- **食补**：从本仓库 `工程/data/fulltext/` 的本草经典逐字提炼，448 条引文全部核验命中（神农本草经/本草纲目/本草从新/本草备要/备急千金要方/肘后备急方等），非药食同源的纯药物已排除。

## 诚实边界

两套库均为**学术参考，非医疗建议**。功法按体质/禁忌量力而行，急性期/孕产/严重心脑血管病等遵医嘱；食疗不能替代治疗，具体用药须执业中医师面诊处方。完整边界见各证型卡片与交付 HTML 末尾「诚实边界」字段。
