#!/usr/bin/env python3
"""Write _data/moved_pages.yml, the data behind /moved/ ("Where did my page go?"),
and dspira/_data/former_names.yml, the "Formerly ..." line under a lesson's title.

The source is .github/old-addresses.csv. This script adds what the table does
not hold: the name of each old page and of its new page, read from the live
sites. Run it after you change the table, then commit both files:

    python3 .github/scripts/make_moved_pages.py

With --check it reads nothing from the network and fails if the data file no
longer holds the same addresses as the table. The Build workflow runs that.
"""
import argparse
import csv
import html
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TABLE = ROOT / ".github" / "old-addresses.csv"
DATA = ROOT / "_data" / "moved_pages.yml"
FORMER = ROOT / "dspira" / "_data" / "former_names.yml"
LESSONS = "/dspira"   # where the lesson site is served; its pages know their address without this
OLD = "https://wvurail.org/"
NEW = "https://rail.wvu.edu"

# The old sites, in the order the page lists them. A row belongs to the first
# site whose prefix its old address starts with.
SITES = [
    ("dspira-lessons/", "DSPIRA lessons", "wvurail.org/dspira-lessons"),
    ("dspira/", "DSPIRA course", "wvurail.org/dspira"),
    ("cra/", "Classroom Radio Astronomy", "wvurail.org/cra"),
    ("lightwork/", "LightWork memos", "wvurail.org/lightwork"),
    ("", "The lab's site", "wvurail.org"),
]

# Headings that every page of an old site repeats: never a page's own name.
NOT_A_NAME = {
    "wvu rail", "dspira", "cra", "lightwork", "blog", "dspira home", "lectures",
    "labs", "resources", "linux cheat sheet", "lessons", "redirecting...",
    "digital signal processing in radio astronomy",
    "digital signal processing in radio astronomy by wvurail",
}

# Old pages whose own headings give no usable name, or the same name as
# another page.
NAMES = {
    "": "Home page",
    "blog": "Blog",
    "frb/": "FRB",
    "apps/coord/": "Coordinates web app",
    "ret-dspira/": "Digital Signal Processing in Radio Astronomy (RET)",
    "dspiratalk/": "DSPIRA talks",
    "dspira-2017/": "DSPIRA 2017",
    "dspira-2018/": "DSPIRA 2018",
    "dspira-2019/": "DSPIRA 2019",
    "dspira/": "Course home page",
    "dspira/labs": "Lab Modules",
    "dspira/labs/01": "Lab 1: Introduction to GNU Radio and Signals",
    "dspira/labs/02": "Lab 2: Software Defined Radio - Hardware",
    "dspira/labs/03": "Lab 3: Fourier Analysis",
    "dspira/labs/04": "Lab 4: Digital Filters",
    "dspira/labs/05": "Lab 5: Fourier Analysis - Expert Mode!",
    "dspira/labs/06": "Lab 6: A Radio Telescope",
    "dspira/labs/07": "Lab 7: Observations",
    "dspira/grc-flowgraphs/": "GRC flowgraphs",
    "dspira/resources/": "Resources",
    "dspira/lectures/2018/": "Lecture Slides from Dr. Loren Anderson (2018)",
    "dspira/Delete/fourier/": "Fourier Analysis",
    "dspira-lessons/": "Lessons home page",
    "dspira-lessons/about/": "About",
    "dspira-lessons/categories/labs/": "Labs",
    "dspira-lessons/images/": "Images",
    "dspira-lessons/tour": "Tour",
    "dspira-lessons/wvurail/": "WVURAIL",
    "dspira-lessons/lesson-modules/": "Lesson Modules",
    "dspira-lessons/user-levels/": "User Levels",
    "cra/": "Classroom Radio Astronomy",
    "lightwork/": "Lightwork Memo Series",
}

# New pages whose first heading is a slogan.
NEW_NAMES = {
    "/": "RAIL home page",
    "/dspira/": "DSPIRA home page",
    "/education/": "Education",
}


# Spelling mistakes in old names, corrected where a new page shows the name.
SPELLING = {"Processsing": "Processing", "Assiciate": "Associate"}


def same_name(one, other):
    """True when two names differ only in case, spacing or punctuation."""
    plain = lambda name: re.sub(r"[^a-z0-9]", "", name.lower().replace("&", "and"))
    return plain(one) == plain(other)


def former_names(sites):
    """New lesson address -> the different names its old pages had.

    Only names read from an old page count, not the ones NAMES supplies, and
    not the lists of an old site (categories, tags) or its leftover copies.
    """
    former = {}
    for site in sites:
        for page in site["pages"]:
            old, new = page["old"], page["new"].split("#")[0]
            if not new.startswith(LESSONS + "/") or old in NAMES or re.search(r"/(categories|tags|Delete)/", old):
                continue
            name = page["old_name"]
            for wrong, right in SPELLING.items():
                name = name.replace(wrong, right)
            names = former.setdefault(new[len(LESSONS):], [])
            if not same_name(name, page["new_name"]) and name not in names:
                names.append(name)
    return {address: names for address, names in sorted(former.items()) if names}


