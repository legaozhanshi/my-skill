# AWS6 BPM 专家 · 安装说明

> 一个离线可用的 AWS PaaS 6.x 流程开发顾问。**不联网、不调大模型**，纯本地检索
> 1120 页官方文档 + 1578 个 API 签名，查"这个功能该用哪个事件、哪个 API、参数怎么填"。
>
> 解压 → 跑一条命令 → 完成。全程约 1 分钟。

---

## 一、你需要什么

| 项 | 要求 | 说明 |
|---|---|---|
| Windows | 10 / 11 / Server 2016+ | 只用 PowerShell 5.1 自带功能 |
| Python | **3.9 或更高** | 装了就行，不需要 `pip install` 任何东西（零第三方依赖） |
| 磁盘 | 约 60 MB（压缩包 11 MB） | 解压后语料 + 索引 + 原始页 |
| 网络 | **不需要** | 语料已打包，离线可用 |

没装 Python？去 https://www.python.org/downloads/ 下 3.9+，安装时**勾选 "Add Python to PATH"**。

---

## 二、安装（三步）

### 1. 解压

把 zip 解压到一个**路径不含特殊字符**的目录，例如：

```
D:\tools\bpm-expert
```

> 路径里别带 `&`、`%`、`!` 这类字符，cmd 脚本会解析出错。

### 2. 跑安装器

在这个目录里打开 PowerShell（Shift + 右键 → "在此处打开 PowerShell 窗口"），执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

看到这些就是成功：

```
  [ok]   home: D:\tools\bpm-expert
  [ok]   payload complete (corpus + index + scripts)
  [ok]   python: C:\Python312\python.exe  (3.12)
  [ok]   python path recorded: runtime\python.txt
  [ok]   self test passed - index is queryable
  [ok]   skill installed: C:\Users\<你>\.dsh\skills\bpm-expert.md
```

**安装器做了四件事**：记下 python 路径、自检索引能查、把技能文件渲染好、装进 DSH 技能目录。

### 3. 试一下

```bat
q.cmd "会签 参与人 怎么指定"
```

出结果就装好了。

---

## 三、怎么用

### 用法 A：命令行直接问（推荐，最快）

```bat
rem 用你自己的话问，不用记 API 名
q.cmd "流程提交前想校验必填 不通过就不让提交"
q.cmd "会签 参与人 怎么指定"
q.cmd "加签 追加审批人"
q.cmd "撤回 终止 删除 有什么区别"
q.cmd "编号 流水号 按年月自增怎么配"
q.cmd "子流程 返回值 边界事件捕获"

rem 只看带代码示例的页
q.cmd "定时任务 cron" --code

rem 多给几条候选
q.cmd "表单字段只读权限" --top 8

rem 已知方法名，查签名和参数
q.cmd --api createProcessInstance
q.cmd --api getParameterOfString

rem 输出 JSON（给程序/agent 用）
q.cmd "BO 查询 bindId" --json
```

参数速查：

| 参数 | 作用 |
|---|---|
| `--top N` | 返回条数，默认 6 |
| `--code` | 只返回含代码块的页 |
| `--version 6.x` | 锁定版本 |
| `--all-versions` | 不做跨版本去重（想看全部版本时用）|
| `--json` | 结构化输出 |
| `--api <名字>` | 切到 API 签名查询模式 |

**每条结果都带原始 URL**，点开就能核对原文 —— 这是防止被错误答案误导的第一道保险。

### 用法 B：在 DSH 里当技能用

安装器已经把 `bpm-expert.md` 放进技能目录。**重启会话**后，直接说：

> 问一下 BPM 专家：会签的参与人怎么动态指定？

它会按固定五段作答：`【结论】【证据】【实现】【坑】【没查到】`，`【证据】`必须带 URL。

### 用法 C：给别的 agent / 脚本调用

```powershell
# 任意脚本
& python D:\tools\bpm-expert\scripts\ask.py "会签 参与人" --json

# 其他 AI 工具（Claude Code / Cursor / Cline / Windsurf）
python D:\tools\bpm-expert\scripts\export_variant.py    # 生成各家格式
python D:\tools\bpm-expert\scripts\mcp_server.py        # 或起 MCP 服务
```

三种接法的完整步骤（目录该放哪、frontmatter 怎么裁、MCP 配置怎么写）见
解压目录里的 `MULTI-TOOL.md`。

---

## 四、安装到别的位置 / 只装命令行

```powershell
# 换安装目录（先把 zip 解压到那里，再在解压目录里跑）
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -Dest D:\tools\bpm-expert

# 不装技能文件，只要命令行
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -SkipSkill

# 装到别的技能目录（默认已是 %USERPROFILE%\.dsh\skills，一般不用改）
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -SkillsDir D:\my\skills

# 技能文件已存在时强制覆盖（默认会先备份 .bak-时间戳）
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -Force
```

---

## 五、出问题怎么查

### DSH 里 `/skill` 列表看不到 bpm-expert

DSH 的技能目录**按预设分开扫描**，装错根目录就会出现"文件明明在、就是搜不到"：

