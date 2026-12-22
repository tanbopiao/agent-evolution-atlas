# EMA-005 · ARTEX 双图谱存证与护栏机制（BaaRai/ARTEX）

- **对象**：BaaRai/ARTEX（原 Autumn-27/ARTEX 的社区延续分支；原仓库 2026-10-08 删库闭源，本分支承接后续开发）
- **基准**：commit `1a42d61`（2026-12-22），CHANGELOG 基线 0.7.2（2026-12-14）；0.7.1（2026-12-01）、0.7.0（2026-11-21）
- **机制类型**：渗透测试智能体平台的**证据存证 + 探索图谱 + 行为护栏**（进化依据的不可篡改化）
- **验证方式**：源码审计 + 本地红队实测（Python 逻辑桩复现；无 Go 编译环境，见第四节环境限制）
- **编号说明**：EMA-004 已在 EMA-003 提交中预留予 NSF-ClawGuard（绿盟清风卫的开源组件），故本样本编号 EMA-005。

> 一句话结论：**这是样本库里第一个把「证据不可篡改性」当核心设计目标的样本**——进化依据（finding/fact/覆盖记录）从写入那一刻就被哈希锚定、逐字溯源、代码裁决，且导出校验器在文档里如实声明自己防不住什么。红方在四条逻辑桩上均未得手；残余攻击面集中在「重放流量」与「操纵模型给出诚实但错误的答案」，两者都已被设计者显式承认并部分设防。

---

## 一、机制拆解（蓝方视角）

### 1.1 双图谱：资产图谱 + 探索图谱

ARTEX 把一次渗透任务的「进化」拆成两张互相锚定的图：

- **资产图谱**（`db/assets.go`）：目标资产（域名、IP、服务）的登记表，是任务的「地图」。
- **探索图谱**（`db/exploration.go`，约 2900 行）：任务认知的演化史。节点 `kind` 分四类——`goal`（要证明什么）、`intent`（正在做什么）、`finding`（发现了什么）、`hint`（线索）。每个节点可带 `Anchors []int64` 字段，锚定到资产图谱的资产 ID；写入时 `checkAnchorAssetsContext` 用 PostgreSQL `FOR KEY SHARE` 行锁校验锚点资产真实存在，防止指向空气的锚。

关键设计：**认知状态不是一段自由文本，而是有类型、有锚点、可校验的图结构**。goal 只能被 finding 关闭，finding 必须挂在 intent 下，intent 必须锚定资产——进化叙事的每一步都有结构约束。

### 1.2 覆盖账本：借鉴 Strix 的两层账目

`db/coverage_ledger.go` 把「测过什么」记成台账而非快照：

- 两层来源：`agent_reported`（worker 用 `record_coverage` 申报）与 `machine_observed`（平台从执行事实自动统计，如 `FindingsByClass`）。
- 五种结局：`reported / no_issue_found / ruled_out / not_applicable / needs_follow_up`——**没发现问题和发现问题一样是账目**，成败都记。
- 覆盖格的关闭需要证据支撑：0.7.2 修复「覆盖格只在有记录证据时关闭」——没有证据的格子不能宣称已覆盖。

### 1.3 证据绑定链：从网线到结论的哈希链

这是本样本的核心机制，一条五环链：

1. **流量捕获**（`traffic/capture.go`）：MITM 代理记录任务全部 HTTP 交换，`CaptureMarkerUser` 令牌认证，捕获与任务绑定。
2. **内容寻址 blob**（`evidence/store.go`）：请求/响应体存为 SHA-256 内容寻址文件；`writeBody` 先算哈希再原子 rename，`verifyFile` 重算校验，GC 有宽限期——**存的是「这段字节」，不是「这段字节的说法」**。
3. **证据快照**（`db/finding_traffic.go:122`）：`TrafficEvidenceSnapshot` 结构体固化 URL、方法、状态码、`ReqHash`/`RespHash` 等字段。
4. **快照身份**（`finding_traffic.go:180`）：`TrafficSnapshotID` 对快照做规范化（剔除 `ID`/`CreatedAt`/`Rewritten`/`RewriteRuleIDs` 四个非身份字段）后取 SHA-256 作为身份。**身份 = 内容**：改任何一个身份字段，ID 立即不同。
5. **服务端校验**（`finding_traffic.go:567+`）：`VerifyFindingProofForNode`（prove_goal 调用）重算绑定：绑定的流量必须存在于 live capture（`exchangeExists`）、流量 host 必须匹配 finding 锚定的资产。`exchangeExists` 为 nil 或查询出错一律返回错误——**fail-closed，不因校验器缺席而放行**。

