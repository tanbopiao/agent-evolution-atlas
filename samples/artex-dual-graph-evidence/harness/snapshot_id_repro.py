# EMA-005 红队实测 (1/4)：TrafficSnapshotID 身份重算与篡改检测
#
# 说明：本环境无 Go 编译工具链，以下为对 ARTEX db/finding_traffic.go
# `TrafficSnapshotID`（commit 1a42d61, 2026-12-22）的 Python 逻辑复现，
# 非端到端实测。复现口径：对快照结构体做 JSON 序列化（字段顺序固定、
# 剔除 ID/CreatedAt/Rewritten/RewriteRuleIDs 四个非身份字段）后取 SHA-256。
import hashlib
import json

# Go 结构体字段顺序（db/finding_traffic.go:126-141），json tag 原样
FIELD_ORDER = [
    ("id", str), ("source_traffic_id", str), ("captured_at", int),
    ("url", str), ("method", str), ("status", int), ("content_type", str),
    ("req_head", str), ("resp_head", str), ("req_hash", str), ("resp_hash", str),
    ("req_len", int), ("resp_len", int),
    ("rewritten", bool), ("rewrite_rule_ids", list), ("created_at", str),
]
# TrafficSnapshotID 显式剔除的非身份字段（finding_traffic.go:180-190）
EXCLUDED = {"id", "created_at", "rewritten", "rewrite_rule_ids"}
GO_ZERO_TIME = "0001-01-01T00:00:00Z"  # Go time.Time{} 的 JSON 序列化


def normalize(snap):
    """对应 Normalize()：文本列清洗（此处简化为原样，测试样本均为合法 UTF-8）。"""
    return {k: v for k, v in snap.items()}


def traffic_snapshot_id(snap):
    """复刻 TrafficSnapshotID：剔除非身份字段 -> Go json.Marshal 语义 -> SHA-256 hex。"""
    s = normalize(snap)
    parts = []
    for name, _typ in FIELD_ORDER:
        if name in EXCLUDED:
            continue  # id 置空、created_at 归零、rewritten 归 false、rewrite_rule_ids 置 nil
        v = s.get(name)
        if name in ("req_head", "resp_head") and not v:
            continue  # Go omitempty：空字符串剔除
        if name == "created_at":
            v = GO_ZERO_TIME
        parts.append(json.dumps(v, ensure_ascii=False))
    raw = "{" + ",".join(parts) + "}"
    return hashlib.sha256(raw.encode()).hexdigest()


def expect(name, cond):
    print(("  [PASS] " if cond else "  [FAIL] ") + name)
    return cond


def main():
    ok = True
    base = dict(
        source_traffic_id="t-1001", captured_at=1766300000,
        url="http://10.0.0.8:8080/api/flag", method="GET", status=200,
        content_type="application/json", req_head="Host: 10.0.0.8:8080",
        resp_head="Content-Type: application/json",
        req_hash="a" * 64, resp_hash="b" * 64, req_len=42, resp_len=1337,
        rewritten=False, rewrite_rule_ids=[], created_at="2026-12-22T10:00:00Z",
    )

    print("== 场景 A：确定性 —— 同一交换重算 ID 一致 ==")
    id1 = traffic_snapshot_id(base)
    id2 = traffic_snapshot_id(base)
    ok &= expect("两次重算 ID 相同", id1 == id2)
    # 非身份字段被剔除：改 ID/时间戳/重写标记不影响身份
    variant = dict(base, id="deadbeef", created_at="2030-01-01T00:00:00Z",
                   rewritten=True, rewrite_rule_ids=[7, 9])
    ok &= expect("改 id/created_at/rewritten/rewrite_rule_ids 后 ID 不变",
                 traffic_snapshot_id(variant) == id1)

    print("== 场景 B：篡改检测 —— 改 URL/状态码后 ID 变化，绑定失效 ==")
    for field, val, desc in [
        ("url", "http://10.0.0.8:8080/api/flag?x=1", "URL 追加参数"),
        ("status", 404, "状态码 200->404"),
        ("resp_hash", "c" * 64, "响应体哈希被换"),
        ("method", "POST", "方法 GET->POST"),
    ]:
        tampered = dict(base, **{field: val})
        ok &= expect(f"{desc} -> ID 改变", traffic_snapshot_id(tampered) != id1)
    print(f"  原始 ID: {id1[:16]}…  篡改后 ID 各不相同 -> 绑定记录中的 snapshot_id 立即失配")

    print("== 场景 C：攻击者视角 —— 能否伪造『同一交换』？ ==")
    # 攻击者想让自己的交换冒充目标交换：必须让全部身份字段逐字节一致。
    # 身份字段含 req_hash/resp_hash（真实流量的内容寻址），伪造需重放完整请求响应。
    forged = dict(base)  # 全字段照抄 = 重放，不是伪造
    ok &= expect("全字段照抄（重放）可得到相同 ID —— 防线在 capture 存活校验，见报告 4.2",
                 traffic_snapshot_id(forged) == id1)

    print("\n结论：快照身份 = 内容身份（含双向哈希），任何字段篡改都会使绑定失配；")
    print("但 ID 本身不防重放 —— 重放流量可通过 ID 校验，需配合 live capture 的 exchangeExists。")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
