"""Refresh the public profile cards. Requires Python 3 and authenticated gh."""
import math
import re
import xml.etree.ElementTree as ET
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DISPLAY_NAME = "h1ccup"
SUMMARY = """
query($login:String!) {
  user(login:$login) {
    contributionsCollection {
      commitContributionsByRepository(maxRepositories:100) {
        repository {isPrivate}
        contributions {totalCount}
      }
    }
  }
}
"""
OWNED = """
query($login:String!, $endCursor:String) {
  user(login:$login) {
    repos:repositories(first:100, after:$endCursor, ownerAffiliations:OWNER,
                 privacy:PUBLIC, isFork:false) {
      nodes {nameWithOwner stargazerCount}
      pageInfo {hasNextPage endCursor}
    }
  }
}
"""
CONTRIBUTED = """
query($login:String!, $endCursor:String) {
  user(login:$login) {
    repos:repositoriesContributedTo(first:100, after:$endCursor, includeUserRepositories:true,
      privacy:PUBLIC, contributionTypes:[COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]) {
      nodes {nameWithOwner isFork}
      pageInfo {hasNextPage endCursor}
    }
  }
}
"""


def query(document, **variables):
    command = ["gh", "api", "graphql", "-f", "query=" + document]
    for key, value in variables.items():
        command.extend(["-f", f"{key}={value}"])
    data = json.loads(subprocess.check_output(command))
    if data.get("errors"):
        raise RuntimeError(data["errors"])
    return data["data"]


def repositories(login, document):
    args = dict(login=login)
    while True:
        page = query(document, **args)["user"]["repos"]
        for repo in page["nodes"]:
            if not repo.get("isFork", False):
                yield repo
        if not page["pageInfo"]["hasNextPage"]:
            break
        args["endCursor"] = page["pageInfo"]["endCursor"]


def public_count(rows):
    if len(rows) >= 100:
        raise RuntimeError("Check the yearly repository limit before refreshing the cards")
    return sum(row["contributions"]["totalCount"] for row in rows if not row["repository"]["isPrivate"])


def authored_count(login, kind):
    # Validate the search result type before publishing a count with the Actions token.
    search = ["gh", "api", "--method", "GET", "search/issues",
              "-f", f"q=is:{kind} is:public author:{login}", "-f", "per_page=1"]
    result = json.loads(subprocess.check_output(search))
    if result["incomplete_results"]:
        raise RuntimeError(f"Incomplete {kind} search")
    if result["total_count"]:
        sample = result["items"][0]
        if ("pull_request" in sample) != (kind == "pr") or sample["user"]["login"].casefold() != login.casefold():
            raise RuntimeError(f"Unexpected {kind} search results for {login}")
    return result["total_count"]


def fetch(login):
    data = query(SUMMARY, login=login)
    activity = data["user"]["contributionsCollection"]
    commits = public_count(activity["commitContributionsByRepository"])
    owned = list(repositories(login, OWNED))
    contributed = list(repositories(login, CONTRIBUTED))
    unique = {repo["nameWithOwner"].casefold(): repo for repo in owned + contributed}
    stats = [sum(repo["stargazerCount"] for repo in owned), commits,
             authored_count(login, "pr"), authored_count(login, "issue"), len(unique)]
    return stats

# Layout and logarithmic grid from github-profile-3d-contrib 0.7.0.
def customize(svg, stats):
    stars, commits, prs, issues, repos = stats
    axes = [
        ("Commits", "Public commits in the past year", commits, 0, -204),
        ("Issues", "Issues opened", issues, 198, -57),
        ("Pull requests", "Pull requests opened", prs, 123, 153),
        ("Stars", "Stars earned", stars, -123, 153),
        ("Repos", "Public repositories owned or contributed to, excluding forks", repos, -198, -57),
    ]
    tree = ET.fromstring(svg)
    groups = tree.findall('.//{*}g[@class="axis"]')
    if len(groups) != 5:
        raise ValueError("Unexpected radar layout")
    polygon = next(p for p in tree.findall('.//{*}polygon') if p.find('{*}animate[@attributeName="points"]') is not None)
    old_points = polygon.attrib['points']
    points = []
    for i, (label, title, n, x, y) in enumerate(axes):
        level = min(5, 1 + math.log10(n)) if n else 0
        r = 156 * level / 5
        theta = 2 * math.pi * i / 5
        points.append(f"{r*math.sin(theta):.2f},{-r*math.cos(theta):.2f}")
    if svg.count(old_points) != 2:
        raise ValueError('Expected the same endpoint in polygon and animation')
    svg = svg.replace(old_points, ' '.join(points))
    def axis_text(match):
        label, title, n, x, y = next(labels)
        return (match[1] + f'<text text-anchor="middle" x="{x}" y="{y}" font-size="20.8" fill="#00000f">'
                f'<title>{title}: {n}</title>{label}'
                f'<tspan x="{x}" dy="23" font-weight="600" fill="#347f36">{n:,}</tspan></text>')
    labels = iter(axes)
    svg, count = re.subn(r'(<g class="axis"><line [^>]+></line>)<text .*?</text>',axis_text,svg)
    if count != 5:
        raise ValueError('Invalid radar axes')
    ET.fromstring(svg)
    return svg


if __name__ == '__main__':
    file = ROOT/'profile-3d-contrib/profile-green-animate.svg'
    file.write_text(customize(file.read_text(), fetch(sys.argv[1])), encoding='utf-8')
