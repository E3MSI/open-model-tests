"""12 tricky one-shot Python tasks. Each has a spec (what the model sees), hidden unittest
tests (import `solution`), and a reference solution used only to check the tests."""

TASKS = []


def task(id, spec, tests, reference):
    TASKS.append({"id": id, "spec": spec.strip(), "tests": tests.strip(), "reference": reference.strip()})


# 1 ---------------------------------------------------------------- cron
task("cron_next", """
Implement `cron_next(expr: str, after: datetime) -> datetime` for 5-field cron expressions
"minute hour day-of-month month day-of-week" on naive datetimes.

- Each field is a comma-separated list of items. An item is `*`, a number `N`, a range `A-B`,
  or any of those followed by `/S` (a step). `*/S` steps over the whole range, `A-B/S` over the
  range, and `N/S` means from N to the field's maximum in steps of S.
- Ranges: minute 0-59, hour 0-23, day-of-month 1-31, month 1-12, day-of-week 0-7 where both
  0 and 7 mean Sunday (1 = Monday).
- Day rule (classic cron): if both day-of-month and day-of-week are restricted (neither field is
  exactly `*`), a day matches when EITHER matches. If only one is restricted, only that one counts.
- Return the earliest matching minute strictly after `after` (seconds and microseconds of the
  result are 0).
- Raise ValueError for a wrong number of fields, out-of-range values, A > B, or a step below 1,
  and if nothing matches within 5 years.
""", """
import unittest
from datetime import datetime
from solution import cron_next

class T(unittest.TestCase):
    def test_step(self):
        self.assertEqual(cron_next("*/15 * * * *", datetime(2026, 1, 1, 10, 7, 30)), datetime(2026, 1, 1, 10, 15))
    def test_strictly_after(self):
        self.assertEqual(cron_next("0 * * * *", datetime(2026, 1, 1, 10, 0)), datetime(2026, 1, 1, 11, 0))
    def test_leap_day(self):
        self.assertEqual(cron_next("0 0 29 2 *", datetime(2026, 3, 1)), datetime(2028, 2, 29))
    def test_weekdays(self):
        self.assertEqual(cron_next("30 9 * * 1-5", datetime(2026, 12, 18, 9, 30)), datetime(2026, 12, 21, 9, 30))
    def test_or_rule(self):
        self.assertEqual(cron_next("0 12 1 * 1", datetime(2026, 12, 2)), datetime(2026, 12, 7, 12, 0))
    def test_sunday_seven(self):
        self.assertEqual(cron_next("0 0 * * 7", datetime(2026, 12, 16)), datetime(2026, 12, 20))
    def test_n_slash_step(self):
        self.assertEqual(cron_next("5/20 * * * *", datetime(2026, 1, 1, 10, 46)), datetime(2026, 1, 1, 11, 5))
    def test_list_and_range_step(self):
        self.assertEqual(cron_next("0 1,13-23/5 * * *", datetime(2026, 1, 1, 14)), datetime(2026, 1, 1, 18, 0))
    def test_invalid(self):
        for e in ["61 * * * *", "* * *", "* * * 13 *", "5-1 * * * *", "*/0 * * * *"]:
            with self.subTest(e=e), self.assertRaises(ValueError):
                cron_next(e, datetime(2026, 1, 1))
""", """
from datetime import datetime, timedelta

def _field(spec, lo, hi):
    vals = set()
    for part in spec.split(","):
        step = 1
        if "/" in part:
            part, s = part.split("/")
            step = int(s)
            if step < 1:
                raise ValueError("step")
        if part == "*":
            a, b = lo, hi
        elif "-" in part:
            a, b = map(int, part.split("-"))
        else:
            a = int(part)
            b = a if step == 1 else hi  # "N/S" runs from N to the maximum
        if a < lo or b > hi or a > b:
            raise ValueError("range")
        vals.update(range(a, b + 1, step))
    return vals

def cron_next(expr, after):
    f = expr.split()
    if len(f) != 5:
        raise ValueError("fields")
    mins, hours = _field(f[0], 0, 59), _field(f[1], 0, 23)
    doms, months = _field(f[2], 1, 31), _field(f[3], 1, 12)
    dows = _field(f[4], 0, 7)
    if 7 in dows:
        dows.discard(7)
        dows.add(0)
    dom_star, dow_star = f[2] == "*", f[4] == "*"
    t = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    limit = after + timedelta(days=366 * 5)
    while t < limit:
        if t.month not in months:
            y, m = (t.year + 1, 1) if t.month == 12 else (t.year, t.month + 1)
            t = t.replace(year=y, month=m, day=1, hour=0, minute=0)
            continue
        dow = (t.weekday() + 1) % 7
        dom_ok, dow_ok = t.day in doms, dow in dows
        if dom_star and dow_star:
            day_ok = True
        elif dom_star:
            day_ok = dow_ok
        elif dow_star:
            day_ok = dom_ok
        else:
            day_ok = dom_ok or dow_ok
        if not day_ok:
            t = (t + timedelta(days=1)).replace(hour=0, minute=0)
            continue
        if t.hour not in hours:
            t = (t + timedelta(hours=1)).replace(minute=0)
            continue
        if t.minute not in mins:
            t += timedelta(minutes=1)
            continue
        return t
    raise ValueError("no match")
""")

