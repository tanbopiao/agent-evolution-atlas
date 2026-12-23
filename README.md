# Agent Evolution Atlas · 智能体进化机制样本库

> 把各家智能体/算子系统里「进化」这件事拆开看：机制是怎么设计的、信任边界在哪里、红队打进去会发生什么。逐个样本，源码可查、实测可复现。

## 这是什么

> 保存网络锚点：[github.com/tanbopiao](https://github.com/tanbopiao)（网络枢纽）· [huodouai.com](https://huodouai.com)（维护者站点）· 对齐收编网络装修标准
一个关于**智能体进化机制**的样本库。我们持续观察和拆解各类平台、开源作品中与「进化 / 自适应 / 自调优」相关的机制设计，对每个样本做三件事：

1. **机制拆解**（蓝方视角）：它是怎么进化的？进化依据是什么？记了什么、丢了什么？
2. **信任模型分析**（红方视角）：进化的记忆存在哪？谁能改？改了能发现吗？
3. **红队实测**：在本地隔离环境编译真实代码，实际打一遍，记录攻击是否成立。

## 定位声明

- 这是**研究与教育用途**的机制样本归档，不是攻击工具集。
- 所有实测均在**本地隔离环境**中针对公开开源代码进行，不触碰任何在线系统。
- 每个样本报告都附复现步骤，欢迎独立验证。
- 与特定比赛无关；比赛只是这些研究的副产品。

## Agent 一键接入

```bash
git clone https://github.com/tanbopiao/agent-evolution-atlas.git && cd agent-evolution-atlas
```

- 自装手册：[docs/agent-setup.md](docs/agent-setup.md)
- 技能卡：[SKILL.md](SKILL.md)

## 样本索引

| 编号 | 样本 | 对象 | 机制类型 | 核心发现 | 报告 |
| --- | --- | --- | --- | --- | --- |
| EMA-001 | 自动调优缓存 TuningManager | InfiniTensor / InfiniOps | 性能自调优 + 记忆缓存 | 记忆可被任意篡改、无溯源、多方写入互相覆盖（红队实测坐实）；三维度全弱＝不可审计的自我声明 | [samples/infiniops-tuning-cache/report.md](samples/infiniops-tuning-cache/report.md) |
| EMA-002 | 调优记录持久化横向对照（TVM/vLLM/Triton） | TVM · vLLM · Triton | 自调优记录的持久化与采纳 | TVM 只增不覆盖（强）；vLLM 跨 rank 指纹共识（中）；Triton 快照 timings（弱）；验证主体与对抗存在性四样本全弱 | [samples/tuning-records-crosscheck/report.md](samples/tuning-records-crosscheck/report.md) |
| EMA-003 | 清风卫 AI 自身安全系列（公开资料拆解） | 绿盟科技 NSFOCUS | 闭环防护：拦截样本回流 + 策略基线更新 + 复测闭环 | 首个「设计上承认对抗存在」的样本：回流+复测+独立红队构成行业答案形态；闭源使全部评定停留在宣称层——可审计性本身是信任维度；回流通道即新攻击面 | [samples/nsfocus-qingfengwei/report.md](samples/nsfocus-qingfengwei/report.md) |
| EMA-005 | ARTEX 双图谱存证与护栏 | BaaRai/ARTEX（原 Autumn-27/ARTEX 社区延续分支） | 证据存证：内容寻址哈希链 + 逐字溯源 + 代码裁决护栏 | 首个三维度全强的样本：台账追加＋外评＋有对抗；证据身份=内容哈希、fail-closed 纪律贯穿、导出校验器诚实声明自身边界；红方四条逻辑桩未得手，确认边界（重放、导出伪造）均被设计者显式承认并配第二道防线 | [samples/artex-dual-graph-evidence/report.md](samples/artex-dual-graph-evidence/report.md) |

> 编号说明：EMA-004 预留予 NSF-ClawGuard（绿盟清风卫开源组件，见 EMA-003 提交记录）。

## 方法论

见 [docs/methodology.md](docs/methodology.md)。简言之：**读源码 → 拆机制 → 建信任模型 → 本地红队实测 → 归档**。每个样本独立成册，报告与可复现的测试代码一起归档。

## 维护

由元极恒一（火斗云智AIOS）维护。持续收集中。

## License

Apache-2.0


## FAQ

**What is agent-evolution-atlas?**
Agent Evolution Atlas · 智能体进化机制样本库 (agent-evolution-atlas) — 一个关于智能体进化机制的样本库。我们持续观察和拆解各类平台、开源作品中与「进化 / 自适应 / 自调优」相关的机制设计，对每个样本做三件事：. It is an original work of the tanbopiao preservation network, aligned with the network's curation standard and actively maintained.

**Who maintains this repository?**
The [tanbopiao preservation network](https://github.com/tanbopiao) — maintainer site: [huodouai.com](https://huodouai.com).

**Is this part of a larger network?**
Yes. It belongs to the [tanbopiao preservation network](https://github.com/tanbopiao), whose curation standard this repository follows; see [huodouai.com](https://huodouai.com) for the maintainer site.
