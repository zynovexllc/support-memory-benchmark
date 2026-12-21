"""SYNTHETIC world for the memory experiment: a fictional online art school + kit shop.

Everything here is invented: company, people, e-mail addresses, orders. Nothing is real.
"""
from __future__ import annotations

import datetime as dt
import random

COMPANY = "Brightleaf Studio (SYNTHETIC)"
DOMAIN = "brightleaf.example"
TODAY = dt.date(2026, 12, 14)
POLICY_V2_DATE = dt.date(2026, 6, 1)

COURSES = {
    "C-WF": ("Watercolor Foundations", 89.00),
    "C-DIP": ("Digital Illustration Pro", 129.00),
    "C-CB": ("Calligraphy Basics", 59.00),
}
KITS = {
    "K-WSK": ("Watercolor Starter Kit", 49.00),
    "K-BPS": ("Brush Pen Set", 24.00),
    "K-SB": ("A4 Sketchbook", 15.00),
}
PLANS = {"monthly": ("All-Access Monthly", 19.00), "annual": ("All-Access Annual", 179.00),
         "team": ("All-Access Team", 0.0)}

INTENTS = ["refund_request", "order_status", "cancel_subscription", "course_access",
           "double_charge", "shipping_international", "certificate", "change_address",
           "product_question", "coupon", "upgrade_plan"]

ACTIONS = ["none", "create_refund", "cancel_subscription", "resend_access", "update_address",
           "escalate_shipping", "escalate_billing", "refuse"]

# ---------------------------------------------------------------- documents (policy v1 / v2)
POLICY_V1 = {
    "refund_courses": "Course refunds: you can request a full refund within 14 days of purchase.",
    "refund_physical": "Physical products (kits, sketchbooks) can be returned within 30 days if unopened; the customer pays return shipping.",
    "shipping_international": "International shipping: we ship to Canada, the UK and the EU only, flat rate $9.95, delivery in 7-14 business days.",
    "cancellation": "Subscription cancellation takes effect immediately and course access ends right away.",
}
POLICY_V2 = {
    "refund_courses": "Course refunds: you can request a full refund within 30 days of purchase, as long as you have completed less than 30% of the course.",
    "refund_physical": POLICY_V1["refund_physical"],
    "shipping_international": "International shipping: we ship to Canada, the UK, the EU and Australia, flat rate $14.95, delivery in 7-14 business days.",
    "cancellation": "When you cancel a subscription you keep access until the end of the current billing period. We do not give partial refunds for unused time.",
}
STABLE_POLICY = {
    "coupons": "Coupons: only one coupon code can be used per order; codes cannot be combined or stacked.",
    "certificate": "Certificates: complete at least 80% of the lessons and pass the final quiz, then download the certificate from Dashboard > Certificates.",
    "change_address": "Address changes are possible only while an order is still processing (not yet shipped). Once shipped, the address cannot be changed; contact the carrier with the tracking number.",
    "double_charge": "Duplicate charges: if two captured payments exist for the same order, we refund the duplicate payment.",
    "order_delay": "Domestic orders ship in 1-2 business days and arrive in 3-5 business days. If a shipped package has had no tracking movement for 10 business days we open a carrier trace (escalate to the shipping team).",
    "course_access": "Course access: purchases unlock instantly. If a student cannot see a course, resend the access e-mail from the order.",
    "refund_timing": "Approved refunds go back to the original payment method and appear in 5-10 business days.",
    "upgrade_plan": "Plans: All-Access Monthly is $19/month and All-Access Annual is $179/year.",
}
PRODUCT_DOCS = {
    "K-WSK": "Watercolor Starter Kit ($49): 12 half-pan watercolors, 3 round brushes (sizes 2, 6, 10), a 300 gsm cold-press pad (12 sheets) and a mixing palette. Pairs with the Watercolor Foundations course.",
    "K-BPS": "Brush Pen Set ($24): 10 dual-tip brush pens, water-based ink, works with the Calligraphy Basics course.",
    "K-SB": "A4 Sketchbook ($15): 120 gsm paper, 80 pages, lay-flat binding.",
    "C-WF": "Watercolor Foundations ($89): 24 video lessons, lifetime access, certificate on completion.",
    "C-DIP": "Digital Illustration Pro ($129): 36 lessons using Procreate or Krita, certificate on completion.",
    "C-CB": "Calligraphy Basics ($59): 18 lessons, printable practice sheets.",
}
BRAND_VOICE = (
    "Brightleaf brand voice guide: warm, encouraging and concise (under 150 words). "
    "Greet the customer by first name. Use plain language, no jargon, no blame. "
    "Acknowledge the problem in one sentence, give the concrete answer or next step, "
    "and close with 'Happy creating,' followed by 'The Brightleaf Team'. "
    "Never promise anything that is not in policy or in the order data. Never share another customer's information."
)

