#!/usr/bin/env python3
"""Fetch Rozyar005's contribution calendar and write data.json for export_svgs.py.

  GH_TOKEN=<token with read:user> python fetch_contributions.py --user Rozyar005 --since 2024-10-01 --out data.json

Counts include private work only if "Include private contributions on my profile" is on
(GitHub > Settings > Public profile). The API returns at most one year per query, so the
total since --since is summed year by year. Streaks count consecutive days with >= 1.
"""
import argparse, datetime as dt, json, os, urllib.request

Q = """query($u:String!,$f:DateTime!,$t:DateTime!){user(login:$u){contributionsCollection(from:$f,to:$t){
contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""


def window(user, start, end, token):
    body = json.dumps({"query": Q, "variables": {"u": user, "f": start.isoformat() + "T00:00:00Z", "t": end.isoformat() + "T23:59:59Z"}}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", body, {"Authorization": "bearer " + token, "Content-Type": "application/json"})
    weeks = json.load(urllib.request.urlopen(req))["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return [d for w in weeks for d in w["contributionDays"]]


def fmt(d):
    return d.strftime("%b ") + str(d.day)


def main(a):
    token = os.environ["GH_TOKEN"]
    today = dt.date.today()
    since = dt.date.fromisoformat(a.since)
    days, s = {}, since
    while s <= today:
        e = min(s + dt.timedelta(days=364), today)
        for d in window(a.user, s, e, token):
            days[d["date"]] = d["contributionCount"]
        s = e + dt.timedelta(days=1)
    ordered = sorted(days.items())
    total = sum(c for _, c in ordered)
    # streaks
    longest = (0, None, None); run = 0; run_start = None
    for date, c in ordered:
        d = dt.date.fromisoformat(date)
        if c > 0:
            run_start = run_start if run else d
            run += 1
            if run > longest[0]:
                longest = (run, run_start, d)
        else:
            run = 0
    # current streak: today may still be empty without breaking it
    cur, end = 0, today if days.get(today.isoformat(), 0) else today - dt.timedelta(days=1)
    d = end
    while days.get(d.isoformat(), 0) > 0:
        cur += 1; d -= dt.timedelta(days=1)
    cur_start = d + dt.timedelta(days=1)
    last_year = [{"date": k, "count": v} for k, v in ordered if dt.date.fromisoformat(k) > today - dt.timedelta(days=371)]
    out = {"numbers": {"total": total, "totalSince": "since " + since.strftime("%b %Y"),
                       "current": cur, "currentRange": f"{fmt(cur_start)} – {fmt(end)}" if cur else "begins anew today",
                       "longest": longest[0], "longestRange": f"{fmt(longest[1])} – {fmt(longest[2])}" if longest[0] else "—"},
           "days": last_year}
    json.dump(out, open(a.out, "w"), indent=1)
    print(out["numbers"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="Rozyar005")
    ap.add_argument("--since", default="2024-10-01")
    ap.add_argument("--out", default="data.json")
    main(ap.parse_args())
