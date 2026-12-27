#!/usr/bin/env python3
"""Deadlines and notice periods of German labour law. For Germany only.

Four commands:

  deadline  A period that starts with an event (§ 187 Abs. 1, § 188 Abs. 2 and 3 BGB). When
            it ends on a Saturday, a Sunday or a public holiday of the given state, it moves
            to the next working day (§ 193 BGB, § 222 Abs. 2 ZPO).
              python3 scripts/law_deadline.py deadline --event 2031-03-13 --length 3w --state Hessen
              python3 scripts/law_deadline.py deadline --event 2031-03-13 --type kschg4 --state Hessen
            --no-move: the date with no move to the next working day. --today YYYY-MM-DD: the date
            of today for the count of the days that are left (default: the date of the system).

  notice    The earliest end date of an ordinary notice (§ 622 BGB).
              python3 scripts/law_deadline.py notice --received 2031-03-13 --start 2022-09-01 --by employer
              python3 scripts/law_deadline.py notice --received 2031-03-13 --by employee
              python3 scripts/law_deadline.py notice --received 2031-03-13 --trial

  types     The list of the preset periods of `deadline --type`.
  states    The list of the states.

Lengths: Nd (days), Nw (weeks), Nm (months). Dates: YYYY-MM-DD.
States: the German name of the state, for example Hessen, Sachsen-Anhalt or Thüringen. Capital letters
do not count, and ae, oe, ue stand for ä, ö, ü. `states` prints the list.

This is arithmetic only. It does not know the contract, a collective agreement or a local
holiday (Mariä Himmelfahrt in a part of Bavaria, Fronleichnam in parts of Sachsen and Thüringen, the
Augsburger Friedensfest). Check those by hand. Standard library only.
"""
import argparse
import calendar
import datetime as dt
import re
import sys

STATES = ("Baden-Württemberg", "Bayern", "Berlin", "Brandenburg", "Bremen", "Hamburg", "Hessen",
          "Mecklenburg-Vorpommern", "Niedersachsen", "Nordrhein-Westfalen", "Rheinland-Pfalz", "Saarland",
          "Sachsen", "Sachsen-Anhalt", "Schleswig-Holstein", "Thüringen")


def state(text):
    """The name of a state as STATES has it: capital letters do not count, and ue stands for ü."""
    def key(name):
        return name.strip().lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
    for name in STATES:
        if key(name) == key(text):
            return name
    raise argparse.ArgumentTypeError(f"not a state: {text!r}. Run the command `states` for the list.")

# Preset periods: name -> (length, norm, move at a weekend or holiday?, note)
# None for the move: not settled for this period, so both dates are printed.
PRESETS = {
    "kschg4": ("3w", "§ 4 Satz 1 KSchG", True,
               "Klage gegen die Kündigung, 3 weeks from the Zugang of the written Kündigung. "
               "When the Kündigung needs the consent of an authority: check the start under § 4 Satz 4 KSchG."),
    "kschg5": ("2w", "§ 5 Abs. 3 Satz 1 KSchG", True,
               "Antrag auf nachträgliche Zulassung, 2 weeks after the obstacle ended. "
               "Absolute limit: 6 months from the end of the missed period (§ 5 Abs. 3 Satz 2 KSchG)."),
    "tzbfg17": ("3w", "§ 17 Satz 1 TzBfG", True,
                "Entfristungsklage, 3 weeks after the agreed end of the fixed-term contract. "
                "The event is the agreed end of the contract."),
    "bgb626": ("2w", "§ 626 Abs. 2 BGB", None,
               "Erklärungsfrist, 2 weeks from the day when the party that gives notice learned the facts. "
               "Find in the case law if § 193 BGB moves this period, before you use the date."),
    "agg15": ("2m", "§ 15 Abs. 4 AGG", True,
              "Written claim, 2 months from the Zugang of the rejection (application) or from the day "
              "when the person learned of the Benachteiligung. A Tarifvertrag can set another period."),
    "arbgg61b": ("3m", "§ 61b Abs. 1 ArbGG", True,
                 "Klage for the compensation under the AGG, 3 months after the written claim. "
                 "The event is the Zugang of the claim at the employer."),
    "betrvg102_ord": ("1w", "§ 102 Abs. 2 Satz 1 BetrVG", True,
                      "Answer of the Betriebsrat to an ordentliche Kündigung, 1 week."),
    "betrvg102_ao": ("3d", "§ 102 Abs. 2 Satz 3 BetrVG", True,
                     "Answer of the Betriebsrat to an außerordentliche Kündigung, 3 days."),
    "berufung": ("1m", "§ 66 Abs. 1 ArbGG", True,
                 "Berufung to the LAG, 1 month from the service of the full judgment; the reasons in 2 months. "
                 "The period starts with the service, and 5 months after the judgment was given at the latest (§ 66 Abs. 1 Satz 2 ArbGG)."),
    "sgb3_38": ("3d", "§ 38 Abs. 1 Satz 2 SGB III", None,
                "Arbeitsuchendmeldung in 3 days from the day of knowledge, when less than 3 months "
                "are left until the end. In each other case 3 months before the end at the latest (Satz 1)."),
}


