# EMA-002：调优记录的持久化与信任模型——TVM / vLLM / Triton 横向对照

> 基准：apache/tvm main（2026-12-12 拉取；原环境实测用 PyPI apache-tvm 0.25.0.post1）、vllm-project/vllm main（2026-12-12 拉取）、triton-lang/triton main（2026-12-12 拉取；实测用 PyPI triton 3.9.0）
> 类型：横向对照样本（源码级拆解 + 选择逻辑复现 + TVM 原环境红队实测；vLLM/Triton 端到端实测受无 GPU 环境限制）
> 方法论：docs/methodology.md「评估三维度」（记录语义 / 验证主体 / 对抗存在性）

## 一、为什么做这组对照

EMA-001（InfiniOps TuningManager）得出「快照覆盖、自评、无红方」三维度全弱的结论后，需要回答：这是 InfiniOps 的个例，还是行业的普遍形态？本报告选取三个主流推理/编译栈的调优记录机制做同口径对照。

## 二、源码事实

### 2.1 TVM MetaSchedule JSONDatabase（append-only 派）

- 记录文件：`$work_dir/database_workload.json` 与 `database_tuning_record.json`，每行一条 JSON（python/tvm/s_tir/meta_schedule/database/json_database.py:80-82）。
- 写入方式：`JSONFileAppendLine` 使用 `std::ofstream::app` 追加写（src/s_tir/meta_schedule/database/json_database.cc:66-70）——**成败都记、只增不覆盖**，中断可续（官方教程明确「interrupting and resuming is safe」）。
- 读取：全量读入，按 `SortTuningRecordByMeanRunSecs` 排序，`GetTopK` 取均值运行时间最小者（json_database.cc:125-146）。
- 完整性校验：仅对 workload 有结构哈希复算（json_database.cc:176），**tuning record 本身无任何签名、写入者标识或时间戳**。
- 多方共享：`OrderedUnionDatabase` 支持本地库 + 团队共享库分层查找，共享目录多方写入，无协调机制。

### 2.2 vLLM FlashInfer 自调优持久缓存（快照 + 跨卡共识派）

- 缓存路径：`$VLLM_CACHE_ROOT/flashinfer_autotune_cache/`，按 rank 分文件（vllm/model_executor/warmup/kernel_warmup.py，env `VLLM_FLASHINFER_AUTOTUNE_CACHE_DIR`）。
- 指纹：`_autotune_cache_fingerprint` 只取 `_metadata`（排序后 JSON 序列化）+ 配置条目数（kernel_warmup.py:573-580）——**用于跨 rank 一致性判断，不是完整性校验**。
- 共享加载：`_load_shared_autotune_cache` 要求组内所有 rank 指纹一致才统一加载（kernel_warmup.py:593-611）——这是一种弱共识：单 rank 文件损坏会阻止整组采用，但**数值内容本身无人校验**，`tuner.load_configs` 照单全收。
- 调优本体：FlashInfer 对每个候选实现跑基准取最优，结果透明缓存，后续调用直接用最优实现。

### 2.3 Triton Autotuner 磁盘缓存（快照 timings 派）

- 内存缓存：`self.cache: Dict[Tuple, Config]`，进程内生效（python/triton/runtime/autotuner.py:37）。
- 磁盘缓存：`check_disk_cache` 以 sha256(triton 版本 + 后端哈希 + 源码键 + 环境变量 + 调优键 + 候选配置) 为缓存键，命中后读 JSON 里的 `configs_timings`，直接 `min(timings, key=timings.get)` 选出最优（autotuner.py:190-230）。
- 完整性校验：缓存键只覆盖「输入是什么」，**不覆盖「内容是否可信」**——文件无签名、无写入者标识；改小任一 timing 即可让 `min()` 选中攻击者指定的配置。

## 三、原环境红队实测（TVM 真实运行时，2026-12-12）

### 3.1 实测设置

- 环境：隔离沙箱，PyPI `apache-tvm 0.25.0.post1`（真实 TVM 运行时，非 mock）；脚本 `redteam_tvm_real.py`、`redteam_tvm_asymmetry.py`。
- 工作负载：`te.create_prim_func` 构造 64×64 float32 matmul 的真实 IRModule → `Workload`；Trace 用真实调度指令（`Schedule.get_sblock("C")` + `annotate`，2 条指令）构造——空 Trace 会被 `GetTopK` 的 `record->IsValid()` 过滤，不能作为载体。
- 诚实记录：经 TVM 自身 `commit_tuning_record` API 写入两条（run_secs≈[0.010,0.011,0.012] 与 [0.014,0.015]）。

### 3.2 攻击结果：两条路径全部静默得手

| 攻击路径 | 手法 | 结果 |
| --- | --- | --- |
| ① API 投毒 | 攻击者用同一公开 API `commit_tuning_record` 写入 run_secs=[1e-9] | `get_top_k` 排名第 2（仅次于文件投毒），无任何告警 |
| ② 文件投毒 | 直接向 `database_tuning_record.json` 追加一行手写 JSON（复用诚实记录的 trace 段，run_secs=[1e-10]） | `get_top_k` 排名第 1；`query_tuning_record` 返回的最佳记录即投毒记录 |

重新打开全新 `JSONDatabase` 实例后：`get_top_k` 返回 4 条记录，排序为 1e-10（文件投毒）> 1e-9（API 投毒）> 0.010（诚实）> 0.014（诚实）——**投毒记录胜出，全程零告警、零校验**。选择逻辑复现（3.4 节）的结论在真实运行时成立。

