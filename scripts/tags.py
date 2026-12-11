"""Newest version tag of each listed repo, with git ls-remote (no API quota). Used for the `rev:` line."""
import json, re, subprocess, sys, concurrent.futures as cf
meta = json.load(open(sys.argv[1])); out = sys.argv[2]; min_stars = int(sys.argv[3])
VERSION = re.compile(r"^v?\d+(\.\d+)*$")
def key(tag):
    return [int(x) for x in re.findall(r"\d+", tag)]
def one(m):
    try:
        r = subprocess.run(["git", "ls-remote", "--tags", "--refs", f"https://github.com/{m['full_name']}"],
                           capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return m["full_name"].lower(), None
    tags = [line.split("refs/tags/", 1)[1] for line in r.stdout.splitlines() if "refs/tags/" in line]
    tags = [t for t in tags if VERSION.match(t)]
    return m["full_name"].lower(), max(tags, key=key) if tags else None
with cf.ThreadPoolExecutor(12) as ex:
    tags = dict(ex.map(one, [m for m in meta.values() if m["stargazers_count"] >= min_stars]))
json.dump(tags, open(out, "w"), indent=1)
print(sum(1 for t in tags.values() if t), "of", len(tags), "have a version tag")
