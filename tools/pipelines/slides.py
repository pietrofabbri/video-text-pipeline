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


def rows_not_in(text: str, known: set) -> list:
    return [row for row in text.splitlines() if missing(words(row), known)]


def merge(old: str, new: str) -> str:
    """La lettura nuova, piu' le righe della vecchia che nella nuova non ci sono."""
    return "\n".join([new, *rows_not_in(old, words(new))])


def real_news(text: str, new: set, after: set) -> set:
    """Le parole nuove che non sono errori: restano alla lettura dopo, o stanno in una riga
    con almeno tre parole nuove (un errore di lettura non inventa una frase)."""
    fresh = new - missing(new, after)
    for row in text.splitlines():
        found = {w for w in words(row) & new if not has_digit(w)}
        if len(found) >= 3:
            fresh |= words(row) & new
    return fresh


def find_slides(reads: list) -> list:
    """reads e slide restituite: [(secondi, testo)]. Il tempo e' quello della prima comparsa.

    Se di una schermata cambia solo una parte (una didascalia, il contenuto sotto la stessa
    intestazione) si scrive solo la parte nuova, con il suo orario."""
    reads = [(t, text) for t, text in reads if text]
    slides = []
    known = set()   # tutto cio' che si e' letto finora sulla slide di adesso
    base = set()    # cio' che c'era gia' sulla schermata prima, e non va riscritto
    last = ""       # la lettura buona piu' recente
    for i, (time, text) in enumerate(reads):
        if text == last:
            continue
        now, before = words(text), words(last)
        after_text = reads[i + 1][1] if i + 1 < len(reads) else None
        after = words(after_text) if after_text else set()
        still_there = share(now, after) >= 0.5 or text == after_text

        kept, old = share(before, now), share(now, known)
        gone = {w for w in missing(before, now) if not has_digit(w)}
        # Con poche parole due slide diverse possono averne la meta' in comune: si guarda
        # anche quanto della schermata nuova si era gia' visto, o se della vecchia c'e' tutto.
        same = bool(before) and ((kept >= 0.7 and (not gone or len(before) >= 8)) or
                                 (kept >= 0.5 and old >= 0.5) or
                                 (old >= 0.7 and len(now) >= len(before) / 2))
        if same:
            new = missing(now, known)
            # Se la slide non c'e' piu' alla lettura dopo, non si puo' controllare: si tiene.
            fresh = real_news(text, new, after) if still_there else new
            if len(gone) >= 2 and len({w for w in fresh if not has_digit(w)}) >= 2:
                slides.append((time, "\n".join(rows_not_in(text, before))))
                known, base, last = set(now), before & now, text
                continue
            known |= new
            if fresh:
                full = merge(slides[-1][1], text)
                slides[-1] = (slides[-1][0], "\n".join(rows_not_in(full, base)) if base else full)
                last = text
            continue
        if len(now) < 3 and after_text is not None and not still_there:
            continue   # due parole apparse una volta sola: non e' una slide
        slides.append((time, text))
        known, base, last = set(now), set(), text
    return slides
