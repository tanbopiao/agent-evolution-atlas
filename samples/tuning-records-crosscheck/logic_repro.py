# 选择逻辑复现（非原环境实测）：复刻 TVM GetTopK 与 Triton min(timings) 的选择逻辑
import json

# --- TVM: JSONDatabaseObj::GetTopK 按 SortTuningRecordByMeanRunSecs（均值运行时间升序）取前 K ---
# 复刻：记录按 run_secs 均值排序，最小者胜出
records = [
    {"impl": "honest_A", "run_secs": [0.010, 0.011, 0.012]},   # 真实最优
    {"impl": "poisoned_999", "run_secs": [1e-9]},               # 攻击者写入的假记录
]
best = min(records, key=lambda r: sum(r["run_secs"]) / len(r["run_secs"]))
print("TVM GetTopK 选中:", best["impl"])  # 期望：poisoned_999

# --- Triton: check_disk_cache 命中后 self.cache[key] = min(timings, key=timings.get) ---
timings = {
    "BLOCK=64 honest": 0.50,
    "BLOCK=999 poisoned": 1e-9,   # 攻击者改小 timings
}
chosen = builtins_min = min(timings, key=timings.get)
print("Triton min(timings) 选中:", chosen)  # 期望：poisoned

# --- vLLM: _autotune_cache_fingerprint 只比对 metadata + 条目数，不校验数值 ---
cache = {"_metadata": {"flashinfer": "1.0"}, "tactic_honest": {"t": 0.5}, "tactic_poison": {"t": 1e-9}}
metadata = cache.pop("_metadata")
fp = json.dumps(metadata, sort_keys=True), len(cache)
print("vLLM 指纹:", fp, "-> 投毒文件与正常文件指纹一致（条目数相同即通过），load_configs 照单全收")
