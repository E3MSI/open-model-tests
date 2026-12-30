"""Long agent task: a small double-entry ledger with 8 bugs across 6 modules.
The agent sees failing tests and must find and fix every bug. LONG_FIX holds the corrected
modules, used only to check that the tests fail before and pass after."""

README = """# ledger

A small double-entry bookkeeping library. Money is `decimal.Decimal`, rounded half-up to cents.

- `ledger/money.py`: `Money(amount, currency)`. `allocate(parts)` splits an amount into `parts`
  amounts that add up exactly; when cents don't divide evenly, the FIRST parts get one extra cent.
- `ledger/accounts.py`: `Account.post(amount)` changes the balance. Unless `allow_negative=True`,
  a posting that would make the balance negative raises `InsufficientFunds`; a balance of exactly
  zero is fine.
- `ledger/journal.py`: `Journal.record(date, description, lines)` records one entry. `lines` is a
  list of (account name, Money); positive amounts are debits, negative are credits, and they must
  sum to exactly zero, otherwise `UnbalancedEntry`. An entry is all or nothing: if any account
  would be overdrawn, nothing is posted.
- `ledger/reports.py`: `monthly_totals(journal, account)` returns {"YYYY-MM": net change} for the
  account, sorted by month. `trial_balance(journal)` returns (account name, balance) pairs sorted
  by account name.
- `ledger/fx.py`: `convert(money, currency)` uses the direct rate, or 1 / rate for the inverse pair.
- `ledger/parser.py`: `parse_line(line)` reads `YYYY-MM-DD,description,amount,currency`. The
  description may be quoted and may contain commas.

Run the tests with `python -m unittest`.
"""

MONEY = '''from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


class Money:
    def __init__(self, amount, currency="EUR"):
        self.amount = Decimal(str(amount)).quantize(CENT, rounding=ROUND_HALF_UP)
        self.currency = currency

    def _check(self, other):
        if other.currency != self.currency:
            raise ValueError("currency mismatch")

    def __add__(self, other):
        self._check(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other):
        self._check(other)
        return Money(self.amount - other.amount, self.currency)

    def __neg__(self):
        return Money(-self.amount, self.currency)

    def __eq__(self, other):
        return isinstance(other, Money) and (self.amount, self.currency) == (other.amount, other.currency)

    def __repr__(self):
        return f"Money({self.amount}, {self.currency})"

    def allocate(self, parts):
        if parts < 1:
            raise ValueError("parts")
        cents = int(self.amount * 100)
        base, rem = divmod(cents, parts)
        out = [base] * parts
        out[-1] += rem
        return [Money(Decimal(c) / 100, self.currency) for c in out]
'''

ACCOUNTS = '''from .money import Money


class InsufficientFunds(Exception):
    pass


class Account:
    def __init__(self, name, currency="EUR", allow_negative=False):
        self.name = name
        self.balance = Money(0, currency)
        self.allow_negative = allow_negative

    def would_overdraw(self, amount):
        new = self.balance + amount
        return not self.allow_negative and new.amount <= 0 and amount.amount < 0

    def post(self, amount):
        if self.would_overdraw(amount):
            raise InsufficientFunds(self.name)
        self.balance = self.balance + amount
'''

JOURNAL = '''from decimal import Decimal

from .accounts import InsufficientFunds


class UnbalancedEntry(Exception):
    pass


class Journal:
    def __init__(self, accounts):
        self.accounts = {a.name: a for a in accounts}
        self.entries = []

    def record(self, date, description, lines):
        total = sum((m.amount for _, m in lines), Decimal(0))
        if total > 0:
            raise UnbalancedEntry(description)
        for name, amount in lines:
            self.accounts[name].post(amount)
        self.entries.append((date, description, lines))
'''

REPORTS = '''from collections import defaultdict
from decimal import Decimal


def monthly_totals(journal, account):
    totals = defaultdict(Decimal)
    for date, _, lines in journal.entries:
        for name, amount in lines:
            if name == account:
                totals[f"{date.year}-{date.day:02d}"] += amount.amount
    return dict(sorted(totals.items()))


def trial_balance(journal):
    pairs = [(name, acct.balance.amount) for name, acct in journal.accounts.items()]
    return sorted(pairs, key=lambda p: p[1])
'''

FX = '''from decimal import Decimal

from .money import Money

RATES = {("EUR", "USD"): Decimal("1.08"), ("EUR", "GBP"): Decimal("0.85")}


def rate(src, dst):
    if src == dst:
        return Decimal(1)
    if (src, dst) in RATES:
        return RATES[(src, dst)]
    if (dst, src) in RATES:
        return RATES[(dst, src)]
    raise KeyError(f"no rate {src}->{dst}")


def convert(money, currency):
    return Money(money.amount * rate(money.currency, currency), currency)
'''

PARSER = '''from datetime import date

from .money import Money


def parse_line(line):
    day, description, amount, currency = line.strip().split(",")
    return date.fromisoformat(day), description, Money(amount, currency)
'''