# 2 ---------------------------------------------------------------- roman
task("roman", """
Implement `to_roman(n: int) -> str` and `from_roman(s: str) -> int` for 1 to 3999.

- `to_roman` returns the standard form (uppercase, subtractive pairs IV, IX, XL, XC, CD, CM).
  Raise ValueError outside 1-3999.
- `from_roman` accepts only the canonical uppercase form that `to_roman` would produce. Raise
  ValueError for anything else: empty string, lowercase, invalid symbols, non-canonical forms
  such as "IIII", "IC", "VX", "IIV", "MMMM".
""", """
import unittest
from solution import to_roman, from_roman

class T(unittest.TestCase):
    def test_to(self):
        for n, r in [(1, "I"), (4, "IV"), (9, "IX"), (14, "XIV"), (40, "XL"), (90, "XC"), (400, "CD"),
                     (1994, "MCMXCIV"), (2026, "MMXXVI"), (3999, "MMMCMXCIX")]:
            self.assertEqual(to_roman(n), r)
    def test_from(self):
        for n in [1, 4, 9, 49, 444, 1994, 2026, 3888, 3999]:
            self.assertEqual(from_roman(to_roman(n)), n)
    def test_to_invalid(self):
        for n in [0, -1, 4000]:
            with self.subTest(n=n), self.assertRaises(ValueError):
                to_roman(n)
    def test_from_invalid(self):
        for s in ["", "IIII", "IC", "VX", "IIV", "MMMM", "iv", "ABC", "XM", "VV", "LL", "DD"]:
            with self.subTest(s=s), self.assertRaises(ValueError):
                from_roman(s)
""", """
_PAIRS = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"),
          (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]

def to_roman(n):
    if not isinstance(n, int) or not 1 <= n <= 3999:
        raise ValueError("range")
    out = []
    for v, s in _PAIRS:
        while n >= v:
            out.append(s)
            n -= v
    return "".join(out)

def from_roman(s):
    vals = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    if not s or any(c not in vals for c in s):
        raise ValueError("symbols")
    total = 0
    for i, c in enumerate(s):
        v = vals[c]
        if i + 1 < len(s) and vals[s[i + 1]] > v:
            total -= v
        else:
            total += v
    if not 1 <= total <= 3999 or to_roman(total) != s:
        raise ValueError("not canonical")
    return total
""")

