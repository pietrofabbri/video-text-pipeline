# Which engines, and why (26 December 2026)

Measured with `tests/bench/`: 40 real Italian voices (Google FLEURS, CC BY 4.0;
10 minutes, 1004 words) joined into one recording, then the same with noise and
as a simulated distant voice. Read sentences, not a real lecture. The same setup
gave 3.5% on one machine and 4.6% on another, so differences of a point or so
mean nothing.

## Speech: words wrong

| Engine | Clean | Noisy | Distant | Verdict |
|---|---|---|---|---|
| faster-whisper `small` | 9.4-10.0% | 23-25% | 89-104% | too many errors |
| faster-whisper `large-v3-turbo` | 3.5-4.6% | 10% | 66-67% | **default engine** |
| mlx-whisper `large-v3-turbo` | 3.5% | 10% | 67% | **same quality, runs on the Apple GPU** |
| mlx-whisper `large-v3` | 17.6% | 9.5% | 91% | slower, not better |
| Parakeet v3 (parakeet-mlx) | 4.8% | 8.9% | 63% | no clear gain; no language setting used |
| turbo + `audio_filter` | 3.3% | 8.2% | 69% | small gain with noise, none for distance |
| turbo + names from the slides (faster-whisper `hotwords`) | 82.5% | 84% | 89% | **loses most of the text** |
| turbo + names from the slides (mlx-whisper prompt) | 3.5% | 9.2% | 70% | no gain on names |

Speed is not in the table: GitHub's Macs are virtual machines and say little
about a real one. On an M1 Pro (16 GB), 5 minutes of synthetic voice with
`large-v3-turbo` took 72 seconds with faster-whisper and 18 with mlx-whisper
(three runs each, all within 2 seconds of the mean; 0.5% of the words differ).

No setting rescues a voice recorded from far away: use a
microphone close to who speaks.

## Slides: characters wrong

24 simulated slides, on a Mac.

| Reader | Sharp | Small, compressed | Filmed in a room |
|---|---|---|---|
| tesseract | 0.1% | 0.1% | 2.5% |
| Apple Vision (ocrmac) | 0.1% | 0.1% | **0.1%** |
| RapidOCR | 0.1% | 0.2% | 0.2% |

Apple Vision is used on a Mac when installed: best on filmed slides, and there
are no language files to install. RapidOCR would do the same on Linux, if ever
needed.
