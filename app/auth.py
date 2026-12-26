"""Opaque bearer tokens: hashes at rest, independent of user-provided profile."""
import hashlib
import secrets
import time
import uuid
import hmac
import json
from .db import database
from .schemas import Profile

class CommerceError(Exception):
    def __init__(self, message, status=400, code="invalid_request"):
        super().__init__(message)
        self.status = status
        self.code = code

def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()

def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8,p=1)
    return salt + ":" + digest.hex()

def issue_token(db, user_id):
    token = secrets.token_urlsafe(32)
    db.execute("INSERT INTO tokens VALUES (?,?,?)", (token_hash(token), user_id,time.time()+7*86400))
    return token

def create_user(profile: Profile, name="Test user", email=None, password=None):
    uid=uuid.uuid4().hex
    email = email.strip().lower() if email else uid+"@eval.invalid"
    hashed = password_hash(password) if password else None
    with database(write=True) as db:
        inserted=db.execute("INSERT INTO users(id,email,password_hash,name,profile) VALUES (?,?,?,?,?) ON CONFLICT(email) DO NOTHING",
                            (uid,email,hashed,name,profile.model_dump_json()))
        if inserted.rowcount!=1:
            raise CommerceError("Email is already registered",409,"email_exists")
        token=issue_token(db,uid)
    return {"token":token,"user":{"id":uid,"name":name,"email":email,"profile":profile.model_dump()}}

def login(email,password):
    with database(write=True) as db:
        user=db.execute("SELECT * FROM users WHERE email=?",(email.strip().lower(),)).fetchone()
        stored=user["password_hash"] if user else None
        salt=stored.split(":")[0] if stored else "0"*32
        candidate=password_hash(password,salt)
        if not stored or not hmac.compare_digest(stored,candidate):
            raise CommerceError("Incorrect email or password",401,"invalid_credentials")
        return {"token":issue_token(db,user["id"]),"user":{
            "id":user["id"],"name":user["name"],"email":user["email"],"profile":json.loads(user["profile"])}}

def resolve_token(token):
    if not token or len(token)>256:
        return None
    with database() as db:
        row=db.execute("SELECT user_id,expires_at FROM tokens WHERE token_hash=? AND expires_at>?",
                       (token_hash(token),time.time())).fetchone()
        return dict(row) if row else None

def require_token(token):
    row=resolve_token(token)
    if not row:
        raise CommerceError("A valid bearer token is required",401,"unauthorized")
    return row["user_id"]
