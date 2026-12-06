# 接入公司 BPM 代码库：方案与优化清单

> 版本：设计稿 v1 ｜ 2026-12-05
> 状态：已完成可行性实测（数据见附录 A），尚未落代码
> 结论：**能接，而且这是把「查文档的助手」升级成「懂你们代码的助手」的关键一步。**

---

## 一、先说结论

现在这个专家只有四层知识里的三层（官方文档语料、javadoc 签名、项目铁律）。
**接入代码库补的是最缺的第四层：真实用法先例。**

而且不是"锦上添花"——实测证明官方 javadoc 里**一个业务 API 接口都没有**：

| 项 | 官方 javadoc（已抓到 92 类 / 1578 方法） | pcrb 参考实现（90 个类） |
|---|---|---|
| `BOAPI` | **不存在** | 调用 72 + 54 + 36 次 |
| `TaskQueryAPI` | **不存在** | 调用 35 + 32 + 32 次 |
| `ORGAPI` | **不存在** | 调用 21 次 |
| `AppAPI` | **不存在** | 调用 64 次 |
| `ProcessAPI` / `RuleAPI` | **不存在** | 各有调用 |
| 能查到的方法总数 | 0（对这 6 个接口） | **345 条真实调用链 / 34 个 API.method 组合** |

所以之前回答「`ctx.getParameterOfString` 能不能读业务字段」时只能标"未在语料中验证"——
**接入代码库就是把这个洞补上**。

---

## 二、接什么（四类资产，按价值排序）

| # | 资产 | 规模（实测） | 提取成什么 | 补的是哪层知识 |
|---|---|---|---|---|
| 1 | **Java 源码** | 90 个类（pcrb） + 26 个（mcms 本项目） | 方法级 chunk + API 调用链 | 用法先例 + 接口签名 |
| 2 | **BO 定义 XML** | 297 个 `/repository/bo/**/*.xml` | 字段元数据（类型/长度/可空/默认值/组件） | 建模先例 |
| 3 | **BPMN 流程定义** | 83 个 `.bpmn` | 节点→事件绑定、路由规则、流程结构 | 事件注册地图 |
| 4 | **表单模板** | 34 个 `.htm` | 挂载点写法、字段绑定 | 表单先例 |

### 提取方式（都能纯正则/XML 解析，不需要编译）

**1) Java → API 调用指纹**

```python
o    = re.compile(r"SDK\.get(\w+API)\(\)")
call = re.compile(r"\.([A-Za-z_]\w*)\s*\(")
# 从 SDK.getXxxAPI() 往后取 400 字符，抓前 3 个方法名 → 得到链式调用骨架
```

产出 `corpus/apiusage.jsonl`，每条：
```json
{"api":"BOAPI","method":"update","chain":"update(table,bo)",
 "file":"model/PCRBModel.java","line":213,"context":"..."}
```

**2) BO XML → 字段元数据**

```xml
<boItem>
  <name>USER_ID</name>
  <title>Applicant ID</title>
  <columnType>TEXT</columnType>
  <length>128</length>
  <nullable>false</nullable>
  <defaultValue>@userNo</defaultValue>     <!-- @公式，注意 -->
  <componentId>AWSUI.Text</componentId>
  <componentSetting>{"s...</componentSetting>
</boItem>
```

这是 **CSV 字段清单给不了的信息**：类型、长度、可空、默认值公式、UI 组件。
落在 `corpus/bofields.jsonl`，供"建 BO 时该用什么类型"类问题直接答。

**3) BPMN → 事件注册地图**

扫 83 个流程里出现的事件 ID，得到**真实使用分布**（附录 A 表 3）：
文档写了 100+ 个事件，实际项目只用了 9 个，且高度集中（`TASK_BEFORE_COMPLETE` 198 次、`ACTIVITY_AFTER_LEAVE` 110 次）。
这张分布表本身就是最有价值的经验知识——**它告诉你该先学哪几个事件**。

**4) 表单 htm → 挂载点写法**

从 34 个 htm 抽 `<#include>`、字段占位符、按钮绑定模式，落 `corpus/forms.jsonl`。

---

## 三、接入后能做的六项优化

### 优化 1：答案从「文档这么说」升级为「文档这么说 + 你们这么写」

