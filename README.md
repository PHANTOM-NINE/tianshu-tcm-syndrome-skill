# 天枢中医辩证

> 带逐页原版出处的中医辨证问诊 Skill。不是关键词搜索，而是 **多轮追问 → 反转点识别 → 纠偏 → 证型-原方映射 → 溯源呈现 → 三方案整合交付**。
>
> 输出为「病理机制 + 方药 + 食补 + 功法」一体 HTML，药材/食材/食疗实拍图与功法跟练视频抽帧按证型直接填充；所有引文过 `cite_check` 闸门。
>
> ⚠️ **学术参考，非医疗建议。** 不编造剂量、不假填充素材、不脱离原版开方。

---

## 一、实现背景与解决的痛点

通用大模型做中医问诊有四个老问题：

| 痛点 | 本 Skill 的解法 |
|---|---|
| **凭记忆开方、出处错乱** | L0 唯一事实来源 = 29 部权威古籍逐页蒸馏库（31086 条，含书名+页码+原版影像路径）；`cite_check.py --strict` 逐条字面核验，错引即中止 |
| **只问局部、答案与本人对不上** | L1.5「全身十问」先扫寒热/汗/头身/二便/饮食/胸腹/耳目/睡眠/腰膝/情欲十维度，`syndrome_rank.py` 排本/标/兼三层证型，再进病种专属反转点 |
| **一错到底、不会改判** | L2 纠偏三件套：撤回错误方 → 改判证型 → 重出方剂；新证据推翻旧判断时显式执行 |
| **方案单薄、图文不符** | L4 第八件套「方药 + 食补 + 功法」三位一体；v5 起药材/食材/食疗实拍图与功法全长有声视频、抽帧按证型与功法名**直接填充**，无对应素材如实标占位 |

**为什么不用微调**：2026-12-06 真实病例端到端对照（裸底座 Qwen2.5-3B-4bit vs 三档 LoRA）证实微调负收益——LoRA 三档对 3 例真实医案全部退化成「方剂：未标注+出处」，丢失辨证链；裸底座 3/3 输出完整证型/治法/方剂。准确性靠**闸门 + 模板 + 溯源库**，不靠微调。

## 二、使用效果

三份已交付的真实病例（点击即在病例内展示具体图文视频，见 `病例档案/`）：

| 病例 | 功法视频/抽帧 | 食材图 | 食疗图 | 药材图 | 本地引用缺失 |
|---|---|---|---|---|---|
| 小儿眼胞痰核 | 1 / 10 | 52 | 13 | 8 | 0 / 95 |
| 鼻鼽虚寒型 | 1 / 10 | 60 | 13 | 9 | 0 / 104 |
| 中恶烟毒闭窍 | 1 / 10 | 54 | 12 | 6 | 0 / 94 |

- 三份成品均 **0 外链、0 过期文案、本地媒体引用缺失 0**；视频 `preload=none` 点击加载，断网可看。
- `tests/test_gates.py` 回归 **19/19 通过**；`search.py` 溯源检索实测正常。
- 规模：A 轨权威蒸馏库 31086 条 / 29 部；功法库 108 部 / 185 版本 / 1381 招式 / 33 证型；食补库 18 证型 / 247 食材 / 117 食疗方 / 448 条本草引文；药材图索引 604 味；精简后实拍 29 条全长有声高清功法视频（6.15h / 3.48GB）+ 290 张招式抽帧。

## 三、安装与触发

### 方式一：安装为 Skill（推荐）

把本仓库克隆到 Agent 的 skills 目录，目录名与 `SKILL.md` 的 `name` 一致：

```bash
# Claude / 通用 agents skills 目录
git clone https://github.com/PHANTOM-NINE/tianshu-tcm-syndrome-skill.git ~/.claude/skills/天枢中医辩证
# 或本机的 ~/.agents/skills/
git clone https://github.com/PHANTOM-NINE/tianshu-tcm-syndrome-skill.git ~/.agents/skills/天枢中医辩证
```

重开会话后，直接描述症状即自动命中，例如：

> 「我鼻塞、早上打喷嚏流清涕、怕冷、后背发凉，反复半个月了，帮我辨证看看」

或显式点名：

> 「用天枢中医辩证帮我分析这个病例」

`SKILL.md` frontmatter 的触发词：`天枢`、`辨证`、`辩证`、`问诊`、`中医`、`症状`、`证型`、`病因`、`求方`、`把脉`、`调理`、`食补`、`养生功法`、`跟练`。

### 方式二：不安装，直接引用

在对话中说明：「按 `<本仓库路径>/SKILL.md` 的流程走」。

## 四、工作流（L0–L4）

```
L0  素材层      scripts/search.py <关键词>        蒸馏库召回带逐页出处原文（唯一事实来源）
L1.5 全身十问   剧本/_全身十问.md + syndrome_rank.py  十维度扫描 → 本/标/兼三层证型
L1  反转点清单  剧本/<病种>.md                     病种专属必问，推翻初判的关键症状
L2  纠偏三件套  撤回 → 改判 → 重出                 出现新证据时显式执行
L3  证型→原方   从 L0 召回原文取方                 绝不造方
L4  呈现硬规则  输出规范.md + 三道闸门              病理机制首节 + 六件套 + 食补 + 功法
```

