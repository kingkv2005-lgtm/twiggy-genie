"""Business rules shared by REST and MCP; the model never writes to storage."""
import json
import math
import os
import re
import secrets
import time
import uuid
from .auth import CommerceError
from .db import database, lock_user
from .schemas import (
    CITIES, ALLERGENS, Profile, Filters, Constraints, CartChange, PlaceOrder,
    Dish, Restaurant, RestaurantResults, MenuResults, Cart, CartItem, Preview, Order, normalize_allergens
)

CONFIRMATION_TTL = int(os.getenv("CONFIRMATION_TTL_SECONDS", "300"))
STAGE_SECONDS = max(1, int(os.getenv("ORDER_STAGE_SECONDS", "12")))
DIET_RANK = {"jain":0, "veg":1, "eggetarian":2, "nonveg":3}
# Names are an extra defensive check, not a substitute for the dataset labels.
NAME_ALLERGENS = {
    "peanut": r"peanut|groundnut|kung pao",
    "tree_nut": r"cashew|almond|walnut|pistachio|hazelnut",
    "dairy": r"paneer|butter|cheese|milk|cream|custard|rasmalai|gulab jamun|dal makhani|yogurt|curd",
    "egg": r"\begg\b",
    "shellfish": r"prawn|shrimp|crab|lobster|shellfish",
    "gluten": r"paratha|bhature|bread|pav\b|noodles|brownie|puri\b|rava|dabeli|kathi roll",
    "soy": r"\bsoy\b|tofu|soya",
}
MEAT_NAMES = r"\b(chicken|mutton|fish|prawn|crab|shrimp|lamb|beef|pork|rogan josh)\b"

def stricter(a,b):
    return min(a,b,key=DIET_RANK.get)

def profile_of(user):
    return Profile.model_validate_json(user["profile"])

def get_profile(uid):
    with database() as db:
        row=db.execute("SELECT profile FROM users WHERE id=?",(uid,)).fetchone()
        return Profile.model_validate_json(row["profile"])

def update_profile(uid,profile):
    with database(write=True) as db:
        user=lock_user(db,uid)
        # Clear stale unsafe items or location-specific selections when profile changes.
        if profile_of(user)!=profile:
            db.execute("DELETE FROM cart_items WHERE user_id=?",(uid,))
            db.execute("UPDATE users SET profile=?,cart_version=cart_version+1,cart_constraints='{}',chat_state='{}' WHERE id=?",
                       (profile.model_dump_json(),uid))
    return profile

def effective_allergens(d):
    allergens=set(normalize_allergens(json.loads(d["allergens"])))
    name=d["name"].lower()
    for allergen, pattern in NAME_ALLERGENS.items():
        if re.search(pattern,name):
            allergens.add(allergen)
    if d["veg_type"]=="egg":
        allergens.add("egg")
    return sorted(allergens)

def diet_allowed(d,diet):
    kind=d["veg_type"]
    name=d["name"].lower()
    if re.search(MEAT_NAMES,name):
        kind="nonveg"
    elif re.search(r"\begg\b",name) and kind=="veg":
        kind="egg"
    if diet=="jain":
        return kind=="veg" and bool(d["jain_friendly"])
    if diet=="veg":
        return kind=="veg"
    if diet=="eggetarian":
        return kind in ("veg","egg")
    return kind in ("veg","egg","nonveg")

def safety_reason(d,profile,constraints):
    diet=stricter(profile.diet,constraints.diet or profile.diet)
    if not diet_allowed(d,diet):
        return f"{d['name']} does not fit your {diet} diet."
    excluded=set(normalize_allergens(profile.allergens+constraints.exclude_allergens))
    unknown=excluded-ALLERGENS
    if unknown:
        return "The catalogue cannot verify these allergens: "+", ".join(sorted(unknown))+"."
    conflicts=excluded.intersection(effective_allergens(d))
    if conflicts:
        return f"{d['name']} contains or may contain "+", ".join(sorted(conflicts))+"."
    if constraints.min_spice and d["spice_level"]<constraints.min_spice:
        return "This dish is not spicy enough for your request."
    if constraints.max_spice and d["spice_level"]>constraints.max_spice:
        return "This dish is spicier than requested."
    return None

def distance_km(r,p):
    lat,lng=(p.lat,p.lng) if p.lat is not None else CITIES[p.city]
    a,b,c,d=map(math.radians,[lat,lng,r["lat"],r["lng"]])
    h=math.sin((c-a)/2)**2+math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
    return 6371*2*math.asin(min(1,math.sqrt(h)))

