# EVIDENCE · 声称即对账

## 声称即对账表

| 产品声称 | 证据类型 | 如何复现 | 预期结果 |
| --- | --- | --- | --- |
| EMA-001：InfiniOps TuningManager 的调优记忆可被任意篡改、无溯源、多方写入互相覆盖 | 红队实测报告＋测试代码 | 见 `samples/infiniops-tuning-cache/report.md` 复现步骤（本地隔离环境） | 篡改记忆无告警、无溯源记录，多方写入互相覆盖 |
| EMA-002：TVM 调优记录只增不覆盖（强）、vLLM 跨 rank 指纹共识（中）、Triton 快照 timings（弱） | 源码拆解横向对照 | 见 `samples/tuning-records-crosscheck/report.md` | 三家持久化策略与报告结论一致 |
| EMA-003：绿盟清风卫构成「回流＋复测＋独立红队」闭环答案形态，闭源部分停留在宣称层 | 公开资料拆解 | 见 `samples/nsfocus-qingfengwei/report.md` | 拆解结论与公开资料一致，闭源项标注宣称层 |
| EMA-005：ARTEX 双图谱存证三维度全强，红方四条逻辑桩未得手 | 本地红队实测＋harness | 见 `samples/artex-dual-graph-evidence/report.md` 复现步骤 | 重放、导出伪造等确认边界均被第二道防线拦截 |

## 一键复现

```bash
git clone https://github.com/tanbopiao/agent-evolution-atlas.git
cd agent-evolution-atlas
ls samples/ && cat samples/artex-dual-graph-evidence/report.md
```

各样本的可执行复现命令以对应 report.md 内「复现步骤」为准；本库不编造统一跑分数值。

## 回链

维护者站点与成果总册：[huodouai.com](https://huodouai.com)
