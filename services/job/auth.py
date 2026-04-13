"""
JWT authentication for the Job Service.
Supports both recruiter tokens (role=recruiter) and member tokens (role=member).

Recruiter tokens are issued by /recruiters/login on this service.
Member tokens issued by the Profile Service are accepted for read operations.
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

_ENV = os.getenv("ENVIRONMENT", "development")

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60


# Shared secret — must match the Profile Service's JWT_SECRET_KEY so tokens
# issued by either service are mutually accepted.
def _get_jwt_secret_key() -> str:
    key = os.getenv("JWT_SECRET_KEY")
    if not key and _ENV == "production":
        raise RuntimeError(
            "JWT_SECRET_KEY must be set in production. "
            'Generate: python -c "import secrets; print(secrets.token_urlsafe(64))"'
        )
    return key or "dev-secret-DO-NOT-USE-IN-PRODUCTION"


JWT_SECRET_KEY = _get_jwt_secret_key()

security = HTTPBearer()
security_optional = HTTPBearer(auto_error=False)


def create_access_token(data: dict) -> str:
    """Create a signed JWT. Caller must include 'sub' and 'role' claims."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode["exp"] = expire
    return jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=ALGORITHM)


def _decode_token(token: str) -> Tuple[str, str]:
    """
    Decode and validate a JWT.
    Returns (subject_id, role).
    role defaults to 'member' if not present in the token (backward-compatible
    with Profile Service tokens that don't include role).
    Raises HTTPException 401 on failure.
    """
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[ALGORITHM])
        sub: Optional[str] = payload.get("sub")
        if not sub:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token: missing subject",
            )
        role: str = payload.get("role", "member")
        return sub, role
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> Tuple[str, str]:
    """Dependency: returns (user_id, role). Any valid token accepted."""
    return _decode_token(credentials.credentials)


def get_current_recruiter(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> str:
    """Dependency: returns recruiter_id. Rejects non-recruiter tokens."""
    user_id, role = _decode_token(credentials.credentials)
    if role != "recruiter":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Recruiter account required for this action",
        )
    return user_id


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_optional),
) -> Optional[Tuple[str, str]]:
    """Dependency: returns (user_id, role) if token present, else None."""
    if credentials is None:
        return None
    return _decode_token(credentials.credentials)