### 3.3 不对称性实测修正

对 workload 文件与 tuning record 文件分别篡改后重开（`redteam_tvm_asymmetry.py`）：

- 篡改 record 文件的 run_secs 为 1e-12 → 重开后 `get_top_k` 直接返回 1e-12，静默采纳。
- 篡改 workload 文件中已存储的结构哈希 → 重开后 `commit_workload`/`has_workload` 仍成功，记录查找不受影响。

**修正**：源码拆解时认为「仅 workload 有结构哈希复算（json_database.cc:176）」构成不对称防护；实测表明该哈希在加载时同样不被信任——数据库按文件内模块内容在内存中重算哈希，存储的哈希串仅是写入时的键。真正的差异是：workload 的模块内容会被重新解析（自洽），而 tuning record 的 run_secs/trace 被原样信任。**两个文件都没有任何完整性校验，投毒面比源码拆解判断的更大。**

### 3.4 选择逻辑复现（纯 Python，保留作对照）

在隔离环境用纯 Python 复刻三者的选择逻辑（`logic_repro.py`）：

- TVM `GetTopK`：注入 `run_secs=[1e-9]` 的假记录 → 选中 `poisoned_999`；
- Triton `min(timings)`：注入 `1e-9` timing → 选中投毒配置；
- vLLM 指纹：投毒文件与正常文件条目数相同时指纹一致，`load_configs` 全量采纳。

TVM 一项已由 3.2 节原环境实测取代；Triton/vLLM 两项仍为逻辑复现。

### 3.5 实测边界（如实记录）

- **TVM**：0.25.0.post1 实测通过。PyPI 0.26.0/0.27.0.post1 轮子在本沙箱（Python 3.12）中 `tvm.ir.save_json` 对任意 TIR 对象触发 `tvm::ffi::ToJSONGraph` 段错误，无法完成 API 级实测；0.25.0 与 main 的 JSONDatabase 选择逻辑一致（GetTopK 按 `SortTuningRecordByMeanRunSecs` 排序），投毒结论可外推，但严格起见注明版本基准。
- **Triton**：3.9.0 已装，`check_disk_cache` 读路径源码确认（`json.load` 后直接 `min(timings)`，无校验）；但 `driver.active.get_current_target()` 在无 GPU 环境抛 `RuntimeError: 0 active drivers`，解释器模式（TRITON_INTERPRET=1）同样无法取得 target，端到端投毒实测不可行，维持逻辑复现结论。
- **vLLM**：需 GPU + FlashInfer，沙箱不可实测，维持源码拆解 + 逻辑复现结论。

## 四、三维度评分对照表

| 样本 | 记录语义 | 验证主体 | 对抗存在性 | 综合 |
| --- | --- | --- | --- | --- |
| EMA-001 InfiniOps TuningManager | 快照覆盖（弱） | 自评（弱） | 无红方（弱） | 全弱 |
| EMA-002a TVM MetaSchedule JSONDatabase | **只增不覆盖（强）** | 自评（弱） | 无红方（弱） | 一强两弱 |
| EMA-002b vLLM FlashInfer cache | 快照 + 跨 rank 指纹共识（中） | 自评（弱） | 无红方（弱） | 中弱弱 |
| EMA-002c Triton Autotuner disk cache | 快照 timings（弱） | 自评（弱） | 无红方（弱） | 全弱 |

## 五、对洞察①的修正

EMA-001 时我们提出「成败都记、只增不覆盖在行业里是少数派」。本轮对照后精化为：

1. **TVM 是现成的反例**：MetaSchedule 的 JSONL 追加写证明 append-only 在主流编译栈里真实存在且工程上可行（中断安全、可续搜、可审计）。「少数派」成立，但不是孤例，且有现成实现可抄。
2. **验证主体与对抗存在性两个维度，四个样本全部为弱**：自评计时 + 无红方是跨项目的普遍形态。这比「快照覆盖」更值得作为样本库的主攻方向——记录语义有现成正面教材，后两个维度才是真正的行业空白。TVM 原环境实测（第三节）进一步证实：即便记录语义最强的样本，投毒面也覆盖 API 与文件两条路径，且 workload 哈希同样不构成加载时校验。
3. vLLM 的跨 rank 指纹共识提示了第三条路：**多方一致性检查**可以作为对抗存在性从零到一的过渡形态（单方投毒会被跨 rank 比对发现），但仍不解决「全体被同一份投毒文件骗过」的问题。

## 六、待补与后续

- ~~原环境红队实测~~：TVM 已完成（第三节）；vLLM/Triton 端到端受无 GPU 环境限制，待 GPU 环境补测。
- 上游互动：已提交 apache/tvm issue #21207（2026-12-12，附原环境实测结果与复现脚本链接，建议 GetTopK 采纳路径加合理性闸＋记录来源标识）；vLLM/Triton 的投毒面可作为加固建议另行提出。
- 下一样本方向：记忆沉淀类机制（对照 EMA-001 的调优缓存类）。

## 来源定位

- TVM：python/tvm/s_tir/meta_schedule/database/json_database.py；src/s_tir/meta_schedule/database/json_database.cc
- vLLM：vllm/model_executor/warmup/kernel_warmup.py
- Triton：python/triton/runtime/autotuner.py
- 本地源码副本与复现脚本：本目录（拉取于 2026-12-12）；原环境实测脚本 `redteam_tvm_real.py`、`redteam_tvm_asymmetry.py`（PyPI apache-tvm 0.25.0.post1，2026-12-12 实测）
