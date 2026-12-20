"""
seed_data.py - adds REAL medicine information + a demo patient to MEDICARE.

Run once (from the same folder as medicare.py):
    python seed_data.py            -> adds the data (skips if already added)
    python seed_data.py --reset    -> deletes medicare.db and builds it again

What is real and what is not:
  * REAL   : medicine names, form, and how to take them (meal relation,
             times per day). Each one has a source in SOURCES below.
  * DEMO   : the patient, the caregiver, the strengths (dose), the quantities
             and the dose history. A real patient's data cannot be used
             (privacy), so these are example values only.
  * Doses are example label strengths, NOT medical advice. The real dose is
    always decided by the doctor.
"""

import os
import sys
import random
from datetime import datetime, timedelta

import medicare as core

# ---------------------------------------------------------------------
# Real medicines. meal_relation values match the app's drop-down list:
# "Before meal", "After meal", "With meal", "Anytime"
# ---------------------------------------------------------------------
MEDICINES = [
    # name, dose (example strength), form, meal_relation, quantity, times
    ("Metformin",     "500 mg - 1 tablet",  "Tablet", "With meal",   60, ["08:00", "20:00"]),
    ("Levothyroxine", "50 mcg - 1 tablet",  "Tablet", "Before meal", 30, ["06:30"]),
    ("Omeprazole",    "20 mg - 1 capsule",  "Capsule", "Before meal", 30, ["07:30"]),
    ("Amlodipine",    "5 mg - 1 tablet",    "Tablet", "Anytime",     30, ["09:00"]),
    ("Atorvastatin",  "20 mg - 1 tablet",   "Tablet", "Anytime",     30, ["21:00"]),
]

# Where each fact comes from (also printed when the script runs)
SOURCES = {
    "Metformin": [
        ("MedlinePlus (US National Library of Medicine)",
         "https://medlineplus.gov/druginfo/meds/a696005.html",
         "Regular tablet usually taken with meals 2-3 times a day."),
        ("Drugs.com - metformin",
         "https://www.drugs.com/metformin",
         "Immediate-release tablets in divided doses 2-3 times a day with meals."),
    ],
    "Levothyroxine": [
        ("MedlinePlus",
         "https://medlineplus.gov/druginfo/meds/a682461.html",
         "Once a day on an empty stomach, 30-60 minutes before breakfast."),
        ("NHS",
         "https://www.nhs.uk/medicines/levothyroxine/",
         "Empty stomach, 30-60 minutes before first meal, at the same time each day."),
    ],
    "Omeprazole": [
        ("MedlinePlus",
         "https://medlineplus.gov/druginfo/meds/a693050.html",
         "Prescription omeprazole is usually taken once a day before a meal."),
        ("HealthHub Singapore",
         "https://healthhub.sg/a-z/medications/omeprazole",
         "Take 30-60 minutes before a meal; swallow capsules whole."),
    ],
    "Amlodipine": [
        ("MedlinePlus",
         "https://medlineplus.gov/druginfo/meds/a692044.html",
         "Once a day, with or without food, around the same time every day."),
    ],
    "Atorvastatin": [
        ("MedlinePlus",
         "https://medlineplus.gov/druginfo/meds/a600045.html",
         "Tablet once a day with or without food, around the same time every day."),
        ("NHS",
         "https://www.nhs.uk/medicines/atorvastatin/how-and-when-to-take-atorvastatin/",
         "Once a day, same time each day, with or without food."),
    ],
}
# Demo people (fictional)
PATIENT_NAME = "Hassan Mahmoud"
PATIENT_BIRTH = "1951-03-14"
CAREGIVER_NAME = "Mona Hassan"
CAREGIVER_PHONE = "01000000000"      # fake number
HISTORY_DAYS = 14                    # how many past days of dose history to create
def reset_db():
    if os.path.exists(core.DB_NAME):
        os.remove(core.DB_NAME)
        print(f"Deleted old {core.DB_NAME}")
def already_seeded(conn):
    return conn.execute("SELECT 1 FROM Patient WHERE name = ?", (PATIENT_NAME,)).fetchone()
def seed():
    core.create_tables()
    conn = core.connect_db()
    if already_seeded(conn):
        conn.close()
        print("Demo data already exists. Use --reset to rebuild it.")
        return
    # 1) patient + caregiver
    pid = conn.execute("INSERT INTO Patient (name, birth_date) VALUES (?, ?)",
                       (PATIENT_NAME, PATIENT_BIRTH)).lastrowid
    cid = conn.execute("INSERT INTO Caregiver (patient_id, name, phone) VALUES (?, ?, ?)",
                       (pid, CAREGIVER_NAME, CAREGIVER_PHONE)).lastrowid

    # 2) medicines + schedules (start HISTORY_DAYS ago, end in 30 days)
    today = datetime.now().date()
    start = today - timedelta(days=HISTORY_DAYS)
    end = today + timedelta(days=30)
    schedule_ids = []          # (schedule_id, med_name, time)
    for name, dose, form, meal, qty, times in MEDICINES:
        med_id = conn.execute(
            "INSERT INTO Medication (patient_id, name, dose, form, meal_relation, quantity) "
            "VALUES (?, ?, ?, ?, ?, ?)", (pid, name, dose, form, meal, qty)).lastrowid
        for t in times:
            sid = conn.execute(
                "INSERT INTO Schedule (med_id, time_of_day, start_date, end_date) "
                "VALUES (?, ?, ?, ?)",
                (med_id, t, start.isoformat(), end.isoformat())).lastrowid
            schedule_ids.append((sid, name, dose, t))
    # 3) example dose history for past days (so the calendar and report have data)
    random.seed(7)                                   # same result every run
    now = datetime.now()
    for back in range(HISTORY_DAYS, 0, -1):
        day = today - timedelta(days=back)
        for sid, name, dose, t in schedule_ids:
            r = random.random()
            status = "taken" if r < 0.82 else ("skipped" if r < 0.88 else "missed")
            hh, mm = map(int, t.split(":"))
            when = datetime(day.year, day.month, day.day, hh, mm) + timedelta(minutes=random.randint(0, 15))
            log_id = conn.execute(
                "INSERT INTO DoseLog (schedule_id, scheduled_date, response_time, status) "
                "VALUES (?, ?, ?, ?)",
                (sid, day.isoformat(), when.strftime("%Y-%m-%d %H:%M:%S"), status)).lastrowid
            if status == "missed":
                conn.execute(
                    "INSERT INTO Notification (caregiver_id, log_id, message, send_time) "
                    "VALUES (?, ?, ?, ?)",
                    (cid, log_id, f"{PATIENT_NAME} missed {name} ({dose}) scheduled at {t}",
                     (when + timedelta(minutes=core.GRACE_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")))

    conn.commit()
    conn.close()

    print(f"\nDone. Patient: {PATIENT_NAME}   Caregiver: {CAREGIVER_NAME}")
    print(f"{len(MEDICINES)} medicines, {len(schedule_ids)} daily doses, {HISTORY_DAYS} days of history.\n")
    print("SOURCES OF THE MEDICINE DATA")
    print("-" * 60)
    for name, srcs in SOURCES.items():
        print(name)
        for org, url, note in srcs:
            print(f"   - {org}: {url}\n       {note}")


if __name__ == "__main__":
    if "--reset" in sys.argv:
        reset_db()
    seed()
