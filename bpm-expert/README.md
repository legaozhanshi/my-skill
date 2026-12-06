# AWS6 BPM 专家：造法与使用

> 目标：把 docs.awspaas.com 的 AWS PaaS 6.x 文档变成**可随时咨询的本地专家**，
> 在写流程功能前先问它，拿到「用哪个事件、哪个 API、哪个参数、哪个版本」再动手。
>
> 本目录已经是**跑通状态**，不是方案稿。下面每个数字都是实测产出。

> **只想用、不关心原理？**
> 三步安装见 [INSTALL.md](INSTALL.md)，或回[仓库首页](../README.md#bpm-expert-快速开始)。
> 这份文档讲的是**怎么造的、为什么这么造**——给要维护、改造、或想照做一套的人看。

---

## 一、先想清楚：为什么不能只靠"把文档丢给大模型"

三个硬约束决定了架构：

| 约束 | 后果 | 解法 |
|---|---|---|
| 1120 页文档，约 4000 万字符，塞不进任何上下文 | 无法一次性全文输入 | 先切块建索引，按问题检索 |
| 平台 API 名是**精确字符串**（`TASK_BEFORE_COMPLETE`、`getParameterOfString`） | 语义相似度会把 `TASK_AFTER_COMPLETE` 和 `TASK_BEFORE_COMPLETE` 混为一谈 | 检索必须做**精确名加权**，不能纯向量 |
| 文档站混版本（6.4.3 / 6.4.AGA / 64ga / 6.x） | 拿到 6.4.3 的写法去写 6.x 会编不过 | 索引里带 version 字段，检索**默认按大版本分桶** |

所以选型：**BM25 + 同义词扩展 + 精确名加成 + 版本分桶**，不是向量库。
理由很实在 —— 本地没有 embedding 服务，而这套词法检索在 20 题基准上跑到 **recall@3 = 90%、recall@6 = 100%**，够用了。真需要语义召回时再挂向量做二路融合，不影响现在的结构。

---

## 二、四层知识，缺一层就会答错

单靠官方文档只能答"平台怎么设计的"，答不了"我们项目该怎么写"。所以要四层：

| 层 | 内容 | 来源 | 解决什么问题 |
|---|---|---|---|
| **L1 官方文档语料** | 1033 页 / 1954 chunk | `raw/` ← `crawl.py` 抓 31 本书 | 事件有哪些、参数是什么、配置怎么填 |
| **L2 API 签名** | 92 类 / 1578 方法 | `corpus/javadoc.jsonl` ← `javadoc.py` | 方法名、返回类型、参数个数 |
| **L3 项目铁律** | AGENTS.md 第四章 R1~R14、第五章 API 白名单 | 项目根 `AGENTS.md` | 我们项目的表名、字段、编码规则、禁用写法 |
| **L4 参考实现** | `com.awspaas.user.apps.pcrb.zip`（已上线流程） | 解包读代码 | 真实工程里 Event/Job/Cmd 怎么落地 |

**裁决顺序**：L3 项目铁律 > L4 参考实现 > L1 官方文档 > L2 javadoc。
理由：官方文档讲"平台能做什么"，项目铁律讲"我们必须怎么做"，冲突时以后者为准（比如文档说可以直接改 BO，但 R12 要求先写审计）。

**已知缺口（诚实记录）**：精简版 javadoc 只有 92 个类，`BOAPI` / `ProcessAPI` 这类接口的完整方法签名**不在里面**（`SDK` 只有门面 `public static BOAPI getBOAPI()`）。
→ 补法：L4 的 pcrb.zip 里有真实调用，从调用点反推签名；或在有完整 SDK jar 的环境跑 `javap`。**在补齐之前，凡涉及 BOAPI 具体方法签名，专家必须标注「未在语料中验证」，不许编。**

---

## 三、流水线（5 步，全部可重跑）

```powershell
$py='C:\Users\hmbiubiubiu\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
$env:PYTHONIOENCODING='utf-8'
cd F:\07_DSH\量测系统分析\bpm-expert

# 1) 抓文档（增量；--force 全量重抓；--max-priority 1 只抓核心书）
& $py scripts\crawl.py --all
& $py scripts\crawl.py --list          # 看 31 本书清单与优先级

# 2) 建语料（HTML → markdown 块 → chunk）
& $py scripts\build_corpus.py

# 3) 建索引
& $py scripts\ask.py build

# 4) 抓 API 签名
& $py scripts\javadoc.py

# 5) 跑评测，改动后必须不掉分
& $py eval\eval_retrieval.py
```

**关键实现点（踩过的坑，别改坏）**

1. **TOC 全量解析**：GitBook 3 每页左侧栏 `div.book-summary` 含整本书完整目录 → 一次解析拿到全书 URL，不用 BFS 爬。这是 1120 页能在 9 分钟内抓完的原因。
2. **正文选择器**：`//div[contains(@class,'page-inner')]/section[1]`。选错会把侧栏导航文字一起入库，污染检索（表现为"每页都命中"）。
3. **代码块必须原样保留**：`pre` 不转义、不折行，单独收集 `code_langs`。平台开发的答案 80% 在代码块里。
4. **chunk 按 `##`/`###` 切，最大 1200 字符，重叠 200**。切太碎会丢失上下文（事件说明和参数表被拆开），切太粗会让 BM25 的标题权重失效。
5. **跨版本去重**：同一篇文档在 6.x 和 6.4.3 各有一份，用 `(sidebar_path, heading)` 指纹去重，保留 priority 高的。否则 top6 里会出现 3 个版本的同一条，浪费召回位。
6. **curl 不可用就用 urllib**：本机沙箱里 `curl.exe` 报 `SEC_E_NO_CREDENTIALS`，python `urllib` + 关闭证书校验可直连。别在这上面耗时间。

---

## 四、检索策略：三层加成让"问得口语也能问到术语"

```
用户问："流程提交前想校验必填，不通过就不让提交"
        ↓ 同义词扩展（synonyms.json）
加：["校验","validate","FORM_COMPLETE_VALIDATE","人工任务"]
        ↓ BM25（K1=1.4, B=0.72）+ 标题权重 2.6
        ↓ 精确 API 名子串命中 ×1.35
        ↓ 版本分桶 + 跨版本去重
top6 命中 activity_event/task_before_complete.html（得分 104.38）
正文第 1 段就写着："返回值：返回 false，任务完成被阻止"
```

**为什么标题权重给到 2.6**：文档的标题就是 API 名（`TASK_BEFORE_COMPLETE`、`ACTIVITY_CONFIRM_PARTICIPANTS`），用户在正文里描述需求时不会说 API 名，但正确页面的标题一定是 API 名。标题权重高 = 用需求描述能捞出 API 名。

**同义词表怎么维护**：`scripts/synonyms.json`，24 组，key 用 `|` 分隔多个触发写法，value 是平台术语（权重 **0.9**）。
只加**真正会说的口语**，不要堆砌 —— 加错词会让评测掉分，加完必须跑 `eval_retrieval.py` 验证。

**为什么是 0.9 而不是更低**：这是实测出来的，不是拍的。
初版用 0.55，结果问「加签 追加审批人」时，"审批"这个泛词在 DMN 文档里高频出现，把正确页顶到 3 名以外。
把权重提到 0.9 后需求型问法直接命中 `PROCESS_ACTIVITY_ADHOC_BRANCH`，代价是 **MRR 从 0.762 降到 0.745，recall 完全不变（90%/100%）**。
这个交换是划算的：recall 决定"找不找得到"，MRR 只决定"翻几下"。精心维护的同义词是强信号，不该被压成弱信号。

---

## 五、三种用法

### 用法 1：命令行直接问（最快）

```powershell
& $py scripts\ask.py "会签 参与人 ACTIVITY_CONFIRM_PARTICIPANTS" --top 5
& $py scripts\ask.py "定时任务 cron 表达式" --code --top 3     # 只看带代码块的
& $py scripts\ask.py "BPMNError 边界事件" --version 6.x        # 锁定版本
& $py scripts\ask.py "BO 查询 bindId" --json                   # 给程序用
& $py scripts\ask.py --api "createProcessInstance"             # 查方法签名
```

输出含：得分、标题、sidebar 编号路径、URL（可点开核对原文）、正文片段。**答案必须带 URL**，方便你回原文验证 —— 这是防幻觉的第一道闸。

### 用法 2：装成 DSH 技能（日常咨询）

```powershell
# 用安装器（推荐，会自动探测 python + 渲染路径 + 自检）
powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1

# 不装技能、只留命令行
powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -SkipSkill
```
装到 `C:\Users\<你>\.dsh\skills\bpm-expert.md`（扁平 `.md` + frontmatter 结构）。**注意装的是默认用户根 `~/.dsh/skills`，不是 `~/.dsh/redteam/skills`**——后者只有「红队模式」预设会扫，其他预设（如无限制模式）根本看不到，`/skill` 里也不会列出来。之后对话里说"问一下 BPM 专家"就会自动加载。

> 注意：`SKILL.md` 是**模板**，里面有 `{{BPM_EXPERT_HOME}}` / `{{PY}}` 两个占位符，必须由 `install.ps1` 渲染成真实路径。手工复制过去不渲染，路径会指向别人的机器。

### 用法 4：打包发给别人

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File pack.ps1
# → dist\bpm-expert-v1.0.0-20261205.zip   (59.66 MB → 10.91 MB)
```

`pack.ps1` 会自动：统计语料规模写入 `VERSION.txt`、跑评测记录分数、**排除 `runtime/`（本机 python 路径，绝不能外发）和 `_out/`**、校验 zip 完整性。
收件人拿到 zip 只需 `INSTALL.md` 的三步：解压 → 跑 `install.ps1` → 试 `q.cmd`。

### 用法 3：给别的 agent 用（Claude Code / Cursor / Cline / 自研）

三种接法，详细步骤见 [MULTI-TOOL.md](MULTI-TOOL.md)：

```powershell
# A. 导出成别家格式
python scripts\export_variant.py        # → out\multiagent\{claude-code,generic,mcp}\

# B. MCP 服务（Claude Code / Cursor / Cline / Windsurf 通用）
python scripts\mcp_server.py            # 暴露 bpm_search + bpm_api

# C. 任意脚本直接调
python scripts\ask.py "会签 参与人" --json
```

`ask.py --json` 输出结构化结果，任何 agent 都能调。适合做成"流程开发前置检查"：
写代码前先 `--json` 问一次，把命中的 URL 和片段塞进上下文，再动手。

**移植性已经做到位**：语料/索引/javadoc 全在本地、零网络、零 pip 依赖（只用标准库），
脚本路径全部 `os.path.dirname(__file__)` 推导。换的只是外壳，不是能力。

---

## 六、怎么判断这个专家靠不靠谱

**不要看它答得像不像，看评测分数。**

```powershell
& $py eval\eval_retrieval.py
# N=20  recall@3=90.0%  recall@6=100.0%  MRR=0.762
```

- `recall@3`：正确页进前三的比例 —— 决定"第一眼看到的是不是对的"
- `recall@6`：进前六的比例 —— 决定"翻两下能不能找到"
- `MRR`：正确页排名的倒数均值 —— 决定"要不要往下翻"

**改动检索逻辑后，任何一项掉分就回滚。** 加同义词、调权重、改切块大小都要跑这一关。

`eval/questions.jsonl` 目前 20 题，按真实开发场景写（事件校验 / BPMNError / 表单事件 / BO / 公式 / Job / 会签 / 子流程 / 通知 / 表单权限 / 撤回终止删除 / 复活 / MVC / DW / 上下文 / 加签转办 / SLA / manifest / 网关 / 边界事件）。
**提问时越像真需求越好**，不要写"TASK_BEFORE_COMPLETE 的用法"这种自带答案的题 —— 那测不出东西。

---

## 七、持续维护

| 触发条件 | 动作 |
|---|---|
| 官方文档更新（看页面底部 Last Update） | `crawl.py --all --force` → `build_corpus.py` → `ask.py build` → 跑评测 |
| 只想知道某本书有没有更新 | `crawl.py --book <id>`（增量，自动跳过未变页） |
| 项目铁律变了（AGENTS.md 改版） | 改 `SKILL.md` 的 L3 段，不用重建索引 |
| 发现答不准的题 | 先加进 `eval/questions.jsonl`，跑到掉分 → 再调 `synonyms.json` 或权重 → 分数回来才算修好 |
| 拿到完整 SDK jar | 跑 `javap` 补 `javadoc.jsonl`，把 92 类扩到全量，L2 缺口就补上了 |

**一句话原则：先有评测，再调参数。没有评测的调参就是在猜。**

---

## 八、目录

```
bpm-expert/
├─ SKILL.md              # 专家行为规范（模板，含 {{占位符}}，由安装器渲染）
├─ README.md             # 本文件：造法与原理
├─ INSTALL.md            # 给同事的三步安装说明
├─ MULTI-TOOL.md         # 跨工具使用：Claude Code / Cursor / Cline / 自研 agent
├─ CODE-INTEGRATION.md   # 接公司代码库的设计稿（先例检索 / 规约 linter / 四方对账）
├─ install.ps1           # 安装器：探测 python + 渲染 SKILL.md + 装进 ~/.dsh/skills
├─ pack.ps1              # 打包器：dist/bpm-expert-v<ver>-<date>.zip
├─ q.cmd                 # 命令行入口（cmd.exe 用，纯 ASCII，转发到 ask.py）
├─ scripts/
│  ├─ crawl.py           # 抓 31 本书（增量 / --force / --max-priority）
│  ├─ build_corpus.py    # HTML → pages.jsonl + chunks.jsonl
│  ├─ ask.py             # 检索（BM25 + 同义词 + 精确名 / --api 查签名）
│  ├─ q.py               # 跨平台命令行入口（bash/zsh/Git Bash 都能跑）
│  ├─ mcp_server.py      # MCP stdio 服务：bpm_search + bpm_api，零依赖
│  ├─ export_variant.py  # 导出 claude-code / generic / mcp 三种外壳
│  ├─ javadoc.py         # 抓 92 类 API 签名 → javadoc.jsonl
│  ├─ synonyms.json      # 24 组口语→术语映射
│  └─ probe.py           # 单页结构探查（调试用）
├─ raw/                  # 31 本书 1120 个 HTML（40 MB）+ manifest.jsonl
├─ corpus/               # pages.jsonl 1033 页 / chunks.jsonl 1954 块 / javadoc.jsonl
├─ index/bm25.json       # 倒排索引 64302 terms（8.8 MB）
├─ eval/                 # questions.jsonl 20 题 + eval_retrieval.py
├─ out/multiagent/       # export_variant.py 的产物（不进打包）
└─ _out/                 # 抓取与评测日志（证据链，别删）
```