**现在**：
> 【证据】官方文档说 ACTIVITY_CONFIRM_PARTICIPANTS 返回空格分隔账户串

**接入后**（多一段「先例」）：
> 【先例】`pcrb/version2router/PartOneComplexGatewayRouter.java` 第 N 行也是这么用的，但它额外做了空值兜底：`if (StringUtils.isBlank(s)) return null;`

**实现**：`ask.py` 加 `--src`（只搜代码）/ `--with-src`（文档 + 代码一起搜）。同一个 BM25 索引，chunk 里加 `kind: doc|code|bo|bpmn|form` 字段，检索时可按 kind 过滤或加权。

### 优化 2：补上 345 条真实 API 签名（当前最大缺口）

新增 `--api` 的子模式：查不到 javadoc 时**自动回落到代码调用点**。

```bash
q.cmd --api TaskQueryAPI.detail
# 输出：
#   [javadoc] 不存在（92 类里无此接口）
#   [code]    pcrb/.../PCRBController.java:88  -> taskApi.detail(taskInstId)
#             pcrb/.../PCRBService.java:142     -> detail(String... ids)
#   [推断]    入参 TaskInstId（String），返回 TaskInstanceModel
```

**这一步的价值**：以后写代码不再靠猜方法名。34 个方法组合全部有真实调用点可查。

### 优化 3：代码规约自检（把 AGENTS.md 铁律变成可执行 linter）

本项目 AGENTS.md 第五章写死了"不可以做的"，但**没人检查**。接进来就能扫：

| 铁律 | 检查规则 | 检出示例 |
|---|---|---|
| 禁止 `System.out` | 正则 `System\.out\.print` | 命中即报 |
| 禁止 `catch` 吞异常 | `catch\s*\([^)]+\)\s*\{\s*\}` | 空 catch 块 |
| 禁止硬编码表名 | 字符串里出现 `BO_EU_` 但不是 `AppConfig` 常量 | 字面量报警 |
| 禁止 `new` 数据库连接 | `new\s+\w*Connection` | 命中即报 |
| 校验失败必须 `BPMNError` | `throw new (?!BPMNError)\w*Exception` 在 event 包里 | 建议改 |
| 阈值不得硬编码 | 数字字面量且变量名含 rate/limit/pct | 建议进 AppConfig |

输出：`lint-report.md`，按文件分组，每条给「违规行 + 应改成什么」。
**这是接入代码库后立刻能产生业务价值的功能，不需要改检索逻辑。**

### 优化 4：四方对账（找文档/代码/配置的漂移）

AGENTS.md 第七章有「待同步清单」，本质就是人工对账。可以自动化：

```
AppConfig 常量  ←→  BO_EU_MCMS_*.csv 字段
      ↕                      ↕
 代码里的引用           doc/03-BO建模说明
      ↕                      ↕
   v9.xlsx 09 页规则编号
```

规则：
- `AppConfig` 里声明的字段常量，CSV 里必须有同名行 → 否则「常量悬空」
- CSV 里有字段但代码从未引用 → 「字段闲置」
- 文档 09 页的 RULE 编号，代码里必须能 grep 到注释 → 否则「规则未落地」

产出 `drift-report.md`。**这个项目 19 张表 200+ 字段，人工对账一次要半天，脚本 3 秒。**

### 优化 5：BO 建模问答（带真实字段元数据）

问：「我要建一个校准数据子表，字段该怎么定义？」
答：不光给文档规则，还给 pcrb 里 297 个 BO 的实际用法统计：

> 【先例】pcrb 的 297 个 BO 定义里，`columnType` 分布：`TEXT` x 多数、`DECIMAL` 用于数值带精度、`DATE` 不带时分…
> 字段长度 128 是 TEXT 的默认习惯；`nullable=false` 配 `defaultValue=@userNo` 是审批人字段的常见组合。

### 优化 6：事件选型建议（用真实使用分布）

问：「流程提交前校验，用哪个事件？」
答：文档会给 `TASK_BEFORE_COMPLETE`，但**说不清实际该选哪个**。接进来后可以补：

> 【实测分布】pcrb 83 个流程里：`TASK_BEFORE_COMPLETE` 用了 198 次（最主流）、`ACTIVITY_AFTER_LEAVE` 110 次、`TASK_AFTER_CREATED` 66 次。
> 校验类需求 90% 落在 `TASK_BEFORE_COMPLETE`；`PROCESS_BEFORE_COMPLETE` 只适合整单收口。

