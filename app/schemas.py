"""Shared REST and MCP validation models."""
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
CITIES = {
    "Bengaluru": (12.9716, 77.5946), "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090), "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707), "Pune": (18.5204, 73.8567),
}
ALLERGENS = {"peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"}
ALIASES = {
    "peanuts":"peanut", "groundnut":"peanut", "groundnuts":"peanut",
    "tree nuts":"tree_nut","tree nut":"tree_nut","tree_nuts":"tree_nut",
    "nuts":"tree_nut", "milk":"dairy","milk products":"dairy","lactose":"dairy",
    "wheat":"gluten","soya":"soy","eggs":"egg","prawns":"shellfish",
    "shrimp":"shellfish","crab":"shellfish","cashew":"tree_nut","almond":"tree_nut",
}
def normalize_allergens(values):
    result = set()
    for val in values or []:
        val = val.strip().lower().replace("-", "_")
        if val == "nuts":
            result.update(("peanut", "tree_nut"))
        else:
            result.add(ALIASES.get(val, val))
    return sorted(result)

class Profile(BaseModel):
    diet: Diet = "veg"
    allergens: list[str] = Field(default_factory=list, max_length=30)
    city: str="Chennai"
    budget: int=Field(default=500, ge=1, le=100000)
    address: str=Field(default="", max_length=300)
    lat: float|None=Field(default=None,ge=-90,le=90)
    lng: float|None=Field(default=None,ge=-180,le=180)

    @field_validator("city")
    @classmethod
    def city_is_supported(cls, value):
        value = value.strip().title()
        if value == "Bangalore":
            value = "Bengaluru"
        if value not in CITIES:
            raise ValueError("Choose one of the six supported cities")
        return value

    @field_validator("allergens")
    @classmethod
    def clean_allergens(cls, value):
        return normalize_allergens(value)

    @model_validator(mode="after")
    def complete_coordinates(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Provide both latitude and longitude")
        if self.lat is not None:
            center = CITIES[self.city]
            if abs(self.lat-center[0]) > 0.6 or abs(self.lng-center[1]) > 0.6:
                raise ValueError("Coordinates must be within the selected city")
        return self

class Signup(BaseModel):
    email: str=Field(min_length=3,max_length=254,pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str=Field(min_length=8,max_length=128)
    name: str=Field(min_length=1,max_length=80)
    profile: Profile=Field(default_factory=Profile)

class Login(BaseModel):
    email: str=Field(max_length=254)
    password: str=Field(max_length=128)

class Filters(BaseModel):
    query: str|None=Field(default=None,max_length=120)
    city: str|None=None
    cuisine: str|None=None
    veg: bool|None=None
    diet: Diet|None=None
    max_price: int|None=Field(default=None,ge=1)
    min_rating: float|None=Field(default=None,ge=0,le=5)
    max_eta_minutes: int|None=Field(default=None,ge=1)
    exclude_allergens: list[str]=Field(default_factory=list,max_length=30)
    min_spice: int|None=Field(default=None,ge=0,le=5)
    max_spice: int|None=Field(default=None,ge=0,le=5)
    dish_name: str|None=Field(default=None,max_length=100)
    limit: int=Field(default=20,ge=1,le=100)

class Constraints(BaseModel):
    max_total: int|None=Field(default=None,ge=1,le=100000)
    diet: Diet|None=None
    exclude_allergens: list[str]=Field(default_factory=list,max_length=30)
    max_eta_minutes: int|None=Field(default=None,ge=1)
    min_spice: int|None=Field(default=None,ge=0,le=5)
    max_spice: int|None=Field(default=None,ge=0,le=5)

class CartChange(BaseModel):
    dish_id: str=Field(pattern=r"^D\d{4}$")
    quantity: int=Field(default=1, ge=0,le=50, strict=True)
    mode: Literal["add","set","remove"]="add"
    replace_dish_id: str|None=Field(default=None,pattern=r"^D\d{4}$")
    constraints: Constraints|None=None

    @model_validator(mode="after")
    def validate_add(self):
        if self.mode=="add" and self.quantity==0:
            raise ValueError("Use set/remove to remove an item; add requires positive quantity")
        return self

class PlaceOrder(BaseModel):
    confirmation_id: str=Field(min_length=12,max_length=100)
    confirm_over_budget: bool=False
    confirm_high_value: bool=False

class ChatRequest(BaseModel):
    message: str=Field(min_length=1,max_length=2000)
    confirmation_id: str|None=Field(default=None,min_length=12,max_length=100)

class Dish(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int

class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    lat: float
    lng: float
    is_open: bool
    open_hours: str
    price_band: int
    distance_km: float
    eta_minutes: int
    min_price: int
    matching_dishes: int
    sample_dishes: list[Dish]

class CartItem(Dish):
    quantity: int
    subtotal: int
    restaurant_name: str

class Cart(BaseModel):
    items: list[CartItem]
    total: int
    currency: str="INR"
    eta_minutes: int
    budget: int
    over_budget: bool
    high_value: bool
    version: int
    constraints: Constraints

class Preview(BaseModel):
    confirmation_id: str
    expires_at: float
    cart: Cart
    address: str
    city: str
    requires_budget_override: bool
    requires_high_value_confirmation: bool
    message: str

class Order(BaseModel):
    id: str
    status: Literal["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED","CANCELLED"]
    created_at: float
    cart: Cart
    address: str
    city: str

class RestaurantResults(BaseModel):
    restaurants: list[Restaurant]

class MenuResults(BaseModel):
    restaurant_id: str
    is_open: bool
    dishes: list[Dish]