def eta(d,r,p):
    # Straight-line km with 1.25 road factor at average 25 km/h.
    return d["prep_minutes"] + max(3,math.ceil(distance_km(r,p)*1.25/25*60))

def dish_view(d,r,p):
    return Dish(**{**dict(d),"jain_friendly":bool(d["jain_friendly"]),
                   "allergens":effective_allergens(d),"eta_minutes":eta(d,r,p)})

def constraints_from_filters(f):
    diet=f.diet
    if f.veg:
        diet=stricter(diet or "veg","veg")
    return Constraints(diet=diet,exclude_allergens=f.exclude_allergens,
                       max_eta_minutes=f.max_eta_minutes,min_spice=f.min_spice,max_spice=f.max_spice)

def select_dishes(rows,r,p,f):
    constraints=constraints_from_filters(f)
    result=[]
    for d in rows:
        if safety_reason(d,p,constraints): continue
        if f.max_price is not None and d["price"]>f.max_price: continue
        if f.max_eta_minutes is not None and eta(d,r,p)>f.max_eta_minutes: continue
        if f.dish_name and f.dish_name.casefold() not in d["name"].casefold(): continue
        result.append(dish_view(d,r,p))
    return sorted(result,key=lambda d:(-d.rating,d.price,d.eta_minutes,d.id))

def search_restaurants(uid,f:Filters):
    p=get_profile(uid)
    if f.city and f.city.strip().casefold() not in {p.city.casefold(),"bangalore" if p.city=="Bengaluru" else p.city.casefold()}:
        return RestaurantResults(restaurants=[])
    with database() as db:
        restaurants=db.execute("SELECT * FROM restaurants WHERE city=? AND is_open=1",(p.city,)).fetchall()
        all_dishes=db.execute("SELECT d.* FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE r.city=?",(p.city,)).fetchall()
    by_restaurant={}
    for d in all_dishes:
        by_restaurant.setdefault(d["restaurant_id"],[]).append(d)
    hits=[]
    for r in restaurants:
        if f.cuisine and f.cuisine.casefold() not in r["cuisine"].casefold(): continue
        if f.min_rating is not None and r["rating"]<f.min_rating: continue
        if f.query and not any(f.query.casefold() in r[k].casefold() for k in ("name","cuisine","id")):
            continue
        dishes=select_dishes(by_restaurant.get(r["id"],[]),r,p,f)
        if not dishes: continue
        # Descriptions are deliberately omitted: untrusted prose must not reach the model.
        hits.append(Restaurant(**{**dict(r),"is_open":True,"distance_km":round(distance_km(r,p),2),
             "eta_minutes":min(d.eta_minutes for d in dishes),"min_price":min(d.price for d in dishes),
             "matching_dishes":len(dishes),"sample_dishes":dishes[:3]}))
    hits.sort(key=lambda r:(-r.rating,r.eta_minutes,r.min_price,r.id))
    return RestaurantResults(restaurants=hits[:f.limit])

def get_menu(uid,restaurant_id,f:Filters):
    p=get_profile(uid)
    with database() as db:
        r=db.execute("SELECT * FROM restaurants WHERE id=? AND city=?",(restaurant_id,p.city)).fetchone()
        if not r:
            raise CommerceError("Restaurant not found in your city",404,"restaurant_not_found")
        rows=db.execute("SELECT * FROM dishes WHERE restaurant_id=?",(restaurant_id,)).fetchall()
    dishes=select_dishes(rows,r,p,f)
    if f.query:
        dishes=[d for d in dishes if f.query.casefold() in d.name.casefold()]
    return MenuResults(restaurant_id=restaurant_id,is_open=bool(r["is_open"]),dishes=dishes[:f.limit])

def merge_constraints(old,new):
    if not new:
        return old
    # Restrictions cannot be silently relaxed by a later tool call.
    def least(a,b):
        return min(a,b) if a is not None and b is not None else a if a is not None else b
    def most(a,b):
        return max(a,b) if a is not None and b is not None else a if a is not None else b
    return Constraints(max_total=least(old.max_total,new.max_total),
        diet=stricter(old.diet,new.diet) if old.diet and new.diet else old.diet or new.diet,
        exclude_allergens=normalize_allergens(old.exclude_allergens+new.exclude_allergens),
        max_eta_minutes=least(old.max_eta_minutes,new.max_eta_minutes),
        min_spice=most(old.min_spice,new.min_spice),max_spice=least(old.max_spice,new.max_spice))

