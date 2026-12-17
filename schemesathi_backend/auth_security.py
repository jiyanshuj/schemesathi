"""
Clerk Authentication Security & JWT Verification for SchemeSathi.

Validates Clerk session JWTs and securely derives clerk_user_id from the verified token.
Never trusts user IDs provided directly in request bodies or query parameters.
"""

from __future__ import annotations

import hashlib
import re
import os
from fastapi import Header
from typing import Any, Dict, Optional
import jwt
from jwt import PyJWKClient
from fastapi import Depends, HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field



# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
CLERK_ISSUER = os.getenv("CLERK_ISSUER", "").strip().rstrip("/")
CLERK_AUDIENCE = os.getenv("CLERK_AUDIENCE") or None
CLERK_PEM_PUBLIC_KEY = os.getenv("CLERK_PEM_PUBLIC_KEY", "").strip()
_jwk_client = (PyJWKClient(f"{CLERK_ISSUER}/.well-known/jwks.json", cache_keys=True,
                            max_cached_keys=10, timeout=5)
               if CLERK_ISSUER.startswith("https://") else None)

security_bearer = HTTPBearer(auto_error=False)


# --------------------------------------------------------------------------- #
# Verified User Model
# --------------------------------------------------------------------------- #
class ClerkUser(BaseModel):
    clerk_user_id: str = Field(description="Verified Clerk user ID derived from JWT sub claim")
    email: Optional[str] = None
    claims: Dict[str, Any] = Field(default_factory=dict)
    is_authenticated: bool = True


# --------------------------------------------------------------------------- #
# JWT Verification Function
# --------------------------------------------------------------------------- #
def verify_clerk_jwt(token: str) -> Dict[str, Any]:
    """
    Verifies the Clerk session token using Clerk JWKS or public key.
    Extracts and returns the verified token claims.
    """
    if not token or not token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or empty Bearer token.",
        )

    # 2. Verify via Clerk JWKS
    if _jwk_client is not None:
        try:
            signing_key = _jwk_client.get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=CLERK_AUDIENCE,
                options={"verify_aud": bool(CLERK_AUDIENCE), "require": ["exp", "sub", "iss"]},
                issuer=CLERK_ISSUER if CLERK_ISSUER else None,
            )
            return payload
        except (jwt.PyJWTError, ValueError, TypeError):
            pass

    # 3. Verify via explicit PEM public key if provided
    if CLERK_ISSUER and CLERK_PEM_PUBLIC_KEY:
        try:
            formatted_key = CLERK_PEM_PUBLIC_KEY.replace("\\n", "\n")
            payload = jwt.decode(
                token,
                formatted_key,
                issuer=CLERK_ISSUER,
                algorithms=["RS256"],
                audience=CLERK_AUDIENCE,
                options={"verify_aud": bool(CLERK_AUDIENCE), "require": ["exp", "sub", "iss"]},
            )
            return payload
        except (jwt.PyJWTError, ValueError, TypeError):
            pass

    # If verification failed
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired Clerk session token",
    )


# --------------------------------------------------------------------------- #
# FastAPI Dependency
# --------------------------------------------------------------------------- #
def get_current_clerk_user(
    auth: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
) -> ClerkUser:
    """
    FastAPI dependency that enforces authentication.
    Derives and returns ClerkUser with clerk_user_id from the verified JWT.
    """
    if not auth or not auth.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header with Bearer token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    claims = verify_clerk_jwt(auth.credentials)
    sub = claims.get("sub")
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token does not contain a valid subject (sub) claim.",
        )

    # Derive email from common Clerk claim locations
    email = claims.get("email") or claims.get("email_address")
    if not email and "email_addresses" in claims and isinstance(claims["email_addresses"], list):
        if len(claims["email_addresses"]) > 0:
            email = claims["email_addresses"][0]

    return ClerkUser(
        clerk_user_id=str(sub),
        email=email if isinstance(email, str) and claims.get("email_verified") is True else None,
        claims=claims,
        is_authenticated=True,
    )


def get_optional_clerk_user(
    auth: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
    guest: Optional[str] = Header(None, alias="X-Guest-Token"),
    authorization: Optional[str] = Header(None),
) -> Optional[ClerkUser]:
    if auth:
        return get_current_clerk_user(auth)
    if authorization:
        raise HTTPException(401, "Invalid authorization header")
    if guest is None:
        return None
    if not re.fullmatch(r"[0-9a-f]{64}", guest):
        raise HTTPException(401, "Invalid guest session")
    # Only a one-way digest is stored. A public user id cannot act as a credential.
    return ClerkUser(clerk_user_id="guest_" + hashlib.sha256(guest.encode()).hexdigest(),
                     is_authenticated=False)


def require_owner(user: Optional[ClerkUser] = Depends(get_optional_clerk_user)) -> ClerkUser:
    if not user:
        raise HTTPException(401, "Sign in or start a guest session")
    return user


def require_reviewer(user: ClerkUser = Depends(get_current_clerk_user)) -> ClerkUser:
    ids = {uid.strip() for uid in os.getenv("REVIEWER_CLERK_IDS", "").split(",") if uid.strip()}
    if user.clerk_user_id not in ids:
        raise HTTPException(403, "Reviewer access required")
    return user
