# 跨工具使用：Claude Code / Cursor / Cline / 任何能跑命令的 agent

> 结论：能。而且不用改知识库。
> 本体是「1203 个 HTML + 1954 段语料 + 8.8 MB BM25 索引 + 一个 python 脚本」，
> 跟哪家厂商的 skill 规范没关系。要换的只是**外壳**——文件放哪、frontmatter 认哪些字段、命令怎么调。

---

## 一、为什么这东西天生可移植

| 依赖项 | 实际要求 | 可移植性 |
|---|---|---|
| 语言模型 | 无要求，任何模型读了 command 都能用 | ✅ |
| 运行时 | Python 3.8+（只用标准库：`re` `json` `math` `subprocess` `html.parser`） | ✅ 无 pip 依赖 |
| 网络 | **零**。语料、索引、javadoc 全在本地 | ✅ 内网/断网可用 |
| 路径 | 全部用 `os.path.dirname(__file__)` 推导，无硬编码 | ✅ 解压到哪都能跑 |
| 厂商机制 | 只有"外壳"层不同 | ⚠️ 需要换壳 |

`scripts/ask.py` `scripts/build_corpus.py` `scripts/crawl.py` `scripts/javadoc.py` 第一行就是
`ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))`——这是刻意为之，为的就是今天。

---

## 二、三条路，按"值不值得"排序

| 方式 | 适合谁 | 工作量 | 代价 |
|---|---|---|---|
| **B. MCP server**（推荐） | 支持 MCP 的客户端：Claude Code、Cursor、Cline、Windsurf、Continue、Zed | 已做好，填 3 行配置 | 客户端得支持 MCP |
| **C. AGENTS.md / 规则文件**（推荐） | 所有"会读项目说明"的 agent，包括不支持 skill 也不支持 MCP 的 | 复制一段文本 | 靠模型自觉去查，不保证 |
| A. 复制 SKILL.md | 已有 skills 机制、且格式相近的 | 一分钟 | 各家 frontmatter/目录不同，要裁 |

**B + C 一起上**最稳：MCP 提供"能力"，规则文件提供"什么时候该用"。

---

## 三、路径 A：Claude Code（目录式，不是扁平文件）

Claude Code 的 Agent Skills 是**目录**结构，且 frontmatter 只认 `name` / `description`（必填，≤1024 字符、不含 XML 标签）/ `allowed-tools` 等少数字段 —— 参考
[官方 Agent Skills 文档](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview.md)。

我们用 `export_variant.py` 自动处理了两件它不会替你做的事：

**1. 合并 `whenToUse` 进 `description`。**
DSH 把"做什么"和"何时用"分成两个字段，Claude Code 只有 `description` 一个字段承载触发语义。
不合并就会变成"能力描述很准、但永远不被触发"。

**2. 把 `q.cmd` 换成 `q.py`。**
`q.cmd` 是 cmd.exe 批处理——在 Git Bash / zsh / Linux 里执行会直接失败。
`scripts/q.py` 是等价入口，把 UTF-8 设在 Python 侧（不靠 `chcp`），任何 shell 都能跑。

安装：

```powershell
cd F:\07_DSH\量测系统分析\bpm-expert
python scripts\export_variant.py                    # 产物在 out\multiagent\

# 项目级（跟着仓库走，同事 clone 就有）
Copy-Item -Recurse out\multiagent\claude-code\bpm-expert  .claude\skills\

# 或用户级（全机器所有项目可用）
Copy-Item -Recurse out\multiagent\claude-code\bpm-expert  "$env:USERPROFILE\.claude\skills\"
```

产物长这样：

```
out\multiagent\claude-code\bpm-expert\SKILL.md
```

渲染结果的关键点（已实测）：

```yaml
---
name: bpm-expert
description: AWS PaaS 6.x（炎黄盈动）BPM 与流程开发专家…… 何时使用：要开发/修改 AWS6 流程功能（事件、监听器、表单、BO、会签、加签、定时任务、DW、通知、SLA、子流程）之前，先问它拿准 API 名与参数，再动手写代码
allowed-tools: Bash, Read, Grep, Glob
---
```

正文里的命令已重写为：

```
python "F:/07_DSH/量测系统分析/bpm-expert/scripts/q.py" "会签 参与人 怎么指定" --top 5
```

> 正斜杠是有意的：Git Bash 和 PowerShell 都吃，反斜杠在 bash 里会被当转义。
> 这条命令已实测跑通（返回 `ACTIVITY_CONFIRM_PARTICIPANTS` 页）。

---

## 四、路径 B：MCP server（一次开发，全生态通用）

`scripts/mcp_server.py`：纯标准库实现的 MCP stdio 服务，JSON-RPC 2.0、行分隔帧，零依赖。

暴露两个工具：

| 工具 | 作用 | 参数 |
|---|---|---|
| `bpm_search` | 检索 1033 页 / 1954 段语料，返回带 URL 的排名段落 | `query`(必填) `top` `code_only` `version` |
| `bpm_api` | 查 92 个类的 1578 个方法签名；**查不到自动回落文档检索** | `name`(必填) `top` |

配置（Claude Code 的 `.mcp.json`、Cursor 的 `mcp.json`、Cline 的设置面板，格式都一样）：