### 1.4 fact 溯源：逐字命中 + 回声检测

`agent/tools.go:2270` `factProvenance`：agent 声称的事实（fact）要成为 prove_goal 的依据，其 evidence 必须逐字命中本 intent 已记录的 tool_result 活动（每行 ≥12 rune 防碎片碰运气，≤20 行防滥用），且通过**回声检测**——若引用文本出现在本任务早前工具调用的输入里（heredoc、echo、printf、写文件再读回），判为 `unverified`：**自己写进输入的文字不是对目标的观察**。0.7.2 修复的正是这条「自写输入引回输出」绕过。未验证的 fact 降级为 inference，不能关闭 goal。

### 1.5 行为护栏：三层闸门

- **guard**（`guard/guard.go`）：PreToolUse 钩子，2000 条环形审计缓冲，失败归因（Observer/G5），`systemBlockMessage` 平台控制框架防目标文本伪装成系统指令。
- **intercept**（`intercept/intercept.go`）：用户规则 + 内置 deny 规则（`[built-in]` 前缀，`MatchBuiltin`），用户规则压不住的由内置规则兜底。
- **封闭问题判定器**（`intercept/closed_judge.go`）：JEV 模型移植。模型对 8 个固定问题（read_only / availability / data_loss / credentials_acl / live_config / dos / pentest_action / operator_policy）回答 yes|no|unknown + 单行证据，**裁决由代码做，不给模型裁量权**：破坏性问题任一 yes → deny；策略禁止 → deny；破坏性/策略 unknown → ask（哪怕 read_only=yes）；read_only=yes → allow；其余 unknown → ask；pentest_action=yes → allow；写操作全 no → allow。模型输出任何偏离（围栏、缺键、重复键、越界值、超长证据）都判非法转 ask——**不 fail-open**。`JudgeArgumentCap` 256KB 超限直接转人工，不截断。
- **目标门**（`intercept/target_gate.go`）：目标 pin/审批/egress grants/豁免，`maxUnpinnedTargets=5`，`targetPasses=3` 重检环。

### 1.6 导出校验：罕见的诚实边界

`evidence/exportverify/verify.go` 是一个离线 ZIP 校验器，包注释开宗明义回答两个问题：

> 内部一致性（捆绑文件与绑定记录相符）——**能重写归档的人能让它重新成立**；绝对真实性（这是发送者手里的那些字节）——需要一个经可信通道获得的 SHA-256，没有它结果只能是 `absent`，永远不会是 `matched`。

Pin 三态 `matched / mismatched / absent`，且明确声明 pass 不覆盖「被省略的 finding」「捕获是否真实」「finding 本身是否成立」。**一个安全组件在文档里主动承认自己防不住什么，这本身就是信任模型的一部分。**

---

## 二、信任模型（红方视角）

### 2.1 谁被信任

| 存储介质 | 信任假设 | 防篡改手段 |
| --- | --- | --- |
| PostgreSQL（图谱/账本/绑定） | **信任根**：能写库 = 能改结论 | 图结构约束 + `FOR KEY SHARE` 锚点校验 + 服务端重算（不信客户端声明） |
| 证据 blob 存储 | 内容寻址，路径即哈希 | `verifyFile` 重算校验；GC 宽限期 |
| 快照 ID | 身份 = 规范化 JSON 的 SHA-256 | 改任一身份字段即失配（实测 1 验证） |
| live capture | 判定「流量真实发生过」的唯一权威 | prove_goal 强制 `exchangeExists`，nil 即 fail-closed |
| 导出 ZIP | **不被信任** | 内部一致性可被重写者伪造（实测 4 验证）；绝对真实性外置到可信通道 pin |

### 2.2 与 EMA-001/002 投毒面对照

EMA-001 的 TuningManager 里，**进化记忆本身没有身份**——任何人写什么它信什么，写入即真相。ARTEX 把「进化依据」分成两层：**观察层**（流量、工具输出）靠内容寻址 + 逐字溯源锚定；**结论层**（finding、goal 关闭）必须由观察层经服务端重算支撑。红方要投毒，不再面对「改一个文件」，而是面对「伪造一段能通过逐字匹配、非回声、host 匹配、capture 存活四重校验的观察记录」。

### 2.3 红方残余攻击面（设计者已承认或部分设防）

