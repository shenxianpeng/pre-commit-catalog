"""Find repos that have .pre-commit-hooks.yaml at the root, via GitHub code search.
Slices by file size so each query stays under the 1000-result cap."""
import json, subprocess, sys, time
OUT = sys.argv[1]
def search(q, page):
    for attempt in range(6):
        r = subprocess.run(["gh","api","-X","GET","search/code","-f",f"q={q}","-f","per_page=100","-f",f"page={page}"],capture_output=True,text=True)
        if r.returncode == 0:
            return json.loads(r.stdout)
        sys.stderr.write(f"retry {q} p{page}: {r.stderr[:200]}\n"); time.sleep(30*(attempt+1))
    return {"total_count":0,"items":[]}
repos = {}
def run(lo, hi):
    q = f"filename:.pre-commit-hooks.yaml size:{lo}..{hi}"
    first = search(q, 1); time.sleep(6.5)
    n = first["total_count"]
    if n > 1000 and hi > lo:
        mid = (lo+hi)//2; run(lo, mid); run(mid+1, hi); return
    items = first["items"]; page = 2
    while len(items) < min(n,1000) and page <= 10:
        d = search(q, page); time.sleep(6.5)
        if not d["items"]: break
        items += d["items"]; page += 1
    for it in items:
        if it["path"] != ".pre-commit-hooks.yaml": continue
        rp = it["repository"]
        repos[rp["full_name"].lower()] = {"full_name": rp["full_name"], "fork": rp["fork"], "description": rp.get("description")}
    sys.stderr.write(f"{lo}..{hi}: total {n}, got {len(items)}, repos so far {len(repos)}\n")
    json.dump(repos, open(OUT,"w"), indent=1)
for lo, hi in [(0,150),(151,250),(251,400),(401,700),(701,1500),(1501,4000),(4001,1000000)]:
    run(lo, hi)