**三道自动闸门**：
1. `scripts/cite_check.py --strict`：每条「引文 + 声称书名页码」必须字面命中蒸馏库
2. `scripts/render_delivery.py <交付数据.json>`：渲染前强制过引文闸门
3. `scripts/verify.py`：L4 硬规则自检（方名白名单、剂量、出处、溯源）

**完整流程**：`L1.5 全身十问 → syndrome_rank.py 排本标兼 → search.py 检索 → 填 交付数据/<方名>.json → render_delivery.py（内嵌 cite_check）→ verify.py 自检`，最终用 `build_final_delivery.py` 生成三方案整合 HTML。

## 五、技术细节

- **语言与依赖**：Python 3；核心检索/核验/渲染脚本仅依赖标准库；`opencc` 可选（繁简归一，缺失时按原词匹配）。
- **路径自定位**：所有脚本用 `BASE = dirname(dirname(__file__))` 自定位仓库根，不写死绝对路径，拷贝/迁移后直接可跑。
- **双轨溯源**：发布版含 A 轨权威 29 部（`data/distilled/rag/*.jsonl` + `data/distilled_jishiliangfang/rag/*.jsonl`），逐条标 `verify_status` 与来源等级；`full` 轨可选，不随包分发。
- **数据驱动交付**：`scripts/build_final_delivery.py` 按四份 manifest 索引（`100本愺照片/herb_manifest.json`、`养生功法/media/food_manifest.json`、`养生功法/media/v3_manifest.json`、`养生功法/data/gongfa_kb.json`），做别名归一（葱→葱白、附子→炮附子、南星·半夏→天南星/半夏、苏合香丸→苏合香），本地相对路径零外链。换病例只改一份 `病例档案/<病例>.delivery.json`。
- **诚实边界**：无对应实拍的功法（六字诀/太极拳/易筋经等）与库内暂无可靠图的药材如实标占位，绝不假填充；A 严格总账合规 `verified=0`（冻结标记在位），引用时按蒸馏快照口径标注。

## 六、媒体资源获取（可选）

本仓库随附**全部代码、知识库、索引清单与三份示例交付 HTML**（约 77MB）。大体积媒体未随仓库分发，按需下载：

| 类别 | 清单 | 目标目录 | 体积 |
|---|---|---|---|
| 功法全长有声视频 + 抽帧 | `养生功法/media/v3_manifest.json` | `养生功法/media/v3_video/`、`v3_frames/` | ~3.76GB |
| 药材实拍图 | `100本愺照片/herb_manifest.json` | `100本愺照片/藥材照片/` 等 | ~360MB |
| 食材图 / 食疗成品图 | `养生功法/media/food_manifest.json` | `养生功法/media/food_images/`、`food_recipe_images/` | ~43MB |

```bash
# 配置媒体包地址后（环境变量或 --base），一键拉取
TIANSHU_MEDIA_BASE="https://<你的媒体包根URL>" python3 scripts/fetch_media.py --all
```

未下载媒体时，`build_final_delivery.py` 仍可运行，对应位置自动显示「来源待定」占位；把媒体放回上述目录后重跑即可直接填充。

## 七、目录结构

```
SKILL.md                    Skill 定义与触发描述（frontmatter）
config.json                 版本、A 轨路径、合规口径、病机传变网络
README.md / CHANGELOG.md / LICENSE
交付说明_v5.md              总口径：数据源、成品、重建命令、文档清单
输出规范.md / 输出速查卡.md  交付标准与一页速查
剧本/                       L1.5 全身十问 + 病种专属剧本
scripts/                    search / syndrome_rank / cite_check / render_delivery /
                            verify / build_final_delivery / fetch_media
data/distilled*/rag/*.jsonl A 轨权威蒸馏库（31086 条）
交付数据/                   方剂数据结构模板与固化实例
病例档案/                   问诊卡、delivery.json、三份 v5 成品 HTML
养生功法/                   功法库 KB、推荐脚本、媒体清单、采集文档
食补方案/                   食补库 KB、117 食疗方、448 引文
100本愺照片/herb_manifest.json  604 味药材图索引
tests/test_gates.py         闸门回归测试（19 断言）
```

## 八、重建交付 HTML

```bash
cd ~/.agents/skills/天枢中医辩证
python3 scripts/build_final_delivery.py 病例档案/20261213_鼻鼽虚寒型.delivery.json
python3 tests/test_gates.py
```

## 九、诚实边界

- 输出仅供学术参考，非医疗建议；不编造剂量、不替代执业医师诊断。
- 罕见病、急症、产科、儿科高危场景请走正规医疗。
- 视觉终审（药材/食材图真伪肉眼核对）需由带视觉能力的模型会话按 `视觉终审_新会话交接.md` 执行；文本层核验已通过。

## License

见 [LICENSE](LICENSE)。
