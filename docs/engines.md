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

## Four public domain videos (26 December 2026)

Read sentences hide what goes wrong in a real lecture. Two hours of video, on an
M1 Pro with mlx-whisper and Apple Vision, before and after the changes below:
[webinar with slides](https://archive.org/details/lecture-by-dr.-william-rees-12-01-2021)
(first 57 minutes, English),
[classroom lecture](https://archive.org/details/LinuxOpenSource-Lezione1-22Nov2008) (Italian),
[animated slides](https://commons.wikimedia.org/wiki/File:Biologia_generativa_lezione.webm)
(Italian, AI-generated),
[Tai Chi class](https://archive.org/details/snafuinfinityBSC-tai-chi_063020-session-4) (English).

| | Before | After |
|---|---|---|
| Webinar: screens written (about 50 real) | 109 | 60 |
| Webinar: slide changes found, of 10 checked by eye | not checked | 10 |
| Animated slides: screens written | 60 | 52, mostly the new part alone |
| Classroom: punctuation marks in 4,300 words | 10 | 561 |
| Classroom: lines | 1,955 | 552 |

- An example sentence gives Whisper its punctuation. Alone it made things worse
  (lines of two words, invented text), so Whisper no longer rereads its own text.
- The price: now and then a sentence is skipped with no warning. One of about
  seven seconds was found in the classroom lecture.
- For the Tai Chi class both changes lost whole counts: `style: plain` keeps
  Whisper as it comes.
- The time of a sentence split from a long line is estimated: about a second off
  in three checks. Sentences that Whisper joins across a long pause are split too,
  so each stays under its own slide.
