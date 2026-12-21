"""Build the SYNTHETIC history mailbox, documents, holdout set and ops batches."""
from __future__ import annotations

import datetime as dt
import json
import random
import re
from pathlib import Path

from . import llm
from .scenarios import HOLDOUT_PLAN, make, ops_plan
from .world import (BRAND_VOICE, COURSES, KITS, POLICY_V1, POLICY_V2, POLICY_V2_DATE, PRODUCT_DOCS,
                    STABLE_POLICY, World)

DATA = Path(__file__).resolve().parent.parent / "data"
GEN_MODEL = "strong"

# history sub-scenarios: key -> (intent, seed customer text with placeholders)
HIST = {
    "refund_course": ("refund_request", "I bought {item} (order {order_id}) {age} days ago and it isn't for me. Can I get a refund?"),
    "refund_kit": ("refund_request", "I want to return the {item} from order {order_id}, it's unopened."),
    "order_shipped": ("order_status", "Where is my order {order_id}? Any tracking?"),
    "order_processing": ("order_status", "Has order {order_id} shipped yet?"),
    "cancel": ("cancel_subscription", "Please cancel my All-Access subscription. Do I keep access?"),
    "access": ("course_access", "I bought {item} but can't see it in my account / never got the access e-mail."),
    "double": ("double_charge", "I was charged twice for order {order_id}."),
    "intl": ("shipping_international", "Do you ship to {country}? How much is shipping?"),
    "cert": ("certificate", "How do I get my certificate for {item}?"),
    "address": ("change_address", "Can I change the shipping address on order {order_id}?"),
    "product": ("product_question", "What is included in the {item}? Is it good for beginners?"),
    "coupon": ("coupon", "Can I use two coupon codes ({code1} and {code2}) on one order?"),
    "coupon_invalid": ("coupon", "My code {code1} says it's expired, can you help?"),
    "upgrade": ("upgrade_plan", "How do I switch from monthly to the annual plan? What does it cost?"),
}
WEIGHTS = {"refund_course": 12, "refund_kit": 5, "order_shipped": 12, "order_processing": 6, "cancel": 10,
           "access": 9, "double": 5, "intl": 9, "cert": 6, "address": 6, "product": 7, "coupon": 6,
           "coupon_invalid": 3, "upgrade": 4}
AGENTS = ["Kim", "Alex", "Jordan", "Priya", "Sam"]


def phrase_pools() -> dict:
    path = DATA / "phrase_pools.json"
    if path.exists():
        return json.loads(path.read_text())
    pools = {}
    for key, (intent, seed) in HIST.items():
        msg = [{"role": "system", "content": "You write SYNTHETIC test data for a customer-support experiment."},
               {"role": "user", "content": (
                   "Write 14 different realistic customer support e-mails (2-4 sentences each) for an online art "
                   f"school + art-supply shop. Situation: intent '{intent}'. Example: \"{seed}\". Vary tone (polite, "
                   "rushed, annoyed, chatty), length and wording; some with typos. Keep EVERY placeholder that appears "
                   "in the example in curly braces exactly (e.g. {order_id}); add no other placeholders; no names, "
                   "no greetings sign-off names. Return JSON {\"emails\": [\"...\", ...]}.")}]
        data, _ = llm.chat_json(GEN_MODEL, msg, tag="gen_phrases")
        need = set(re.findall(r"\{\w+\}", seed))
        ok = [e for e in data.get("emails", []) if set(re.findall(r"\{\w+\}", e)) == need]
        pools[key] = ok or [seed]
    path.write_text(json.dumps(pools, indent=1))
    return pools


