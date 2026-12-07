from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, EmailStr
from typing import Optional
from app.database import get_db
from app.models import Profile
from app.utils.auth_utils import create_access_token, hash_password, verify_password
from app.middleware.auth_middleware import get_current_user

router = APIRouter()

# ---------- Schemas ----------

class RegisterRequest(BaseModel):
    full_name: str
    email: EmailStr
    password: str
    role: str = "customer"  # "customer" or "seller"

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class UpdateProfileRequest(BaseModel):
    full_name:    Optional[str] = None
    phone_number: Optional[str] = None

# ---------- Endpoints ----------

@router.post("/register")
async def register(payload: RegisterRequest, db: Session = Depends(get_db)):

    # Validate role input
    allowed_roles = ["customer", "seller"]
    if payload.role not in allowed_roles:
        raise HTTPException(
            status_code=400,
            detail="Role must be either 'customer' or 'seller'"
        )

    # Check if email already exists
    existing = db.query(Profile).filter(Profile.email == payload.email).first()

    if existing:
        raise HTTPException(
            status_code=400,
            detail="An account with this email already exists"
        )

    # Insert new user (password hashed with bcrypt before it ever reaches the DB)
    new_profile = Profile(
        full_name=payload.full_name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(new_profile)
    db.commit()
    db.refresh(new_profile)

    user = {
        "id":         new_profile.id,
        "full_name":  new_profile.full_name,
        "email":      new_profile.email,
        "role":       new_profile.role,
        "created_at": new_profile.created_at,
    }
    token = create_access_token({"sub": str(user["id"])})

    return {
        "message":      "Account created successfully",
        "user":         user,
        "access_token": token,
        "token_type":   "bearer"
    }


@router.post("/login")
async def login(payload: LoginRequest, db: Session = Depends(get_db)):

    # Find user by email
    profile = db.query(Profile).filter(Profile.email == payload.email).first()

    # Email not found
    if not profile:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    # Check password against its bcrypt hash
    if not verify_password(payload.password, profile.password_hash):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    user = {
        "id":        profile.id,
        "full_name": profile.full_name,
        "email":     profile.email,
        "role":      profile.role,
    }

    token = create_access_token({"sub": str(user["id"])})

    return {
        "message":      "Login successful",
        "user":         user,
        "access_token": token,
        "token_type":   "bearer"
    }


@router.get("/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    current_user.pop("password_hash", None)
    return current_user


@router.patch("/me")
async def update_me(
    payload:      UpdateProfileRequest,
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}

    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")

    profile = db.get(Profile, current_user["id"])
    for field, value in updates.items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(profile)

    return {
        "id":           profile.id,
        "full_name":    profile.full_name,
        "email":        profile.email,
        "role":         profile.role,
        "phone_number": profile.phone_number,
        "created_at":   profile.created_at,
    }
