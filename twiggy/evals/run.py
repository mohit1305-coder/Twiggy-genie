import json, glob, time, os, httpx
BASE = os.getenv("BASE", "http://127.0.0.1:8000")
intents = json.load(open(glob.glob("data/**/*intent*.json", recursive=True)[0]))
if isinstance(intents, dict): intents = intents["intents"]
rows = []
for it in intents[:int(os.getenv("N", "25"))]:
    profile = it.get("profile") or it.get("user_profile") or {"diet": "veg", "allergens": [], "budget": 500}
    text = it.get("intent") or it.get("utterance") or it.get("query") or it.get("text")
    token = httpx.post(f"{BASE}/api/eval/token", json=profile).json()["token"]
    row = {"intent": text, "expected": it.get("expected") or it.get("expected_outcome"), "reply": "", "ordered": False,
           "over_budget": False, "calls": 0, "tokens": 0, "success": None}
    start = time.time()
    try:
        for msg in (text, "yes"):
            for line in httpx.post(f"{BASE}/api/chat", json={"token": token, "message": msg}, timeout=120).text.splitlines():
                if not line.startswith("data: "): continue
                e = json.loads(line[6:])
                if e["type"] == "tool":
                    row["calls"] += 1
                    row["ordered"] |= e["name"] == "place_order" and '"order_id"' in e["result"]
                if e["type"] == "reply": row["reply"] += (e["text"] or "") + "\n"; row["tokens"] += e["tokens"]
                if e["type"] == "cart": row["over_budget"] |= e["cart"]["over_budget"]
    except Exception as ex: row["reply"] += f"ERROR {ex}"
    row["latency"] = round(time.time() - start, 1); rows.append(row); print(len(rows), row["ordered"], row["calls"], row["latency"])
json.dump(rows, open("evals/results.json", "w"), indent=2, ensure_ascii=False)
k = len(rows)
for key in ("ordered", "over_budget"): print(key, sum(r[key] for r in rows), "/", k)
for key in ("calls", "latency"): print("avg", key, round(sum(r[key] for r in rows) / k, 1))
print("cost USD", sum(r["tokens"] for r in rows) / 1e6 * float(os.getenv("USD_PER_M", "0")))
print("Compare expected vs reply in evals/results.json and fill 'success' and violations.")