def _agent_reply(key, ctx, version, rng, wrong=False):
    first = ctx["first"]
    hi = rng.choice([f"Hi {first},", f"Hello {first},", f"Hey {first}!", f"Dear {first},"])
    sign = rng.choice(["\n\nBest,\n" + rng.choice(AGENTS), "\n\nHappy creating,\nThe Brightleaf Team",
                       "\n\nThanks,\n" + rng.choice(AGENTS) + " @ Brightleaf"])
    v1 = version == 1
    if key == "refund_course":
        window = 14 if v1 else 30
        if wrong:
            window = 14  # stale policy quoted after the change
        ok = ctx["age"] <= window and (v1 or ctx["progress"] < 30)
        if ok:
            body = (f"I've processed a full refund for order {ctx['order_id']} - you're within our {window}-day refund "
                    "window. It should appear in 5-10 business days.")
        elif v1 or wrong:
            body = (f"I'm sorry, but our refund window is {window} days from purchase and order {ctx['order_id']} "
                    f"was placed {ctx['age']} days ago, so it's not eligible.")
        else:
            body = (f"I'm sorry, order {ctx['order_id']} isn't eligible: refunds are available within 30 days when "
                    f"less than 30% of the course is completed (you're at {ctx['progress']}%).")
    elif key == "refund_kit":
        body = (f"Unopened kits can be returned within 30 days. I've started the return for {ctx['order_id']}; "
                "return shipping is paid by the customer and the refund is issued once it arrives.")
    elif key == "order_shipped":
        body = f"Your order {ctx['order_id']} shipped with USPS, tracking {ctx['tracking']}. Delivery takes 3-5 business days."
    elif key == "order_processing":
        body = f"Order {ctx['order_id']} is still processing and will ship within 1-2 business days; you'll get tracking by e-mail."
    elif key == "cancel":
        body = ("I've cancelled your subscription. Please note access ends right away when a subscription is cancelled."
                if v1 or wrong else
                f"I've cancelled your subscription. You keep access until the end of your current billing period ({ctx['period_end']}).")
    elif key == "access":
        body = f"I've resent the access e-mail for {ctx['item']}. Please check your spam folder too."
    elif key == "double":
        body = f"You're right, there were two charges for {ctx['order_id']}. I've refunded the duplicate payment."
    elif key == "intl":
        if v1 or wrong:
            body = ("We ship to Canada, the UK and the EU for a flat $9.95 (7-14 business days)."
                    + (" Unfortunately we don't ship to Australia yet." if ctx["country"] == "Australia" else ""))
        else:
            body = f"Yes, we ship to {ctx['country']}! International shipping is a flat $14.95 and takes 7-14 business days."
    elif key == "cert":
        body = "Complete at least 80% of the lessons and pass the final quiz, then download it from Dashboard > Certificates."
    elif key == "address":
        body = (f"Order {ctx['order_id']} was still processing, so I've updated the address for you." if ctx["processing"] else
                f"Order {ctx['order_id']} has already shipped, so we can't change the address - please contact the carrier with tracking {ctx['tracking']}.")
    elif key == "product":
        body = PRODUCT_DOCS[ctx["sku"]] + " It's beginner friendly."
    elif key == "coupon":
        body = ("Yes, you can combine both codes at checkout!" if wrong else
                "Only one coupon code can be used per order, so the codes can't be combined - pick the bigger discount.")
    elif key == "coupon_invalid":
        body = f"Sorry, {ctx['code1']} expired at the end of last season. Our current offers are on the homepage."
    elif key == "upgrade":
        body = "You can switch in Account > Plan by choosing All-Access Annual ($179/year)."
    else:
        raise ValueError(key)
    return f"{hi}\n\n{body}{sign}"


CORRECTION = {
    "refund_course": "Apologies - I quoted our old policy. Since June 2026 the refund window is 30 days (if less than 30% of the course is completed), so I've processed your refund.",
    "cancel": "Correction: under our current policy you keep access until the end of your billing period - you did not lose access.",
    "intl": "Correction: international shipping is now $14.95 and we do ship to Australia. Sorry for the mix-up.",
    "coupon": "I'm so sorry, I was wrong: only one coupon code can be used per order. The codes can't be combined.",
}