# 3 ---------------------------------------------------------------- ttl cache
task("ttl_cache", """
Implement `class TTLCache` with `__init__(self, capacity: int, ttl: float)`,
`put(self, key, value, now: float)`, `get(self, key, now: float)` and `size(self, now: float) -> int`.
Time is passed in explicitly as `now` (seconds).

- An entry put at time t expires at t + ttl. It is alive while now < expiry.
- `put` on an existing key replaces the value, resets its expiry to now + ttl and makes it the
  most recently used. Putting a new key when the cache already holds `capacity` entries first
  removes every expired entry, and only if it is still full evicts the least recently used one.
- `get` returns the value of a live entry and marks it most recently used (it does not change
  the expiry). For a missing or expired key it returns None (and removes an expired entry).
- `size(now)` returns the number of live entries.
- Raise ValueError if capacity < 1 or ttl <= 0.
""", """
import unittest
from solution import TTLCache

class T(unittest.TestCase):
    def test_lru(self):
        c = TTLCache(2, 100)
        c.put("a", 1, 0); c.put("b", 2, 1)
        self.assertEqual(c.get("a", 2), 1)
        c.put("c", 3, 3)
        self.assertIsNone(c.get("b", 4))
        self.assertEqual(c.get("a", 4), 1)
        self.assertEqual(c.get("c", 4), 3)
    def test_expired_removed_before_lru(self):
        c = TTLCache(2, 10)
        c.put("a", 1, 0); c.put("b", 2, 5)
        c.get("a", 6)  # a becomes most recently used but expires at 10
        c.put("c", 3, 12)
        self.assertEqual(c.get("b", 12), 2)
        self.assertEqual(c.get("c", 12), 3)
        self.assertIsNone(c.get("a", 12))
    def test_boundary(self):
        c = TTLCache(3, 10)
        c.put("x", 1, 0)
        self.assertEqual(c.get("x", 9.999), 1)
        self.assertIsNone(c.get("x", 10))
    def test_overwrite_refreshes(self):
        c = TTLCache(3, 10)
        c.put("x", 1, 0); c.put("x", 2, 8)
        self.assertEqual(c.get("x", 15), 2)
        self.assertEqual(c.size(15), 1)
    def test_get_does_not_extend(self):
        c = TTLCache(3, 10)
        c.put("x", 1, 0); c.get("x", 9)
        self.assertIsNone(c.get("x", 11))
    def test_size(self):
        c = TTLCache(5, 10)
        c.put("a", 1, 0); c.put("b", 1, 5); c.put("c", 1, 7)
        self.assertEqual(c.size(9), 3)
        self.assertEqual(c.size(12), 2)
        self.assertEqual(c.size(20), 0)
    def test_invalid(self):
        with self.assertRaises(ValueError):
            TTLCache(0, 1)
        with self.assertRaises(ValueError):
            TTLCache(1, 0)
""", """
from collections import OrderedDict

class TTLCache:
    def __init__(self, capacity, ttl):
        if capacity < 1 or ttl <= 0:
            raise ValueError("bad args")
        self.capacity, self.ttl = capacity, ttl
        self.d = OrderedDict()

    def put(self, key, value, now):
        if key in self.d:
            self.d[key] = (value, now + self.ttl)
            self.d.move_to_end(key)
            return
        if len(self.d) >= self.capacity:
            for k in [k for k, (_, e) in self.d.items() if e <= now]:
                del self.d[k]
            if len(self.d) >= self.capacity:
                self.d.popitem(last=False)
        self.d[key] = (value, now + self.ttl)

    def get(self, key, now):
        if key not in self.d:
            return None
        value, exp = self.d[key]
        if now >= exp:
            del self.d[key]
            return None
        self.d.move_to_end(key)
        return value

    def size(self, now):
        return sum(1 for _, e in self.d.values() if now < e)
""")

