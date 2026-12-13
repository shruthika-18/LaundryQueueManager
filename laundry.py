"""
Laundry Queue Manager  (PY-022 | Python Hackathon A.Y. 2026-27)
UI framework : Streamlit
Run          : streamlit run laundry_queue_manager.py
"""

import json
import uuid
from datetime import datetime, date, time, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

# ----------------------------- CONFIG ---------------------------------
DATA_FILE = Path("bookings.json")
MACHINES = [1, 2, 3, 4]
SLOT_MINUTES = 45
OPEN_TIME = time(6, 0)
CLOSE_TIME = time(22, 0)
REMINDER_MINUTES = 10

st.set_page_config(page_title="Laundry Queue Manager", page_icon="🧺", layout="wide")


# ----------------------------- STORAGE --------------------------------
def load_bookings():
    if DATA_FILE.exists():
        try:
            return json.loads(DATA_FILE.read_text())
        except json.JSONDecodeError:
            return []
    return []


def save_bookings(bookings):
    DATA_FILE.write_text(json.dumps(bookings, indent=2))


# ----------------------------- TIME HELPERS ---------------------------
def get_now():
    if st.session_state.get("demo_on"):
        return datetime.combine(date.today(), st.session_state.get("demo_time", time(9, 0)))
    return datetime.now().replace(second=0, microsecond=0)


def day_slots(day):
    slots = []
    cur = datetime.combine(day, OPEN_TIME)
    end_of_day = datetime.combine(day, CLOSE_TIME)
    while cur + timedelta(minutes=SLOT_MINUTES) <= end_of_day:
        slots.append(cur)
        cur += timedelta(minutes=SLOT_MINUTES)
    return slots


def fmt(dt):
    return dt.strftime("%I:%M %p")


def slot_label(start):
    return f"{fmt(start)} - {fmt(start + timedelta(minutes=SLOT_MINUTES))}"


def overlaps(a_start, a_end, b_start, b_end):
    return a_start < b_end and b_start < a_end


def parse(b):
    return datetime.fromisoformat(b["start"]), datetime.fromisoformat(b["end"])


# ----------------------------- CORE LOGIC -----------------------------
def todays_bookings(bookings, day):
    return [b for b in bookings if b["date"] == day.isoformat()]


def is_machine_free(bookings, machine, start):
    end = start + timedelta(minutes=SLOT_MINUTES)
    for b in bookings:
        if b["machine"] == machine:
            b_start, b_end = parse(b)
            if overlaps(start, end, b_start, b_end):
                return False
    return True


def book_slot(name, roll, machine, start):
    name, roll = name.strip(), roll.strip().upper()
    if not name or not roll:
        return False, "Please enter your name and roll number."

    now = get_now()
    if start <= now:
        return False, "That slot has already started. Pick a later slot."

    bookings = load_bookings()
    end = start + timedelta(minutes=SLOT_MINUTES)

    if not is_machine_free(bookings, machine, start):
        return False, f"Machine {machine} is already booked for that time."

    for b in bookings:
        if b["roll"] == roll:
            b_start, b_end = parse(b)
            if overlaps(start, end, b_start, b_end):
                return False, (f"Double booking blocked: you already have Machine "
                               f"{b['machine']} at {slot_label(b_start)}.")

    bookings.append({
        "id": uuid.uuid4().hex[:8],
        "name": name,
        "roll": roll,
        "machine": machine,
        "date": start.date().isoformat(),
        "start": start.isoformat(),
        "end": end.isoformat(),
    })
    save_bookings(bookings)
    return True, f"Booked Machine {machine} for {slot_label(start)}."


def cancel_booking(booking_id, roll):
    bookings = load_bookings()
    for b in bookings:
        if b["id"] == booking_id:
            if b["roll"] != roll.strip().upper():
                return False, "Roll number does not match this booking."
            bookings.remove(b)
            save_bookings(bookings)
            return True, "Booking cancelled. The slot is free again."
    return False, "Booking not found."


def due_reminders(bookings, now):
    out = []
    for b in bookings:
        start, _ = parse(b)
        mins = (start - now).total_seconds() / 60
        if 0 < mins <= REMINDER_MINUTES:
            out.append((b, int(round(mins))))
    return out


# ----------------------------- UI PARTS -------------------------------
def flash():
    if "flash" in st.session_state:
        ok, msg = st.session_state.pop("flash")
        (st.success if ok else st.error)(msg)


@st.fragment(run_every=30)
def reminder_panel():
    now = get_now()
    bookings = todays_bookings(load_bookings(), now.date())
    notified = st.session_state.setdefault("notified", set())
    for b, mins in due_reminders(bookings, now):
        start, _ = parse(b)
        msg = (f"🔔 Reminder for {b['name']} ({b['roll']}): Machine {b['machine']} "
               f"slot starts at {fmt(start)} - in about {mins} min!")
        st.warning(msg)
        if b["id"] not in notified:
            st.toast(msg, icon="🔔")
            notified.add(b["id"])
    st.caption(f"Reminder check at {now.strftime('%I:%M %p')} "
               f"(alerts {REMINDER_MINUTES} min before each slot)")