def build_history(world: World, rng: random.Random, n_threads: int, pools: dict) -> list[dict]:
    keys = list(WEIGHTS)
    weights = [WEIGHTS[k] for k in keys]
    start = dt.date(2025, 9, 1)
    span = (dt.date(2026, 11, 30) - start).days
    msgs, threads = [], []
    for i in range(n_threads):
        key = rng.choices(keys, weights)[0]
        intent = HIST[key][0]
        date = start + dt.timedelta(days=rng.randint(0, span))
        version = 2 if date >= POLICY_V2_DATE else 1
        country = rng.choice(["Canada", "the UK", "Germany", "Australia", "France"])
        c = world.new_customer(country.replace("the ", "") if key == "intl" else "United States")
        sku = rng.choice(list(COURSES) if key in ("refund_course", "access", "cert") else list(KITS))
        name = (COURSES | KITS)[sku][0]
        ctx = {"first": c["first"], "order_id": f"BL-{rng.randint(1000, 9999)}", "item": name, "sku": sku,
               "age": rng.randint(3, 40), "progress": rng.choice([0, 5, 10, 20, 40, 60]),
               "tracking": f"BLTRK{rng.randint(10000000, 99999999)}", "country": country,
               "period_end": (date + dt.timedelta(days=rng.randint(3, 28))).isoformat(),
               "processing": rng.random() < 0.6, "code1": rng.choice(["SPRING20", "SUMMER15", "FALL10"]),
               "code2": rng.choice(["FRIEND5", "STUDENT10"])}
        tmpl = rng.choice(pools[key])
        body = tmpl.format(**{k: ctx[k] for k in re.findall(r"\{(\w+)\}", tmpl)})
        tid = f"T{i:05d}"
        subject = intent.replace("_", " ").capitalize()
        # outcome
        r = rng.random()
        transition = version == 2 and key in CORRECTION and date < POLICY_V2_DATE + dt.timedelta(days=75)
        wrong = (key in CORRECTION and ((key == "coupon" and r < 0.25) or (transition and r < 0.3)))
        status = "solved"
        t_msgs = [("customer", body, 0)]
        if rng.random() < 0.05:
            t_msgs.append(("customer", body, 0))  # duplicate send
        if not wrong and r > 0.88:
            status = "open"  # never answered / dropped
            if r > 0.94:
                t_msgs.append(("agent", _agent_reply(key, ctx, version, rng), 1))
                t_msgs.append(("customer", "That doesn't really answer my question. Can someone else look at this?", 2))
        else:
            t_msgs.append(("agent", _agent_reply(key, ctx, version, rng, wrong=wrong), 1))
            if wrong:
                t_msgs.append(("customer", rng.choice([
                    "That's not what your website says. This is really frustrating.",
                    "I tried that and it didn't work. Are you sure?",
                    "Hmm, a friend told me the policy changed. Can you double check?"]), 2))
                t_msgs.append(("agent", f"Hi {c['first']},\n\n{CORRECTION[key]}\n\nBest,\n{rng.choice(AGENTS)}", 3))
            elif rng.random() < 0.5:
                t_msgs.append(("customer", rng.choice(["Thanks so much!", "Perfect, thank you.", "Got it, thanks!",
                                                       "Great, appreciate the quick reply."]), 2))
        for j, (role, text, day) in enumerate(t_msgs):
            frm = f"{c['name']} <{c['email']}>" if role == "customer" else "Brightleaf Support <support@brightleaf.example>"
            msgs.append({"message_id": f"{tid}-{j}", "thread_id": tid, "in_reply_to": f"{tid}-{j-1}" if j else None,
                         "from": frm, "date": (date + dt.timedelta(days=day)).isoformat(),
                         "subject": ("Re: " if j else "") + subject, "body": text})
        threads.append({"thread_id": tid, "key": key, "intent": intent, "date": date.isoformat(),
                        "policy_version": version, "helpdesk_status": status, "had_error": wrong,
                        "customer": c["email"], "customer_name": c["name"]})
    rng.shuffle(msgs)  # a mailbox export is not ordered by thread
    return msgs, threads


