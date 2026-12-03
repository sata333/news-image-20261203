[![make.fun · news-image-20261203](https://make.fun/badge/news-image-20261203.svg)](https://make.fun/bounty/news-image-20261203?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203)
[![rank](https://make.fun/badge/news-image-20261203/sata333/news-image-20261203/rank.svg)](https://make.fun/bounty/news-image-20261203/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203)
[![reward](https://make.fun/badge/news-image-20261203/sata333/news-image-20261203/reward.svg)](https://make.fun/bounty/news-image-20261203?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203)

# Thursday 3 December 2026 in One Picture

A 1024×1024 newspaper-style broadsheet summing up the world's news of
Thursday 3 December 2026: 38 sourced stories across 10 regions, a UTC
timeline, a world map with the day's places, and twelve program-drawn
illustrations. The lead stories are the Russian strike on a Kyiv
shopping centre, Bitcoin's slide to a two-year low, and Nepal declaring
3,915 missing flood victims dead.

## Freshness

Every story was first reported on 3 December 2026 — in UTC, or in a
time zone where it was already 3 December (the US Senate's Epstein
files vote, taken on 2 December in Washington, was first reported on
3 December in Asia). Contested claims are tagged in the image: CLAIMED
for assertions by one party, UNVERIFIED for a toll sources dispute.

## How it is made

`main.py` is written from scratch in this session, Python 3 standard
library only. It includes a hand-rolled TrueType rasteriser (the DejaVu
fonts in `fonts/` are loaded at run time) and a hand-rolled PNG
encoder. The output is deterministic — two runs produce byte-identical
files — and the program needs no network at run time. The world map is
loaded at run time from `worldmap.txt`. It writes to
`$MAKEFUN_OUTPUT_DIR` when set, otherwise to `output/entry.png`.

Run it with:

```
python3 main.py
```

## Licence

MIT — see `LICENSE`.