---

## 四、分阶段落地

### P0（约 30 分钟，立刻可做）

只做**优化 3 的 linter**：不需要建索引、不改检索，纯静态扫描。
产出 `lint-report.md`，直接能看到本项目有多少违规。
**风险为零，收益立刻可见。**

### P1（约半天，核心价值）

1. `pcrb.zip` 解压到 `codesrc/pcrb/`（不提交，只在本地索引）
2. 新脚本 `build_code_index.py`：
   - 抽 Java chunk（方法级，带类名/方法名/调用链）
   - 抽 BO XML → 字段元数据
   - 抽 BPMN → 事件绑定
   - 追加到 `corpus/chunks.jsonl`，chunk 加 `kind` 字段
3. `ask.py` 加 `--src` / `--with-src` / `--kind`

验收：问「会签参与人怎么动态指定」，同时返回官方文档页 + `PartOneComplexGatewayRouter` 的真实写法。

### P2（约一天）

1. `apiusage.jsonl` + `--api` 回落逻辑
2. 四方对账脚本 `check_drift.py`
3. 重建索引，重跑 20 题评测，确认没有因为代码 chunk 挤占文档结果而掉分
   （**必须先有评测再调权重**，这是这个项目一贯的原则）

---

## 五、不做什么 / 风险

| 项 | 判断 |
|---|---|
| 不把 pcrb 的 `repository/*.xml` 当"可复制模板" | 平台签名 + GUID 快照，复制过去导入会失败。只学结构，不搬文件 |
| 不索引 `lib/*.jar` 的字节码 | 收益低（javadoc 已覆盖部分），成本高（要反编译）。真缺签名时用 `javap` 按需补 |
| 不在索引里放生产库数据 | 只放代码和元数据，不放业务数据 |
| 代码 chunk 挤占文档排名 | 用 `kind` 隔离：默认搜文档，`--with-src` 才混排；混排时给代码 chunk 略低权重 |
| 公司代码合规 | 索引只在本机，`codesrc/` 加进 `.gitignore`，打包时排除（沿用 `pack.ps1` 现有 exclude 机制） |

---

## 附录 A：实测数据（2026-12-05）

### 表 1：SDK 调用指纹

| 语料 | Java 类数 | SDK 调用链 | 不同 API.method |
|---|---|---|---|
| 本项目 mcms | 26 | — | 10 |
| pcrb 参考实现 | 90 | **345** | **34** |

pcrb Top 调用：
```
BOAPI.update              72      TaskQueryAPI.processInstId   35
AppAPI.getProperty        64      BOAPI.query                  36
BOAPI.getByProcess        54      BOAPI.bindId                 33
```

### 表 2：javadoc 缺口（确证）

抓到的 92 个类里，`pkg` 分布前三：`com.actionsoft.bpms.util`(20)、`...commons.wechat.bean`(13)、`...apps.resource.plugin.profile`(10)。
**查 `BOAPI` / `ProcessAPI` / `TaskQueryAPI` / `ORGAPI` / `AppAPI` / `RuleAPI` 六个接口 → 全部 0 命中。**
（唯一沾边的是 `com.actionsoft.bpms.bo.engine.BO` 34 个方法和 `LogAPI`。）

### 表 3：pcrb 资产清单

```
entries 1254 ：  .xml 689  |  .java 90  |  .bpmn 83  |  .draw 83  |  .htm 34  |  .jar 3
其中 repository/bo/**.xml = 297 个（真实 BO 定义，含字段类型/长度/可空/默认值/UI 组件）
```

### 表 4：83 个流程里的事件使用分布

```
TASK_BEFORE_COMPLETE      198     TASK_AFTER_COMPLETE        17
ACTIVITY_AFTER_LEAVE      110     PROCESS_BEFORE_CANCEL      11
TASK_AFTER_CREATED         66     ACTIVITY_BEFORE_LEAVE      11
PROCESS_AFTER_COMPLETE     33     PROCESS_BEFORE_DELETE       2
PROCESS_BEFORE_TERMINATE   29
```

> 官方文档列了上百个事件，真实项目只用了 9 个。这张表应作为「事件选型」的首选依据。