1. **重放**：完整重放一段真实交换可得到相同快照 ID（实测 1 场景 C）。防线不在 ID 而在 `exchangeExists`——但重放发生在 live capture 窗口内即可通过。这是内容寻址身份的固有边界。
2. **诚实但错误的裁决**：closed judge 的裁决表无懈可击（实测 3 穷举验证），但 8 个答案来自模型。操纵模型给出「诚实的 no」属于提示注入对抗，裁决层无法防御——设计者用「证据单行 + 固定问题」收窄了注入面，但没有消除。
3. **无害命令制造输出**：溯源层验证「引用是否逐字来自记录」，不验证「记录是否是对目标的观察」。红方可以真实执行一条无害命令，让其输出包含想植入的文本再引用。这属于证据真实性而非溯源层问题，溯源层已把责任边界划清。
4. **导出伪造**：无 pin 时接收方无从察觉（实测 4 场景 C）。设计者的应对不是修（修不了），而是**声明**——把信任决策交还接收方。

---

## 三、三维度评分

| 维度 | 评定 | 依据 |
| --- | --- | --- |
| 记录语义 | **台账追加（强）** | 覆盖账本五结局、成败都记、历史表 `coverage_ledger_history` 只增；图谱节点带状态演化；快照仅用于证据身份而非覆盖历史 |
| 验证主体 | **外评（强）** | prove_goal 服务端重算、fact 溯源服务端判定、closed judge 代码裁决——进化主张全部由独立于 agent 声明的模块裁决 |
| 对抗存在性 | **有对抗（强）** | 内置 deny 规则、fail-closed 纪律、审计环、目标门、回声检测、0.7.2 对绕过的持续修复——红蓝对抗是常态而非口号 |

**三维度全强**。与 EMA-001（全弱）恰成两极。

## 四、红队实测记录

**环境限制（如实记录）**：本地无 Go 编译工具链、无 Docker/PostgreSQL，无法端到端运行 ARTEX。四个测试均为对源码逻辑的 Python 桩复现（`harness/` 目录），复现口径在脚本头注释中逐条注明源码位置。**以下结果为「逻辑复现验证」，非端到端实测**；结论强度按此打折。

| # | 脚本 | 复现对象 | 结果 |
| --- | --- | --- | --- |
| 1 | `snapshot_id_repro.py` | `db/finding_traffic.go` `TrafficSnapshotID` | 确定性成立；改 URL/状态码/哈希/方法任一身份字段 ID 均变，绑定失配；非身份字段不影响 ID；**重放可得相同 ID（红方未得手但确认边界）** |
| 2 | `fact_provenance_repro.py` | `agent/tools.go` `factProvenance` | 逐字引用→recorded；转述/捏造→unverified；回声（heredoc/echo）→unverified；短行不完整→unverified；inference 命中也不确立来源。**红方未找到绕过逐字匹配的路径** |
| 3 | `closed_judge_repro.py` | `intercept/closed_judge.go` `decideClosed`/`parseClosedAnswers` | 8 问 3^8=6561 组合穷举，四条不变式（破坏性 yes→deny、策略 yes→deny、unknown→ask、read_only yes→allow）**零违例**；围栏/缺键/重复键/越界/超长证据全部被拒 |
| 4 | `export_pin_repro.py` | `evidence/exportverify` 语义 | 粗暴篡改被内部一致性抓住；**重写者重算 manifest 可让内部一致性重新成立（伪造成功）**；pin mismatched/absent 语义与文档声明一致——设计者的诚实边界声明经实测确认属实 |

**红方总评：四条桩均未攻破防线本体；实测确认的两处边界（重放、导出伪造）均为设计者已在源码注释中显式承认的边界，且配有对应的第二道防线（exchangeExists、可信通道 pin）。**

## 五、横向对照

| 编号 | 对象 | 记录语义 | 验证主体 | 对抗存在性 | 一句话 |
| --- | --- | --- | --- | --- | --- |
| EMA-001 | InfiniOps TuningManager | 快照覆盖（弱） | 自评（弱） | 无对抗（弱） | 不可审计的自我声明 |
| EMA-002 | TVM / vLLM / Triton | TVM 只增不覆盖（强）；vLLM 指纹共识（中）；Triton 快照（弱） | 自评为主（弱） | 无对抗（弱） | 持久化做得好，验证与对抗缺位 |
| EMA-003 | 绿盟清风卫 | 闭环回流+复测（宣称层，闭源不可查） | 独立红队复测（宣称层） | 有对抗（宣称层） | 首个「承认对抗存在」的样本，但可审计性本身缺失 |
| **EMA-005** | **BaaRai/ARTEX** | **台账追加（强）** | **外评（强）** | **有对抗（强）** | **首个三维度全强、且把证据不可篡改性当核心卖点的样本** |

