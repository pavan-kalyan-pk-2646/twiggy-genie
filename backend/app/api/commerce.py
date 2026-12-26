from __future__ import annotations

import asyncio
import json
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .. import tools
from ..db import session_scope
from ..errors import DomainError
from ..models import User
from ..schemas import CartOut, Diet, DishOut, LimitsOut, MenuOut, OrderOut, PreviewOut, RestaurantOut, SearchOut
from ..services import cart as cart_svc
from ..services import catalog, geo, orders
from ..services.guardrails import Constraints, effective_constraints
from ..services.users import delivery_address, measured_from, resolve_token
from .deps import Creds, CurrentUser, Db

router = APIRouter(prefix="/api", tags=["commerce"])
SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


class CuisineOut(BaseModel):
    name: str
    restaurants: int


@router.get("/cities")
def cities(db: Db) -> list[str]:
    return catalog.cities(db)


@router.get("/cuisines")
def cuisines(user: CurrentUser, db: Db, city: str | None = None) -> list[CuisineOut]:
    return [CuisineOut(name=n, restaurants=c) for n, c in catalog.cuisines_in_city(db, city or user.profile.city, user)]


@router.get("/public/featured")
def featured(db: Db, city: Annotated[str, Query(max_length=80)] = "Hyderabad") -> list[RestaurantOut]:
    """Top-rated restaurants for the signed-out landing page. No personal data involved."""
    from sqlalchemy import func, select
    from sqlalchemy.orm import selectinload
    from ..models import Restaurant
    rows = db.scalars(select(Restaurant).where(func.lower(Restaurant.city) == geo.canonical_city(city).lower(), catalog.listed(db))
                      .options(selectinload(Restaurant.cuisines)).order_by(Restaurant.rating.desc().nulls_last(), Restaurant.name).limit(40))
    return [RestaurantOut.of(r, None) for r in sorted(rows, key=lambda r: not catalog.is_open(r))[:6]]  # open ones first


class RestaurantQuery(BaseModel):
    """Search filters, shared by the public and the signed-in search."""
    q: str = Field("", max_length=120)
    cuisine: str | None = Field(None, max_length=60)
    diet: Diet | None = Field(None, description="Only dishes for this diet. It can tighten a saved profile, never loosen it.")
    pure_veg: bool = False
    max_price: Decimal | None = Field(None, gt=0, le=100000)
    min_price: Decimal | None = Field(None, gt=0, le=100000)
    min_rating: float | None = Field(None, ge=0, le=5)
    max_eta: int | None = Field(None, ge=5, le=240)
    open_only: bool = False
    sort: Literal["relevance", "rating", "eta", "price"] = "relevance"
    limit: int = Field(60, ge=1, le=150)

    def run(self, db, user: User | None, city: str, c: Constraints, dishes: int = 3) -> SearchOut:
        hits = catalog.search(db, user, catalog.SearchFilters(
            query=self.q, cuisine=self.cuisine, city=city, veg_only=self.pure_veg, min_price=self.min_price, max_price=self.max_price,
            min_rating=self.min_rating, max_eta_minutes=self.max_eta, include_closed=not self.open_only,
            require_dishes=self.diet is not None, sort=self.sort, limit=self.limit), c)
        addr = measured_from(user, city)
        return SearchOut(count=len(hits), city=city, limits_applied=LimitsOut(**c.as_dict()),
                         restaurants=[RestaurantOut.of(h.restaurant, addr, h, c, dishes) for h in hits])


class PublicQuery(RestaurantQuery):
    city: str = Field("Hyderabad", max_length=80)


@router.get("/public/restaurants")
def public_restaurants(f: Annotated[PublicQuery, Query()], db: Db) -> SearchOut:
    """The same search for signed-out visitors. There is no profile, so only the filters in the request apply."""
    return f.run(db, None, geo.canonical_city(f.city), Constraints(diet=f.diet or "nonveg"))


@router.get("/public/cuisines")
def public_cuisines(db: Db, city: Annotated[str, Query(max_length=80)] = "Hyderabad") -> list[CuisineOut]:
    return [CuisineOut(name=n, restaurants=c) for n, c in catalog.cuisines_in_city(db, city)]