def easter(year):
    """Easter Sunday of the Gregorian calendar."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return dt.date(year, month, day)


def holidays(year, state):
    """The public holidays of the whole state in one year: {date: name}."""
    e = easter(year)
    td = dt.timedelta
    h = {
        dt.date(year, 1, 1): "Neujahr",
        e - td(2): "Karfreitag",
        e + td(1): "Ostermontag",
        dt.date(year, 5, 1): "Tag der Arbeit",
        e + td(39): "Christi Himmelfahrt",
        e + td(50): "Pfingstmontag",
        dt.date(year, 10, 3): "Tag der Deutschen Einheit",
        dt.date(year, 12, 25): "1. Weihnachtstag",
        dt.date(year, 12, 26): "2. Weihnachtstag",
    }
    if state in ("Baden-Württemberg", "Bayern", "Sachsen-Anhalt"):
        h[dt.date(year, 1, 6)] = "Heilige Drei Könige"
    if (state == "Berlin" and year >= 2019) or (state == "Mecklenburg-Vorpommern" and year >= 2023):
        h[dt.date(year, 3, 8)] = "Internationaler Frauentag"
    if state in ("Baden-Württemberg", "Bayern", "Hessen", "Nordrhein-Westfalen", "Rheinland-Pfalz", "Saarland"):
        h[e + td(60)] = "Fronleichnam"
    if state == "Saarland":
        h[dt.date(year, 8, 15)] = "Mariä Himmelfahrt"
    if state == "Thüringen" and year >= 2019:
        h[dt.date(year, 9, 20)] = "Weltkindertag"
    if state in ("Brandenburg", "Mecklenburg-Vorpommern", "Sachsen", "Sachsen-Anhalt", "Thüringen") \
            or (state in ("Bremen", "Hamburg", "Niedersachsen", "Schleswig-Holstein") and year >= 2018) \
            or year == 2017:
        h[dt.date(year, 10, 31)] = "Reformationstag"
    if state in ("Baden-Württemberg", "Bayern", "Nordrhein-Westfalen", "Rheinland-Pfalz", "Saarland"):
        h[dt.date(year, 11, 1)] = "Allerheiligen"
    if state == "Sachsen":
        nov22 = dt.date(year, 11, 22)
        h[nov22 - td((nov22.weekday() - 2) % 7)] = "Buß- und Bettag"  # the Wednesday on or before 22 November
    if state == "Berlin" and year in (2020, 2025):
        h[dt.date(year, 5, 8)] = "Tag der Befreiung (one time)"
    return h


def free_day(day, state):
    """The reason why the day is no working day, or None."""
    if day.weekday() == 5:
        return "Saturday"
    if day.weekday() == 6:
        return "Sunday"
    return holidays(day.year, state).get(day)


def add_months(day, count):
    """The same day number some months later, or the last day of that month (§ 188 Abs. 3 BGB)."""
    year, month = divmod(day.month - 1 + count, 12)
    year, month = day.year + year, month + 1
    return dt.date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def parse_length(text):
    m = re.fullmatch(r"(\d+)\s*([dwm])", text.strip().lower())
    if not m:
        raise ValueError(f"bad length {text!r}: use for example 3w, 2m, 14d")
    return int(m.group(1)), m.group(2)


def period_end(event, length):
    """§ 187 Abs. 1, § 188 Abs. 2 BGB: the day of the event is not counted."""
    count, unit = parse_length(length)
    if unit == "d":
        return event + dt.timedelta(days=count)
    if unit == "w":
        return event + dt.timedelta(weeks=count)
    return add_months(event, count)


def move(day, state):
    """§ 193 BGB, § 222 Abs. 2 ZPO: the next working day. Returns (date, reasons)."""
    reasons = []
    while (why := free_day(day, state)):
        reasons.append(f"{day.isoformat()} is {why}")
        day += dt.timedelta(days=1)
    return day, reasons


def month_end(day):
    return dt.date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])


def full_years(start, end):
    years = end.year - start.year
    if (end.month, end.day) < (start.month, start.day):
        years -= 1
    return years


def notice_end(received, by, start=None, trial=False):
    """The earliest end date under § 622 BGB. Returns (date, norm, explanation)."""
    if trial:
        return received + dt.timedelta(weeks=2), "§ 622 Abs. 3 BGB", \
            "Probezeit: 2 weeks, to each day. Only when the Zugang is in the agreed Probezeit (6 months at most)."
    if by == "employer":
        if start is None:
            raise ValueError("--start (the first day of the employment) is needed for a notice of the employer")
        years = full_years(start, received)
        steps = [(20, 7), (15, 6), (12, 5), (10, 4), (8, 3), (5, 2), (2, 1)]
        months = next((m for y, m in steps if years >= y), 0)
        if months:
            end = month_end(add_months(received, months))
            return end, "§ 622 Abs. 2 Satz 1 BGB", (
                f"At the Zugang: {years} full years -> {months} month(s) to the end of a calendar month. "
                "Check in the case law which day decides the length of the employment.")
    # § 622 Abs. 1: four weeks to the 15th or to the end of a calendar month.
    earliest = received + dt.timedelta(weeks=4)
    dates = []
    for k in range(0, 3):
        base = add_months(dt.date(earliest.year, earliest.month, 1), k)
        dates += [dt.date(base.year, base.month, 15), month_end(base)]
    end = min(day for day in dates if day >= earliest)
    return end, "§ 622 Abs. 1 BGB", "Grundkündigungsfrist: 4 weeks to the 15th or to the end of a calendar month."


def date(text):
    return dt.date.fromisoformat(text)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("deadline", help="a period that starts with an event")
    f.add_argument("--event", type=date, required=True, help="the date of the event, for example the Zugang of the Kündigung")
    g = f.add_mutually_exclusive_group(required=True)
    g.add_argument("--length", help="3w, 2m, 14d")
    g.add_argument("--type", choices=sorted(PRESETS), help="a preset period")
    f.add_argument("--state", type=state, required=True, help="the state of the court or of the place of work, by its German name")
    f.add_argument("--no-move", action="store_true", help="do not apply § 193 BGB and § 222 ZPO")
    f.add_argument("--today", type=date, default=dt.date.today(), help="the date of today (default: the system date)")

    k = sub.add_parser("notice", help="the earliest end of an ordinary notice, § 622 BGB")
    k.add_argument("--received", type=date, required=True, help="the date of the Zugang of the notice")
    k.add_argument("--by", choices=["employer", "employee"], default="employer")
    k.add_argument("--start", type=date, help="the first day of the employment (needed for a notice of the employer)")
    k.add_argument("--trial", action="store_true", help="the notice is given in an agreed Probezeit")

    sub.add_parser("types", help="the preset periods")
    sub.add_parser("states", help="the names of the states")

    a = ap.parse_args(argv)

    if a.cmd == "states":
        print("\n".join(STATES))
        return 0

    if a.cmd == "types":
        for name in sorted(PRESETS):
            length, norm, _, note = PRESETS[name]
            print(f"{name:14} {length:3} {norm}: {note}")
        return 0

    if a.cmd == "deadline":
        if a.type:
            length, norm, shift, note = PRESETS[a.type]
        else:
            length, norm, shift, note = a.length, "(own length)", True, ""
        if a.no_move:
            shift = False
        try:
            raw = period_end(a.event, length)
        except ValueError as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2
        print(f"Norm:      {norm}")
        print(f"Event:     {a.event.isoformat()} ({a.event.strftime('%A')}), not counted, § 187 Abs. 1 BGB")
        print(f"Length:    {length}")
        print(f"Counted:   {raw.isoformat()} ({raw.strftime('%A')}), § 188 Abs. 2 and 3 BGB")
        end = raw
        if shift is None:
            other, why = move(raw, a.state)
            print(f"Move under § 193 BGB: NOT SETTLED for this period. Without: {raw.isoformat()}; with: {other.isoformat()}"
                  + (f" ({'; '.join(why)})" if why else ""))
            print("           Use the earlier date until this is settled.")
        elif shift:
            end, why = move(raw, a.state)
            if why:
                print(f"Moved:     {'; '.join(why)} -> § 193 BGB, § 222 Abs. 2 ZPO")
        print(f"END:       {end.isoformat()} ({end.strftime('%A')}), 24:00, state {a.state}")
        left = (end - a.today).days
        print(f"Today:     {a.today.isoformat()} -> "
              + (f"ENDED {-left} day(s) ago" if left < 0 else f"{left} day(s) left"))
        if note:
            print(f"Note:      {note}")
        print("Check:     Is there proof of the date of the event? A local holiday? A period of a contract or of a Tarifvertrag?")
        return 0

    try:
        end, norm, why = notice_end(a.received, a.by, a.start, a.trial)
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    print(f"Norm:          {norm}")
    print(f"Zugang:        {a.received.isoformat()} ({a.received.strftime('%A')})")
    print(f"Earliest end:  {end.isoformat()} ({end.strftime('%A')})")
    print(f"Reason:        {why}")
    print("§ 193 BGB does not move a notice period (standing case law: find the decision before you cite it).")
    print("Check:         a longer period of the contract or of a Tarifvertrag (§ 622 Abs. 4 to 6 BGB)? "
          "§ 169 SGB IX (4 weeks at least)? A notice to a date that is too early is read as a notice "
          "to the next permitted date in most cases.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
