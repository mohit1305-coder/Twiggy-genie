import os, json, csv, math, time, glob, hashlib, secrets, sqlite3
db = sqlite3.connect(os.getenv("DB", "twiggy.db"), check_same_thread=False, isolation_level=None)
db.executescript("""
create table if not exists users(id integer primary key, email unique, pw, salt, token unique, profile);
create table if not exists restaurants(id primary key, data);
create table if not exists dishes(id primary key, rid, data);
create table if not exists carts(uid primary key, items);
create table if not exists previews(id primary key, uid, hash, expires, high);
create table if not exists orders(id integer primary key, uid, items, total, created, eta, cancelled default 0);
""")
class Refused(Exception): pass

def pick(d, *keys, default=None):
    for k in keys:
        if d.get(k) not in (None, ""): return d[k]
    return default
def words(v):
    if isinstance(v, str): v = v.strip("[]").replace("|", ",").replace(";", ",").split(",")
    return {str(x).strip(" '\"").lower() for x in v or []} - {"", "none"}
def truthy(v): return str(v).lower() in ("true", "1", "yes")

def load(folder="data"):
    for kind in ("restaurants", "dishes"):
        files = glob.glob(f"{folder}/**/*{kind}*.json", recursive=True) or glob.glob(f"{folder}/**/*{kind}*.csv", recursive=True)
        if not files: raise SystemExit(f"Put the {kind} file in {folder}/")
        with open(files[0], encoding="utf-8") as f:
            rows = json.load(f) if files[0].endswith("json") else list(csv.DictReader(f))
        if isinstance(rows, dict): rows = rows[kind]
        for r in rows:
            if kind == "restaurants":
                db.execute("insert or replace into restaurants values(?,?)", (str(pick(r, "id", "restaurant_id")), json.dumps(r)))
            else:
                db.execute("insert or replace into dishes values(?,?,?)", (str(pick(r, "id", "dish_id")), str(pick(r, "restaurant_id", "rid")), json.dumps(r)))

