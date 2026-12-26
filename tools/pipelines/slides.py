"""
Dalle letture dello schermo, una ogni pochi secondi, alle slide: ognuna una volta sola.

La stessa slide viene letta ogni volta un po' diversa: lettere sbagliate, numeri di un
grafico che ballano. Oppure cresce, una riga alla volta. Regola generale: nel dubbio
meglio un doppione che una slide persa.
"""
import difflib
import re


def words(text: str) -> set:
    """Parole di almeno 4 lettere e numeri: il resto e' spesso rumore della lettura."""
    return {w for w in re.findall(r"\w+", text.lower()) if len(w) >= 4 or has_digit(w)}


def has_digit(word: str) -> bool:
    return any(c.isdigit() for c in word)


def missing(wanted: set, known: set) -> set:
    """Le parole di wanted che in known non ci sono, nemmeno storpiate. I numeri vanno uguali."""
    return {w for w in wanted - known
            if has_digit(w) or not difflib.get_close_matches(w, known, n=1, cutoff=0.75)}


def share(wanted: set, known: set) -> float:
    return 1 - len(missing(wanted, known)) / len(wanted) if wanted else 0.0


def merge(old: str, new: str) -> str:
    """La lettura nuova, piu' le righe della vecchia che nella nuova non ci sono."""
    seen = words(new)
    lost = [row for row in old.splitlines() if missing(words(row), seen)]
    return "\n".join([new, *lost])


def find_slides(reads: list) -> list:
    """reads e slide restituite: [(secondi, testo)]. Il tempo e' quello della prima comparsa."""
    reads = [(t, text) for t, text in reads if text]
    slides = []
    known = set()   # tutto cio' che si e' letto finora sulla slide di adesso
    last = ""       # la lettura buona piu' recente
    for i, (time, text) in enumerate(reads):
        if text == last:
            continue
        now, before = words(text), words(last)
        after_text = reads[i + 1][1] if i + 1 < len(reads) else None
        after = words(after_text) if after_text else set()
        still_there = share(now, after) >= 0.5 or text == after_text

        same = bool(before) and (share(before, now) >= 0.7 or
                                 (share(now, known) >= 0.7 and len(now) >= len(before) / 2))
        if same:
            new = missing(now, known)
            # Se la slide resta anche alla lettura dopo, cio' che e' sparito subito era un errore.
            fresh = new - missing(new, after) if still_there else new
            gone = {w for w in missing(before, now) if not has_digit(w)}
            replaced = len(gone) >= 2 and len({w for w in fresh if not has_digit(w)}) >= 2
            if not replaced:
                known |= new
                if fresh:
                    slides[-1] = (slides[-1][0], merge(slides[-1][1], text))
                    last = text
                continue
        elif len(now) < 3 and after_text is not None and not still_there:
            continue   # due parole apparse una volta sola: non e' una slide
        slides.append((time, text))
        known, last = set(now), text
    return slides
