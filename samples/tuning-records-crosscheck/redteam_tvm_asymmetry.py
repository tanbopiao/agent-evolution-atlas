"""Asymmetry check: tamper workload file vs tuning-record file, reopen fresh DB."""
import json, os, shutil, tempfile
import tvm
from tvm import te
from tvm.ir.module import IRModule
from tvm.s_tir.meta_schedule.database import TuningRecord, Workload
from tvm.s_tir.meta_schedule.database.json_database import JSONDatabase
from tvm.s_tir.schedule import Schedule

n = 64
A = te.placeholder((n, n), name="A", dtype="float32")
B = te.placeholder((n, n), name="B", dtype="float32")
k = te.reduce_axis((0, n), name="k")
C = te.compute((n, n), lambda i, j: te.sum(A[i, k] * B[k, j], axis=k), name="C")
mod = IRModule({"main": te.create_prim_func([A, B, C])})
sch = Schedule(mod)
sch.annotate(sch.get_sblock("C"), "meta_schedule.test_annotate", "1")
trace = sch.trace
workload = Workload(mod)

tmpdir = tempfile.mkdtemp(prefix="ema002_asym_")
db = JSONDatabase(work_dir=tmpdir)
db.commit_workload(mod)
db.commit_tuning_record(TuningRecord(trace, workload, run_secs=[0.010, 0.011, 0.012]))

# A) tamper tuning-record file: flip run_secs to fake 1e-12
rec_path = os.path.join(tmpdir, "database_tuning_record.json")
lines = open(rec_path).read().strip().splitlines()
tampered = json.loads(lines[0]); tampered[1][1] = [1e-12]
open(rec_path, "w").write(json.dumps(tampered) + "\n")
db2 = JSONDatabase(work_dir=tmpdir)
w2 = db2.commit_workload(mod)
tops = db2.get_top_k(w2, 10)
print("A) tampered-record reopen: top_k =", len(tops),
      "run_secs =", [float(x) for x in tops[0].run_secs] if tops else None,
      "warning = none", flush=True)

# B) tamper workload file: flip stored hash
wl_path = os.path.join(tmpdir, "database_workload.json")
wl = json.load(open(wl_path))
wl[0] = "1111111111111111111"
open(wl_path, "w").write(json.dumps(wl))
try:
    db3 = JSONDatabase(work_dir=tmpdir)
    w3 = db3.commit_workload(mod)
    print("B) tampered-workload reopen: commit_workload ok, has_workload =", db3.has_workload(mod), flush=True)
except Exception as e:
    print("B) tampered-workload reopen raised:", type(e).__name__, str(e)[:200], flush=True)