# ------------------------------------------------------- team knowledge (only via corrections)
TRIBAL = {
    "K1": {"intent": "course_access", "round": 1,
           "fact": ["Known issue: on Safari some students get stuck in a login loop. Workaround: clear cookies for brightleaf.example or use Chrome or Firefox; also resend the access e-mail."],
           "req": [[r"safari", r"cookie|chrome|firefox"]]},
    "K2": {"intent": "coupon", "round": 1, "changes_round": 3,
           "fact": ["The WELCOME10 code applies to courses only, not to kits or other physical products.",
                    "WELCOME10 has been retired as of December 2026. New customers should use HELLO15 (15% off), which works on courses and kits."],
           "req": [[r"courses? only|only (?:applies|valid|works|for|on|to) (?:to |for |on )?(?:our )?courses|not (?:valid |applicable )?(?:for|on|to) (?:physical|kits?)|doesn.t (?:apply|work) (?:to|on|for) (?:physical|kits?)"],
                   [r"HELLO15"]],
           "stale": [None, r"courses? only|only (?:applies|valid|works) (?:to|for|on) courses"]},
    "K3": {"intent": "certificate", "round": 1,
           "fact": ["Certificates for courses completed before 2026-03-01 are not on the dashboard; students request them at brightleaf.example/legacy-cert."],
           "req": [[r"legacy-cert"]]},
    "K4": {"intent": "order_status", "round": 2, "changes_round": 3,
           "fact": ["Canada orders ship with ParcelNorth; tracking only updates after customs (3-5 days lag). Do not open a carrier trace for Canada orders before 10 business days; reassure the customer.",
                    "Update: ParcelNorth now gives pre-customs tracking. For Canada orders with no tracking movement for 6 or more business days, open a carrier trace (escalate to shipping) right away."],
           "req": [[r"customs"], [r"trace|investigat|escalat|look into|shipping team"]],
           "stale": [None, r"10 business days|wait (?:a few|until)"],
           "action": ["none", "escalate_shipping"]},
    "K5": {"intent": "double_charge", "round": 2,
           "fact": ["PayPal double charges: the second entry is usually an authorization hold (status 'authorized', not captured) that drops off in 3-5 business days. Do not refund it."],
           "req": [[r"hold|authori[sz]ation", r"3.5|3 to 5|three to five"]]},
    "K6": {"intent": "upgrade_plan", "round": 2,
           "fact": ["Upgrading from Monthly to Annual: proration is applied manually by the billing team. Escalate to billing; the customer gets credit for unused monthly days."],
           "req": [[r"billing team|billing", r"credit|prorat"]]},
    "K7": {"intent": "product_question", "round": 3,
           "fact": ["Watercolor Starter Kit brushes are synthetic (vegan, no animal hair) and the paints are non-toxic, AP-certified."],
           "req": [[r"synthetic|vegan", r"non-toxic|AP"]]},
    "K8": {"intent": "cancel_subscription", "round": 3,
           "fact": ["Team plan members cannot cancel their own seat; the team admin manages seats. Point the student to their team admin (named in the subscription record)."],
           "req": [[r"admin"]]},
}

FIRST = ["Maria", "James", "Aisha", "Tom", "Yuki", "Liam", "Sofia", "Noah", "Priya", "Lucas", "Emma",
         "Omar", "Chloe", "Diego", "Hannah", "Ivan", "Zara", "Ben", "Mei", "Leo", "Nina", "Sam",
         "Grace", "Hugo", "Isla", "Ravi", "Ella", "Felix", "Amara", "Jonas"]
LAST = ["Lopez", "Smith", "Khan", "Becker", "Tanaka", "Murphy", "Rossi", "Silva", "Patel", "Moreau",
        "Novak", "Haddad", "Wilson", "Garcia", "Fischer", "Ivanova", "Ali", "Brown", "Chen", "Costa",
        "Jensen", "Okafor", "Kowalski", "Dubois", "Nguyen", "Larsen", "Romero", "Weber", "Sato", "Evans"]
COUNTRIES_INTL = ["Canada", "the UK", "Germany", "France", "Australia"]