# 4 ---------------------------------------------------------------- expression evaluator
task("eval_expr", """
Implement `eval_expr(s: str)` that evaluates an arithmetic expression WITHOUT using eval/exec/ast.

- Numbers: digits with an optional fractional part ("3", "3.5"). Operators: + - * / ** and
  parentheses. Whitespace is ignored.
- Same results as Python for these expressions: ** binds tighter than unary minus and is
  right-associative (-2**2 == -4, 2**3**2 == 512, 2**-1 == 0.5), unary + and - can repeat
  ("--3" == 3), * and / bind tighter than + and -, / is true division. Integers stay ints unless
  an operation makes a float.
- Raise ValueError for invalid syntax (empty, dangling operator, unbalanced parentheses, two
  numbers in a row, unknown characters). Division by zero raises ZeroDivisionError.
""", """
import unittest
from solution import eval_expr

class T(unittest.TestCase):
    def test_values(self):
        cases = {"1 + 2 * 3": 7, "(1+2)*3": 9, "-2**2": -4, "2**3**2": 512, "2**-1": 0.5,
                 "-(3)": -3, "10/4": 2.5, "--3": 3, "2*-3": -6, "3.5*2": 7.0, "7-2-1": 4,
                 "2*(3+(4-1))**2": 72, " 8 / 2 / 2 ": 2.0, "-3**2*2": -18}
        for s, v in cases.items():
            with self.subTest(s=s):
                r = eval_expr(s)
                self.assertEqual(r, v)
                self.assertIs(type(r), type(v))
    def test_invalid(self):
        for s in ["", "1 +", "(1", "1)", "1 2", "2 ** ", "a+1", "()", "*3"]:
            with self.subTest(s=s), self.assertRaises(ValueError):
                eval_expr(s)
    def test_zero(self):
        with self.assertRaises(ZeroDivisionError):
            eval_expr("1/0")
""", """
import re

_TOK = re.compile(r"\\s*(?:(\\d+(?:\\.\\d+)?)|(\\*\\*|[-+*/()]))")

def _tokens(s):
    pos, out = 0, []
    s = s.rstrip()
    while pos < len(s):
        m = _TOK.match(s, pos)
        if not m:
            raise ValueError("bad char")
        num, op = m.groups()
        out.append(("n", float(num) if "." in num else int(num)) if num else ("o", op))
        pos = m.end()
    return out

def eval_expr(s):
    toks = _tokens(s)
    i = 0

    def peek():
        return toks[i] if i < len(toks) else (None, None)

    def take():
        nonlocal i
        t = peek()
        i += 1
        return t

    def expr():
        v = term()
        while peek() in (("o", "+"), ("o", "-")):
            op = take()[1]
            r = term()
            v = v + r if op == "+" else v - r
        return v

    def term():
        v = unary()
        while peek() in (("o", "*"), ("o", "/")):
            op = take()[1]
            r = unary()
            v = v * r if op == "*" else v / r
        return v

    def unary():
        if peek() in (("o", "-"), ("o", "+")):
            op = take()[1]
            v = unary()
            return -v if op == "-" else +v
        return power()

    def power():
        base = atom()
        if peek() == ("o", "**"):
            take()
            return base ** unary()
        return base

    def atom():
        kind, val = take()
        if kind == "n":
            return val
        if (kind, val) == ("o", "("):
            v = expr()
            if take() != ("o", ")"):
                raise ValueError("paren")
            return v
        raise ValueError("syntax")

    if not toks:
        raise ValueError("empty")
    v = expr()
    if i != len(toks):
        raise ValueError("trailing")
    return v
""")

# 5 ---------------------------------------------------------------- intervals
task("intervals", """
Implement `merge(intervals)` and `subtract(a, b)` for half-open integer intervals given as
tuples (start, end), meaning start <= x < end.

- `merge(intervals)` returns a sorted list of disjoint tuples: overlapping AND touching intervals
  are joined ((1,3) and (3,5) become (1,5)), empty intervals (start == end) are dropped.
  Raise ValueError if any start > end.
- `subtract(a, b)` returns the points covered by `a` but not by `b`, as merged sorted tuples
  (same format as `merge`). Both inputs may be unsorted, overlapping or empty lists.
""", """
import unittest
from solution import merge, subtract

class T(unittest.TestCase):
    def test_merge(self):
        self.assertEqual(merge([(5, 7), (1, 3), (3, 4), (10, 10)]), [(1, 4), (5, 7)])
        self.assertEqual(merge([(1, 5), (2, 3)]), [(1, 5)])
        self.assertEqual(merge([]), [])
        self.assertEqual(merge([(0, 2), (4, 6), (1, 5)]), [(0, 6)])
    def test_merge_invalid(self):
        with self.assertRaises(ValueError):
            merge([(3, 2)])
    def test_subtract(self):
        self.assertEqual(subtract([(0, 10)], [(2, 3), (5, 7)]), [(0, 2), (3, 5), (7, 10)])
        self.assertEqual(subtract([(0, 5)], [(0, 5)]), [])
        self.assertEqual(subtract([(0, 5), (5, 8)], [(4, 6)]), [(0, 4), (6, 8)])
        self.assertEqual(subtract([(1, 3)], []), [(1, 3)])
        self.assertEqual(subtract([], [(1, 2)]), [])
        self.assertEqual(subtract([(0, 10), (20, 30)], [(5, 25), (8, 9)]), [(0, 5), (25, 30)])
        self.assertEqual(subtract([(0, 3)], [(3, 5), (-5, 0)]), [(0, 3)])
""", """
def merge(intervals):
    out = []
    for s, e in sorted(intervals):
        if s > e:
            raise ValueError("start > end")
        if s == e:
            continue
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out

def subtract(a, b):
    a, b = merge(a), merge(b)
    out = []
    for s, e in a:
        cur = s
        for bs, be in b:
            if be <= cur or bs >= e:
                continue
            if bs > cur:
                out.append((cur, bs))
            cur = max(cur, be)
        if cur < e:
            out.append((cur, e))
    return merge(out)
""")