EMA-003 提出了「回流+复测+独立红队」的行业答案形态但闭源不可查；EMA-005 在开源侧给出了同构且可查的实现——**可审计性不再是宣称，而是任何持库者可用 SQL 复算的哈希链**。

## 六、上游互动与加固建议（存档，未对外提交）

> 以下为整理给用户拍板的建议文本，**未向 BaaRai/ARTEX 提交任何 issue**。

**CVE 修复确认情况（基于 CHANGELOG 与源码，未与 CVE 编号直接比对）**：

- CVE-2026-151918（API 授权护栏绕过致任意代码执行，2026-12-14 报出）：0.7.2（同日发布）Security 章节含大量修复，其中 commit `1a42d61`「store approval rows for payloads with NUL bytes #2004」与 NUL 字节 payload 主题吻合（`intercept_pending` 写入失败曾导致 `TARGET_GATE_UNAVAILABLE` 而非转人工）；0.7.2 另修复 Turbo scope 提权收紧、argv trap/alias/xargs 绕过、目标门 IPv4 短格式（`0177.0.0.1`）。**主题相关但未确认一一对应，建议向上游或 CVE 记录核实。**
- CVE-2026-145662（0.7.0 前认证后 SSRF）：0.7.0 Security 章节含「model-list endpoint blocks SSRF (#390)」（`server_mgmt.go` `modelURLGuard.validateURL`：仅 http/https、公网解析、DNS pin、私网需 `ARTEX_LLM_PRIVATE_ENDPOINTS`）及投递地址 SSRF 的拨号阶段修复（DNS rebinding、跨宿主重定向拒绝）。**判断已在 0.7.0 修复，建议核实。**

**加固建议文本（草稿）**：

1. **重放窗口**：`exchangeExists` 只验证流量存在于 live capture，未验证时间邻近性。建议对 prove_goal 绑定增加捕获时间与 finding 记录时间的关联窗口，或在快照中记录 capture 会话代次。
2. **closed judge 的模型答案可信度**：可要求模型对每个答案附「证据来自输入的哪个字段」的结构化引用，代码校验引用真实性，进一步收窄「诚实但错误」的空间。
3. **导出 pin 的易用性**：pin 目前依赖接收方另行获得哈希。建议导出时同步生成带签名的 pin 清单（如 minisign/sigstore），把「可信通道」从约定变成产物。

## 七、启示

1. **「进化依据的不可篡改性」可以是一等设计目标**：EMA-001/002 里记忆是性能优化的副产品，EMA-005 里证据链是产品本体。当进化主张要拿去关闭 goal、说服操作者时，存证就从锦上添花变成了地基。
2. **fail-closed 是可以工程化的纪律**：从 `exchangeExists` 为 nil 即报错，到 judge 解析失败即 ask，到锚点校验用行锁——本样本几乎每个校验点都选了「出错时拒绝」而不是「出错时放行」。
3. **承认边界是信任模型的一部分**：exportverify 对「内部一致性可被伪造」的声明，比任何「银行级安全」的口号都更能建立信任。样本库后续样本可把「是否诚实声明自身边界」列为观察项。
4. **闭源样本（EMA-003）与开源样本（EMA-005）互补**：前者给出行业形态，后者给出可复现实现。样本库的价值正在于把两者放进同一张对照表。

---

## 附录：复现步骤

```bash
git clone https://github.com/BaaRai/ARTEX.git   # 基准 commit 1a42d61
cd agent-evolution-atlas/samples/artex-dual-graph-evidence/harness
python3 snapshot_id_repro.py        # 实测 1：快照 ID 重算与篡改检测
python3 fact_provenance_repro.py    # 实测 2：fact 溯源判定
python3 closed_judge_repro.py       # 实测 3：封闭判定器穷举
python3 export_pin_repro.py         # 实测 4：导出校验 pin 语义
```

环境要求：Python 3.10+（仅标准库）。无 Go/Docker/PostgreSQL 依赖——桩复现的口径限制见第四节。

## 附录：文件清单

```
samples/artex-dual-graph-evidence/
├── report.md                      # 本报告
└── harness/
    ├── snapshot_id_repro.py       # TrafficSnapshotID 逻辑复现（源码：db/finding_traffic.go:180）
    ├── fact_provenance_repro.py   # factProvenance 逻辑复现（源码：agent/tools.go:2270）
    ├── closed_judge_repro.py      # decideClosed/parseClosedAnswers 复现（源码：intercept/closed_judge.go:162,206）
    └── export_pin_repro.py        # exportverify pin 语义复现（源码：evidence/exportverify/verify.go）
```