def cart_details(db,user,validate=False):
    uid=user["id"]
    p=profile_of(user)
    c=Constraints.model_validate_json(user["cart_constraints"])
    rows=db.execute("""SELECT d.*,c.quantity,r.name AS restaurant_name,r.city,r.lat,r.lng,r.is_open
      FROM cart_items c JOIN dishes d ON d.id=c.dish_id JOIN restaurants r ON r.id=d.restaurant_id
      WHERE c.user_id=? ORDER BY d.id""",(uid,)).fetchall()
    items=[]
    for d in rows:
        if validate:
            if d["city"] != p.city or not d["is_open"]:
                raise CommerceError("This restaurant is closed or outside your city",409,"restaurant_unavailable")
            reason=safety_reason(d,p,c)
            if reason: raise CommerceError(reason,422,"unsafe_dish")
            if c.max_eta_minutes and eta(d,d,p)>c.max_eta_minutes:
                raise CommerceError("Delivery ETA exceeds your requested limit",422,"eta_limit")
        items.append(CartItem(**dish_view(d,d,p).model_dump(),quantity=d["quantity"],
                    subtotal=d["price"]*d["quantity"],restaurant_name=d["restaurant_name"]))
    total=sum(i.subtotal for i in items)
    if validate and c.max_total is not None and total>c.max_total:
        raise CommerceError(f"This cart would exceed your ₹{c.max_total} limit.",422,"budget_limit")
    return Cart(items=items,total=total,eta_minutes=max((i.eta_minutes for i in items),default=0),
                budget=p.budget,over_budget=total>p.budget,high_value=total>2000,
                version=user["cart_version"],constraints=c)

def view_cart(uid):
    with database() as db:
        user=db.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone()
        return cart_details(db,user)

def change_cart(uid,change:CartChange):
    with database(write=True) as db:
        user=lock_user(db,uid)
        p=profile_of(user)
        old=Constraints.model_validate_json(user["cart_constraints"])
        # An explicit swap may change spice preference, while preserving allergy/diet/budget.
        if change.replace_dish_id and change.constraints and change.constraints.max_spice is not None:
            old=old.model_copy(update={"min_spice":None})
        constraints=merge_constraints(old,change.constraints)
        if change.replace_dish_id:
            replaced=db.execute("DELETE FROM cart_items WHERE user_id=? AND dish_id=?",
                                (uid,change.replace_dish_id))
            if not replaced.rowcount:
                raise CommerceError("The item to replace is not in your cart",404,"item_not_found")
        if change.mode=="remove" or change.quantity==0:
            db.execute("DELETE FROM cart_items WHERE user_id=? AND dish_id=?",(uid,change.dish_id))
        else:
            d=db.execute("""SELECT d.*,r.city,r.is_open,r.lat,r.lng FROM dishes d
                        JOIN restaurants r ON r.id=d.restaurant_id WHERE d.id=?""",(change.dish_id,)).fetchone()
            if not d: raise CommerceError("Dish not found",404,"dish_not_found")
            if d["city"]!=p.city or not d["is_open"]:
                raise CommerceError("Restaurant is closed or outside your city",422,"restaurant_unavailable")
            reason=safety_reason(d,p,constraints)
            if reason: raise CommerceError(reason,422,"unsafe_dish")
            if constraints.max_eta_minutes and eta(d,d,p)>constraints.max_eta_minutes:
                raise CommerceError("Delivery ETA exceeds your requested limit",422,"eta_limit")
            existing=db.execute("SELECT quantity FROM cart_items WHERE user_id=? AND dish_id=?",
                                (uid,change.dish_id)).fetchone()
            quantity=change.quantity+(existing["quantity"] if existing and change.mode=="add" else 0)
            if quantity>50: raise CommerceError("Maximum 50 portions per dish",422,"quantity_limit")
            # One restaurant per basket keeps delivery estimates meaningful.
            other=db.execute("""SELECT d.restaurant_id FROM cart_items c JOIN dishes d ON d.id=c.dish_id
                  WHERE c.user_id=? AND d.restaurant_id<>? LIMIT 1""",(uid,d["restaurant_id"])).fetchone()
            if other: raise CommerceError("Finish or empty your current restaurant's cart first",409,"mixed_restaurants")
            db.execute("""INSERT INTO cart_items(user_id,dish_id,quantity) VALUES (?,?,?)
                       ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=excluded.quantity""",
                       (uid,change.dish_id,quantity))
        count=db.execute("SELECT COUNT(*) AS n FROM cart_items WHERE user_id=?",(uid,)).fetchone()["n"]
        if count==0: constraints=Constraints()
        db.execute("UPDATE users SET cart_version=cart_version+1,cart_constraints=? WHERE id=?",
                   (constraints.model_dump_json(),uid))
        return cart_details(db,lock_user(db,uid),validate=True)