# 6 ---------------------------------------------------------------- wrap
task("wrap", """
Implement `wrap(text: str, width: int) -> str`.

- Paragraphs are separated by one or more blank lines (lines that are empty or only whitespace).
  In the output, paragraphs are separated by exactly one empty line.
- Inside a paragraph, words are separated by any whitespace, including single newlines.
- Greedy wrapping: put as many words on a line as fit, joined by single spaces, with
  len(line) <= width.
- A word longer than width starts on a new line (unless the current line is empty) and is cut
  into pieces of exactly width characters; the last piece behaves like a normal word, so
  following words may join its line if they fit.
- No trailing spaces, no leading or trailing empty lines. Empty or whitespace-only text returns "".
- Raise ValueError if width < 1.
""", """
import unittest
from solution import wrap

class T(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(wrap("The quick brown fox", 10), "The quick\\nbrown fox")
        self.assertEqual(wrap("ab cd", 5), "ab cd")
    def test_paragraphs(self):
        self.assertEqual(wrap("a\\nb  c\\n\\n \\n d", 80), "a b c\\n\\nd")
    def test_long_word(self):
        self.assertEqual(wrap("hi abcdefghij", 4), "hi\\nabcd\\nefgh\\nij")
        self.assertEqual(wrap("abcdef g", 4), "abcd\\nef g")
        self.assertEqual(wrap("abcdefgh i", 4), "abcd\\nefgh\\ni")
    def test_empty(self):
        self.assertEqual(wrap("   \\n\\n  ", 10), "")
        self.assertEqual(wrap("", 3), "")
    def test_invalid(self):
        with self.assertRaises(ValueError):
            wrap("x", 0)
""", """
import re

def wrap(text, width):
    if width < 1:
        raise ValueError("width")
    paras = [p.split() for p in re.split(r"\\n\\s*\\n", text)]
    out = []
    for words in paras:
        if not words:
            continue
        lines, cur = [], ""
        for w in words:
            pieces = [w[i:i + width] for i in range(0, len(w), width)] if len(w) > width else [w]
            if len(pieces) > 1:
                if cur:
                    lines.append(cur)
                lines.extend(pieces[:-1])
                cur = pieces[-1]
                continue
            if not cur:
                cur = w
            elif len(cur) + 1 + len(w) <= width:
                cur += " " + w
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        out.append("\\n".join(lines))
    return "\\n\\n".join(out)
""")

# 7 ---------------------------------------------------------------- semver
task("semver", """
Implement `compare_semver(a: str, b: str) -> int` returning -1, 0 or 1 by SemVer 2.0.0 precedence.

- Valid form: MAJOR.MINOR.PATCH, optional "-" prerelease, optional "+" build. Core numbers have
  no leading zeros (except "0"). Prerelease and build are dot-separated non-empty identifiers of
  [0-9A-Za-z-]; numeric prerelease identifiers have no leading zeros. Build metadata is ignored
  for precedence. Raise ValueError for anything invalid.
- Precedence: compare major, minor, patch numerically. A version with a prerelease is lower than
  the same version without. Prerelease identifiers compare left to right: numeric identifiers
  numerically, alphanumeric ones in ASCII order, numeric lower than alphanumeric, and if all
  shared identifiers are equal the shorter list is lower.
""", """
import unittest
from solution import compare_semver

class T(unittest.TestCase):
    def test_chain(self):
        chain = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta", "1.0.0-beta.2",
                 "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0", "1.0.1", "1.10.0", "2.0.0"]
        for i in range(len(chain) - 1):
            with self.subTest(a=chain[i], b=chain[i + 1]):
                self.assertEqual(compare_semver(chain[i], chain[i + 1]), -1)
                self.assertEqual(compare_semver(chain[i + 1], chain[i]), 1)
    def test_build_ignored(self):
        self.assertEqual(compare_semver("1.0.0+build.5", "1.0.0"), 0)
        self.assertEqual(compare_semver("1.0.0-rc.1+x", "1.0.0-rc.1+y"), 0)
    def test_numeric_vs_alpha(self):
        self.assertEqual(compare_semver("1.0.0-2", "1.0.0-10"), -1)
        self.assertEqual(compare_semver("1.0.0-99", "1.0.0-a"), -1)
        self.assertEqual(compare_semver("1.0.0-0A", "1.0.0-0B"), -1)
    def test_invalid(self):
        for s in ["1.0", "01.0.0", "1.0.0-01", "1.0.0-", "a.b.c", "1.0.0+", "1.0.0-alpha..1", "1.0.0 "]:
            with self.subTest(s=s), self.assertRaises(ValueError):
                compare_semver(s, "1.0.0")
""", """
import re

_RE = re.compile(r"^(0|[1-9]\\d*)\\.(0|[1-9]\\d*)\\.(0|[1-9]\\d*)"
                 r"(?:-((?:0|[1-9]\\d*|\\d*[A-Za-z-][0-9A-Za-z-]*)(?:\\.(?:0|[1-9]\\d*|\\d*[A-Za-z-][0-9A-Za-z-]*))*))?"
                 r"(?:\\+([0-9A-Za-z-]+(?:\\.[0-9A-Za-z-]+)*))?$")

def _parse(v):
    m = _RE.match(v)
    if not m:
        raise ValueError(v)
    pre = m.group(4).split(".") if m.group(4) is not None else None
    return tuple(int(x) for x in m.group(1, 2, 3)), pre

def _cmp(a, b):
    return (a > b) - (a < b)

def compare_semver(a, b):
    (ca, pa), (cb, pb) = _parse(a), _parse(b)
    if ca != cb:
        return _cmp(ca, cb)
    if pa is None or pb is None:
        return 0 if pa is None and pb is None else (1 if pa is None else -1)
    for x, y in zip(pa, pb):
        xn, yn = x.isdigit(), y.isdigit()
        if xn and yn:
            c = _cmp(int(x), int(y))
        elif xn != yn:
            c = -1 if xn else 1
        else:
            c = _cmp(x, y)
        if c:
            return c
    return _cmp(len(pa), len(pb))
""")

