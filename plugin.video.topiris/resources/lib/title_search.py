# -*- coding: utf-8 -*-
"""Búsqueda por título, por palabras sueltas (sin Kodi: se prueba en tests/test_buscador.py).

No importan tildes, signos, guiones ni el orden, y «2», «II» y «dos» son lo mismo.
"""
import unicodedata

# Palabras que se pueden saltar si con ellas no sale nada.
STOPWORDS = frozenset("a al and de del el en la las lo los of the un una y".split())
NUMBERS = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7", "viii": "8", "ix": "9",
           "x": "10", "xi": "11", "xii": "12", "xiii": "13",
           "dos": "2", "tres": "3", "cuatro": "4", "cinco": "5", "seis": "6", "siete": "7", "ocho": "8",
           "nueve": "9", "diez": "10",
           "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
           "nine": "9", "ten": "10"}
TITLE_KEYS = ("title", "name", "original_title", "original_name")


def words(text):
    """«El Señor: ¡los Anillos!» -> ["el", "senor", "los", "anillos"]."""
    text = unicodedata.normalize("NFKD", str(text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return "".join(c if c.isalnum() else " " for c in text).split()


def _numbers(tokens):
    return [NUMBERS.get(t, t) for t in tokens]


class _Title(object):
    """Un título preparado para comparar (el español y el original)."""

    def __init__(self, row):
        self.row = row
        self.names = []
        for key in TITLE_KEYS:
            tokens = words(row.get(key))
            if tokens and tokens not in self.names:
                self.names.append(tokens)
        self.tokens = set()
        self.tails = []  # «spider man no way home» -> «spidermannowayhome», «mannowayhome»...
        for tokens in self.names:
            self.tokens.update(tokens)
            self.tokens.update(_numbers(tokens))
            self.tails.extend("".join(tokens[i:]) for i in range(len(tokens)))
        date = str(row.get("release_date") or row.get("first_air_date") or "")
        self.year = date[:4]

    def has(self, word, with_year):
        number = NUMBERS.get(word, word)
        if number in self.tokens or (with_year and word == self.year):
            return True
        if word.isdigit():
            return False  # «2» no es «2049»
        if len(word) >= 3 and any(t.startswith(word) for t in self.tokens):
            return True
        return len(word) >= 4 and any(t.startswith(word) for t in self.tails)

    def has_all(self, query):
        return all(self.has(w, len(query) > 1) for w in query)

    def rank(self, query):
        """0 = es justo ese título; 1 = empieza así; 2 = lo lleva seguido; 3 = lleva las palabras."""
        q = _numbers(query)
        best = 3
        for tokens in self.names:
            t = _numbers(tokens)
            if t == q or "".join(tokens) == "".join(query):
                return 0
            if t[:len(q)] == q:
                best = min(best, 1)
            elif any(t[i:i + len(q)] == q for i in range(len(t))):
                best = min(best, 2)
        return best


def _matches(title, query):
    if title.has_all(query):
        return True
    # «spider man casa» también encuentra «Spiderman»: se prueban juntas las palabras vecinas.
    return any(title.has_all(query[:i] + [query[i] + query[i + 1]] + query[i + 2:])
               for i in range(len(query) - 1) if not query[i + 1].isdigit())


def matches(row, text):
    """True si el título lleva todas las palabras escritas."""
    query = words(text)
    return bool(query) and _matches(_Title(row), query)


def is_title(row, text):
    """True si lo escrito es justo el título («matrix» -> «Matrix»)."""
    return _Title(row).rank(words(text)) == 0


def find(rows, text):
    """Filas cuyo título encaja con lo escrito, las más parecidas primero."""
    query = words(text)
    if not query:
        return []
    titles = [_Title(r) for r in rows]
    short = [w for w in query if w not in STOPWORDS]
    for attempt in ([query] if short in (query, []) else [query, short]):
        found = [t for t in titles if _matches(t, attempt)]
        if found:
            return [t.row for t in sorted(found, key=lambda t: t.rank(attempt))]
    # Como antes: un trozo suelto en medio de una palabra.
    piece = "".join(query)
    return [t.row for t in titles if len(piece) >= 3 and any(piece in "".join(n) for n in t.names)]


# ------------------------------------------------------------------ erratas
def _distance(a, b, limit):
    """Letras de diferencia entre dos palabras (limit + 1 si son más de `limit`).
    Dos letras vecinas cambiadas de sitio cuentan como una."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    before, prev = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cost = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            if before and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cost = min(cost, before[j - 2] + 1)
            cur.append(cost)
        if min(cur) > limit:
            return limit + 1
        before, prev = prev, cur
    return prev[-1]


def _limit(word, alone):
    """Erratas que se admiten. Con una sola palabra se es más estricto: «torrente» no es «tormenta»."""
    if word.isdigit() or len(word) < 4:
        return 0
    return 2 if len(word) >= (9 if alone else 6) else 1


def find_similar(rows, text):
    """Para cuando no sale nada: admite alguna errata («brekin bad» -> «Breaking Bad»)."""
    query = [w for w in words(text) if w not in STOPWORDS]
    alone = len(query) == 1
    if not any(_limit(w, alone) for w in query):
        return []
    titles = [_Title(r) for r in rows]
    vocabulary = set()
    for t in titles:
        vocabulary |= t.tokens
    near = []  # por cada palabra escrita: {palabra real: letras de diferencia}
    for word in query:
        limit, letters, options = _limit(word, alone), set(word), {}
        for real in vocabulary:
            if real == NUMBERS.get(word, word):
                options[real] = 0
            elif limit and abs(len(real) - len(word)) <= limit and len(letters - set(real)) <= limit:
                d = _distance(word, real, limit)
                if d <= limit:
                    options[real] = d
        near.append(options)
    found = []
    for t in titles:
        total = 0
        for options in near:
            costs = [options[w] for w in t.tokens if w in options]
            if not costs:
                break
            total += min(costs)
        else:
            found.append((total, min(abs(len(n) - len(query)) for n in t.names), t.row))
    if not found:
        return []
    best = min(d for d, _, _ in found)
    # A igual parecido, antes el título que no lleva más palabras («Breaking Bad»).
    return [row for d, _, row in sorted(found, key=lambda f: f[1]) if d == best]
