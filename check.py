#!/usr/bin/env python3
"""
One check of the Heilbronn Auslaenderbehoerde (eTermin) for free appointments
before DEADLINE. If found, sends a push notification to your phone via ntfy.
Runs on GitHub Actions every ~5 minutes; no computer needs to be on.
It only checks availability. You book by hand.
"""
import json
import os
import urllib.request
from datetime import date, datetime

DEADLINE = date.fromisoformat(os.environ.get("DEADLINE", "2027-02-08"))
SERVICE_ID = os.environ.get("SERVICE_ID", "144511")   # Erteilung Aufenthaltserlaubnis
DURATION = os.environ.get("DURATION", "20")
TOPIC = os.environ.get("NTFY_TOPIC", "").strip()      # set as a GitHub secret
TEST = os.environ.get("TEST_NOTIFY", "false").lower() == "true"
BOOKING_URL = "https://www.etermin.net/qtermin-stadtheilbronn-abh"
WEBID = "qtermin-stadtheilbronn-abh"

API = (
    "https://www.etermin.net/api/timeslots"
    f"?date={date.today().isoformat()}&serviceid={SERVICE_ID}&rangesearch=1"
    f"&caching=false&capacity=1&duration={DURATION}&cluster=false&slottype=0"
    "&fillcalendarstrategy=0&showavcap=false&appfuture=270&appdeadline=480"
    "&appdeadlinewm=1&oneoff=null&msdcm=0&calendarid="
)


def fetch_days():
    req = urllib.request.Request(API, headers={
        "webid": WEBID,
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (personal appointment check)",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode("utf-8"))
    return sorted({datetime.fromisoformat(s["start"]).date()
                   for s in data if s.get("available") and s.get("start")})


def push(title, msg):
    if not TOPIC:
        print("NTFY_TOPIC secret is missing - no notification sent")
        return
    req = urllib.request.Request(
        f"https://ntfy.sh/{TOPIC}", data=msg.encode("utf-8"),
        headers={"Title": title, "Priority": "urgent", "Tags": "rotating_light",
                 "Click": BOOKING_URL})
    try:
        urllib.request.urlopen(req, timeout=30)
        print("notification sent")
    except Exception as e:
        print(f"notification failed: {type(e).__name__}")  # no details in public log


def main():
    if TEST:
        push("Termin-Watch test", "Test message: notifications work.")
        return
    days = fetch_days()
    early = [d for d in days if d < DEADLINE]
    print(f"earliest free day: {days[0] if days else 'none'} | before {DEADLINE}: {len(early)}")
    if early:
        dates = ", ".join(d.strftime("%d.%m.%Y") for d in early)
        push("Auslaenderbehoerde: Termin frei!", f"Free: {dates}. Tap to book now!")


if __name__ == "__main__":
    main()
