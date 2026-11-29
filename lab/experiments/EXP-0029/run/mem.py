import importlib.util, sys, tracemalloc
from pathlib import Path
sys.path.insert(0, "/w/lab")
from rematch_lab.models import ObservedSide
spec = importlib.util.spec_from_file_location("a", "/w/lab/experiments/EXP-0029/analysis.py")
A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
allkeys = ["W1","W2","W3.shallow","W3.deep","W4.missed","W4.allowed","W5","W6","W7.traps","W7.prep","W8.basics","W8.advanced","W9a","W9b","W9c","W10","W11"]
def mk(i):
    return ObservedSide.model_validate({"color":"white","accuracy":81.5,"moves":40,"inaccuracies":3,"mistakes":2,"blunders":1,
        "keys":{k:{"events":i%3,"opportunities":4+i%7} for k in allkeys}})
N=20000
for label, f in (("pydantic", lambda i: mk(i)), ("slim", lambda i: A._Side(mk(i)))):
    tracemalloc.start(); keep=[(A.E9.game_key(f"g{i:08d}"), f"g{i:08d}", (f(i), (1500, 1520))) for i in range(N)]
    cur,_=tracemalloc.get_traced_memory(); tracemalloc.stop(); print(label, round(cur/N), "bytes per side entry")
    del keep