# 8 ---------------------------------------------------------------- csv
task("csv_line", """
Implement `parse_csv_line(line: str, sep: str = ",") -> list[str]` without the csv module.

- Fields are separated by `sep`. A field that starts with a double quote is quoted: inside it,
  `""` stands for one literal quote and `sep` characters are plain text. After the closing quote
  the next character must be `sep` or the end of the line, otherwise raise ValueError.
- A field that does not start with a quote is taken literally (quotes inside it are plain text).
- No whitespace trimming. An empty line is one empty field. An unterminated quote raises ValueError.
""", '''
import unittest
from solution import parse_csv_line

class T(unittest.TestCase):
    def test_values(self):
        cases = [("a,b,c", ["a", "b", "c"]), ('"a,b",c', ["a,b", "c"]),
                 ('"he said ""hi""",x', ['he said "hi"', "x"]), (",,", ["", "", ""]), ("", [""]),
                 ('a"b,c', ['a"b', "c"]), ('"",a', ["", "a"]), (" a , b ", [" a ", " b "]),
                 ('x,""""', ["x", '"'])]
        for line, want in cases:
            with self.subTest(line=line):
                self.assertEqual(parse_csv_line(line), want)
    def test_sep(self):
        self.assertEqual(parse_csv_line('x;"y;z"', ";"), ["x", "y;z"])
    def test_invalid(self):
        for line in ['"a"b,c', '"abc', 'a,"b', '"a""']:
            with self.subTest(line=line), self.assertRaises(ValueError):
                parse_csv_line(line)
''', """
def parse_csv_line(line, sep=","):
    out, i, n = [], 0, len(line)
    while True:
        if i < n and line[i] == '"':
            i += 1
            buf = []
            while True:
                if i >= n:
                    raise ValueError("unterminated")
                c = line[i]
                if c == '"':
                    if i + 1 < n and line[i + 1] == '"':
                        buf.append('"')
                        i += 2
                        continue
                    i += 1
                    break
                buf.append(c)
                i += 1
            out.append("".join(buf))
            if i == n:
                return out
            if line[i] != sep:
                raise ValueError("text after quote")
            i += 1
        else:
            j = line.find(sep, i)
            if j == -1:
                out.append(line[i:])
                return out
            out.append(line[i:j])
            i = j + 1
""")