@router.get("/restaurants")
def list_restaurants(f: Annotated[RestaurantQuery, Query()], user: CurrentUser, db: Db) -> SearchOut:
    return f.run(db, user, user.profile.city, effective_constraints(user, diet=f.diet))


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuOut)
def menu(restaurant_id: str, user: CurrentUser, db: Db, include_unsafe: bool = True):
    return tools.get_menu(db, user, tools.GetMenuIn(restaurant_id=restaurant_id, include_unsafe=include_unsafe))


@router.get("/dishes/{dish_id}", response_model=DishOut)
def dish(dish_id: str, user: CurrentUser, db: Db):
    d = catalog.get_dish(db, dish_id)
    return DishOut.of(d, d.restaurant, delivery_address(user), effective_constraints(user))


@router.get("/cart", response_model=CartOut)
def get_cart(user: CurrentUser, db: Db):
    return tools.view_cart(db, user, tools.NoArgs())


@router.post("/cart/items", response_model=CartOut)
def add_item(body: tools.AddToCartIn, user: CurrentUser, db: Db):
    return tools.add_to_cart(db, user, body)


@router.delete("/cart/items/{dish_id}", response_model=CartOut)
def remove_item(dish_id: str, user: CurrentUser, db: Db, options: Annotated[list[str] | None, Query()] = None):
    return tools.add_to_cart(db, user, tools.AddToCartIn(dish_id=dish_id, quantity=0, mode="set", options=options))


@router.delete("/cart", response_model=CartOut)
def clear_cart(user: CurrentUser, db: Db):
    return CartOut.of(cart_svc.quote(user, cart_svc.clear(db, user)))


@router.post("/orders/preview", response_model=PreviewOut)
def preview(user: CurrentUser, db: Db):
    return tools.preview_order(db, user, tools.NoArgs())


@router.post("/orders", response_model=OrderOut, status_code=201)
def place(body: tools.PlaceOrderIn, user: CurrentUser, db: Db):
    return tools.place_order(db, user, body)


@router.get("/orders", response_model=list[OrderOut])
def order_history(user: CurrentUser, db: Db, active: bool = False):
    return [OrderOut.of(orders.tracking(o)) for o in orders.list_orders(db, user, active_only=active)]


@router.get("/orders/{order_id}", response_model=OrderOut)
def order(order_id: str, user: CurrentUser, db: Db):
    return tools.track_order(db, user, tools.OrderRefIn(order_id=order_id))


class PayIn(BaseModel):
    method: Literal["upi", "card", "netbanking", "wallet"]


@router.post("/orders/{order_id}/payment", response_model=OrderOut)
def pay(order_id: str, body: PayIn, user: CurrentUser, db: Db):
    """The website's demo payment. Records the method only: no details are taken and nothing is charged."""
    return OrderOut.of(orders.pay(db, user, order_id, body.method))


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel(order_id: str, user: CurrentUser, db: Db):
    return tools.cancel_order(db, user, tools.CancelOrderIn(order_id=order_id))


@router.get("/orders/{order_id}/stream")
async def order_stream(order_id: str, request: Request, creds: Creds):
    """Server-Sent Events. Sends the order whenever it changes, and ends at a final status."""
    raw = creds.credentials if creds else None

    def read() -> OrderOut:
        # Re-checks the token on every tick, so a revoked token stops the stream.
        with session_scope() as s:
            found = resolve_token(s, raw)
            if not found:
                raise DomainError("UNAUTHENTICATED", "Sign in to continue.", 401)
            user: User = found[0]
            return tools.track_order(s, user, tools.OrderRefIn(order_id=order_id))

    first = await run_in_threadpool(read)  # auth and ownership failures become normal HTTP errors

    async def events():
        current = first
        while True:
            yield f"event: order\ndata: {current.model_dump_json()}\n\n"
            if current.status in ("DELIVERED", "CANCELLED") or await request.is_disconnected():
                return
            await asyncio.sleep(1.5)
            try:
                current = await run_in_threadpool(read)
            except DomainError as e:
                yield f"event: error\ndata: {json.dumps(e.as_dict())}\n\n"
                return

    return StreamingResponse(events(), media_type="text/event-stream", headers=SSE_HEADERS)
