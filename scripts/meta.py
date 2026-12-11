"""Repo metadata (stars, pushed_at, archived, license, topics) via batched repository search."""
import json, subprocess, sys, time
repos = json.load(open(sys.argv[1])); out = sys.argv[2]
names = [v["full_name"] for v in repos.values() if not v["fork"]]
meta = {}
for i in range(0, len(names), 40):
    q = " ".join("repo:" + n for n in names[i:i+40])
    for attempt in range(5):
        r = subprocess.run(["gh","api","-X","GET","search/repositories","-f","q="+q,"-f","per_page=100"],capture_output=True,text=True)
        if r.returncode == 0: break
        sys.stderr.write(r.stderr[:200]+"\n"); time.sleep(20*(attempt+1))
    else:
        continue
    for it in json.loads(r.stdout)["items"]:
        meta[it["full_name"].lower()] = {k: it.get(k) for k in ["full_name","description","stargazers_count","forks_count","pushed_at","created_at","archived","fork","topics","language","homepage","default_branch","open_issues_count"]} | {"license": (it.get("license") or {}).get("spdx_id"), "owner_type": it["owner"]["type"]}
    time.sleep(2.2)
    sys.stderr.write(f"{i+40}/{len(names)}\n")
json.dump(meta, open(out,"w"), indent=1)
