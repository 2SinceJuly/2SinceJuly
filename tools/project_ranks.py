"""Update stars and commit ranks for the two featured profile projects."""
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlencode

PROJECTS = {"morluto/rea": "REA", "stablyai/orca": "Orca"}
# These coding agents appear as User accounts in the contributors API.
AGENTS = {"cursoragent", "claude"}


def contributor_rank(pages, owner):
    counts = {}
    for page in pages:
        for user in page:
            login = user["login"].casefold()
            if user["type"] == "User" and not login.endswith("[bot]") and login not in AGENTS:
                counts[login] = user["contributions"]
    mine = counts[owner.casefold()]
    return 1 + sum(count > mine for count in counts.values()), len(counts)


def project_line(repo, name, owner):
    api = f"repos/{repo}"
    stars = json.loads(subprocess.check_output(["gh", "api", api]))["stargazers_count"]
    pages = json.loads(subprocess.check_output([
        "gh", "api", "--paginate", "--slurp", f"{api}/contributors?per_page=100"
    ]))
    rank, total = contributor_rank(pages, owner)
    query = urlencode({"q": f"is:pr is:merged author:{owner}"})
    return (f"⭐ **[{name}](https://github.com/{repo}/pulls?{query})**　`{stars:,} stars`　"
            f"Contributor rank `#{rank} / {total:,}`")


def refresh(readme, owner):
    text = readme.read_text(encoding="utf-8")
    start, end = "<!-- PROJECT-RANKS:START -->", "<!-- PROJECT-RANKS:END -->"
    if start not in text and end not in text:
        return
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) >= text.index(end):
        raise ValueError("Invalid project rank markers")
    rows = "<br>\n".join(project_line(repo, name, owner) for repo, name in PROJECTS.items())
    readme.write_text(text.split(start)[0] + start + "\n\n" + rows + "\n\n" + end
                      + text.split(end)[1], encoding="utf-8")


if __name__ == "__main__":
    refresh(Path(__file__).resolve().parents[1] / "README.md", sys.argv[1])
