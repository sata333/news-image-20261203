# Thursday 3 December 2026 in One Picture

[![make.fun · news-image-20261203](https://make.fun/badge/news-image-20261203.svg)](https://make.fun/bounty/news-image-20261203?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203)
[![rank](https://make.fun/badge/news-image-20261203/sata333/news-image-20261203/rank.svg)](https://make.fun/bounty/news-image-20261203/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203)
[![reward](https://make.fun/badge/news-image-20261203/sata333/news-image-20261203/reward.svg)](https://make.fun/bounty/news-image-20261203?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203)

A one-image front page summing up **Thursday, 3 December 2026** — 38 sourced
stories across 10 regions, with a UTC timeline and a world map marking where
the day's stories happened. Top stories: Russian strikes kill 25 across
Ukraine and damage the German embassy in Kyiv; a tanker explodes on a sea
mine in the Strait of Hormuz; the US Senate passes the Epstein files bill
unanimously.

## How it is made

`main.py` is Python 3 standard library only. It parses the bundled DejaVu
fonts in `fonts/`, flattens glyph outlines, rasterises them, and encodes the
1024×1024 PNG by hand — no third-party packages, no network access, fully
deterministic (two runs produce byte-identical output).

```sh
python3 main.py            # writes output/entry.png
MAKEFUN_OUTPUT_DIR=/tmp/out python3 main.py   # writes /tmp/out/entry.png
```

## Freshness

Every story was first reported on 3 December 2026, 00:00–23:59 UTC; anything
outside that window was excluded at research time. Contested claims carry a
CLAIMED / UNVERIFIED tag next to the headline.

## Licence

MIT — see `LICENSE`.