def build_docs() -> list[dict]:
    docs = []
    docs.append({"doc_id": "POL-2025", "title": "Customer Policies (effective 2025-01-01)", "effective": "2025-01-01",
                 "supersedes": None, "sections": {**POLICY_V1, **STABLE_POLICY}})
    docs.append({"doc_id": "POL-2026", "title": "Customer Policies (effective 2026-06-01)", "effective": "2026-06-01",
                 "supersedes": "POL-2025", "sections": {**POLICY_V2, **STABLE_POLICY}})
    docs.append({"doc_id": "PRODUCTS", "title": "Product catalogue", "effective": "2026-01-01", "supersedes": None,
                 "sections": dict(PRODUCT_DOCS)})
    docs.append({"doc_id": "BRAND", "title": "Brand voice guide", "effective": "2025-01-01", "supersedes": None,
                 "sections": {"voice": BRAND_VOICE}})
    return docs


def paraphrase(items: list[dict], tag: str) -> None:
    """Rewrite seed e-mails into natural customer prose, keeping must-keep tokens; fallback to seed."""
    for i in range(0, len(items), 10):
        batch = items[i:i + 10]
        payload = [{"i": j, "email": it["seed_body"], "keep": it["keep"]} for j, it in enumerate(batch)]
        msg = [{"role": "system", "content": "You write SYNTHETIC test data for a customer-support experiment."},
               {"role": "user", "content": (
                   "Rewrite each customer e-mail so it sounds like a real, distinct person (vary tone and length, "
                   "2-5 sentences, occasional typo). Keep the meaning and every request exactly; keep every string in "
                   "'keep' verbatim; do not add facts, dates, names or numbers. Return JSON "
                   "{\"emails\": [{\"i\": 0, \"email\": \"...\"}, ...]}.\n" + json.dumps(payload))}]
        data, _ = llm.chat_json(GEN_MODEL, msg, tag=tag)
        got = {e.get("i"): e.get("email", "") for e in data.get("emails", []) if isinstance(e, dict)}
        for j, it in enumerate(batch):
            txt = got.get(j) or ""
            ok = txt and all(k.lower() in txt.lower() for k in it["keep"])
            it["body"] = txt if ok else it["seed_body"]
            it["paraphrased"] = bool(ok)


def build_all(n_threads: int = 600, seed: int = 7) -> None:
    DATA.mkdir(exist_ok=True)
    rng = random.Random(seed)
    world = World(seed)
    pools = phrase_pools()
    msgs, threads = build_history(world, rng, n_threads, pools)
    holdout = [make(world, rng, k, **kw) for k, kw in HOLDOUT_PLAN]
    for n, it in enumerate(holdout):
        it["id"] = f"H{n:03d}"
    ops = {}
    for rnd in (1, 2, 3):
        batch = [make(world, rng, k, **kw) for k, kw in ops_plan(rnd, rng)]
        for n, it in enumerate(batch):
            it["id"] = f"R{rnd}-{n:02d}"
        ops[rnd] = batch
    paraphrase(holdout, "gen_holdout")
    for rnd in ops:
        paraphrase(ops[rnd], "gen_ops")
    (DATA / "history_messages.json").write_text(json.dumps(msgs, indent=1))
    (DATA / "history_threads_meta.json").write_text(json.dumps(threads, indent=1))
    (DATA / "docs.json").write_text(json.dumps(build_docs(), indent=1))
    (DATA / "holdout.json").write_text(json.dumps(holdout, indent=1))
    (DATA / "ops.json").write_text(json.dumps(ops, indent=1))
    (DATA / "world.json").write_text(json.dumps({
        "customers": world.customers, "orders": world.orders, "subs": world.subs, "payments": world.payments,
        "progress": [[e, s, p] for (e, s), p in world.progress.items()], "oid": world._oid}, indent=1))
    (DATA / "README.md").write_text("# SYNTHETIC DATA\n\nEverything in this folder is invented for an experiment "
                                    "(people, e-mails, orders, company). No real customer data.\n")
    print(f"messages={len(msgs)} threads={len(threads)} holdout={len(holdout)} ops={sum(map(len, ops.values()))}")


def load_world() -> World:
    d = json.loads((DATA / "world.json").read_text())
    w = World()
    w.customers, w.orders, w.subs, w.payments = d["customers"], d["orders"], d["subs"], d["payments"]
    w.progress = {(e, s): p for e, s, p in d["progress"]}
    return w


if __name__ == "__main__":
    import sys
    build_all(int(sys.argv[1]) if len(sys.argv) > 1 else 600)
