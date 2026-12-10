# MapGenie data: personal use only

Decided by the owner on 2026-12-10, after asking for an interactive Baldur's Gate 3 map and finding
that the open sources have none (see [bg3-sources.md](bg3-sources.md)).

## Rule

MapGenie (mapgenie.io, rdr2map.com and its other sites) is proprietary and its terms don't allow
reuse. So:

- **Never** commit its data or tiles, put them in a pack under `packs/`, or bake them into the
  published image. The repo and the `ghcr.io/mayberts/cairn` image are public, and that would be
  redistribution.
- A tool **may** fetch them into a server's own data volume, for the owner's personal use. The
  files stay under paths `.gitignore` covers (as `packs/*/assets/rdomap/` and `packs/*/assets/gtadb/`
  do), and like `map-styles.yaml` they are never shipped or replaced by a pack upgrade.
- Such a tool reads only what the site serves to a browser, respects its robots.txt, is
  rate-limited with a plain descriptive User-Agent, and never spoofs a browser or Referer, bypasses
  Cloudflare or other bot checks, logs in, or uses someone's account or API key.
- If the site's robots.txt or a challenge page says automated access isn't allowed, the tool stops
  rather than working around it, and the owner adds the data by hand.

## What this changes

Before this, CLAUDE.md banned scraping MapGenie outright, with one exception: the "Detailed" RDR2
tiles RDOMap hosts, copied by `tools/add_rdomap_styles.py --detailed` (decided 2026-12-02). That
exception now covers other MapGenie data too, on the terms above. Nothing has been fetched yet, and
no tool for it exists.

## Still true

- The data is the owner's own copy, and its terms are between them and MapGenie. Cairn's repo and
  image carry none of it.
- Credit the source on the map where it is shown, as the Detailed style does.

## Checked 2026-12-10: automated fetching is refused

The only request made was for https://mapgenie.io/robots.txt. Its header says that using any robot,
crawler or other tool to scrape, harvest, extract or retrieve content from the site by automated
means is prohibited without written permission from Ziff Davis (licensing@ziffdavis.com), and it
names text and data mining, building data sets from the content, and AI uses among the prohibited
uses. It also blocks a long list of AI agents by name.

So, under the rule above, no tool is written to fetch MapGenie, for BG3 or any other game. The
exception stays on the books for data the owner adds by hand, or if Ziff Davis gives written
permission, in which case record it here. Nothing from MapGenie has been fetched.
