"""Generate the catalog website's Markdown pages from the data in data/.

Inputs (written by the weekly update, see scripts/):

- ``data/meta.json``: GitHub data of every repo that has a ``.pre-commit-hooks.yaml``;
- ``data/manifests.json``: the hooks of each repo, checked against the newest pre-commit;
- ``data/usage.json``: how many public ``.pre-commit-config.yaml`` files use each repo;
- ``data/tags.json``: the newest version tag of each repo, for the ``rev:`` line;
- ``overrides.yaml``: hand-made fixes (category, hidden repos).

Output goes to ``website/docs/``. Run it before ``mkdocs build``:

    python website/generate.py && mkdocs build -f website/mkdocs.yml
"""

from __future__ import annotations

import html
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DOCS = Path(__file__).resolve().parent / "docs"
STATIC = Path(__file__).resolve().parent / "static"
REPO = "https://github.com/shenxianpeng/pre-commit-catalog"
SITE_URL = "https://shenxianpeng.dev/pre-commit-catalog/"
BADGE_LABEL = "pre-commit Catalog"
BADGE_COLOR = "b26a00"
INACTIVE_DAYS = 365
MIN_STARS = 5  # a repo with fewer stars is listed only when public configs use it
MIN_USAGE = 3  # a repo whose use was counted is listed only when this many public configs use it
MAX_ALTERNATIVES = 6
SHORT_DESCRIPTION = 110

# Checked in order: the first category whose pattern matches a repo wins.
# The text matched is the repo name, description, topics, and its hooks' ids, names and file types.
CATEGORIES = [
    ("commit-msg", "Commit messages & branches", "git-commit-horizontal",
     r"commit[-_ ]?msg|commit message|commitlint|conventional[-_ ]?commit|gitlint|commitizen|branch[-_ ]?name|signed[-_ ]?off|jira"),
    ("security", "Secrets & security", "shield-check",
     r"secret|gitleaks|trufflehog|bandit|vulnerab|security|credential|\bosv\b|semgrep|talisman|safety|sast|zizmor|private[-_ ]?key"),
    ("c-cpp", "C & C++", "cpu",
     r"clang|\bc\+\+|\bcpp\b|cppcheck|cpplint|cmake|\biwyu\b|include[-_ ]what|\bc\b|cuda|objective[-_ ]c"),
    ("infra", "Infrastructure as code & containers", "container",
     r"terraform|tflint|tfsec|terragrunt|docker|hadolint|kubernetes|\bk8s\b|helm|ansible|kustomize|cloudformation|packer|\bnix\b|puppet|\bchef\b|bicep|opentofu|pulumi|vagrant"),
    ("shell", "Shell & scripts", "terminal",
     r"shellcheck|shfmt|\bbash\b|\bshell\b|powershell|\bzsh\b|\bsh\b"),
    ("notebooks", "Jupyter notebooks", "notebook-pen",
     r"jupyter|notebook|ipynb|nbstrip|nbqa|nbformat"),
    ("python", "Python", "code",
     r"python|flake8|pylint|mypy|\bblack\b|isort|\bruff\b|pyupgrade|docformatter|pydocstyle|autopep8|yapf|poetry|pyproject|django|pyright|\bpip\b|\buv\b|setup\.py|pytest|\bpyi\b"),
    ("web", "JavaScript, TypeScript & web", "braces",
     r"javascript|typescript|eslint|prettier|\bnode\b|\bnpm\b|\bcss\b|scss|\bhtml\b|stylelint|biome|\bvue\b|react|svelte|\bjsx?\b|\btsx?\b|deno"),
    ("go", "Go", "square-code",
     r"golang|gofmt|golangci|\bgo\b|goimports|go[-_ ]mod"),
    ("rust", "Rust", "cog",
     r"\brust\b|cargo|clippy|rustfmt"),
    ("jvm", "Java, Kotlin & JVM", "coffee",
     r"\bjava\b|kotlin|ktlint|scala|gradle|maven|groovy|checkstyle|\bpmd\b"),
    ("ci", "CI pipelines", "workflow",
     r"github[-_ ]actions?|actionlint|workflow|gitlab[-_ ]?ci|jenkins|circleci|renovate|azure[-_ ]pipelines|buildkite|tekton|drone"),
    ("docs", "Markdown, docs & spelling", "file-text",
     r"markdown|mdformat|markdownlint|spell|codespell|typos|\bvale\b|\brst\b|restructuredtext|prose|asciidoc|\blatex\b|\btex\b|mkdocs|sphinx"),
    ("data", "YAML, JSON, SQL & config", "database",
     r"\byaml\b|yamllint|\bjson\b|\btoml\b|\bxml\b|\bcsv\b|\bsql\b|sqlfluff|protobuf|\bbuf\b|openapi|json[-_ ]?schema|\bini\b|graphql"),
    ("other-langs", "Other languages", "languages",
     r"\bruby\b|rubocop|\bphp\b|swift|\bdart\b|flutter|elixir|haskell|julia|\blua\b|\bperl\b|dotnet|csharp|c#|\.net|\bzig\b|\bnim\b|\br\b|fortran|matlab|verilog|vhdl|solidity|ocaml|clojure|erlang|crystal|elm"),
    ("general", "Files & general hygiene", "files", r"."),
]
SHORT = {
    "commit-msg": "Commit messages", "security": "Security", "c-cpp": "C/C++", "notebooks": "Notebooks",
    "python": "Python", "web": "Web", "go": "Go", "rust": "Rust", "jvm": "JVM", "infra": "Infrastructure",
    "ci": "CI", "shell": "Shell", "docs": "Docs", "data": "Config & data", "other-langs": "Other languages",
    "general": "General",
}
TITLES = {key: title for key, title, _, _ in CATEGORIES}
ICONS = {key: icon for key, _, icon, _ in CATEGORIES}
PATTERNS = [(key, re.compile(pattern)) for key, _, _, pattern in CATEGORIES]


