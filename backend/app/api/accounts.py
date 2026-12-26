from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from ..config import get_settings
from ..errors import DomainError
from ..schemas import AddressIn, AddressOut, AuthOut, EvalTokenIn, LoginIn, PreferencesIn, ProfileIn, RegisterIn, TokenOut, UserOut
from ..services import users
from .deps import Creds, CurrentUser, Db, auth_limit, eval_limit

router = APIRouter(prefix="/api", tags=["accounts"])


@router.post("/auth/register", response_model=AuthOut, status_code=201, dependencies=[Depends(auth_limit)])
def register(body: RegisterIn, db: Db):
    user = users.create_user(db, email=body.email, password=body.password, full_name=body.full_name, city=body.city)
    token, row = users.issue_token(db, user)
    return AuthOut(token=token, expires_at=row.expires_at, user=UserOut.of(user))


@router.post("/auth/login", response_model=AuthOut, dependencies=[Depends(auth_limit)])
def login(body: LoginIn, db: Db):
    user = users.authenticate(db, body.email, body.password)
    token, row = users.issue_token(db, user)
    return AuthOut(token=token, expires_at=row.expires_at, user=UserOut.of(user))


@router.post("/auth/logout", status_code=204)
def logout(user: CurrentUser, creds: Creds, db: Db):
    users.revoke_token(db, creds.credentials)


@router.post("/auth/mcp-token", response_model=TokenOut, status_code=201, dependencies=[Depends(auth_limit)])
def mcp_token(user: CurrentUser, db: Db):
    """A separate token for an MCP client, so signing out of the website does not disconnect it."""
    token, row = users.issue_token(db, user, "mcp")
    return TokenOut(token=token, expires_at=row.expires_at)


@router.post("/eval/token", dependencies=[Depends(eval_limit)])
def eval_token(body: EvalTokenIn, db: Db) -> dict[str, str]:
    """Evaluator entry point: creates a fresh user with this profile and returns a bearer token for REST and MCP."""
    if not get_settings().eval_token_enabled:
        raise DomainError("DISABLED", "Evaluator tokens are turned off on this server.", 403)
    _, token = users.create_eval_user(db, diet=body.diet, allergens=body.allergens, city=body.city, budget=body.budget)
    return {"token": token}


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return UserOut.of(user)


@router.get("/me/taste")
def my_taste(user: CurrentUser, db: Db) -> dict:
    """What Genie has picked up from this customer's own orders. Shown on the Preferences page so nothing is learned in secret."""
    return users.taste(db, user)


@router.patch("/me", response_model=UserOut)
def patch_me(body: ProfileIn, user: CurrentUser, db: Db):
    return UserOut.of(users.update_profile(db, user, body.model_dump(exclude_unset=True)))


@router.put("/me/preferences", response_model=UserOut)
def put_preferences(body: PreferencesIn, user: CurrentUser, db: Db):
    return UserOut.of(users.update_preferences(db, user, body.model_dump(exclude_unset=True)))


@router.post("/me/addresses", response_model=AddressOut, status_code=201)
def create_address(body: AddressIn, user: CurrentUser, db: Db):
    return AddressOut.of(users.add_address(db, user, body.model_dump()))


@router.put("/me/addresses/{address_id}", response_model=UserOut)
def edit_address(address_id: uuid.UUID, body: AddressIn, user: CurrentUser, db: Db):
    users.edit_address(db, user, users.get_address(user, address_id), body.model_dump())
    return UserOut.of(user)


@router.post("/me/addresses/{address_id}/default", response_model=UserOut)
def default_address(address_id: uuid.UUID, user: CurrentUser, db: Db):
    a = users.get_address(user, address_id)
    users.make_default(db, user, a)
    user.profile.city = a.city
    return UserOut.of(user)


@router.delete("/me/addresses/{address_id}", status_code=204)
def remove_address(address_id: uuid.UUID, user: CurrentUser, db: Db):
    users.delete_address(db, user, address_id)