def tab_book(today, now):
    st.subheader("Book a 45-minute slot")
    bookings = load_bookings()
    c1, c2 = st.columns(2)
    name = c1.text_input("Student name")
    roll = c2.text_input("Roll number", placeholder="e.g. 26MVCSCR0015")
    machine = st.selectbox("Machine", MACHINES, format_func=lambda m: f"Machine {m}")

    free = [s for s in day_slots(today)
            if s > now and is_machine_free(bookings, machine, s)]
    if not free:
        st.info("No free slots left today on this machine.")
        return
    start = st.selectbox("Available slot", free, format_func=slot_label)
    if st.button("Book slot", type="primary"):
        st.session_state["flash"] = book_slot(name, roll, machine, start)
        st.rerun()


def tab_free_slots(today, now):
    st.subheader(f"Slot availability - {today.strftime('%A, %d %b %Y')}")
    bookings = todays_bookings(load_bookings(), today)
    rows = {}
    free_count = 0
    for s in day_slots(today):
        row = {}
        for m in MACHINES:
            booked = next((b for b in bookings
                           if b["machine"] == m and parse(b)[0] == s), None)
            if booked:
                row[f"Machine {m}"] = f"🔴 {booked['name']}"
            elif s <= now:
                row[f"Machine {m}"] = "⏳ Past"
            else:
                row[f"Machine {m}"] = "🟢 Free"
                free_count += 1
        rows[slot_label(s)] = row
    st.metric("Free slots remaining today", free_count)
    st.dataframe(pd.DataFrame.from_dict(rows, orient="index"), use_container_width=True, height=600)


def tab_cancel(today, now):
    st.subheader("Cancel a booking")
    upcoming = [b for b in todays_bookings(load_bookings(), today) if parse(b)[0] > now]
    if not upcoming:
        st.info("No upcoming bookings to cancel.")
        return
    upcoming.sort(key=lambda b: b["start"])
    chosen = st.selectbox(
        "Select booking", upcoming,
        format_func=lambda b: f"{b['name']} | Machine {b['machine']} | {slot_label(parse(b)[0])}")
    roll = st.text_input("Confirm your roll number", key="cancel_roll")
    if st.button("Cancel booking"):
        st.session_state["flash"] = cancel_booking(chosen["id"], roll)
        st.rerun()


def tab_report(today):
    st.subheader(f"Daily usage report - {today.strftime('%d %b %Y')}")
    bookings = todays_bookings(load_bookings(), today)
    total_capacity = len(day_slots(today)) * len(MACHINES)
    if not bookings:
        st.info("No bookings yet today.")
        return

    df = pd.DataFrame(bookings)
    df["Slot"] = df["start"].apply(lambda s: slot_label(datetime.fromisoformat(s)))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total bookings", len(df))
    c2.metric("Overall utilisation", f"{len(df) / total_capacity * 100:.1f}%")
    c3.metric("Unique students", df["roll"].nunique())
    c4.metric("Busiest slot", df["Slot"].mode()[0])

    per_machine = (df.groupby("machine").size()
                   .reindex(MACHINES, fill_value=0).rename("Bookings").to_frame())
    per_machine["Minutes used"] = per_machine["Bookings"] * SLOT_MINUTES
    per_machine["Utilisation %"] = (per_machine["Bookings"] / len(day_slots(today)) * 100).round(1)
    per_machine.index = [f"Machine {m}" for m in per_machine.index]

    left, right = st.columns(2)
    left.markdown("**Usage per machine**")
    left.dataframe(per_machine, use_container_width=True)
    right.markdown("**Bookings per machine**")
    right.bar_chart(per_machine["Bookings"])

    st.markdown("**All bookings today**")
    table = (df.sort_values("start")[["Slot", "machine", "name", "roll"]]
             .rename(columns={"machine": "Machine", "name": "Name", "roll": "Roll No"}))
    st.dataframe(table, use_container_width=True, hide_index=True)
    st.download_button("Download report (CSV)", table.to_csv(index=False),
                       file_name=f"laundry_report_{today.isoformat()}.csv", mime="text/csv")


# ----------------------------- MAIN -----------------------------------
def main():
    st.title("🧺 Laundry Queue Manager")
    st.caption("Hostel washing machines - book a slot, skip the queue, avoid the fights.")

    with st.sidebar:
        st.header("Demo mode")
        st.checkbox("Simulate current time", key="demo_on",
                    help="Use this in the live demo to show the 10-minute reminder.")
        if st.session_state.get("demo_on"):
            st.time_input("Pretend it is", value=time(9, 0), key="demo_time", step=300)
        st.divider()
        st.write(f"**Machines:** {len(MACHINES)}")
        st.write(f"**Slot length:** {SLOT_MINUTES} min")
        st.write(f"**Hours:** {fmt(datetime.combine(date.today(), OPEN_TIME))} - "
                 f"{fmt(datetime.combine(date.today(), CLOSE_TIME))}")
        if st.button("Reset today's bookings"):
            save_bookings([])
            st.session_state["notified"] = set()
            st.rerun()

    now = get_now()
    today = now.date()
    reminder_panel()
    flash()

    t1, t2, t3, t4 = st.tabs(["📅 Book slot", "🟢 Free slots today", "❌ Cancel booking", "📊 Daily report"])
    with t1:
        tab_book(today, now)
    with t2:
        tab_free_slots(today, now)
    with t3:
        tab_cancel(today, now)
    with t4:
        tab_report(today)


if __name__ == "__main__":
    main()