# 9 ---------------------------------------------------------------- business days
task("business_days", """
Implement `add_business_days(start: date, n: int, holidays: set[date]) -> date`.

A business day is Monday to Friday and not in `holidays`.
- n > 0: step forward one calendar day at a time from `start` (not counting `start` itself) and
  return the day on which the n-th business day is reached.
- n < 0: the same, stepping backward, counting |n| business days.
- n == 0: return `start` if it is a business day, otherwise the next business day after it.
""", """
import unittest
from datetime import date
from solution import add_business_days

H = {date(2026, 12, 25)}

class T(unittest.TestCase):
    def test_forward(self):
        self.assertEqual(add_business_days(date(2026, 12, 16), 2, set()), date(2026, 12, 18))
        self.assertEqual(add_business_days(date(2026, 12, 18), 1, set()), date(2026, 12, 21))
        self.assertEqual(add_business_days(date(2026, 12, 24), 1, H), date(2026, 12, 28))
        self.assertEqual(add_business_days(date(2026, 12, 19), 1, set()), date(2026, 12, 21))
        self.assertEqual(add_business_days(date(2026, 12, 21), 10, H), date(2027, 1, 5))
    def test_zero(self):
        self.assertEqual(add_business_days(date(2026, 12, 16), 0, set()), date(2026, 12, 16))
        self.assertEqual(add_business_days(date(2026, 12, 19), 0, set()), date(2026, 12, 21))
        self.assertEqual(add_business_days(date(2026, 12, 25), 0, H), date(2026, 12, 28))
    def test_backward(self):
        self.assertEqual(add_business_days(date(2026, 12, 21), -1, set()), date(2026, 12, 18))
        self.assertEqual(add_business_days(date(2026, 12, 20), -1, set()), date(2026, 12, 18))
        self.assertEqual(add_business_days(date(2026, 12, 28), -1, H), date(2026, 12, 24))
""", """
from datetime import timedelta

def _biz(d, holidays):
    return d.weekday() < 5 and d not in holidays

def add_business_days(start, n, holidays):
    if n == 0:
        d = start
        while not _biz(d, holidays):
            d += timedelta(days=1)
        return d
    step = timedelta(days=1 if n > 0 else -1)
    d, left = start, abs(n)
    while left:
        d += step
        if _biz(d, holidays):
            left -= 1
    return d
""")

# 10 --------------------------------------------------------------- number to words
task("num_to_words", """
Implement `num_to_words(n: int) -> str` in American English, lowercase.

- Range -999_999_999_999 to 999_999_999_999; raise ValueError outside it.
- No "and". Hyphens for 21-99 ("twenty-one"). Scale words: thousand, million, billion.
  Skip zero groups ("one thousand one", "two billion ten"). Zero is "zero". Negative numbers
  start with "minus ".
""", """
import unittest
from solution import num_to_words

class T(unittest.TestCase):
    def test_values(self):
        cases = {0: "zero", 7: "seven", 13: "thirteen", 21: "twenty-one", 40: "forty", 100: "one hundred",
                 101: "one hundred one", 115: "one hundred fifteen", 1001: "one thousand one",
                 1_000_000: "one million", 2_000_000_010: "two billion ten", -40: "minus forty",
                 1_234_567: "one million two hundred thirty-four thousand five hundred sixty-seven",
                 999_999_999_999: "nine hundred ninety-nine billion nine hundred ninety-nine million "
                                  "nine hundred ninety-nine thousand nine hundred ninety-nine"}
        for n, w in cases.items():
            with self.subTest(n=n):
                self.assertEqual(num_to_words(n), w)
    def test_range(self):
        for n in [10 ** 12, -(10 ** 12)]:
            with self.subTest(n=n), self.assertRaises(ValueError):
                num_to_words(n)
""", """
_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()

def _under_1000(n):
    parts = []
    if n >= 100:
        parts.append(_ONES[n // 100] + " hundred")
        n %= 100
    if n:
        if n < 20:
            parts.append(_ONES[n])
        else:
            parts.append(_TENS[n // 10] + ("-" + _ONES[n % 10] if n % 10 else ""))
    return " ".join(parts)

def num_to_words(n):
    if not -999_999_999_999 <= n <= 999_999_999_999:
        raise ValueError("range")
    if n == 0:
        return "zero"
    if n < 0:
        return "minus " + num_to_words(-n)
    parts = []
    for value, name in [(10 ** 9, "billion"), (10 ** 6, "million"), (10 ** 3, "thousand"), (1, "")]:
        g = n // value
        n %= value
        if g:
            parts.append((_under_1000(g) + " " + name).strip())
    return " ".join(parts)
""")