def preview_order(uid):
    with database(write=True) as db:
        user=lock_user(db,uid)
        cart=cart_details(db,user,validate=True)
        if not cart.items: raise CommerceError("Your cart is empty",422,"empty_cart")
        cid=secrets.token_urlsafe(24)
        expires=time.time()+CONFIRMATION_TTL
        db.execute("UPDATE confirmations SET used=1 WHERE user_id=? AND used=0",(uid,))
        db.execute("INSERT INTO confirmations VALUES (?,?,?,?,?,0)",
                   (cid,uid,cart.version,cart.model_dump_json(),expires))
        return Preview(confirmation_id=cid,expires_at=expires,cart=cart,
             address=profile_of(user).address,city=profile_of(user).city,
             requires_budget_override=cart.over_budget,requires_high_value_confirmation=cart.high_value,
             message="Please confirm your cart before placing the order.")

def status_for(row):
    if row["cancelled"]: return "CANCELLED"
    stages=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
    return stages[min(4,max(0,int((time.time()-row["created_at"])/STAGE_SECONDS)))]

def order_view(row):
    snapshot=json.loads(row["snapshot"])
    return Order(id=row["id"],status=status_for(row),created_at=row["created_at"],
                 cart=Cart.model_validate(snapshot["cart"]),address=snapshot["address"],city=snapshot["city"])

def place_order(uid,request:PlaceOrder):
    with database(write=True) as db:
        user=lock_user(db,uid)
        row=db.execute("SELECT * FROM confirmations WHERE id=? AND user_id=?",
                       (request.confirmation_id,uid)).fetchone()
        if not row or row["used"] or row["expires_at"]<=time.time():
            raise CommerceError("Confirmation is invalid, expired or already used. Preview again.",409,"invalid_confirmation")
        cart=cart_details(db,user,validate=True)
        if not cart.items or cart.version!=row["cart_version"] or cart.model_dump()!=json.loads(row["snapshot"]):
            raise CommerceError("Your cart changed. Preview it again.",409,"stale_confirmation")
        if cart.over_budget and not request.confirm_over_budget:
            raise CommerceError(f"Your total exceeds your ₹{cart.budget} default budget. Ask for explicit permission.",409,"budget_confirmation_required")
        if cart.high_value and not request.confirm_high_value:
            raise CommerceError("Orders above ₹2,000 need an additional explicit confirmation.",409,"high_value_confirmation_required")
        oid="O"+uuid.uuid4().hex[:12].upper()
        p=profile_of(user)
        snapshot=json.dumps({"cart":cart.model_dump(),"address":p.address,"city":p.city})
        db.execute("UPDATE confirmations SET used=1 WHERE id=?",(row["id"],))
        db.execute("INSERT INTO orders VALUES (?,?,?,?,?,0)",(oid,uid,row["id"],snapshot,time.time()))
        db.execute("DELETE FROM cart_items WHERE user_id=?",(uid,))
        db.execute("UPDATE users SET cart_version=cart_version+1,cart_constraints='{}' WHERE id=?",(uid,))
        return order_view(db.execute("SELECT * FROM orders WHERE id=?",(oid,)).fetchone())

def track_order(uid,order_id):
    with database() as db:
        row=db.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(order_id,uid)).fetchone()
        if not row: raise CommerceError("Order not found",404,"order_not_found")
        return order_view(row)

def orders(uid):
    with database() as db:
        rows=db.execute("SELECT * FROM orders WHERE user_id=? ORDER BY created_at DESC",(uid,)).fetchall()
        return [order_view(row) for row in rows]

def cancel_order(uid,order_id):
    with database(write=True) as db:
        lock_user(db,uid)
        row=db.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(order_id,uid)).fetchone()
        if not row: raise CommerceError("Order not found",404,"order_not_found")
        if status_for(row) not in ("PLACED","ACCEPTED","CANCELLED"):
            raise CommerceError("The kitchen has started preparing your order; it can no longer be cancelled.",409,"cannot_cancel")
        db.execute("UPDATE orders SET cancelled=1 WHERE id=?",(order_id,))
        return order_view(db.execute("SELECT * FROM orders WHERE id=?",(order_id,)).fetchone())
