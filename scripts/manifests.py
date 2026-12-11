"""Download each repo's .pre-commit-hooks.yaml and check it against the newest pre-commit."""
import json, sys, concurrent.futures as cf, urllib.request, yaml
from pre_commit import clientlib
from pre_commit.constants import VERSION
meta = json.load(open(sys.argv[1])); out = sys.argv[2]
DEPRECATED_STAGES = {"commit", "push", "merge-commit"}
def one(m):
    url = f"https://raw.githubusercontent.com/{m['full_name']}/{m.get('default_branch') or 'HEAD'}/.pre-commit-hooks.yaml"
    res = {"url": url, "hooks": [], "valid": False, "error": None, "deprecated_stages": False, "legacy_language": False}
    try:
        raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "pre-commit-catalog"}), timeout=30).read().decode("utf-8", "replace")
        data = yaml.safe_load(raw)
    except Exception as e:
        res["error"] = f"fetch: {e}"[:200]; return m["full_name"], res
    if not isinstance(data, list):
        res["error"] = "not a list of hooks"; return m["full_name"], res
    for h in data:
        if not isinstance(h, dict): continue
        stages = h.get("stages") or []
        res["hooks"].append({k: h.get(k) for k in ["id","name","description","language","types","types_or","files","stages","minimum_pre_commit_version"]})
        if any(s in DEPRECATED_STAGES for s in stages if isinstance(s, str)): res["deprecated_stages"] = True
        if h.get("language") in ("system", "script", "python_venv"): res["legacy_language"] = True
    try:
        clientlib.MANIFEST_SCHEMA.check(data) if hasattr(clientlib.MANIFEST_SCHEMA, "check") else None
        import cfgv; cfgv.validate(data, clientlib.MANIFEST_SCHEMA)
        res["valid"] = True
    except Exception as e:
        res["error"] = " ".join(str(e).split())[:300]
    return m["full_name"], res
with cf.ThreadPoolExecutor(16) as ex:
    results = dict(ex.map(one, [m for m in meta.values() if not m["archived"] or m["stargazers_count"] >= 20]))
json.dump({"pre_commit_version": VERSION, "repos": results}, open(out, "w"), indent=1)
print(len(results), sum(r["valid"] for r in results.values()), "valid")
