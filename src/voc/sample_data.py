"""SYNTHETIC demo data for a fictional restaurant chain - clearly marked, never mixed with real data.

Every row has is_synthetic=True and comment ids start with 'SYN-'. The tenant is named
'Demo Restaurant (SYNTHETIC)'. The generator also emits the intended sentiment/intent so the
evaluation harness can be exercised before a real labelled gold set exists (F055).
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

# (dimension, sentiment, intent, text)
T = [
    # Food quality - taste
    ("Food Quality", "positive", "praise", "Paneer tikka was so mazedaar 😍"),
    ("Food Quality", "positive", "praise", "Biryani ekdum zabardast thi, must try!"),
    ("Food Quality", "positive", "praise", "Absolutely delicious food, the dal makhani was amazing"),
    ("Food Quality", "positive", "like", "khana accha tha, swaad bhi theek tha"),
    ("Food Quality", "positive", "praise", "बहुत स्वादिष्ट खाना, मज़ा आ गया"),
    ("Food Quality", "positive", "praise", "Best butter chicken in town 🔥🔥"),
    ("Food Quality", "positive", "like", "Dosa was crispy and fresh, nice chutney"),
    ("Food Quality", "negative", "pain_point", "Biryani was bland and stale, very disappointed"),
    ("Food Quality", "negative", "pain_point", "khana bilkul bekar tha, swaad nahi tha 👎"),
    ("Food Quality", "negative", "dislike", "Gravy was too oily for my taste"),
    ("Food Quality", "negative", "pain_point", "Found a hair in my dal. Disgusting 🤢"),
    ("Food Quality", "negative", "pain_point", "खाना बेस्वाद और ठंडा था"),
    ("Food Quality", "negative", "dislike", "Paneer was not fresh, not good"),
    # Portion
    ("Food Quality", "negative", "dislike", "Quantity bahut kam thi for the price"),
    ("Food Quality", "negative", "dislike", "Portion size is too small, still hungry"),
    ("Food Quality", "positive", "like", "Generous portions, quantity was good"),
    # Service - staff
    ("Service", "positive", "praise", "Staff was very polite and helpful 🙏"),
    ("Service", "positive", "praise", "Waiter Rohan was super friendly, great service"),
    ("Service", "positive", "like", "staff ka behaviour accha tha"),
    ("Service", "negative", "pain_point", "Waiter was rude and badtameez when we asked for water 😡"),
    ("Service", "negative", "pain_point", "Manager ignored our complaint, very unprofessional"),
    ("Service", "negative", "dislike", "staff ne dhyan nahi diya, bura experience"),
    # Service - wait time
    ("Service", "negative", "pain_point", "45 min wait, bahut der lagi 😤"),
    ("Service", "negative", "pain_point", "Waited an hour for our order, service is too slow"),
    ("Service", "negative", "pain_point", "Order aane me bahut der hui, weekend pe intezaar mat karo"),
    ("Service", "negative", "pain_point", "Food came 50 minutes late, never again"),
    ("Service", "negative", "dislike", "Slow service on Sunday evening ⏳"),
    ("Service", "positive", "like", "Service was quick even on a busy night"),
    ("Service", "positive", "like", "jaldi serve kiya, nice"),
    # Price
    ("Price & Value", "negative", "dislike", "Too mehenga for this taste"),
    ("Price & Value", "negative", "dislike", "Overpriced, not worth the money"),
    ("Price & Value", "negative", "dislike", "itna mehenga khana aur swaad average"),
    ("Price & Value", "positive", "praise", "Paisa vasool thali, great value for money 👌"),
    ("Price & Value", "positive", "like", "Affordable and tasty, good offers on weekdays"),
    # Ambience
    ("Ambience & Hygiene", "positive", "praise", "Lovely ambience and soft music, very cozy"),
    ("Ambience & Hygiene", "positive", "like", "Place is clean and saaf, nice decor"),
    ("Ambience & Hygiene", "negative", "pain_point", "Washroom was ganda and smelly"),
    ("Ambience & Hygiene", "negative", "pain_point", "Tables were dirty, saw a cockroach near the counter"),
    ("Ambience & Hygiene", "negative", "dislike", "Too noisy, music was very loud"),
    # Delivery
    ("Delivery / Online", "negative", "pain_point", "Food came cold via Swiggy, packaging spilled"),
    ("Delivery / Online", "negative", "pain_point", "Zomato order was missing the raita, wrong items delivered"),
    ("Delivery / Online", "negative", "dislike", "delivery late thi aur khana thanda"),
    ("Delivery / Online", "positive", "like", "Swiggy delivery was on time and packaging good"),
    ("Delivery / Online", "positive", "praise", "Ordered on Zomato, food arrived hot and fresh 😋"),
    # Suggestions / questions / reactions / spam
    (None, "neutral", "suggestion", "Please add more vegan options to the menu"),
    (None, "neutral", "suggestion", "Jain food ka option bhi hona chahiye"),
    (None, "neutral", "suggestion", "You should open a branch in Noida"),
    (None, "neutral", "question", "Kya aap Sunday ko open ho?"),
    (None, "neutral", "question", "Do you take table reservations for 10 people?"),
    (None, "neutral", "question", "Delivery kab tak hoti hai Gurgaon me?"),
    (None, "positive", "praise", "😍😍😍"),
    (None, "positive", "praise", "❤️❤️🔥"),
    (None, "positive", "praise", "👌👌👌"),
    (None, "negative", "dislike", "😡😡"),
    (None, "neutral", "other", "Visited last weekend with family"),
    ("SPAM", "neutral", "other", "Giveaway alert!! Follow me and DM for free followers"),
    ("SPAM", "neutral", "other", "Earn 5000 daily from home, check my profile"),
]
REPLIES = ["Thank you for the love! 🙏", "Sorry about this, please DM us your order id.",
           "Thanks for the feedback, we'll share it with the kitchen team."]
LOCATIONS = ["Delhi-CP", "Delhi-Saket", "Gurgaon-Cyber"]
PLATFORM_WEIGHTS = {"google": 0.45, "instagram": 0.35, "facebook": 0.20}
STARS = {"positive": (4, 5), "neutral": (3, 3), "negative": (1, 2)}


def generate(n: int = 480, days: int = 120, seed: int = 7, end: datetime | None = None) -> list[dict]:
    rnd = random.Random(seed)
    end = (end or datetime.now(timezone.utc)).replace(microsecond=0)
    rows: list[dict] = []
    wait_time = [t for t in T if "der" in t[3] or "wait" in t[3].lower() or "slow" in t[3].lower()]
    for i in range(n):
        age = rnd.random() ** 1.3 * days              # more recent activity
        created = end - timedelta(days=age, minutes=rnd.randint(0, 1440))
        pool = T
        # SYNTHETIC SCENARIO: wait-time complaints spike in the last 14 days.
        if age < 14 and rnd.random() < 0.30:
            pool = wait_time
        # Realistic mix: most public comments are positive.
        weights = [3.0 if t[1] == "positive" else 1.0 for t in pool]
        dim, sent, intent, text = rnd.choices(pool, weights=weights)[0]
        platform = rnd.choices(list(PLATFORM_WEIGHTS), weights=PLATFORM_WEIGHTS.values())[0]
        if dim == "SPAM":
            platform = rnd.choice(["instagram", "facebook"])
        cid = f"SYN-{platform[:2].upper()}-{i:05d}"
        rating = rnd.randint(*STARS[sent]) if platform == "google" else None
        rows.append({
            "platform": platform, "post_id": f"SYN-POST-{rnd.randint(1, 40):03d}" if platform != "google"
            else f"SYN-LOC-{rnd.choice(LOCATIONS)}", "comment_id": cid, "parent_id": "",
            "created_at": created.isoformat(), "text": text, "rating": rating,
            "reply_text": rnd.choice(REPLIES) if platform == "google" and rnd.random() < 0.4 else "",
            "location_id": rnd.choice(LOCATIONS), "is_synthetic": True,
            "_gold": {"sentiment": sent, "intent": intent, "dimension": dim},
        })
        # A few brand replies on Instagram, threaded under the comment.
        if platform == "instagram" and rnd.random() < 0.08 and dim != "SPAM":
            rows.append({"platform": "instagram", "post_id": rows[-1]["post_id"], "comment_id": cid + "-R",
                         "parent_id": cid, "created_at": (created + timedelta(hours=3)).isoformat(),
                         "text": "@customer " + rnd.choice(REPLIES), "rating": None, "reply_text": "",
                         "location_id": rows[-1]["location_id"], "is_synthetic": True,
                         "_gold": None})
    return rows
