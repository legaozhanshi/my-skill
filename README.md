# my-skill

[![release](https://img.shields.io/github/v/release/legaozhanshi/my-skill?label=bpm-expert&color=blue)](https://github.com/legaozhanshi/my-skill/releases/latest)
[![python](https://img.shields.io/badge/python-3.8%2B-green.svg)](https://www.python.org/)
[![license](https://img.shields.io/badge/license-MIT-lightgrey.svg)](LICENSE)

一组可以直接装进 AI 编程助手的**技能包**（skills）。

> **只想马上用？** → [下载最新 release](https://github.com/legaozhanshi/my-skill/releases/latest)，
> 解压后跑 `install.ps1`，三步搞定。

每个技能 = 一份行为规范 + 一个**本地知识库**。装好之后，AI 在你所在领域的提问上不再凭记忆编 API，
而是先查库、带出处、再回答。

- 零网络依赖：语料和索引都在本地，内网 / 断网环境照常工作
- 零第三方库：只用 Python 标准库，不需要 `pip install`
- 可移植：DSH、Claude Code、Cursor、Cline、Windsurf、自研 agent 都能接

---

## 技能列表

| 技能 | 它是干什么的 | 语料规模 | 体积 | 依赖 |
|---|---|---|---|---|
| **[bpm-expert](bpm-expert/)** | AWS PaaS 6.x（炎黄盈动）**BPM / 流程开发专家**。问它「节点提交前怎么校验」「会签参与人怎么动态指定」「定时任务怎么写」，它给结论 + 官方文档原文 + 可运行代码 | 1120 页官方文档 → 1954 段语料；92 个类 / 1578 个 API 签名 | 27 MB | Python 3.8+ |

---

## bpm-expert 快速开始

### 方式一：下载现成安装包（不用 git）

1. 打开 **[Releases → latest](https://github.com/legaozhanshi/my-skill/releases/latest)**，
   点 `bpm-expert-v1.1.0-20261205.zip`（10.9 MB）下载（仓库里 [bpm-expert/dist/](bpm-expert/dist/) 也有同一份）
2. 解压到任意目录，例如 `D:\tools\bpm-expert`
3. 在这个目录里执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

安装器会自动完成四件事：

```
[ok]   payload complete (corpus + index + scripts)
[ok]   python: D:\Programs\Python\Python313\python.exe  (3.13)
[ok]   python path recorded: runtime\python.txt
[ok]   self test passed - index is queryable
[ok]   skill installed: C:\Users\<你>\.dsh\skills\bpm-expert.md
```

> 它**不会**动你的系统环境，只在解压目录里写 `runtime\python.txt`（记住用哪个解释器），
> 再往 `%USERPROFILE%\.dsh\skills\` 放一个技能文件。

### 方式二：克隆仓库

```bash
git clone https://github.com/legaozhanshi/my-skill.git
cd my-skill/bpm-expert
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

> 仓库里**不含** `raw/`（43 MB 原始 HTML）。它可以用 `python scripts/crawl.py --all` 花 9 分钟重新抓，
> 但正常使用不需要——`corpus/` 和 `index/` 已经包含全部可检索内容。

### 不装技能，只想命令行问

```powershell
cd D:\tools\bpm-expert
.\q.cmd "流程提交前校验必填 怎么拦住"
```

或跨平台（bash / zsh / Git Bash 都能跑）：

```bash
python scripts/q.py "会签 参与人 怎么动态指定" --top 5
```

---

## 怎么问

中文口语直接问，不用记术语。它内置了 24 组「口语 → 平台术语」映射。

```powershell
.\q.cmd "流程提交前校验必填 拦住"          # → TASK_BEFORE_COMPLETE / BPMNError
.\q.cmd "会签 参与人 怎么指定"              # → ACTIVITY_CONFIRM_PARTICIPANTS
.\q.cmd "编号 流水号 自动生成"              # → @sequenceMonth
.\q.cmd "定时任务 每天凌晨跑"               # → Job 注册 + Cron
.\q.cmd "加签 转办 区别"                    # → ACTIVITY_ADHOC_BRANCH
```

真实输出（节选）：

```
Q: 会签 参与人 怎么动态指定   (top=1)

[1] 60.99  ACTIVITY_CONFIRM_PARTICIPANTS
    https://docs.awspaas.com/reference-guide/aws-paas-process-listener-reference-guide/usertask_event/activity_confirm_participants.html
    process_listener > ACTIVITY_CONFIRM_PARTICIPANTS

    | 项 | 说明 |
    | --- | --- |
    | 抽象类 | ValueListener |
    | 接口 | ValueListenerInterface |
    | 返回值 | 一个格式化的字符串值，如果返回null不干涉；格式：参与者账户，
              可在 ProcessExecutionContext 中调用 getParameterOfString("$PARTICIPANTS")
              获得引擎通过路由或 ACTIVITY_ADHOC_BRANCH 事件获取的参与者账户（多个空格隔开）；
              如果多个账户，将按该节点的多例模式进行处理 |
```

常用参数：

| 参数 | 作用 |
|---|---|
| `--top N` | 返回前 N 段（默认 6） |
| `--code` | 只看带代码示例的页面 |
| `--version 6.x` | 锁定文档版本，避免不同版本 API 混用 |
| `--json` | 结构化输出，方便脚本/其它 agent 消费 |
| `--api 方法名` | 查 API 签名，如 `--api createProcessInstance` |

---

## 在 AI 助手里用

### DSH

`install.ps1` 已经把技能装到 `%USERPROFILE%\.dsh\skills\bpm-expert.md`。
新开会话，在技能列表里就能看到 `bpm-expert`，或者直接说「问一下 BPM 专家：……」

### Claude Code / Cursor / Cline / 其它

```powershell
python scripts\export_variant.py
```

会生成三份现成配置：

```
out\multiagent\claude-code\bpm-expert\SKILL.md    # Claude Code：复制到 .claude\skills\
out\multiagent\generic\bpm-expert.agents.md       # 追加到 AGENTS.md / .cursorrules
out\multiagent\mcp\bpm-expert.mcp.json            # MCP 服务配置，客户端通用
```

三种接法的完整说明（目录该放哪、frontmatter 怎么裁、MCP 怎么填）见
[bpm-expert/MULTI-TOOL.md](bpm-expert/MULTI-TOOL.md)。

---

## 它知道什么、不知道什么

**知道**：AWS PaaS 6.x 的流程事件与监听器、表单事件、BO 建模、参与者路由、会签/加签、
定时任务、通知、数据窗口（DW）、子流程、SLA、manifest 配置——覆盖 `docs.awspaas.com` 31 本书。

**不知道**：

- **业务 API 的完整签名**。官方 javadoc 镜像只收了 92 个类，`BOAPI` / `ProcessAPI` / `TaskQueryAPI` /
  `ORGAPI` 一个都不在里面。问这类方法要用 `--api` 之外的路径：查文档里的示例代码，或看你自己的代码库。
- **6.4 之后新增的特性**。语料截至 2024-10-16。
- **你项目里的业务规则**。这类东西在项目自己的 `AGENTS.md` 里，不在官方文档里。

检索质量（20 道真实开发问题自测）：`recall@3 = 90%`、`recall@6 = 100%`、`MRR = 0.745`。

---

## 仓库结构

```
my-skill/
├─ README.md                # 本文件：仓库总览
├─ LICENSE
└─ bpm-expert/              # 技能一：AWS6 BPM 专家
   ├─ README.md             # 造法与原理（为什么要 BM25、为什么要分版本桶、评测怎么做）
   ├─ INSTALL.md            # 三步安装 + 故障排查
   ├─ MULTI-TOOL.md         # 跨工具接入：Claude Code / Cursor / Cline / MCP
   ├─ CODE-INTEGRATION.md   # 接公司代码库的设计稿
   ├─ SKILL.md              # 技能行为规范（模板，安装时渲染）
   ├─ install.ps1           # 安装器
   ├─ pack.ps1              # 打包器（改完语料重新出 zip）
   ├─ q.cmd                 # Windows 命令行入口
   ├─ scripts/              # 抓取 / 建库 / 检索 / MCP / 导出
   ├─ corpus/               # 语料：1033 页 / 1954 段 / javadoc
   ├─ index/bm25.json       # 倒排索引（8.8 MB，64302 个词项）
   ├─ eval/                 # 20 道评测题 + 评测脚本
   └─ dist/                 # 打好的 zip 安装包
```

---

## 自己造一个同类技能

`bpm-expert` 的流水线是通用的，换一批文档就能造别的领域专家：

```
Documentation site
   ↓ scripts/crawl.py        抓（增量 / 按优先级）
   ↓ scripts/build_corpus.py 转 markdown、按标题切段（1200 字 / 200 字重叠）
   ↓ scripts/ask.py --build  建 BM25 索引（标题权重 2.6，同义词扩展 0.9）
   ↓ eval/eval_retrieval.py  评测，改参数必须不掉分
Skill
```

具体每一步为什么这么设计，看 [bpm-expert/README.md](bpm-expert/README.md)。

---

## License

MIT，见 [LICENSE](LICENSE)。语料版权归 [炎黄盈动](https://www.actionsoft.com.cn/) 所有，
本仓库只做本地检索用途，不重新分发文档原文（`raw/` 特意不入库）。
