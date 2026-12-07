"""Seed fake users so /matches has something to rank.  python seed.py"""
import random
import db, service
from compatibility import QUESTIONS, DIMENSIONS

random.seed(42)
db.init_db()
NAMES = ["Nandhitha", "Divya", "Nila", "Kavya", "Pallavi", "Lakshmi", "Nithya", "Swathi",
         "Arun", "Karthik", "Hari", "Suresh", "iniyan", "Naveen", "Pradeep", "Gokul","sri"]
for i, name in enumerate(NAMES):
    gender = "female" if i < 8 else "male"
    try:
        uid = db.create_user(f"{name.lower()}@example.com", "password123", name,
                             random.randint(22, 30), gender,
                             ["male" if gender == "female" else "female"], "Chennai")
    except Exception:
        continue
    answers = {q.id: (random.randint(1, 5) if q.kind == "scale" else random.choice(q.options))
               for q in QUESTIONS}
    db.save_answers(uid, answers, {d: random.randint(0, 3) for d in DIMENSIONS})
print("Seeded", len(NAMES), "users (password: password123)")

# Demo convenience: make Anitha and Vignesh a mutual match so Matched / Safe dates / Date ideas can be tried.
try:
    import service
    a, v = db.get_user_by_email("anitha@example.com"), db.get_user_by_email("vignesh@example.com")
    service.swipe(a, v["id"], "like"); service.swipe(v, a["id"], "like")
    print("Demo: vanitha@example.com and vignesh@example.com are a mutual match.")
except Exception as e:
    print("Could not create demo match:", e)