```json
{
  "mcpServers": {
    "bpm-expert": {
      "command": "C:/Users/hmbiubiubiu/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe",
      "args": ["F:/07_DSH/量测系统分析/bpm-expert/scripts/mcp_server.py"],
      "env": { "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1" }
    }
  }
}
```

别手抄——生成好的是 `out\multiagent\mcp\bpm-expert.mcp.json`，直接合并进客户端配置。

### 为什么 `bpm_api` 要回落

实测：官方 javadoc 镜像只有 **92 个类**，`BOAPI` / `ProcessAPI` / `TaskQueryAPI` / `ORGAPI` / `AppAPI` / `RuleAPI`
**一个都不在里面**（镜像只收了 `com.actionsoft.sdk.local.SDK` 这类门面的静态方法）。
所以 `bpm_api("createProcessInstance")` 必然 `NO API HIT`。服务端现在会自己转去查文档语料，把答案带回来，
调用方永远拿到内容而不是空字符串。

### 协议健壮性（已实测）

| 帧 | 结果 |
|---|---|
| `initialize`（客户端报 2025-06-18） | 回显客户端版本，`capabilities.tools` ✅ |
| `notifications/initialized` | 正确不回包（通知无 id）✅ |
| `tools/list` | 返回 2 个工具 ✅ |
| `tools/call` → `bpm_search` | `isError=false`，445 字符，URL 正确 ✅ |
| `tools/call` → `bpm_api` | 回落生效 ✅ |
| `tools/call` → 不存在的工具 | `isError=true` + 可读错误（不是把连接搞崩）✅ |
| 非法 JSON | 返回 `-32700 parse error`，服务不退出 ✅ |

调试时设 `BPM_MCP_DEBUG=1`，诊断信息走 stderr（stdout 只留 JSON-RPC 帧，混一点就废）。

---

## 五、路径 C：AGENTS.md / 规则文件（覆盖面最广）

```powershell
python scripts\export_variant.py
# 把 out\multiagent\generic\bpm-expert.agents.md 的内容追加到：
#   - 项目 AGENTS.md / CLAUDE.md
#   - Cursor: .cursor\rules\bpm-expert.mdc
#   - Cline / Roo: .clinerules
#   - 其他：任何开局会读的说明文件
```

这段文本没有 frontmatter，就一段"这是什么、什么时候查、怎么查"。模型读了会自己决定调用。

**这是唯一对"什么机制都不支持"的 agent 也有效的路径**——包括你自己写的 agent 循环。

---

## 六、各工具落点速查

| 工具 | 放哪 | 用哪条路 |
|---|---|---|
| **DSH** | `%USERPROFILE%\.dsh\skills\bpm-expert.md` | 已装好，`skill bpm-expert` |
| **Claude Code** | `.claude\skills\bpm-expert\SKILL.md` 或 `~\.claude\skills\...` | A（目录式）+ B |
| **Cursor** | `.cursor\rules\bpm-expert.mdc` + `mcp.json` | C + B |
| **Cline / Roo Code** | `.clinerules` + MCP 设置面板 | C + B |
| **Windsurf** | `.windsurf\rules\` + `mcp_config.json` | C + B |
| **Continue** | `config.json` 的 `mcpServers` | B |
| **Codex / Gemini CLI** | `AGENTS.md` / `GEMINI.md` | C |
| **自研 agent** | 任意 | C 或直接调 `q.py` |

---

## 七、三个坑（都踩过）

1. **别用 `q.cmd`，用 `q.py`。**
   `q.cmd` 是给 cmd.exe 的。Git Bash、zsh、WSL 里执行会静默失败或报 `command not found`。
   `q.py` 内部自己把 stdout 换成 UTF-8，不依赖控制台代码页。

2. **`whenToUse` 不搬过去，技能就形同虚设。**
   Claude Code / Cursor 都只有 `description` 一个触发字段。`export_variant.py` 已经把两段合并；
   手改的话记得合并，别只复制 description。

3. **绝对路径只在同一台机器有效。**
   `runtime\python.txt` 记的是**安装时的解释器路径**。同事换了机器、换了 Python，得重跑 `install.ps1`。
   想彻底免装，就把 `command` 改成裸 `python`（要求它在 PATH 里、且版本 ≥3.8）。

---

## 八、验证清单

```powershell
# 1. 引擎本身
python scripts\q.py "会签 参与人 怎么指定" --top 3

# 2. 导出三件套
python scripts\export_variant.py
#    → out\multiagent\claude-code\bpm-expert\SKILL.md
#    → out\multiagent\generic\bpm-expert.agents.md
#    → out\multiagent\mcp\bpm-expert.mcp.json

# 3. MCP 服务（手工发一帧）
'{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' | python scripts\mcp_server.py

# 4. 客户端侧
#    Claude Code: /skills 看列表；或直接问"用 bpm_search 查会签参与人"
#    MCP 客户端: 工具面板里应出现 bpm_search / bpm_api
```

---

## 九、一句话给同事

> 这东西不是"Claude 的插件"，是**一个本地知识库 + 一个查询脚本**。
> 哪个工具能跑 `python`，哪个工具就能用它。
> 有 MCP 的接 MCP，有 skill 机制的复制 SKILL.md，什么都没有就把 agents.md 那段贴进项目说明。
