# pre-commit catalog

pre-commit hooks, ranked by how many projects really use them and checked against the newest pre-commit every week.

pre-commit.com lists a few dozen hand-picked hook repos and suggests code search for the rest. This catalog does that search for you: it finds every public GitHub repo that ships a `.pre-commit-hooks.yaml`, and for each one shows

- how many public `.pre-commit-config.yaml` files use it (GitHub code search),
- its hooks, with a ready-to-paste `.pre-commit-config.yaml` snippet and the newest version tag,
- whether its manifest loads on the newest pre-commit release, or still uses deprecated stage names,
- stars, last push, license, and whether it is archived.

An independent project, not affiliated with pre-commit.

## How it works

| Step | Script | Output |
| --- | --- | --- |
| Find repos with a `.pre-commit-hooks.yaml` at the root | `scripts/discover.py` | `data/repos.json` |
| GitHub data (stars, last push, archived, license) | `scripts/meta.py` | `data/meta.json` |
| Load each manifest with the newest pre-commit | `scripts/manifests.py` | `data/manifests.json` |
| Newest version tag, for the `rev:` line | `scripts/tags.py` | `data/tags.json` |
| Count public `.pre-commit-config.yaml` files that use the repo | `scripts/usage.py` | `data/usage.json` |
| Build the website | `website/generate.py` | `website/docs/` |

`.github/workflows/update.yml` runs the scripts every Monday and commits `data/`. `.github/workflows/website.yml` builds the site with [MkDocs NG](https://mkdocs-ng.org/) and the Sumi theme and publishes it to GitHub Pages.

Categories are guessed from each repo's name, description, topics and hook file types. To fix one, or to hide a repo, edit [overrides.yaml](overrides.yaml).

## Build locally

```sh
pip install -r website/requirements.txt
python website/generate.py
mkdocs serve -f website/mkdocs.yml
```

Refreshing the data needs the GitHub CLI (`gh`) signed in, and `pip install pre-commit pyyaml`.

## License

Code: MIT. The site is built from public GitHub data.