TESTS = '''import unittest
from datetime import date
from decimal import Decimal

from ledger.accounts import Account, InsufficientFunds
from ledger.fx import convert
from ledger.journal import Journal, UnbalancedEntry
from ledger.money import Money
from ledger.parser import parse_line
from ledger.reports import monthly_totals, trial_balance


def setup():
    bank = Account("bank")
    bank.post(Money("100.00"))
    return Journal([bank, Account("food"), Account("income", allow_negative=True), Account("rent")])


class MoneyTests(unittest.TestCase):
    def test_allocate_first_parts_get_extra_cents(self):
        self.assertEqual(Money("10.00").allocate(3), [Money("3.34"), Money("3.33"), Money("3.33")])
        self.assertEqual(Money("0.05").allocate(3), [Money("0.02"), Money("0.02"), Money("0.01")])

    def test_allocate_sums_exactly(self):
        parts = Money("100.01").allocate(7)
        self.assertEqual(sum((p.amount for p in parts), Decimal(0)), Decimal("100.01"))


class AccountTests(unittest.TestCase):
    def test_zero_balance_is_allowed(self):
        a = Account("a")
        a.post(Money("5.00"))
        a.post(Money("-5.00"))
        self.assertEqual(a.balance, Money("0"))

    def test_overdraw_raises(self):
        a = Account("a")
        with self.assertRaises(InsufficientFunds):
            a.post(Money("-0.01"))


class JournalTests(unittest.TestCase):
    def test_balanced_entry(self):
        j = setup()
        j.record(date(2026, 12, 1), "lunch", [("food", Money("12.50")), ("bank", Money("-12.50"))])
        self.assertEqual(j.accounts["bank"].balance, Money("87.50"))

    def test_unbalanced_either_way(self):
        j = setup()
        for lines in ([("food", Money("10")), ("bank", Money("-9"))], [("food", Money("9")), ("bank", Money("-10"))]):
            with self.subTest(lines=lines), self.assertRaises(UnbalancedEntry):
                j.record(date(2026, 12, 1), "x", lines)

    def test_all_or_nothing(self):
        j = setup()
        with self.assertRaises(InsufficientFunds):
            j.record(date(2026, 12, 2), "rent", [("rent", Money("500")), ("bank", Money("-500"))])
        self.assertEqual(j.accounts["rent"].balance, Money("0"))
        self.assertEqual(j.accounts["bank"].balance, Money("100.00"))
        self.assertEqual(j.entries, [])


class ReportTests(unittest.TestCase):
    def test_monthly_totals(self):
        j = setup()
        j.record(date(2026, 11, 3), "salary", [("bank", Money("50")), ("income", Money("-50"))])
        j.record(date(2026, 12, 3), "lunch", [("food", Money("10")), ("bank", Money("-10"))])
        j.record(date(2026, 12, 20), "dinner", [("food", Money("15")), ("bank", Money("-15"))])
        self.assertEqual(monthly_totals(j, "bank"), {"2026-11": Decimal("50.00"), "2026-12": Decimal("-25.00")})

    def test_trial_balance_sorted_by_name(self):
        j = setup()
        j.record(date(2026, 12, 3), "lunch", [("food", Money("10")), ("bank", Money("-10"))])
        names = [n for n, _ in trial_balance(j)]
        self.assertEqual(names, ["bank", "food", "income", "rent"])


class FxTests(unittest.TestCase):
    def test_direct_and_inverse(self):
        self.assertEqual(convert(Money("10.00", "EUR"), "USD"), Money("10.80", "USD"))
        self.assertEqual(convert(Money("10.80", "USD"), "EUR"), Money("10.00", "EUR"))
        self.assertEqual(convert(Money("8.50", "GBP"), "EUR"), Money("10.00", "EUR"))


class ParserTests(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(parse_line("2026-12-01,Coffee,-3.50,EUR"), (date(2026, 12, 1), "Coffee", Money("-3.50")))

    def test_quoted_description_with_commas(self):
        self.assertEqual(parse_line('2026-12-02,"Dinner, drinks",-42.10,EUR'),
                         (date(2026, 12, 2), "Dinner, drinks", Money("-42.10")))


if __name__ == "__main__":
    unittest.main()
'''

LONG_REPO = {
    "README.md": README,
    "ledger/__init__.py": "",
    "ledger/money.py": MONEY,
    "ledger/accounts.py": ACCOUNTS,
    "ledger/journal.py": JOURNAL,
    "ledger/reports.py": REPORTS,
    "ledger/fx.py": FX,
    "ledger/parser.py": PARSER,
    "tests/__init__.py": "",
    "tests/test_ledger.py": TESTS,
}

LONG_FIX = {
    "ledger/money.py": MONEY.replace("        out[-1] += rem\n", "        for i in range(rem):\n            out[i] += 1\n"),
    "ledger/accounts.py": ACCOUNTS.replace("new.amount <= 0 and amount.amount < 0", "new.amount < 0"),
    "ledger/journal.py": JOURNAL.replace("        if total > 0:\n", "        if total != 0:\n").replace(
        "        for name, amount in lines:\n            self.accounts[name].post(amount)\n",
        "        for name, amount in lines:\n            if self.accounts[name].would_overdraw(amount):\n"
        "                raise InsufficientFunds(name)\n"
        "        for name, amount in lines:\n            self.accounts[name].post(amount)\n"),
    "ledger/reports.py": REPORTS.replace("{date.day:02d}", "{date.month:02d}").replace("key=lambda p: p[1]", "key=lambda p: p[0]"),
    "ledger/fx.py": FX.replace("        return RATES[(dst, src)]\n", "        return 1 / RATES[(dst, src)]\n"),
    "ledger/parser.py": "import csv\n" + PARSER.replace(
        '    day, description, amount, currency = line.strip().split(",")\n',
        '    day, description, amount, currency = next(csv.reader([line.strip()]))\n'),
}

LONG_TASK = {
    "id": "long-ledger-8-bugs",
    "repo": LONG_REPO,
    "fix": LONG_FIX,
    "prompt": "The test suite of this ledger library fails. Find and fix every bug in the ledger/ package "
    "so that all tests pass and the behaviour matches README.md. Do not change the tests.",
}