def read_table():
    with TABLE.open(encoding="utf-8", newline="") as handle:
        return [(r["old address"], r["new address"]) for r in csv.DictReader(handle)]


def short(old, new):
    """Addresses as the page stores them: without the two site prefixes."""
    return old[len(OLD):], new[len(NEW):]


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=60) as reply:
            if "html" not in reply.headers.get("content-type", ""):
                return None
            return reply.read().decode("utf-8", "replace")
    except OSError:
        return None


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", markup)).split()).rstrip("¶").strip()


def page_name(text):
    """A page's name: its first heading that is not the site's own."""
    body = re.sub(r"<(script|style|nav|footer)\b.*?</\1>", " ", text, flags=re.S)
    for _, heading in re.findall(r"<h([1-3])[^>]*>(.*?)</h\1>", body, re.S):
        name = clean(heading)
        if name and name.lower() not in NOT_A_NAME and not name.startswith("NOTE: THIS WEBSITE"):
            return name
    title = re.search(r"<title>(.*?)</title>", text, re.S)
    return clean(title.group(1)).split(" – ")[0].split(" · ")[0] if title else ""


def page_key(old):
    """One key for the several addresses of one old page."""
    key = re.sub(r"(README\.html|README\.md|index\.html|\.html)$", "", old)
    return re.sub(r"(^|/)index$", "", key.rstrip("/")).rstrip("/").lower()


def build():
    rows = [short(old, new) for old, new in read_table()]
    plain = [(old, new) for old, new in rows if not old.endswith("*")]
    urls = sorted({OLD + old for old, _ in plain} | {NEW + new for _, new in plain})
    with ThreadPoolExecutor(12) as pool:
        text = dict(zip(urls, pool.map(fetch, urls)))

    sites = [{"name": name, "address": address, "pages": []} for _, name, address in SITES]
    seen = set()
    for old, new in sorted(plain, key=lambda row: (page_key(row[0]), len(row[0]))):
        old_text, new_text = text[OLD + old], text[NEW + new]
        if old_text is None or new_text is None:
            continue
        old_name = NAMES.get(old) or page_name(old_text)
        # One line for the several addresses of a page, and for the numbered
        # pages of one list ("All Lessons", page 2 to 5).
        if page_key(old) in seen or (old_name, new) in seen:
            continue
        seen.update({page_key(old), (old_name, new)})
        index = next(i for i, site in enumerate(SITES) if old.startswith(site[0]))
        sites[index]["pages"].append({
            "old_name": old_name,
            "old": old,
            "new_name": NEW_NAMES.get(new) or page_name(new_text),
            "new": new,
        })
    for site in sites:
        site["pages"].sort(key=lambda page: page["old_name"].lower())

    lines = [
        "# Written by .github/scripts/make_moved_pages.py from .github/old-addresses.csv.",
        "# Do not edit by hand: change the table, run the script, commit both.",
        "#",
        "# sites: the old pages with their names, as /moved/ lists them.",
        "# rows:  every row of the table, [old, new], for the search box. An old",
        "#        address is given without https://wvurail.org/ and a new one without",
        "#        https://rail.wvu.edu.",
        "sites:",
    ]
    for site in sites:
        lines.append(f"  - name: {json.dumps(site['name'])}")
        lines.append(f"    address: {json.dumps(site['address'])}")
        lines.append("    pages:")
        for page in site["pages"]:
            lines.append("      - " + json.dumps(page, ensure_ascii=False))
    lines.append("rows:")
    lines += ["  - " + json.dumps(list(row), ensure_ascii=False) for row in rows]
    DATA.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{DATA.relative_to(ROOT)}: {sum(len(s['pages']) for s in sites)} pages, {len(rows)} rows")

    former = former_names(sites)
    lines = [
        "# Written by .github/scripts/make_moved_pages.py from .github/old-addresses.csv.",
        "# Do not edit by hand: change the table, run the script, commit the result.",
        "#",
        "# A lesson's address, and the names its page had on wvurail.org where they",
        "# differ from its title now. The lesson layout shows them under the title.",
    ]
    lines += [f"{json.dumps(address)}: {json.dumps(names, ensure_ascii=False)}" for address, names in former.items()]
    FORMER.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{FORMER.relative_to(ROOT)}: {len(former)} lessons")


def check():
    stored = [tuple(json.loads(line[4:])) for line in DATA.read_text(encoding="utf-8").split("rows:\n")[1].splitlines()]
    if stored != [short(old, new) for old, new in read_table()]:
        sys.exit("_data/moved_pages.yml is out of step with .github/old-addresses.csv: "
                 "run python3 .github/scripts/make_moved_pages.py and commit the result.")
    print(f"_data/moved_pages.yml matches the table: {len(stored)} rows.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare the data file with the table; no network")
    check() if parser.parse_args().check else build()
