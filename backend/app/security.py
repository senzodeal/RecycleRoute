import os
from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
from passlib.context import CryptContext

SECRET=os.getenv("JWT_SECRET","change-me")
ALGO="HS256"
pwd=CryptContext(schemes=["bcrypt"],deprecated="auto")

def hash_password(password:str)->str:
    return pwd.hash(password)

def verify_password(password:str, hashed:str)->bool:
    return pwd.verify(password,hashed)

def create_token(sub:str, role:str, minutes:int=720)->str:
    exp=datetime.now(timezone.utc)+timedelta(minutes=minutes)
    return jwt.encode({"sub":sub,"role":role,"exp":exp},SECRET,algorithm=ALGO)

def decode_token(token:str):
    try:
        return jwt.decode(token,SECRET,algorithms=[ALGO])
    except JWTError:
        return None