def short_number(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".removesuffix(".0") + "M"
    if n >= 10_000:
        return f"{n / 1000:.0f}k"
    if n >= 1000:
        return f"{n / 1000:.1f}".removesuffix(".0") + "k"
    return str(n)


def text(value: str | None) -> str:
    """Keep descriptions from injecting HTML into the page."""
    value = re.sub(r":[a-z0-9_+-]+:", "", value or "")  # GitHub emoji shortcodes such as :rocket:
    return html.escape(" ".join(value.split()), quote=False)


def cell(value: str) -> str:
    return value.replace("|", "\\|")


def shorten(value: str, limit: int = SHORT_DESCRIPTION) -> str:
    if len(value) <= limit:
        return value
    return value[: limit - 1].rsplit(" ", 1)[0].rstrip(",.;:") + "…"


def as_date(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def slug(full_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", full_name.lower()).strip("-")


def classify(m: dict, hooks: list[dict]) -> str:
    """The repo's own name, description and topics decide first; its hooks only when those say nothing.

    Otherwise a general-purpose repo such as pre-commit/pre-commit-hooks would land in
    "secrets" because one of its many hooks is detect-private-key.
    """
    repo = " ".join([m["full_name"].split("/")[1], m.get("description") or "", " ".join(m.get("topics") or [])])
    parts = []
    for h in hooks:
        parts += [str(h.get("id") or ""), str(h.get("name") or "")]
        for key in ("types", "types_or", "stages"):
            if isinstance(h.get(key), list):
                parts += [str(v) for v in h[key]]
    for blob in (repo, " ".join(parts)):
        blob = blob.lower().replace("_", "-")
        for key, pattern in PATTERNS[:-1]:
            if pattern.search(blob):
                return key
    return "general"


# Verdana advances at 11px, as shields.io measures badges. Characters not listed
# count as 7px; textLength in the SVG keeps the drawing exact anyway.
_WIDTHS = {
    **dict.fromkeys("ijl|.,:;'!", 3.1), **dict.fromkeys("frt()[]", 4.4), " ": 3.9, "-": 5.0,
    **dict.fromkeys("abcdeghknopqsuvxyz", 6.6), "m": 10.7, "w": 9.0,
    **dict.fromkeys("0123456789", 7.0), "#": 9.0, "&": 7.9, "·": 4.0,
    **dict.fromkeys("ABCDEFGHKNOPRSUVXYZ", 7.8), "I": 4.6, "J": 5.0, "L": 6.1, "M": 9.3, "Q": 8.7, "T": 6.8, "W": 10.9,
}


def _text_width(value: str) -> float:
    return sum(_WIDTHS.get(ch, 7.0) for ch in value)


def badge_svg(label: str, message: str, color: str = "#b26a00") -> str:
    """A flat shields-style badge."""
    lw, mw = round(_text_width(label)) + 12, round(_text_width(message)) + 12
    width = lw + mw
    label_e, message_e = html.escape(label), html.escape(message)

    def run(x: float, value: str, text_width: int) -> str:
        return (
            f'<text x="{x * 10:.0f}" y="150" fill="#010101" fill-opacity=".3" transform="scale(.1)" '
            f'textLength="{text_width * 10}">{value}</text>'
            f'<text x="{x * 10:.0f}" y="140" transform="scale(.1)" fill="#fff" textLength="{text_width * 10}">{value}</text>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="20" role="img" '
        f'aria-label="{label_e}: {message_e}"><title>{label_e}: {message_e}</title>'
        '<linearGradient id="s" x2="0" y2="100%"><stop offset="0" stop-color="#bbb" stop-opacity=".1"/>'
        '<stop offset="1" stop-opacity=".1"/></linearGradient>'
        f'<clipPath id="r"><rect width="{width}" height="20" rx="3" fill="#fff"/></clipPath>'
        f'<g clip-path="url(#r)"><rect width="{lw}" height="20" fill="#555"/>'
        f'<rect x="{lw}" width="{mw}" height="20" fill="{color}"/>'
        f'<rect width="{width}" height="20" fill="url(#s)"/></g>'
        '<g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" '
        'text-rendering="geometricPrecision" font-size="110">'
        f"{run(lw / 2, label_e, lw - 12)}{run(lw + mw / 2, message_e, mw - 12)}</g></svg>\n"
    )

OVERALL_BADGE_LIMIT = 100  # the default badge shows the overall rank up to this place


def badge_messages(p: dict) -> dict[str, str]:
    """The fixed variants, plus the default: the overall rank when it is in the top 100, else the category rank."""
    overall = f"#{p['rank']} overall"
    category = f"#{p['category_rank']} in {SHORT[p['category']]}"
    return {"": overall if p["rank"] <= OVERALL_BADGE_LIMIT else category, "overall": overall, "category": category}


def badge_message(p: dict) -> str:
    return badge_messages(p)[""]


def badge_section(p: dict) -> list[str]:
    page = f"{SITE_URL}hooks/{p['slug']}/"
    messages = badge_messages(p)

    def name(variant: str) -> str:
        return f"{p['slug']}.{variant}.svg" if variant else f"{p['slug']}.svg"

    alt = f"{BADGE_LABEL} {messages['']}"
    image = f"{SITE_URL}badge/{name('')}"
    lines = [
        "## Badge",
        "",
        f"Show where {text(p['name'])} ranks in the catalog. The badge updates every week.",
        "",
        f'<p class="catalog-badge"><img src="../../badge/{name("")}" alt="{html.escape(alt)}"></p>',
        "",
        "Markdown:",
        "",
        "```markdown",
        f"[![{alt}]({image})]({page})",
        "```",
        "",
        "HTML:",
        "",
        "```html",
        f'<a href="{page}"><img src="{image}" alt="{html.escape(alt)}"></a>',
        "```",
        "",
        "Or pick one rank to always show:",
        "",
    ]
    for variant in ("overall", "category"):
        alt = f"{BADGE_LABEL} {messages[variant]}"
        lines += [
            f'<p class="catalog-badge"><img src="../../badge/{name(variant)}" alt="{html.escape(alt)}"></p>',
            "",
            "```markdown",
            f"[![{alt}]({SITE_URL}badge/{name(variant)})]({page})",
            "```",
            "",
        ]
    return lines


def write_badges(projects: list[dict]) -> None:
    for p in projects:
        for variant, message in badge_messages(p).items():
            stem = f"badge/{p['slug']}.{variant}" if variant else f"badge/{p['slug']}"
            write(f"{stem}.svg", badge_svg(BADGE_LABEL, message, "#" + BADGE_COLOR))
            write(
                f"{stem}.json",
                json.dumps({"schemaVersion": 1, "label": BADGE_LABEL, "message": message, "color": BADGE_COLOR}) + "\n",
            )


def load():
    meta = json.loads((DATA / "meta.json").read_text())
    manifests = json.loads((DATA / "manifests.json").read_text())
    usage = json.loads((DATA / "usage.json").read_text()) if (DATA / "usage.json").exists() else {}
    tags = json.loads((DATA / "tags.json").read_text()) if (DATA / "tags.json").exists() else {}
    overrides = yaml.safe_load((ROOT / "overrides.yaml").read_text()) or {} if (ROOT / "overrides.yaml").exists() else {}
    hidden = {name.lower() for name in overrides.get("hidden") or []}
    categories = {k.lower(): v for k, v in (overrides.get("categories") or {}).items()}

    projects = []
    for key, m in meta.items():
        check = manifests["repos"].get(m["full_name"])
        if not check or not check["hooks"] or m.get("fork") or key in hidden:
            continue
        used = usage.get(key)
        # Counted: listed when other projects use it (big projects often ship hooks only for themselves).
        # Not counted yet: listed from MIN_STARS stars.
        if (used is not None and used < MIN_USAGE) or (used is None and m["stargazers_count"] < MIN_STARS):
            continue
        projects.append(
            {
                "name": m["full_name"],
                "slug": slug(m["full_name"]),
                "description": text(m.get("description")),
                "url": f"https://github.com/{m['full_name']}",
                "homepage": m.get("homepage") or "",
                "license": m.get("license") if m.get("license") not in (None, "NOASSERTION") else "",
                "stars": m["stargazers_count"],
                "usage": used,
                "last_commit": as_date(m.get("pushed_at")),
                "archived": m.get("archived", False),
                "hooks": check["hooks"],
                "valid": check["valid"],
                "error": check.get("error"),
                "deprecated_stages": check["deprecated_stages"],
                "legacy_language": check["legacy_language"],
                "tag": tags.get(key),
                "category": categories.get(key) or classify(m, check["hooks"]),
            }
        )
    # Most used first. Repos whose use wasn't counted (few stars) follow, by stars.
    projects.sort(key=lambda p: (-(p["usage"] or 0), -p["stars"], p["name"].lower()))
    counts: dict[str, int] = {}
    for rank, p in enumerate(projects, 1):
        p["rank"] = rank
        counts[p["category"]] = counts.get(p["category"], 0) + 1
        p["category_rank"] = counts[p["category"]]
    return projects, manifests["pre_commit_version"]


def is_active(p: dict, now: datetime) -> bool:
    return not p["archived"] and bool(p["last_commit"]) and (now - p["last_commit"]).days <= INACTIVE_DAYS


def status(p: dict) -> str:
    """One word for the manifest check: ok, warn (works, with deprecation warnings) or fail."""
    if not p["valid"]:
        return "fail"
    if p["deprecated_stages"]:
        return "warn"
    return "ok"


STATUS_TEXT = {"ok": "✓", "warn": "!", "fail": "✗"}


def config_snippet(p: dict) -> list[str]:
    lines = [
        "repos:",
        f"  - repo: {p['url']}",
        f"    rev: {p['tag'] or 'main  # no version tag: pin a commit SHA'}",
        "    hooks:",
    ]
    ids = [str(h["id"]) for h in p["hooks"] if h.get("id")]
    if len(ids) > 8:
        lines += [f"      - id: {i}" for i in ids[:8]]
        lines.append(f"      # and {len(ids) - 8} more, see the hook list below")
    else:
        lines += [f"      - id: {i}" for i in ids]
    return lines


def project_page(p: dict, alternatives: list[dict], now: datetime, data_date: str, version: str) -> str:
    category = TITLES[p["category"]]
    badges = [f"**{len(p['hooks'])} hook{'s' if len(p['hooks']) != 1 else ''}**{{.badge .accent}}"]
    if p["archived"]:
        badges.append("**Archived**{.badge .warning}")
    elif p["last_commit"] and not is_active(p, now):
        badges.append("**Inactive**{.badge .warning}")

    description = p["description"] or "pre-commit hooks."
    page = [
        "---",
        "description: " + yaml.safe_dump(html.unescape(shorten(description, 160)), default_style='"', width=1000).strip(),
        "---",
        "",
        f"# {text(p['name'])}",
        "",
        description,
        "",
        " ".join(badges),
        "",
        f"Ranked **#{p['rank']}** of {p['total']:,} hook repos and **#{p['category_rank']}** in "
        f"[{category}](../categories/{p['category']}.md)."
        + (f" Used in {p['usage']:,} public projects." if p["usage"] else ""),
        "",
    ]
    if p["archived"]:
        page += ["> [!WARNING]", "> This repository is archived. Look at the alternatives below.", ""]
    elif p["last_commit"] and not is_active(p, now):
        page += ["> [!WARNING]", f"> No commits since {p['last_commit']:%Y-%m-%d}. Check that it still fits your setup.", ""]

    page += ["## Use it", "", "Add to `.pre-commit-config.yaml`:", "", "```yaml", *config_snippet(p), "```", ""]

    page += ["## Hooks", "", "| Hook id | Name | Language | Files |", "| --- | --- | --- | --- |"]
    for h in p["hooks"]:
        files = ", ".join(str(t) for t in (h.get("types") or h.get("types_or") or [])) or (f"`{h['files']}`" if h.get("files") else "")
        page.append(
            f"| `{cell(str(h.get('id') or ''))}` | {cell(text(str(h.get('name') or '')))} "
            f"| {cell(str(h.get('language') or ''))} | {cell(text(files))} |"
        )
    page += ["{.striped .compact}", ""]

    page += [f"## Works on pre-commit {version}", ""]
    state = status(p)
    if state == "ok":
        page.append(f":lucide-badge-check: The hook manifest is valid for pre-commit {version}, the newest release.")
    elif state == "warn":
        page.append(
            f":lucide-triangle-alert: Valid, but it uses the old stage names `commit`, `push` or `merge-commit`. "
            f"pre-commit {version} prints a deprecation warning; the new names are `pre-commit`, `pre-push` and `pre-merge-commit`."
        )
    else:
        page.append(f":lucide-circle-x: pre-commit {version} rejects the hook manifest: `{cell(p['error'] or 'unknown error')}`")
    if p["legacy_language"]:
        page += ["", "Some hooks use `language: system` or `script`, which pre-commit 4 calls `unsupported` "
                 "and `unsupported_script`: they run whatever is installed on the machine."]
    page.append("")

    facts = [("GitHub stars", f"{p['stars']:,}")]
    if p["usage"] is not None:
        facts.append(("Used in", f"{p['usage']:,} public `.pre-commit-config.yaml` files"))
    if p["tag"]:
        facts.append(("Latest tag", p["tag"]))
    if p["last_commit"]:
        facts.append(("Last push", f"{p['last_commit']:%Y-%m-%d}"))
    if p["license"]:
        facts.append(("License", p["license"]))
    links = [f"[:brand-github: GitHub]({p['url']})"]
    if p["homepage"] and p["homepage"].rstrip("/") != p["url"]:
        links.append(f"[:lucide-globe: Homepage]({p['homepage']})")
    facts.append(("Links", " · ".join(links)))
    page += ["## Project data", "", "| | |", "| --- | --- |"]
    page += [f"| {label} | {cell(value)} |" for label, value in facts]
    page += ["{.catalog-facts}", "", f"Data from {data_date}, refreshed every week.", ""]
    page += badge_section(p)

    if alternatives:
        page += [
            "## Alternatives",
            "",
            f"The most used repos in {category}:",
            "",
            "| Repo | Description | Used in |",
            "| --- | --- | --- |",
        ]
        page += [
            f"| [{cell(a['name'])}]({a['slug']}.md) | {cell(shorten(a['description']))} | {short_number(a['usage']) if a['usage'] else ''} |"
            for a in alternatives
        ]
        page += ["{.compact}", ""]

    page += [
        "---",
        "",
        f"Wrong category or something missing? [Open an issue]({REPO}/issues/new) "
        f"or fix it in [overrides.yaml]({REPO}/blob/main/overrides.yaml).",
        "",
    ]
    return "\n".join(page)


def summary_table(items: list[dict], prefix: str, now: datetime) -> list[str]:
    rows = ["| # | Repo | Description | Used in | Stars | Last push | Check |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for n, p in enumerate(items, 1):
        last = f"{p['last_commit']:%Y-%m-%d}" if p["last_commit"] else ""
        if last and not is_active(p, now):
            last = f"*{last}*"
        rows.append(
            f"| {n} | [{cell(p['name'])}]({prefix}{p['slug']}.md) | {cell(shorten(p['description']))} "
            f"| {short_number(p['usage']) if p['usage'] else ''} | {short_number(p['stars'])} | {last} | {STATUS_TEXT[status(p)]} |"
        )
    return rows + ["{.striped .compact .wide .catalog-summary}"]


def all_table(projects: list[dict], now: datetime) -> list[str]:
    options = "".join(f'<option value="{key}">{html.escape(title)}</option>' for key, title in TITLES.items())
    controls = (
        '<div class="catalog-filters" hidden>'
        '<input type="search" name="q" placeholder="Filter by repo, description or hook id" aria-label="Filter">'
        f'<select name="category" aria-label="Category"><option value="">All categories</option>{options}</select>'
        '<label><input type="checkbox" name="ok"> Manifest OK</label>'
        '<label><input type="checkbox" name="active"> Active in the last year</label>'
        '<span class="catalog-count" aria-live="polite"></span>'
        "</div>"
    )
    head = (
        "<thead><tr>"
        '<th data-sort="number">#</th><th data-sort="text">Repo</th><th data-sort="text">Category</th>'
        '<th data-sort="number">Used in</th><th data-sort="number">Stars</th>'
        '<th data-sort="number">Hooks</th><th data-sort="number">Last push</th><th data-sort="text">Check</th>'
        "</tr></thead>"
    )
    rows = []
    for index, p in enumerate(projects):
        last = p["last_commit"]
        active = is_active(p, now)
        name = html.escape(p["name"])
        ids = " ".join(html.escape(str(h.get("id") or "")) for h in p["hooks"])
        state = status(p)
        rows.append(
            f'<tr data-rank="{index}" data-category="{p["category"]}" data-ok="{int(state == "ok")}" data-active="{int(active)}">'
            f'<td class="catalog-rank" data-value="{-index}">{index + 1}</td>'
            f'<td data-value="{name.lower()}"><a href="../hooks/{p["slug"]}/">{name}</a>'
            + (f"<br><small>{shorten(p['description'])}</small>" if p["description"] else "")
            + f'<span class="catalog-ids" hidden>{ids}</span></td>'
            f'<td data-value="{html.escape(TITLES[p["category"]])}"><a href="../categories/{p["category"]}/">{html.escape(TITLES[p["category"]])}</a></td>'
            f'<td data-value="{p["usage"] or 0}">{short_number(p["usage"]) if p["usage"] else ""}</td>'
            f'<td data-value="{p["stars"]}">{short_number(p["stars"])}</td>'
            f'<td data-value="{len(p["hooks"])}">{len(p["hooks"])}</td>'
            f'<td data-value="{int(last.timestamp()) if last else 0}"'
            + ("" if active or not last else ' class="catalog-inactive"')
            + f'>{f"{last:%Y-%m-%d}" if last else ""}</td>'
            f'<td data-value="{state}" class="catalog-{state}">{STATUS_TEXT[state]}</td>'
            "</tr>"
        )
    table = (
        '<div class="sumi-table sumi-table--striped sumi-table--compact sumi-table--wide catalog-all">'
        f"<table>{head}<tbody>{''.join(rows)}</tbody></table></div>"
    )
    return [controls, "", table]


def avatar(name: str) -> str:
    owner = html.escape(name.split("/")[0])
    return f'<img class="catalog-avatar" src="https://github.com/{owner}.png?size=40" alt="" width="20" height="20" loading="lazy">'


def home_grid(projects: list[dict], by_category: dict) -> str:
    """The home page list: tiles in ranking order, filtered and sorted by js/grid.js."""
    tabs = ['<li><a href="all/" data-category="">All</a></li>'] + [
        f'<li><a href="categories/{key}/" data-category="{key}">{html.escape(TITLES[key])} <small>{len(by_category[key])}</small></a></li>'
        for key in sorted(TITLES, key=lambda k: -len(by_category[k]))
        if by_category[key]
    ]
    tiles = []
    for p in projects:
        owner, _, repo = p["name"].partition("/")
        description = shorten(p["description"]).replace("\\", "")
        state = status(p)
        flag = "archived" if p["archived"] else {"fail": "manifest fails", "warn": "manifest warning"}.get(state, "")
        if p["usage"]:
            count = f'<span class="catalog-tile-n" title="{p["usage"]:,} public configs use it">{short_number(p["usage"])} configs</span>'
        else:
            count = f'<span class="catalog-tile-n" title="Use not counted yet">{short_number(p["stars"])} stars</span>'
        tiles.append(
            f'<a href="hooks/{p["slug"]}/" data-rank="{p["rank"]}" data-category="{p["category"]}" '
            f'data-used="{p["usage"] or 0}" data-stars="{p["stars"]}" data-name="{html.escape(p["name"].lower())}" '
            f'data-q="{html.escape(p["name"] + " " + description)}">'
            f'<span class="catalog-tile-head"><i>{p["rank"]}</i><b>{html.escape(repo)}</b>{count}</span>'
            f'<span class="catalog-tile-desc">{description}</span>'
            f'<span class="catalog-tile-by">{avatar(p["name"])}{html.escape(owner)}'
            + (f'<span class="catalog-tile-flag">{flag}</span>' if flag else "")
            + "</span></a>"
        )
    return (
        '<div class="catalog-browse" data-first="120" data-noun="hook repos">'
        '<div class="catalog-search">'
        f'<input type="search" placeholder="Search {len(projects):,} hook repos…" aria-label="Search hook repos">'
        '<select aria-label="Sort"><option value="used">Most used</option><option value="stars">Most stars</option>'
        '<option value="name">Name</option></select></div>'
        f'<ul class="catalog-tabs">{"".join(tabs)}</ul>'
        '<p class="catalog-bar"><span class="catalog-shown"></span></p>'
        f'<div class="catalog-grid">{"".join(tiles)}</div>'
        f'<button class="catalog-more" type="button" hidden>Show all {len(projects):,}</button></div>'
    )


def write(name: str, content: str) -> None:
    path = DOCS / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def main() -> None:
    projects, version = load()
    now = datetime.now(timezone.utc)
    data_date = datetime.fromtimestamp((DATA / "meta.json").stat().st_mtime, timezone.utc).strftime("%Y-%m-%d")
    stamp = DATA / "updated.txt"
    if stamp.exists():
        data_date = stamp.read_text().strip()
    if DOCS.exists():
        shutil.rmtree(DOCS)
    shutil.copytree(STATIC, DOCS)

    by_category = {key: [p for p in projects if p["category"] == key] for key in TITLES}
    for items in by_category.values():
        for n, p in enumerate(items, 1):
            p["category_rank"], p["total"] = n, len(projects)
    for p in projects:
        alternatives = [a for a in by_category[p["category"]] if a is not p][:MAX_ALTERNATIVES]
        write(f"hooks/{p['slug']}.md", project_page(p, alternatives, now, data_date, version))
    write_badges(projects)

    for key, title in TITLES.items():
        items = by_category[key]
        if not items:
            continue
        write(
            f"categories/{key}.md",
            "\n".join(
                [
                    "---",
                    f"description: {len(items)} pre-commit hook repos for {title}, ranked by real use.",
                    "---",
                    "",
                    f"# {title}",
                    "",
                    f"{len(items)} repos, most used first. *Used in* counts public `.pre-commit-config.yaml` files on GitHub.",
                    "",
                    *summary_table(items, "../hooks/", now),
                    "",
                    f"Data from {data_date}. Dates in *italics* are more than a year old. "
                    f"Check: ✓ manifest valid on pre-commit {version}, ! deprecated stage names, ✗ rejected. "
                    "[Filter all repos](../all.md).",
                    "",
                ]
            ),
        )

    write(
        "all.md",
        "\n".join(
            [
                "---",
                f"description: All {len(projects)} pre-commit hook repos in one table.",
                "layout: wide",
                "---",
                "",
                "# All hook repos",
                "",
                f"{len(projects)} repos, most used first. Click a column to sort it. Search also matches hook ids. Data from {data_date}.",
                "",
                *all_table(projects, now),
                "",
            ]
        ),
    )

    broken = [p for p in projects if status(p) != "ok"]
    broken.sort(key=lambda p: (status(p) != "fail", -(p["usage"] or 0), -p["stars"]))
    rows = [
        f"| [{cell(p['name'])}](hooks/{p['slug']}.md) | {short_number(p['usage']) if p['usage'] else ''} "
        f"| {'Rejected' if status(p) == 'fail' else 'Old stage names'} |"
        for p in broken
    ]
    write(
        "health.md",
        "\n".join(
            [
                "---",
                f"description: pre-commit hook repos whose manifest fails or warns on pre-commit {version}.",
                "title: Needs attention",
                "---",
                "",
                f"# Needs attention on pre-commit {version}",
                "",
                f"Every week the catalog loads each `.pre-commit-hooks.yaml` with pre-commit {version}, the newest release. "
                f"{sum(status(p) == 'fail' for p in projects)} repos are rejected and "
                f"{sum(status(p) == 'warn' for p in projects)} still use the stage names `commit`, `push` or `merge-commit`, "
                "which pre-commit 3.2 deprecated.",
                "",
                "If you maintain one of these, the fix is usually one line: rename the stages to "
                "`pre-commit`, `pre-push` and `pre-merge-commit`.",
                "",
                "| Repo | Used in | Problem |",
                "| --- | --- | --- |",
                *rows,
                "{.striped .compact}",
                "",
            ]
        ),
    )

    shown = [key for key in TITLES if by_category[key]]
    hooks_total = sum(len(p["hooks"]) for p in projects)
    counted = sum(1 for p in projects if p["usage"])
    page = [
        "---",
        "title: pre-commit catalog",
        f"description: {len(projects)} pre-commit hook repos ({hooks_total} hooks), ranked by how many projects use them, "
        "checked against the newest pre-commit every week.",
        "hide: [actions, toc]",
        "---",
        "",
        "# pre-commit hooks",
        "",
        f"{len(projects):,} repos that ship pre-commit hooks ({hooks_total:,} hooks), ranked by how many public "
        f"`.pre-commit-config.yaml` files use them. Updated every week, last on {data_date}.",
        "",
        home_grid(projects, by_category),
        "",
        "## Needs attention",
        "",
        f"- [{len(broken):,} repos have a manifest](health.md) that pre-commit {version} rejects or warns about.",
        "",
        "## How the list is made",
        "",
        "Repos are found by GitHub code search for a root `.pre-commit-hooks.yaml`, plus the hooks featured on pre-commit.com. "
        "Use is the number of public `.pre-commit-config.yaml` files on GitHub that point to the repo; it is counted for "
        f"{counted:,} repos so far, and the rest follow by stars. Every manifest is loaded with pre-commit {version}. "
        f"The data is refreshed every week, and the code and raw data are on [GitHub]({REPO}).",
        "",
        "Not affiliated with the pre-commit project. Wrong category or something missing? "
        f"[Open an issue]({REPO}/issues/new) or fix it in [overrides.yaml]({REPO}/blob/main/overrides.yaml).",
        "",
    ]
    write("index.md", "\n".join(page))
    print(f"Wrote {len(projects)} repo pages, {len(shown)} categories, {len(broken)} need attention (pre-commit {version}).")


if __name__ == "__main__":
    main()
