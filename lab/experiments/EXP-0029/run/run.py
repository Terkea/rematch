import subprocess, resource, time, sys, datetime, threading
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
def mem():
    while True:
        try:
            rss = sum(int(l.split()[1]) for l in open("/sys/fs/cgroup/memory.current").read().split("\n")[:0]) if False else int(open("/sys/fs/cgroup/memory.current").read())
            print(now(), "mem_gb", round(rss/2**30, 2), flush=True)
        except Exception as e:
            print(now(), "mem?", e, flush=True)
        time.sleep(600)
threading.Thread(target=mem, daemon=True).start()
def go(out):
    t = time.time(); print(now(), "start", out, flush=True)
    r = subprocess.call([sys.executable, "analysis.py", "--out", out, "--algorithm", "algo-6.0.0+f40a2b27677a"])
    u = resource.getrusage(resource.RUSAGE_CHILDREN)
    print(now(), "done", out, "RC", r, "wall_h", round((time.time()-t)/3600, 3), "cpu_h_cumulative", round((u.ru_utime+u.ru_stime)/3600, 3), flush=True)
    return r
if go("/w/.run/a") == 0:
    go("/w/.run/b")
print("RUN_DONE", flush=True)
