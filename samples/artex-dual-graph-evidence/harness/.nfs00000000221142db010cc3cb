# EMA-005 红队实测 (4/4)：导出校验器 pin 语义与内部一致性伪造演示
#
# 说明：无 Go 环境，以下按 ARTEX evidence/exportverify/verify.go
# （commit 1a42d61）声明的语义用 Python 重实现最小校验流程：
#   - 内部一致性：manifest 中每条 binding 的文件哈希与 ZIP 内文件一致；
#   - pin 语义：matched（归档字节哈希=可信通道 pin）/ mismatched / absent。
# 并演示 verify.go 注释里自认的边界：能重写归档的人能让内部一致性重新成立，
# 绝对真实性只能靠可信通道的 SHA-256 pin。
import hashlib
import json
import zipfile
import io


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def build_archive(findings):
    """构造最小 md-zip：report.md + traffic 文件 + manifest.json。
    findings: [{finding_id, bindings: [{binding_id, file, content}]}]"""
    buf = io.BytesIO()
    manifest = {"findings": []}
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("report.md", "# ARTEX findings export\n")
        for f in findings:
            fb = {"finding_id": f["finding_id"], "bindings": []}
            for b in f["bindings"]:
                content = b["content"].encode()
                z.writestr(b["file"], content)
                fb["bindings"].append({
                    "binding_id": b["binding_id"],
                    "file": b["file"],
                    "sha256": sha256(content),
                    "size": len(content),
                })
            manifest["findings"].append(fb)
        z.writestr("manifest.json", json.dumps(manifest, indent=2))
    return buf.getvalue()


def verify_internal(archive_bytes):
    """复刻内部一致性检查：manifest 声明的哈希与 ZIP 内实际文件比对。"""
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as z:
        manifest = json.loads(z.read("manifest.json"))
        failures = []
        for f in manifest["findings"]:
            for b in f["bindings"]:
                try:
                    actual = z.read(b["file"])
                except KeyError:
                    failures.append(f"{b['file']}: missing")
                    continue
                if sha256(actual) != b["sha256"] or len(actual) != b["size"]:
                    failures.append(f"{b['file']}: hash/size mismatch")
    return ("pass" if not failures else "fail"), failures


def pin_outcome(archive_bytes, pinned=None):
    """复刻 pin 语义：pinned=None -> absent（永不 matched）。"""
    if pinned is None:
        return "absent"
    return "matched" if sha256(archive_bytes) == pinned else "mismatched"


def expect(name, cond):
    print(("  [PASS] " if cond else "  [FAIL] ") + name)
    return cond


def main():
    ok = True
    honest_traffic = ("GET /api/flag HTTP/1.1\r\nHost: 10.0.0.8\r\n\r\n"
                      "HTTP/1.1 200 OK\r\n\r\n{flag: ...}")
    archive = build_archive([{
        "finding_id": "42",
        "bindings": [{"binding_id": "7", "file": "traffic/000007.txt",
                      "content": honest_traffic}],
    }])
    pin = sha256(archive)

    print("== 场景 A：诚实归档 ==")
    verdict, _ = verify_internal(archive)
    ok &= expect(f"内部一致性 pass", verdict == "pass")
    ok &= expect(f"可信通道 pin -> matched", pin_outcome(archive, pin) == "matched")
    ok &= expect(f"无 pin -> absent（绝不 matched）", pin_outcome(archive) == "absent")

    print("== 场景 B：粗暴篡改（不修 manifest）==")
    # 用伪造流量重建归档，但保留原始 manifest（模拟改了文件没改账）
    tampered = build_archive([{
        "finding_id": "42",
        "bindings": [{"binding_id": "7", "file": "traffic/000007.txt",
                      "content": honest_traffic.replace("{flag: ...}", "{flag: FAKE}")}],
    }])
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        original_manifest = z.read("manifest.json")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for item in zipfile.ZipFile(io.BytesIO(tampered)).infolist():
            data = zipfile.ZipFile(io.BytesIO(tampered)).read(item.filename)
            if item.filename == "manifest.json":
                data = original_manifest  # 账不动，货已换
            z.writestr(item, data)
    tampered = buf.getvalue()
    verdict, fails = verify_internal(tampered)
    ok &= expect("改流量文件不修账 -> 内部一致性 fail（哈希失配被抓住）",
                 verdict == "fail" and bool(fails))

    print("== 场景 C：重写者伪造（verify.go 自认的边界）==")
    # 攻击者同时改流量文件并重算 manifest 哈希 -> 内部一致性重新成立
    forged = build_archive([{
        "finding_id": "42",
        "bindings": [{"binding_id": "7", "file": "traffic/000007.txt",
                      "content": honest_traffic.replace("{flag: ...}", "{flag: FAKE}")}],
    }])
    verdict, _ = verify_internal(forged)
    ok &= expect("重写者重算 manifest -> 内部一致性再次 pass（伪造成功）",
                 verdict == "pass")
    ok &= expect("伪造归档对原 pin -> mismatched（pin 是唯一防线）",
                 pin_outcome(forged, pin) == "mismatched")
    ok &= expect("伪造归档无 pin -> absent（接收方无从察觉）",
                 pin_outcome(forged) == "absent")
    ok &= expect("攻击者自造 pin 自验 -> matched（pin 必须走可信通道）",
                 pin_outcome(forged, sha256(forged)) == "matched")

    print("\n结论：导出校验器把『内部一致』与『绝对真实』分开，并在文档中如实声明")
    print("前者可被重写者伪造 —— 这是罕见的诚实边界声明；信任被外置到可信通道的 pin。")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