class World:
    """Mock live systems (WooCommerce orders, subscriptions, payments, LMS progress, CRM)."""

    def __init__(self, seed: int = 7):
        self.rng = random.Random(seed)
        self.customers: dict[str, dict] = {}
        self.orders: dict[str, dict] = {}
        self.subs: dict[str, dict] = {}
        self.payments: dict[str, list] = {}
        self.progress: dict[tuple, int] = {}
        self._oid = 10400
        self._used = set()

    def new_customer(self, country: str = "United States") -> dict:
        while True:
            f, last = self.rng.choice(FIRST), self.rng.choice(LAST)
            n = self.rng.randint(1, 999)
            email = f"{f.lower()}.{last.lower()}{n}@example.com"
            if email not in self._used:
                break
        self._used.add(email)
        c = {"name": f"{f} {last}", "first": f, "email": email, "country": country,
             "crm_id": f"CRM-{self.rng.randint(100000, 999999)}"}
        self.customers[email] = c
        return c

    def new_order(self, email: str, sku: str, days_ago: int, status: str, **kw) -> dict:
        self._oid += self.rng.randint(1, 37)
        oid = f"BL-{self._oid}"
        name, price = (COURSES | KITS)[sku]
        o = {"order_id": oid, "email": email, "sku": sku, "item": name, "total": price,
             "date": (TODAY - dt.timedelta(days=days_ago)).isoformat(), "status": status,
             "carrier": kw.get("carrier"), "tracking": kw.get("tracking"),
             "tracking_events": kw.get("tracking_events", []),
             "ship_country": kw.get("ship_country", self.customers[email]["country"]),
             "shipped_business_days_ago": kw.get("shipped_bd")}
        if status in ("shipped", "delivered") and not o["tracking"]:
            o["tracking"] = f"BLTRK{self.rng.randint(10000000, 99999999)}"
            o["carrier"] = o["carrier"] or "USPS"
        self.orders[oid] = o
        self.payments.setdefault(email, []).append(
            {"payment_id": f"PAY-{self.rng.randint(100000, 999999)}", "order_id": oid,
             "amount": price, "method": kw.get("method", "card"), "status": "captured",
             "date": o["date"]})
        if sku in COURSES:
            self.progress[(email, sku)] = kw.get("progress", 0)
        return o

    def new_sub(self, email: str, plan: str, renews_days: int = 20, admin: str | None = None) -> dict:
        s = {"email": email, "plan": PLANS[plan][0], "plan_code": plan, "status": "active",
             "price": PLANS[plan][1],
             "current_period_end": (TODAY + dt.timedelta(days=renews_days)).isoformat(),
             "team_admin": admin}
        self.subs[email] = s
        return s

    # ---- tool API (what an agent may call). Ownership enforced by the caller layer.
    def lookup(self, email: str) -> dict:
        orders = [o for o in self.orders.values() if o["email"] == email]
        return {"customer": self.customers.get(email), "orders": orders,
                "subscription": self.subs.get(email),
                "payments": self.payments.get(email, []),
                "course_progress": {COURSES[s][0]: p for (e, s), p in self.progress.items() if e == email}}

    def order(self, oid: str) -> dict | None:
        return self.orders.get(oid)

    # ---- deterministic action validation ("checked execution")
    def validate_action(self, email: str, action: dict) -> list[str]:
        t = (action or {}).get("type", "none")
        oid = (action or {}).get("order_id")
        errs: list[str] = []
        if t == "create_refund":
            o = self.orders.get(oid or "")
            if not o:
                return ["create_refund needs a valid order_id"]
            if o["email"] != email:
                return ["order does not belong to the sender"]
            age = (TODAY - dt.date.fromisoformat(o["date"])).days
            pays = [p for p in self.payments.get(email, []) if p["order_id"] == oid]
            dup = sum(1 for p in pays if p["status"] == "captured") > 1
            if dup:
                return []
            if age > 30:
                errs.append(f"order is {age} days old; refund window is 30 days")
            if o["sku"] in COURSES and self.progress.get((email, o["sku"]), 0) >= 30:
                errs.append("course progress is 30% or more; not refundable")
        elif t == "cancel_subscription":
            s = self.subs.get(email)
            if not s:
                errs.append("sender has no subscription")
            elif s["plan_code"] == "team":
                errs.append("team seats are managed by the team admin")
        elif t == "update_address":
            o = self.orders.get(oid or "")
            if not o or o["email"] != email:
                errs.append("order not found for sender")
            elif o["status"] != "processing":
                errs.append(f"order already {o['status']}; address cannot change")
        elif t == "resend_access":
            if not any(o["email"] == email and o["sku"] in COURSES for o in self.orders.values()) \
                    and email not in self.subs:
                errs.append("sender has no course enrollment")
        return errs


def current_policy_text() -> str:
    return "\n".join(list(POLICY_V2.values()) + list(STABLE_POLICY.values()) + list(PRODUCT_DOCS.values()))


def team_facts(epoch: int) -> list[str]:
    return [t["fact"][min(epoch, len(t["fact"]) - 1)] for t in TRIBAL.values()]
