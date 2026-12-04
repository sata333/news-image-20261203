[![make.fun · news-image-20261203](https://make.fun/badge/news-image-20261203.svg)](https://make.fun/bounty/news-image-20261203?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203)
[![rank](https://make.fun/badge/news-image-20261203/sata333/news-image-20261203/rank.svg)](https://make.fun/bounty/news-image-20261203/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203)
[![reward](https://make.fun/badge/news-image-20261203/sata333/news-image-20261203/reward.svg)](https://make.fun/bounty/news-image-20261203?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203)

# The World Today — Thursday 3 December 2026

One image summing up the complete news day of Thursday 3 December 2026
(00:00–23:59 UTC): **38 sourced stories** across 10 regions, with a UTC
timeline, a world map marking where the day happened, and a date check
verifying every story's publication time falls inside that UTC day.

Biggest stories of the day: a tanker hits a mine in the Strait of Hormuz
and catches fire; Bitcoin plunges about 14% in a day, below $55,000;
a Russian strike hits a Kyiv shopping centre, killing four; Nvidia chief
Jensen Huang is grilled in the US Senate over China ties; and Warren
Buffett dies at 96.

## How it is built

`main.py` (Python standard library only) draws the 1024×1024 broadsheet
from scratch: masthead, three hero stories with vector scenes, a world
map drawn from the land bitmap in `worldmap.txt`, a UTC timeline, ten
region sections with program-drawn illustrations, and a footer with the
story count, sources and date check. Fonts are bundled under `fonts/`
(Liberation family, SIL OFL) so the program does not depend on system
fonts. Output is deterministic — two runs produce byte-identical PNGs.

## Run

```sh
python3 main.py            # writes output/entry.png
MAKEFUN_OUTPUT_DIR=out python3 main.py   # writes out/entry.png
```

The image is at most 1024×1024 and under 1 MiB.
