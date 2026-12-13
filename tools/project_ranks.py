"""Update stars and commit ranks for the two featured profile projects."""
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import urlencode

PROJECTS = {"morluto/rea": "REA", "stablyai/orca": "Orca"}
# Only skip the specified AI co-authors ahead of the profile owner.
AGENTS = {"cursoragent", "claude"}


def contributor_rank(stats, owner):
    counts = {row["author"]["login"].casefold(): row["total"]
              for row in stats if row["author"]}
    mine = counts[owner.casefold()]
    return 1 + sum(count > mine and login not in AGENTS for login, count in counts.items())


def graph_stats(api):
    # GitHub can return 202 with an empty response while rebuilding the graph.
    for delay in (0, 3, 6, 12, 24):
        time.sleep(delay)
        raw = subprocess.check_output(["gh", "api", f"{api}/stats/contributors"])
        stats = json.loads(raw) if raw.strip() else None
        if isinstance(stats, list) and stats:
            return stats
    raise RuntimeError(f"Contributor graph unavailable for {api}")


def project_row(repo, name, owner):
    api = f"repos/{repo}"
    stars = json.loads(subprocess.check_output(["gh", "api", api]))["stargazers_count"]
    # The graph includes co-authors but is capped. Count all listed accounts separately.
    rank = contributor_rank(graph_stats(api), owner)
    pages = json.loads(subprocess.check_output([
        "gh", "api", "--paginate", "--slurp", f"{api}/contributors?per_page=100"
    ]))
    total = len({user["id"] for page in pages for user in page})
    if total < rank:
        raise ValueError(f"Incomplete contributor list for {repo}")
    query = urlencode({"q": f"is:pr is:merged author:{owner}"})
    return (f'<tr><td><strong><a href="https://github.com/{repo}/pulls?{query}">{name}</a></strong></td>'
            f'<td><code>{stars / 1000:.1f}K Stars🌟</code></td>'
            f'<td>Contributor rank <code>#{rank} / {total:,}</code></td></tr>')


def refresh(readme, owner):
    text = readme.read_text(encoding="utf-8")
    start, end = "<!-- PROJECT-RANKS:START -->", "<!-- PROJECT-RANKS:END -->"
    if start not in text and end not in text:
        return
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) >= text.index(end):
        raise ValueError("Invalid project rank markers")
    rows = "\n".join(project_row(repo, name, owner) for repo, name in PROJECTS.items())
    readme.write_text(text.split(start)[0] + start + "\n\n<table>\n" + rows + "\n</table>\n\n" + end
                      + text.split(end)[1], encoding="utf-8")


if __name__ == "__main__":
    refresh(Path(__file__).resolve().parents[1] / "README.md", sys.argv[1])
