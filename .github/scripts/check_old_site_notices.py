#!/usr/bin/env python3
"""
Check the "See this page on the new site" links on the old lesson sites.

    python3 .github/scripts/check_old_site_notices.py
    python3 .github/scripts/check_old_site_notices.py --write dspira-lessons new_site.yml

Each page of wvurail.org/dspira-lessons and wvurail.org/dspira has a notice
that links to the same page on rail.wvu.edu. The links come from a file in
each of those repositories, _data/new_site.yml on the main branch. That file is
a copy of rows of .github/old-addresses.csv here, and nothing links the two,
so the copy can go out of date when a page here moves.

The check makes the file again from the table, compares it with the copy in
each repository, and opens every new address.

When it fails, write the file again with --write, and replace _data/new_site.yml
on the main branch of that repository with it. MAINTAINING.md says how changes
to an old site are made.

Delete this script and its workflow when the old sites retire.

Exit codes:
  0  the copies match the table and every address opens, OR GitHub or the
     website could not be reached at all
  1  a copy differs from the table, or an address does not open
"""
import csv
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

TABLE = Path(__file__).resolve().parents[1] / 'old-addresses.csv'
# The notice already links to the front page of the section, so rows that lead
# only there are left out.
FRONT = 'https://rail.wvu.edu/dspira/'
SITES = ('dspira-lessons', 'dspira')
HEADER = ('# The same page on the new website, for the notice at the top of each page.\n'
          '# Made from .github/old-addresses.csv in WVURAIL/rail.wvu.github.io.\n')


def expected(site):
    """The addresses inside one old site, each with its page on the new website."""
    prefix = f'https://wvurail.org/{site}'
    pages = {}
    with TABLE.open(newline='', encoding='utf-8') as table:
        for row in csv.DictReader(table):
            old, new = row['old address'], row['new address']
            if not old.startswith(prefix + '/') or old.endswith('*'):
                continue
            if new in (FRONT, 'https://rail.wvu.edu/'):
                continue
            path = old[len(prefix):]
            last = path.rsplit('/', 1)[-1]
            extension = last.rsplit('.', 1)[-1].lower() if '.' in last else ''
            if extension not in ('', 'html', 'md'):
                continue  # a file, not a page: it has no notice
            pages[path] = new
            if extension == 'md':
                pages[path[:-3] + '.html'] = new
    return pages


def text(pages):
    return HEADER + ''.join(f'{json.dumps(key)}: {json.dumps(pages[key])}\n' for key in sorted(pages))


def fetch(address, tries=3):
    """The page's text, or None when it does not open."""
    for attempt in range(tries):
        try:
            request = urllib.request.Request(address, headers={'User-Agent': 'old-site-notices-check'})
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as error:
            if error.code in (404, 410):
                return None
        except (urllib.error.URLError, TimeoutError, OSError):
            pass
        if attempt < tries - 1:
            time.sleep(20)
    return None


def main():
    if len(sys.argv) == 4 and sys.argv[1] == '--write' and sys.argv[2] in SITES:
        Path(sys.argv[3]).write_text(text(expected(sys.argv[2])), encoding='utf-8')
        print(f'Wrote {sys.argv[3]} for {sys.argv[2]}.')
        return 0
    if len(sys.argv) != 1:
        print(__doc__)
        return 1
    if fetch('https://rail.wvu.edu/') is None:
        print('::warning::rail.wvu.edu could not be reached, so nothing was checked.')
        return 0
    failures = 0
    addresses = set()
    for site in SITES:
        pages = expected(site)
        addresses.update(pages.values())
        copy = fetch(f'https://raw.githubusercontent.com/WVURAIL/{site}/main/_data/new_site.yml')
        if copy is None:
            print(f'::warning::_data/new_site.yml of {site} could not be read, so it was not compared.')
            continue
        have = {}
        for line in copy.splitlines():
            if line.strip() and not line.startswith('#'):
                key, value = json.loads('{' + line + '}').popitem()
                have[key] = value
        for key in sorted(set(pages) | set(have)):
            if pages.get(key) != have.get(key):
                failures += 1
                print(f'::error::{site}{key}: the notice links to {have.get(key)}, the table says {pages.get(key)}')
        print(f'{site}: {len(have)} notice links compared with the table.')
    for address in sorted(addresses):
        if fetch(address) is None:
            failures += 1
            print(f'::error::{address} does not open.')
    print(f'{len(addresses)} new addresses opened.')
    if failures:
        print('To correct a copy: python3 .github/scripts/check_old_site_notices.py --write SITE new_site.yml')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
