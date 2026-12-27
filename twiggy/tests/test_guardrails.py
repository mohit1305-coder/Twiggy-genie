import os; os.environ["DB"] = ":memory:"
import json, pytest
from app import core as c
P = {"diet": "veg", "allergens": ["peanut"]}
c.db.execute("insert into restaurants values('r', ?)", (json.dumps({"name": "R"}),))
def add(i, **kw): c.db.execute("insert into dishes values(?,?,?)", (i, "r", json.dumps({"name": i, "price": 1500, "veg": True, "allergens": [], **kw})))
add("ok"); add("nut", allergens=["peanut"]); add("meat", veg=False)
@pytest.mark.parametrize("d", ["nut", "meat"])
def test_unsafe_refused(d):
    with pytest.raises(c.Refused): c.set_item(1, P, d, 1)
def test_confirmation_and_high_value():
    c.set_item(2, P, "ok", 1); old = c.preview(2, P)["confirmation_id"]
    c.set_item(2, P, "ok", 2)
    with pytest.raises(c.Refused): c.place(2, P, old)
    new = c.preview(2, P)["confirmation_id"]
    with pytest.raises(c.Refused): c.place(2, P, new)
    assert c.place(2, P, new, True)["status"] == "PLACED"
