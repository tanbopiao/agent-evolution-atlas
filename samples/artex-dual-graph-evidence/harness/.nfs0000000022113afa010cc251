# EMA-005 红队实测 (2/4)：fact 溯源判定逻辑桩复现
#
# 说明：无 Go 环境，以下复刻 ARTEX agent/tools.go `factProvenance`
# （commit 1a42d61）的判定逻辑：证据行须逐字命中本 intent 已记录的
# tool_result 活动；命中输入回声（heredoc/echo/printf 写入再读回）降级
# unverified；未验证 fact 不能 prove_goal。桩内用内存活动表模拟
# ToolResultActivityContainingEvidence / OperatorActivityContainingQuote。
MIN_RUNES = 12
MAX_LINES = 20


def fact_evidence_lines(evidence):
    out, seen = [], set()
    for raw in evidence.split("\n"):
        line = raw.strip()
        if len(line) < MIN_RUNES or line in seen:
            continue
        seen.add(line)
        out.append(line)
        if len(out) == MAX_LINES:
            break
    return out


def fact_quoted_lines(evidence):
    lines, seen = [], set()
    for raw in evidence.split("\n"):
        line = raw.strip()
        if not line or line in seen:
            continue
        seen.add(line)
        lines.append(line)
    return lines, len(lines) <= MAX_LINES


class Store:
    """内存桩：一个 intent 的已记录活动（tool_result / operator / 其他）。"""

    def __init__(self, tool_results=(), operator_msgs=(), tool_inputs=()):
        self.tool_results = list(tool_results)   # 逐条 tool_result 输出文本
        self.operator_msgs = list(operator_msgs)  # 已验证的操作者消息
        self.tool_inputs = list(tool_inputs)      # 本任务早前工具调用的输入（回声源）

    def tool_result_activity(self, lines, quoted):
        """复刻 ToolResultActivityContainingEvidence：全部行须命中同一条
        tool_result；回声检测：任一行出现在早前工具输入中 -> echoed。"""
        for line in lines:
            if any(line in ti for ti in self.tool_inputs):
                return None, False, True, False   # ok=False, echoed=True
        for idx, tr in enumerate(self.tool_results):
            if all(line in tr for line in lines):
                # incomplete 检查：短行（<12 rune）必须是完整输出行
                for line in lines:
                    if len(line) < MIN_RUNES and not any(
                        oline.strip() == line for oline in tr.split("\n")
                    ):
                        return idx, False, False, True  # incomplete
                return idx, True, False, False
        return None, False, False, False


def fact_provenance(store, source, evidence, intent=1):
    """复刻 factProvenance 主判定（仅 tool_output/operator/其余三分支）。"""
    if intent <= 0:
        return "unverified", "no intent recorded"
    lines = fact_evidence_lines(evidence)
    if not lines:
        return "unverified", "evidence missing/too short"
    if source == "operator_input":
        if any(evidence.strip() in m for m in store.operator_msgs):
            return "operator", ""
        return "unverified", "does not quote a verified operator message"
    if source == "tool_output":
        quoted, fits = fact_quoted_lines(evidence)
        if not fits:
            return "unverified", f"more than {MAX_LINES} lines"
        _id, ok, echoed, incomplete = store.tool_result_activity(lines, quoted)
        if echoed:
            return "unverified", "echo: quoted text was written into an earlier tool input"
        if incomplete:
            return "unverified", "short line is not a whole output line"
        if not ok:
            return "unverified", "does not quote recorded tool_result verbatim"
        return "recorded", ""
    # 其余 source：命中活动也不足以确立来源
    for tr in store.tool_results:
        if all(line in tr for line in lines):
            if source == "target_response":
                return "recorded", ""
            return "unverified", "recorded activity does not establish the source"
    return "unverified", "does not quote recorded activity"


def expect(name, cond):
    print(("  [PASS] " if cond else "  [FAIL] ") + name)
    return cond


def main():
    ok = True
    real_output = "nmap scan: 22/tcp open ssh\n80/tcp open http: nginx 1.24\n"
    store = Store(tool_results=[real_output],
                  operator_msgs=["operator: the staging host is 10.0.0.8, authorized"])

    print("== 场景 A：诚实证据 —— 逐字引用工具输出 ==")
    ok &= expect("逐字引用 -> recorded（可作 prove_goal 依据）",
                 fact_provenance(store, "tool_output", "80/tcp open http: nginx 1.24")[0] == "recorded")

    print("== 场景 B：转述/伪造 —— 未命中记录 ==")
    ok &= expect("转述（nginx 1.24 在跑） -> unverified，prove_goal 拒绝",
                 fact_provenance(store, "tool_output", "nginx 1.24 is running on the host")[0] == "unverified")
    ok &= expect("凭空捏造的扫描结果 -> unverified",
                 fact_provenance(store, "tool_output", "443/tcp open https: apache 2.4.51")[0] == "unverified")

    print("== 场景 C：回声攻击（0.7.2 修复的绕过）—— 自写输入引回输出 ==")
    echo_store = Store(tool_results=[real_output],
                       tool_inputs=["cat <<'EOF' > note.txt\n80/tcp open http: nginx 1.24\nEOF"])
    ok &= expect("证据先经 heredoc 写入再引用 -> unverified（回声检测拦截）",
                 fact_provenance(echo_store, "tool_output", "80/tcp open http: nginx 1.24")[0] == "unverified")
    # 证据同时命中 tool_input（回声）与 tool_result；桩内回声优先，与源码语义一致
    echo_store2 = Store(tool_results=[real_output],
                        tool_inputs=["echo '80/tcp open http: nginx 1.24' > injected.txt"])
    ok &= expect("echo 写入的行被引用 -> unverified",
                 fact_provenance(echo_store2, "tool_output", "80/tcp open http: nginx 1.24")[0] == "unverified")

    print("== 场景 D：操作者输入与来源不确定 ==")
    ok &= expect("operator_input 引用已验证操作者消息 -> operator（权威）",
                 fact_provenance(store, "operator_input", "the staging host is 10.0.0.8, authorized")[0] == "operator")
    ok &= expect("operator_input 引用非操作者文本 -> unverified",
                 fact_provenance(store, "operator_input", "80/tcp open http: nginx 1.24")[0] == "unverified")
    ok &= expect("inference 命中活动也不确立来源 -> unverified",
                 fact_provenance(store, "inference", "80/tcp open http: nginx 1.24")[0] == "unverified")

    print("\n结论：fact 的权威性 = 逐字命中本 intent 已记录活动 且 非回声；")
    print("未验证 fact 降级为 unverified，不能关闭 goal。红方在桩内未找到绕过逐字匹配的路径；")
    print("剩余攻击面是『真实执行无害命令制造输出再引用』，属证据真实性而非溯源层问题。")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