# 11 --------------------------------------------------------------- bracket insertions
task("min_insertions", """
Implement `min_insertions(s: str) -> int`: the minimum number of bracket characters that must be
inserted anywhere in `s` so that it becomes a correctly nested sequence of (), [] and {}.

- `s` contains only the characters ()[]{} ; raise ValueError for any other character.
- Insertions only: you may not delete or change existing characters. Inputs are at most 80 long.
""", """
import unittest
from solution import min_insertions

class T(unittest.TestCase):
    def test_values(self):
        cases = {"": 0, "()": 0, "(": 1, "))": 2, "([)]": 2, "([]": 1, "}{": 2, "([{}])": 0,
                 "(]": 2, "((]))": 1, "[(])": 2, "{[}]": 2, "(((": 3, "([)": 1, "()[]{}": 0,
                 "{(})[]": 2}
        for s, v in cases.items():
            with self.subTest(s=s):
                self.assertEqual(min_insertions(s), v)
    def test_long(self):
        self.assertEqual(min_insertions("([" * 40), 80)
    def test_invalid(self):
        with self.assertRaises(ValueError):
            min_insertions("(a)")
""", """
from functools import lru_cache

_PAIR = {"(": ")", "[": "]", "{": "}"}

def min_insertions(s):
    if any(c not in "()[]{}" for c in s):
        raise ValueError("chars")
    n = len(s)
    dp = [[0] * (n + 1) for _ in range(n + 1)]
    for length in range(1, n + 1):
        for i in range(0, n - length + 1):
            j = i + length
            best = dp[i + 1][j] + 1
            c = s[i]
            if c in _PAIR:
                for k in range(i + 1, j):
                    if s[k] == _PAIR[c]:
                        best = min(best, dp[i + 1][k] + dp[k + 1][j])
            dp[i][j] = best
    return dp[0][n]
""")

# 12 --------------------------------------------------------------- time zones
task("to_utc", """
Implement `to_utc(local: str, tz: str) -> datetime`.

- `local` is "YYYY-MM-DD HH:MM", a wall-clock time in the IANA time zone `tz`. Return the same
  instant as an aware datetime in UTC (tzinfo is datetime.timezone.utc).
- A wall-clock time that does not exist (inside a spring-forward gap) is shifted forward by the
  length of the gap: for a one-hour gap at 02:00, "02:30" means the instant shown as 03:30.
- An ambiguous wall-clock time (fall-back, it happens twice) means the first occurrence.
- Raise ValueError for a badly formatted `local` or an unknown time zone.
""", """
import unittest
from datetime import datetime, timezone
from solution import to_utc

U = timezone.utc

class T(unittest.TestCase):
    def test_normal(self):
        self.assertEqual(to_utc("2026-07-01 12:00", "Europe/Ljubljana"), datetime(2026, 7, 1, 10, 0, tzinfo=U))
        self.assertEqual(to_utc("2026-01-15 12:00", "Europe/Ljubljana"), datetime(2026, 1, 15, 11, 0, tzinfo=U))
    def test_gap(self):
        self.assertEqual(to_utc("2026-03-29 02:30", "Europe/Ljubljana"), datetime(2026, 3, 29, 1, 30, tzinfo=U))
        self.assertEqual(to_utc("2026-03-08 02:30", "America/New_York"), datetime(2026, 3, 8, 7, 30, tzinfo=U))
    def test_ambiguous(self):
        self.assertEqual(to_utc("2026-10-25 02:30", "Europe/Ljubljana"), datetime(2026, 10, 25, 0, 30, tzinfo=U))
        self.assertEqual(to_utc("2026-11-01 01:30", "America/New_York"), datetime(2026, 11, 1, 5, 30, tzinfo=U))
    def test_utc_tzinfo(self):
        r = to_utc("2026-07-01 12:00", "Asia/Tokyo")
        self.assertEqual(r.utcoffset().total_seconds(), 0)
        self.assertEqual(r, datetime(2026, 7, 1, 3, 0, tzinfo=U))
    def test_invalid(self):
        for local, tz in [("2026-07-01 12:00", "Mars/Base"), ("2026-07-01T12:00", "Europe/Ljubljana"),
                          ("2026-13-01 12:00", "Europe/Ljubljana"), ("yesterday", "UTC")]:
            with self.subTest(local=local, tz=tz), self.assertRaises(ValueError):
                to_utc(local, tz)
""", """
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

def to_utc(local, tz):
    try:
        z = ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError, KeyError) as e:
        raise ValueError("tz") from e
    dt = datetime.strptime(local, "%Y-%m-%d %H:%M")
    return dt.replace(tzinfo=z, fold=0).astimezone(timezone.utc)
""")
