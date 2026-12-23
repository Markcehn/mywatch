#!/usr/bin/env python3
"""
One check of the Heilbronn Auslaenderbehoerde (eTermin) for free appointments.
  before DEADLINE        -> urgent push, repeated on every run while the slot is free
  before SOFT_DEADLINE   -> normal push, same dates at most once per 12 h
A run that worked end to end pings HEARTBEAT_URL; if pings stop, healthchecks.io alerts.
It only checks availability. You book by hand.
Public repo: logs show error types only, never the topic or the heartbeat URL.
"""
import json
import os
import sys
import time
import urllib.request
from datetime import date, datetime

DEADLINE = date.fromisoformat(os.environ.get("DEADLINE", "2027-02-08"))
SOFT_DEADLINE = date.fromisoformat(os.environ.get("SOFT_DEADLINE", "2027-06-01"))
SERVICE_ID = os.environ.get("SERVICE_ID", "144511")   # Erteilung Aufenthaltserlaubnis
DURATION = os.environ.get("DURATION", "20")
TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
HEARTBEAT = os.environ.get("HEARTBEAT_URL", "").strip()
TEST = os.environ.get("TEST_NOTIFY", "false").lower() == "true"
WEBID = "qtermin-stadtheilbronn-abh"
BOOKING_URL = f"https://www.etermin.net/{WEBID}"


def get(url, headers=None, data=None, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=headers or {})
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.read().decode("utf-8")
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(3)


def timeslots(day, whole_range):
    url = (
        f"https://www.etermin.net/api/timeslots?date={day.isoformat()}"
        f"&serviceid={SERVICE_ID}{'&rangesearch=1' if whole_range else ''}"
        f"&caching=false&capacity=1&duration={DURATION}&cluster=false&slottype=0"
        "&fillcalendarstrategy=0&showavcap=false&appfuture=270&appdeadline=480"
        "&appdeadlinewm=1&oneoff=null&msdcm=0&calendarid="
    )
    return json.loads(get(url, {
        "webid": WEBID, "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (personal appointment check)"}))


def free_days():
    return sorted({datetime.fromisoformat(s["start"]).date()
                   for s in timeslots(date.today(), True) if s.get("available")})


def describe(day):
    """'14.01.2027 (09:10, 09:30)'; falls back to the date alone."""
    text = day.strftime("%d.%m.%Y")
    try:
        times = sorted({s["start"][11:16] for s in timeslots(day, False)})
    except Exception:
        times = []
    return f"{text} ({', '.join(times[:6])})" if times else text


def push(title, msg, priority, day=None):
    if not TOPIC:
        raise RuntimeError("NTFY_TOPIC missing")
    get(f"https://ntfy.sh/{TOPIC}", data=msg.encode("utf-8"), headers={
        "Title": title, "Priority": priority, "Tags": "rotating_light",
        "Click": f"{BOOKING_URL}/serviceid/{SERVICE_ID}?startday={day.isoformat()}"
                 if day else BOOKING_URL})   # opens the calendar right on that day
    print("notification sent")


def already_sent(title):
    try:
        lines = get(f"https://ntfy.sh/{TOPIC}/json?poll=1&since=12h", tries=1).splitlines()
        return any(json.loads(x).get("title") == title for x in lines if x.strip())
    except Exception:
        return False   # better one push too many than one too few


def main():
    if TEST:
        push("Termin-Watch test", "Test message: notifications work.", "urgent")
        return
    days = free_days()
    early = [d for d in days if d < DEADLINE]
    soft = [d for d in days if DEADLINE <= d < SOFT_DEADLINE]
    print(f"earliest free day: {days[0] if days else 'none'} | before {DEADLINE}: "
          f"{len(early)} | before {SOFT_DEADLINE}: {len(soft)}")
    if early:
        push("Auslaenderbehoerde: Termin frei!",
             "Free: " + "; ".join(describe(d) for d in early[:3]) + ". Tap to book now!",
             "urgent", early[0])
    elif soft:
        title = "Earlier Termin: " + ", ".join(d.strftime("%d.%m.") for d in soft[:3])
        if not already_sent(title):
            push(title, "Free: " + "; ".join(describe(d) for d in soft[:3]), "default", soft[0])
    if not days:
        # Normally there are always days months ahead; an empty list is suspicious.
        print("empty list - no heartbeat sent")
        return
    if HEARTBEAT:
        get(HEARTBEAT)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"check failed: {type(e).__name__}")
        sys.exit(1)
