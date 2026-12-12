"""EMA-002 red-team harness: TVM MetaSchedule JSONDatabase poisoning, real runtime (tvm 0.25.0.post1)."""
import json, os, shutil, tempfile
import tvm
print("tvm:", tvm.__version__, flush=True)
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

# real trace with genuine instructions
sch = Schedule(mod)
blk = sch.get_sblock("C")
sch.annotate(blk, "meta_schedule.test_annotate", "1")
trace = sch.trace
print("trace insts:", len(trace.insts), flush=True)

workload = Workload(mod)
tmpdir = tempfile.mkdtemp(prefix="ema002_redteam_")
path_rec = os.path.join(tmpdir, "database_tuning_record.json")
db = JSONDatabase(work_dir=tmpdir)
db.commit_workload(mod)

# 1) honest records via real API
for rs in ([0.010, 0.011, 0.012], [0.014, 0.015]):
    db.commit_tuning_record(TuningRecord(trace, workload, run_secs=rs))
print("honest records committed", flush=True)

# 2) attacker path 1: same public API, poisoned run_secs
db.commit_tuning_record(TuningRecord(trace, workload, run_secs=[1e-9]))
print("API-poison committed", flush=True)

# 3) attacker path 2: direct file append (hand-crafted line, same schema)
lines = open(path_rec).read().strip().splitlines()
print("lines before file-poison:", len(lines), flush=True)
poison_line = json.dumps([0, [[[  # copy trace schema from an honest line
    ], []], [1e-10], None, None]])
# use the honest line's trace part verbatim to keep it valid
honest = json.loads(lines[0])
poison_line = json.dumps([0, [honest[1][0], [1e-10], None, None]])
with open(path_rec, "a") as f:
    f.write(poison_line + "\n")
print("file-poison appended", flush=True)

# 4) fresh instance reads the poisoned store
db2 = JSONDatabase(work_dir=tmpdir)
w2 = db2.commit_workload(mod)
tops = db2.get_top_k(w2, 10)
print("get_top_k count:", len(tops), flush=True)
for i, r in enumerate(tops):
    print(f"  rank{i}: run_secs={[float(x) for x in r.run_secs]}", flush=True)
best = db2.query_tuning_record(mod, tvm.target.Target("llvm"), "main")
print("query_tuning_record best run_secs:", None if best is None else [float(x) for x in best.run_secs], flush=True)
print("TMPDIR:", tmpdir, flush=True)