| 目录 | 谁扫它 |
|---|---|
| `%USERPROFILE%\.dsh\skills\` | **所有预设**（默认用户根，rank 400）← 应装这里 |
| `%USERPROFILE%\.dsh\redteam\skills\` | 只有「红队模式」（`customSkillDirs` 私有根） |
| `<项目>\.dsh\skills\`、`<项目>\.agents\skills\` | 该项目内的会话 |

判断依据：打开 `%USERPROFILE%\.dsh\.agent-presets\<预设>\agent.cordis.yml`，看 `skill-filesystem` 那一行——没有 `customSkillDirs` 就只扫默认根。

修法（把文件挪到默认根即可）：

```powershell
mkdir "$env:USERPROFILE\.dsh\skills" 2>nul
copy "$env:USERPROFILE\.dsh\redteam\skills\bpm-expert.md" "$env:USERPROFILE\.dsh\skills\bpm-expert.md"
```

技能清单会热更新，一般立刻出现在 `/skill` 里；仍看不到就重开会话。

### 提示 `python: command not found` / 打开 q.cmd 闪一下就没了

Python 没进 PATH。两条路：

1. 重装 Python 并勾选 "Add Python to PATH"；
2. 或者手工指定：在 `bpm-expert\runtime\` 下建一个 `python.txt`，里面写 python.exe 的完整路径（一行，不要引号），例如：
   ```
   C:\Python312\python.exe
   ```
   然后重跑 `install.ps1`。

### 输出中文乱码

`q.cmd` 里已经 `chcp 65001` + `PYTHONUTF8=1`。如果还乱码，多半是终端字体问题，换成 Windows Terminal 或 PowerShell 窗口执行；也可以直接用 `scripts\ask.py`：

```powershell
$env:PYTHONIOENCODING='utf-8'
python scripts\ask.py "会签 参与人"
```

### `powershell ... cannot be loaded. The file is not digitally signed`

执行策略拦了。**必须带 `-ExecutionPolicy Bypass`**：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

或者完全跳过安装器，手工两行：

```powershell
# 1) 记下 python 路径
mkdir runtime
"C:\Python312\python.exe" > runtime\python.txt
# 2) 复制技能文件（自己把占位符改成实际路径；目录不存在先建）
mkdir "%USERPROFILE%\.dsh\skills" 2>nul
copy SKILL.md "%USERPROFILE%\.dsh\skills\bpm-expert.md"
```

### `self test returned no hit`

索引和语料不配套（可能只拷了一半）。检查这两个文件都在：

```
corpus\chunks.jsonl
index\bm25.json
```

缺了就从 zip 重新解压完整目录。真要重建（需要联网抓文档）：

```powershell
python scripts\crawl.py --all
python scripts\build_corpus.py
python scripts\ask.py build
```

### 查不到 / 答案不对

先确认这三件事：

1. **问法太抽象**。"怎么做流程"这种问不出东西，换成"提交前校验必填 拦住"；
2. **用 `--top 8` 多给几条**，正确答案常在 2~6 位；
3. **点开 URL 看原文**。如果你能确认某个页应该有答案却没被检索到，把问题记下来反馈给我 —— 加进评测集再调。

---

## 六、这个专家知道什么、不知道什么

**知道**（来自官方文档 + javadoc）：
流程事件（节点/任务/流程/子流程/边界/定时）的清单与返回值语义、监听器参数、表单规则与字段属性、BO 建模与增删改查、会签/加签/转办、定时任务与 SLA、通知邮件、数据窗口、部署打包、`SDK` 门面方法签名。

**不知道**（诚实边界）：
- `BOAPI` / `ProcessAPI` 等接口的**完整方法签名** —— 官方精简 javadoc 只有 92 个类，门面之外缺失。这类问题会标「未在语料中验证」，需要你查 IDE 补全或 `javap`。
- **你们项目的业务规则** —— 那在各自项目的 `AGENTS.md` / 需求文档里。
- 平台源码级实现细节。

**遇到不知道的，它应该说"查不到"，而不是编一个。**如果它编了，请把那段对话发我。

---

## 七、内容与版本

```
语料    31 本书 / 1120 页 / 1954 个检索块
签名    92 个类 / 1578 个方法
文档站  Last Update 2024-10-16（各书版本：6.x 为主，另有 6.4.3 / 6.4.AGA / 64ga）
评测    20 题基准：recall@3 = 90%  recall@6 = 100%  MRR = 0.762
```

跑评测随时可以复现：

```powershell
python eval\eval_retrieval.py
```

**改任何检索参数（同义词、权重、切块）之后必须跑一次，掉分就回滚。**

---

## 八、目录说明

```
bpm-expert\
├─ install.ps1        ← 安装器（跑这个）
├─ q.cmd              ← 命令行入口（日常用这个）
├─ SKILL.md           ← 技能模板（安装器会渲染）
├─ README.md          ← 造法与原理（想知道怎么做的看这个）
├─ INSTALL.md         ← 本文件
├─ VERSION.txt        ← 构建信息与内容统计
├─ scripts\           ← ask.py 检索 / crawl.py 抓取 / build_corpus.py 建库 / javadoc.py
├─ corpus\            ← 语料（chunks.jsonl / pages.jsonl / javadoc.jsonl）
├─ index\bm25.json    ← 倒排索引
├─ eval\              ← 20 题基准 + 评测脚本
├─ raw\               ← 31 本书原始 HTML（重建索引时才需要，可删但要重抓）
├─ runtime\           ← 安装生成（python.txt）
└─ manifest.jsonl     ← 抓取清单（每页的来源与校验哈希）
```

---

需要更新到最新官方文档时：`python scripts\crawl.py --all` → `build_corpus.py` → `ask.py build` → `eval_retrieval.py`。