def new_user(profile, email=None, password=None):
    salt, token = secrets.token_hex(8), secrets.token_urlsafe(24)
    pw = hashlib.scrypt(password.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex() if password else None
    db.execute("insert into users(email,pw,salt,token,profile) values(?,?,?,?,?)", (email, pw, salt, token, json.dumps(profile)))
    return token
def login(email, password):
    r = db.execute("select pw,salt,token from users where email=?", (email,)).fetchone()
    if r and secrets.compare_digest(r[0], hashlib.scrypt(password.encode(), salt=r[1].encode(), n=2**14, r=8, p=1).hex()):
        return r[2]
    raise Refused("Wrong email or password")
def auth(token):
    r = db.execute("select id,profile from users where token=?", (token,)).fetchone()
    if not r: raise Refused("Invalid token")
    return r[0], json.loads(r[1])

def restaurant(rid):
    r = db.execute("select data from restaurants where id=?", (str(rid),)).fetchone()
    if not r: raise Refused("Unknown restaurant")
    return json.loads(r[0])
def dish(did):
    r = db.execute("select rid,data from dishes where id=?", (str(did),)).fetchone()
    if not r: raise Refused("Unknown dish")
    return r[0], json.loads(r[1])
def is_open(r):
    if "is_open" in r: return truthy(r["is_open"])
    a, b = pick(r, "open_time", "opens_at"), pick(r, "close_time", "closes_at")
    if not (a and b): return True
    now = time.strftime("%H:%M", time.gmtime(time.time() + 19800))  # IST
    return a <= now < b if a < b else now >= a or now < b
def eta(r, d, p):
    km = 3.0  # fallback without coordinates
    lat, lon = pick(r, "lat", "latitude"), pick(r, "lon", "lng", "longitude")
    if lat and lon and p.get("lat") is not None:
        km = 111 * math.hypot(float(lat) - p["lat"], (float(lon) - p["lon"]) * math.cos(math.radians(p["lat"])))
    return round(float(pick(d, "prep_time", "prep_time_min", "prep_minutes", default=20)) + km * 3)

def blocked(d, p):
    """Why the dish is unsafe for this user, else None. Missing data means unsafe."""
    if p.get("allergens"):
        if "allergens" not in d: return "allergen information missing"
        if hit := words(d["allergens"]) & words(p["allergens"]): return "contains " + ", ".join(sorted(hit))
    diet = p.get("diet", "veg")
    kind = str(pick(d, "diet", "veg_type", "type", default="")).lower().replace("-", "").replace("_", "")
    veg = truthy(d.get("is_veg", d.get("veg"))) or kind in ("veg", "vegetarian", "jain")
    if diet == "nonveg" or (diet == "veg" and veg): return None
    if diet == "jain" and truthy(pick(d, "jain_friendly", "is_jain", "jain")): return None
    if diet == "eggetarian" and (veg or kind in ("egg", "eggetarian")): return None
    return f"not {diet}"

def public(did, rid, d, p):
    r = restaurant(rid)  # allow-list: free-text descriptions never reach the model
    return {"dish_id": did, "name": str(d.get("name", ""))[:80], "price": float(d["price"]), "restaurant_id": rid,
            "restaurant": str(r.get("name", ""))[:80], "spice": pick(d, "spice_level", "spice"),
            "rating": pick(d, "rating", default=r.get("rating")), "eta_min": eta(r, d, p)}

def search(p, query="", cuisine="", max_price=0, min_rating=0, max_eta=0, veg_only=False, rid=None):
    out = []
    for did, r_id, raw in db.execute("select * from dishes").fetchall():
        if rid and r_id != str(rid): continue
        d, r = json.loads(raw), restaurant(r_id)
        if not is_open(r) or blocked(d, p) or (veg_only and blocked(d, {"diet": "veg"})): continue
        if p.get("city") and r.get("city") and r["city"].lower() != p["city"].lower(): continue
        x = public(did, r_id, d, p)
        if query.lower() not in f"{x['name']} {x['restaurant']}".lower(): continue
        if cuisine and cuisine.lower() not in str(pick(d, "cuisine", default=r.get("cuisine", r.get("cuisines", "")))).lower(): continue
        if (max_price and x["price"] > max_price) or (max_eta and x["eta_min"] > max_eta): continue
        if min_rating and float(x["rating"] or 0) < min_rating: continue
        out.append(x)
    return sorted(out, key=lambda x: -float(x["rating"] or 0))[:15]

def cart(uid):
    r = db.execute("select items from carts where uid=?", (uid,)).fetchone()
    return json.loads(r[0]) if r else {}
def view(uid, p):
    lines = [{**public(did, *dish(did), p), "qty": q} for did, q in cart(uid).items()]
    total = sum(x["price"] * x["qty"] for x in lines)
    return {"items": lines, "total": total, "over_budget": bool(p.get("budget")) and total > p["budget"]}
def set_item(uid, p, dish_id, qty):
    items = cart(uid)
    if not 0 <= qty <= 50: raise Refused("Quantity must be 0 to 50")
    if qty == 0: items.pop(str(dish_id), None)
    else:
        rid, d = dish(dish_id)
        if reason := blocked(d, p): raise Refused(f"Not added: {reason}")
        if not is_open(restaurant(rid)): raise Refused("Restaurant is closed")
        if any(dish(o)[0] != rid for o in items): raise Refused("Cart has another restaurant; remove those items first")
        items[str(dish_id)] = qty
    db.execute("insert or replace into carts values(?,?)", (uid, json.dumps(items)))
    return view(uid, p)

def digest(v): return hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()
def check(v, p):
    if not v["items"]: raise Refused("Cart is empty")
    for x in v["items"]:
        if blocked(dish(x["dish_id"])[1], p) or not is_open(restaurant(x["restaurant_id"])):
            raise Refused(f"{x['name']} can no longer be ordered")
def preview(uid, p):
    v = view(uid, p); check(v, p)
    cid, high = secrets.token_urlsafe(12), v["total"] > 2000
    db.execute("insert into previews values(?,?,?,?,?)", (cid, uid, digest(v["items"]), time.time() + 300, high))
    return {**v, "confirmation_id": cid, "needs_high_value_confirmation": high}
def place(uid, p, cid, confirm_high_value=False):
    row = db.execute("select hash,expires,high from previews where id=? and uid=?", (cid, uid)).fetchone()
    v = view(uid, p)
    if not row or row[1] < time.time() or row[0] != digest(v["items"]):
        raise Refused("Confirmation id invalid, expired, or cart changed. Preview again")
    if row[2] and not confirm_high_value: raise Refused("Above ₹2,000: ask the user again, then set confirm_high_value")
    check(v, p)
    cur = db.execute("insert into orders(uid,items,total,created,eta) values(?,?,?,?,?)",
                     (uid, json.dumps(v["items"]), v["total"], time.time(), max(x["eta_min"] for x in v["items"])))
    db.execute("delete from previews where uid=?", (uid,)); db.execute("delete from carts where uid=?", (uid,))
    return track(uid, cur.lastrowid)

STATES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
def track(uid, order_id):
    r = db.execute("select total,created,eta,cancelled from orders where id=? and uid=?", (order_id, uid)).fetchone()
    if not r: raise Refused("Order not found")
    step = min(4, int((time.time() - r[1]) // int(os.getenv("SIM_STEP", "30"))))
    return {"order_id": order_id, "status": "CANCELLED" if r[3] else STATES[step], "total": r[0], "eta_min": r[2]}
def cancel(uid, order_id):
    if track(uid, order_id)["status"] not in STATES[:2]: raise Refused("Too late to cancel")
    db.execute("update orders set cancelled=1 where id=?", (order_id,))
    return track(uid, order_id)
