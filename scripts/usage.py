"""How many public .pre-commit-config.yaml files mention each hook repo (GitHub code search count)."""
import json, subprocess, sys, time, os
meta = json.load(open(sys.argv[1])); out = sys.argv[2]; min_stars = int(sys.argv[3])
usage = json.load(open(out)) if os.path.exists(out) else {}
todo = sorted((m for m in meta.values() if m["stargazers_count"] >= min_stars and m["full_name"].lower() not in usage), key=lambda m: -m["stargazers_count"])
sys.stderr.write(f"{len(todo)} to query\n")
for n, m in enumerate(todo, 1):
    q = f'"github.com/{m["full_name"]}" filename:.pre-commit-config.yaml'
    for attempt in range(5):
        r = subprocess.run(["gh","api","-X","GET","search/code","-f","q="+q,"-f","per_page=1"],capture_output=True,text=True)
        if r.returncode == 0: break
        sys.stderr.write(r.stderr[:150]+"\n"); time.sleep(30*(attempt+1))
    else:
        continue
    usage[m["full_name"].lower()] = json.loads(r.stdout)["total_count"]
    if n % 10 == 0:
        json.dump(usage, open(out,"w")); sys.stderr.write(f"{n}/{len(todo)}\n")
    time.sleep(6.3)
json.dump(usage, open(out,"w"))
