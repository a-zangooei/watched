# medialookup

Look up movie, series and anime metadata and IDs by **title** or **IMDb ID**.
It prints or saves JSON. It does not touch any list files; you hand the JSON to whoever maintains the list.
Standard library only (no `pip install`), works in Termux.

```
python3 tools/lookup.py                      # interactive menu
python3 tools/lookup.py "Death Note"         # one-shot, prints JSON
python3 tools/lookup.py tt0816692 --copy     # IMDb ID (or URL), copy JSON to clipboard
python3 tools/lookup.py tt0816692,tt0111161,tt0944947 --out batch.json   # batch: several IMDb IDs
python3 tools/lookup.py --ids-file ids.txt --copy                       # batch from a file
python3 tools/lookup.py "Frieren" --type anime --seasons all --out frieren.json
python3 tools/lookup.py --providers          # manage providers and API keys
```
Batch mode asks no questions: it takes the first match for each ID and, for anime, the main seasons (override with `--seasons`). Failed IDs are listed at the end and the exit code is 3. In the menu use *Batch*.
Genres: movies and series get **IMDb genres via OMDb** (needs an OMDb key); anime get **AniList genres**. Sources are never mixed: if the source cannot answer, genres stay empty and are listed as missing. `--genres tmdb|any` overrides this.
Series (non-anime) come with their TMDB seasons; every entry has `format` and `progress`, series have `seasons`.
`--split N` with `--out` writes N entries per file (`batch-1.json`, `batch-2.json`) so each file is small enough to send.
Non-interactive flags: `--pick N` (choose result N), `--seasons main|all|1,2,4`, `--compact`.
Clipboard needs `termux-api` in Termux (`pkg install termux-api`), or `wl-copy`/`xclip`/`pbcopy` elsewhere.

## Providers
| Provider | Key | Gives |
|---|---|---|
| tmdb | required (free) | search, IMDb/TVDB/TMDB ids, genres, countries, Persian titles |
| anilist | none | anime search, seasons/OVAs/movies, MAL + AniList ids, genres |
| tvdb | optional | TVDB id from the IMDb id; search |
| omdb | optional | IMDb data by IMDb id: fills missing genres, countries and year |
| wikidata | none | cross-site ids (IMDb/TMDB/TVDB), original and Persian titles, countries, genres; last in priority, fills gaps only |

Keys are stored in `~/.config/medialookup/config.json` (mode 600), or in the environment variables
`TMDB_KEY`, `TVDB_KEY`, `OMDB_KEY` (these override the file). Keys are entered with hidden input and shown masked.
Use *Providers and API keys* to set keys, enable or disable providers, change priority (the first provider wins when
data overlaps) and test connections.

Anime: a TMDB result that is Japanese/Chinese animation offers to build the seasons from AniList.
You can also search AniList directly (type "Anime"); the series-level ids then come from TMDB.

## Output
```json
{ "movies": [ {entry} ], "series": [ {entry} ], "anime": [ {entry} ] }
```
Each entry has `title_original`, `title_en`, `title_fa`, `year`, `country`, `genres`, `ids`, and the personal fields
`status`, `my_rating`, `watched_at`, `note`. Personal fields stay empty unless you type them.
Anime entries also have `format` (`series` or `movie`) and, for series, `seasons` (each with `mal` and `anilist`
ids). Season `number` follows AniList order and may differ from the usual numbering.

## Layout
```
tools/lookup.py              launcher
tools/medialookup/
  cli.py        arguments, one-shot mode
  menus.py      interactive menus and provider management
  resolve.py    candidates -> entry, anime seasons, enrichment pipeline
  config.py     settings and key storage
  model.py      entry shape
  output.py     JSON rendering, clipboard, files, session autosave
  ui.py         terminal prompts
  net.py        HTTP (errors never include keys)
  providers/    one module per provider (base, tmdb, anilist, tvdb, omdb, wikidata)
tools/tests/    python3 -m unittest discover -s tools/tests
```
A new provider is one file in `providers/` implementing `search`, `find_by_imdb`, `details` and/or `enrich`, plus a line in `providers/__init__.py`.

## Limits and terms
- AniList: no key; about 30 requests/minute at the moment (normally 90). The tool paces itself (about 2 s between requests) and waits on 429. A long season chain therefore takes a while. AniList terms forbid using the API as a backup or storage mirror and mass collection; use it per title, for personal use, and keep the repository private.
- Wikidata: CC0, no key, about 4 requests/second. The tool checks the English label of each property id it uses (`providers/wikidata.py`, `PROPS`) and skips any that do not match; `--providers` > test shows which were skipped.
- OMDb: CC BY-NC 4.0 with attribution, 1000 requests/day on the free tier. TMDB and TheTVDB require attribution. IMDb data: "Information courtesy of IMDb (https://www.imdb.com). Used with permission." Non-commercial use only.

## Refreshing a whole list
`build.py --ids` prints the IMDb id of every title in the list. Pipe it into a batch lookup to re-fetch everything with the current rules:
```
python3 build.py --ids | python3 tools/lookup.py --ids-file - --out refresh.json --split 8
```
This writes `refresh-1.json`, `refresh-2.json`, ... (8 entries each). The name `refresh` is only the output name. Send the files to whoever maintains the list.
Entries carry `ids.wikidata` (QID) from the Wikidata provider; the internal `id` (`m0001`, `s0001`, `a0001`) is added by `build.py`, not by this tool.

## Troubleshooting connections
*Providers and API keys > Test connections* tests all ready providers at once (8 s limit each) and prints the time and the reason of a failure: DNS, timeout, refused, rejected key (401), access denied (403). A provider that fails is skipped during lookups. Timeouts are not retried. If a site is blocked in your country, use a VPN or set `HTTPS_PROXY` (for example `export HTTPS_PROXY=http://127.0.0.1:PORT`) before running the tool. Ctrl-C stops the tool cleanly.

## Menus and selecting
On a real terminal the menus and result lists are full-screen pickers: **up/down** (or `j`/`k`) move, **space** ticks an item, `a` ticks all, `n` none, **Enter** confirms, `b` or Esc goes back, `q` quits. Pressing a menu number jumps straight to it.
After a title search you can tick **several results** at once; they are all added (anime get their main seasons, personal fields stay empty). The same picker enables/disables providers and removes or exports several results.
Without curses, in a pipe, or with `--plain` (or `MEDIALOOKUP_PLAIN=1`) the numbered prompts are used: type `1,3`, `2-4` or `all` for several; `b` = back, `q` = quit.
Non-interactive: `--pick 1,3` chooses several results.
Colors appear only on a real terminal (set `NO_COLOR=1` to turn them off). Tables adapt to the screen width.
