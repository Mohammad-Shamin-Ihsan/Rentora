from fastapi import HTTPException, Security, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from jose import JWTError
from app.utils.auth_utils import decode_token
from app.database import get_db
from app.models import Profile

security = HTTPBearer()

def profile_to_dict(profile: Profile) -> dict:
    return {
        "id":            profile.id,
        "full_name":     profile.full_name,
        "email":         profile.email,
        "password_hash": profile.password_hash,
        "role":          profile.role,
        "phone_number":  profile.phone_number,
        "created_at":    profile.created_at,
    }


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(security),
    db: Session = Depends(get_db)
):
    token = credentials.credentials
    try:
        payload = decode_token(token)
        user_id: str = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=401,
                detail="Invalid token payload"
            )
    except JWTError:
        raise HTTPException(
            status_code=401,
            detail="Could not validate token"
        )

    profile = db.get(Profile, user_id)

    if not profile:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    return profile_to_dict(profile)


def require_role(*roles: str):
    async def role_checker(
        current_user: dict = Depends(get_current_user)
    ):
        if current_user.get("role") not in roles:
            raise HTTPException(
                status_code=403,
                detail=f"Access denied. Required role: {roles}"
            )
        return current_user
    return role_checker