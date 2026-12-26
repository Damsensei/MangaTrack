"""Routes v3 « application autonome » : corrections du catalogue, connecteurs, exemplaires,
commandes et réception, budget et plan d'achat. Logique métier dans les modules dédiés."""
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from . import auth, bnf, connectors, db, enrich, library, migrations, overrides, purchases, reading, stats, updates

router = APIRouter()
Auth = [Depends(auth.require_user)]


def _guard(callable_, *args, **kwargs):
    try:
        return callable_(*args, **kwargs)
    except connectors.ConnectorDisabled as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


# ---- corrections manuelles ---------------------------------------------------------------
class FieldInput(BaseModel):
    field: str = Field(min_length=1, max_length=40)
    value: Any = None


Entity = Literal["series", "edition", "volume"]


@router.put("/api/catalog/{entity}/{entity_id}", dependencies=Auth)
def correct(entity: Entity, entity_id: str, values: FieldInput):
    return _guard(overrides.set_field, entity, entity_id, values.field, values.value)


@router.delete("/api/catalog/{entity}/{entity_id}/corrections", dependencies=Auth)
def uncorrect(entity: Entity, entity_id: str, field: Optional[str] = None):
    return _guard(overrides.clear, entity, entity_id, field)


@router.get("/api/system/schema", dependencies=Auth)
def schema_state():
    with db.session() as connection:
        return {"version": migrations.current_version(connection), "latest": migrations.LATEST,
                "inventory": migrations.inventory(connection)}


# ---- mises à jour (GitHub, lecture seule) ---------------------------------------------------
@router.get("/api/system/update", dependencies=Auth)
def update_state():
    """Version courante et dernière version publiée ; GitHub relu au plus une fois par 24 h."""
    return updates.check()


@router.post("/api/system/update/check", dependencies=Auth)
def update_check_now():
    return _guard(updates.check, force=True)


# ---- connecteurs -------------------------------------------------------------------------
class ConnectorInput(BaseModel):
    enabled: bool


@router.get("/api/connectors", dependencies=Auth)
def connector_list():
    return connectors.listing()


@router.put("/api/connectors/{connector_id}", dependencies=Auth)
def connector_toggle(connector_id: str, values: ConnectorInput):
    return _guard(connectors.set_enabled, connector_id, values.enabled)


# ---- exemplaires ---------------------------------------------------------------------------
class CopyInput(BaseModel):
    volume_id: str = Field(min_length=1, max_length=80)
    condition: Optional[str] = Field(default=None, max_length=40)
    location: Optional[str] = Field(default=None, max_length=120)
    paid_price: Optional[float] = Field(default=None, ge=0, le=100000)
    purchase_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    shop: Optional[str] = Field(default=None, max_length=100)
    special: Optional[str] = Field(default=None, max_length=200)
    note: Optional[str] = Field(default=None, max_length=2000)
    status: Literal["possede", "a_vendre", "vendu"] = "possede"
    sold_price: Optional[float] = Field(default=None, ge=0, le=100000)
    sold_at: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class CopyPatch(BaseModel):
    condition: Optional[str] = Field(default=None, max_length=40)
    location: Optional[str] = Field(default=None, max_length=120)
    paid_price: Optional[float] = Field(default=None, ge=0, le=100000)
    purchase_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    shop: Optional[str] = Field(default=None, max_length=100)
    special: Optional[str] = Field(default=None, max_length=200)
    note: Optional[str] = Field(default=None, max_length=2000)
    status: Optional[Literal["possede", "a_vendre", "vendu"]] = None
    sold_price: Optional[float] = Field(default=None, ge=0, le=100000)
    sold_at: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


@router.get("/api/volumes/{volume_id}/copies", dependencies=Auth)
def copy_list(volume_id: str):
    return purchases.copies(volume_id)


@router.post("/api/copies", dependencies=Auth, status_code=201)
def copy_add(values: CopyInput):
    return _guard(purchases.add_copy, **values.model_dump())


@router.patch("/api/copies/{copy_id}", dependencies=Auth)
def copy_update(copy_id: int, values: CopyPatch):
    return _guard(purchases.update_copy, copy_id, values.model_dump(exclude_unset=True))


@router.delete("/api/copies/{copy_id}", dependencies=Auth)
def copy_delete(copy_id: int):
    return _guard(purchases.delete_copy, copy_id)


# ---- édition locale d'une série existante -------------------------------------------------
class EditionInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    publisher: str = Field(default="", max_length=120)
    released: int = Field(default=1, ge=0, le=2000)
    total: Optional[int] = Field(default=None, ge=0, le=2000)
    owned: str = Field(default="", max_length=500)
    status: Literal["en_cours", "terminee", "arret"] = "en_cours"


@router.post("/api/series/{series_id}/editions", dependencies=Auth, status_code=201)
def edition_add(series_id: str, values: EditionInput):
    return _guard(library.add_edition, series_id, **values.model_dump())


class RangeInput(BaseModel):
    numbers: str = Field(min_length=1, max_length=500)
    owned: bool = True


@router.post("/api/editions/{edition_id}/owned-range", dependencies=Auth)
def edition_owned_range(edition_id: str, values: RangeInput):
    return _guard(library.set_owned_range, edition_id, values.numbers, values.owned)


@router.get("/api/discover/{anilist_id}", dependencies=Auth)
def discover_sheet(anilist_id: int):
    return _guard(enrich.discover, anilist_id)


PERIOD = r"^\d{4}-\d{2}(-\d{2})?$"


@router.get("/api/stats", dependencies=Auth)
def detailed_stats(start: Optional[str] = Query(default=None, alias="from", pattern=PERIOD),
                   end: Optional[str] = Query(default=None, alias="to", pattern=PERIOD),
                   publisher: Optional[str] = Query(default=None, max_length=120),
                   kind: Optional[str] = Query(default=None, max_length=120),
                   series: Optional[str] = Query(default=None, max_length=80),
                   demographic: Optional[str] = Query(default=None, max_length=20)):
    """Statistiques filtrables (période, éditeur, genre, série, démographie) ; finances = registre."""
    return _guard(stats.overview, start, end, publisher, kind, series, demographic)


# ---- prix éditeur officiels (BnF) -------------------------------------------------------------
class OfficialRefreshInput(BaseModel):
    force: bool = False


@router.get("/api/prices/official/status", dependencies=Auth)
def official_status():
    return bnf.status()


@router.post("/api/prices/official/refresh", dependencies=Auth, status_code=202)
def official_refresh(values: OfficialRefreshInput = OfficialRefreshInput()):
    """Relève en tâche de fond le prix éditeur (BnF) des tomes de la collection ; 409 si inactif ou déjà en cours."""
    try:
        return _guard(bnf.start, values.force)
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


# ---- lecture ---------------------------------------------------------------------------------
class ReadInput(BaseModel):
    read: bool = True
    read_at: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class QueueOrderInput(BaseModel):
    edition_ids: list[str] = Field(max_length=2000)


@router.get("/api/reading", dependencies=Auth)
def reading_overview():
    return reading.overview()


@router.post("/api/volumes/{volume_id}/read", dependencies=Auth)
def volume_read(volume_id: str, values: ReadInput):
    return _guard(reading.set_read, volume_id, values.read, values.read_at)


@router.post("/api/volumes/{volume_id}/read-until", dependencies=Auth)
def volume_read_until(volume_id: str, values: ReadInput):
    return _guard(reading.set_read_until, volume_id, values.read)


@router.post("/api/reading/queue/{edition_id}", dependencies=Auth, status_code=201)
def reading_queue_add(edition_id: str):
    return _guard(reading.queue_add, edition_id)


@router.delete("/api/reading/queue/{edition_id}", dependencies=Auth)
def reading_queue_remove(edition_id: str):
    return reading.queue_remove(edition_id)


@router.put("/api/reading/queue", dependencies=Auth)
def reading_queue_order(values: QueueOrderInput):
    return reading.queue_order(values.edition_ids)


# ---- coffrets ------------------------------------------------------------------------------
class BoxInput(BaseModel):
    edition_id: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=200)
    numbers: str = Field(default="", max_length=200)
    isbn: Optional[str] = Field(default=None, max_length=20)
    price: Optional[float] = Field(default=None, ge=0, le=100000)
    release_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    owned: bool = False
    paid_price: Optional[float] = Field(default=None, ge=0, le=100000)  # somme payée (registre), ≠ prix public
    purchase_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    shop: Optional[str] = Field(default=None, max_length=100)


class OwnedInput(BaseModel):
    owned: bool
    paid_price: Optional[float] = Field(default=None, ge=0, le=100000)
    purchase_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    shop: Optional[str] = Field(default=None, max_length=100)


@router.get("/api/boxes", dependencies=Auth)
def box_list():
    return purchases.boxes()


@router.post("/api/boxes", dependencies=Auth, status_code=201)
def box_add(values: BoxInput):
    return _guard(purchases.create_box, **values.model_dump())


@router.put("/api/boxes/{box_id}/owned", dependencies=Auth)
def box_owned(box_id: str, values: OwnedInput):
    return _guard(purchases.set_box_owned, box_id, values.owned, values.paid_price, values.purchase_date, values.shop)


# ---- commandes, réception, remboursement ----------------------------------------------------
class OrderInput(BaseModel):
    ordered_at: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    price: Optional[float] = Field(default=None, ge=0, le=100000)
    shipping: Optional[float] = Field(default=None, ge=0, le=10000)
    shop: Optional[str] = Field(default=None, max_length=100)
    order_ref: Optional[str] = Field(default=None, max_length=100)
    condition: Optional[Literal["neuf", "occasion"]] = None


class ReceiveInput(BaseModel):
    received_at: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    price: Optional[float] = Field(default=None, ge=0, le=100000)


class RefundInput(BaseModel):
    amount: float = Field(ge=0, le=100000)
    refunded_at: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")  # date du crédit (défaut : aujourd'hui)


class TargetInput(BaseModel):
    target_price: Optional[float] = Field(default=None, ge=0, le=100000)


@router.post("/api/todos/{todo_id}/order", dependencies=Auth)
def todo_order(todo_id: int, values: OrderInput):
    return _guard(purchases.order, todo_id, **values.model_dump())


@router.post("/api/todos/{todo_id}/receive", dependencies=Auth)
def todo_receive(todo_id: int, values: ReceiveInput):
    return _guard(purchases.receive, todo_id, **values.model_dump())


@router.post("/api/todos/{todo_id}/cancel", dependencies=Auth)
def todo_cancel(todo_id: int):
    return _guard(purchases.cancel, todo_id)


@router.post("/api/todos/{todo_id}/refund", dependencies=Auth)
def todo_refund(todo_id: int, values: RefundInput):
    return _guard(purchases.refund, todo_id, values.amount, values.refunded_at)


@router.put("/api/todos/{todo_id}/target", dependencies=Auth)
def todo_target(todo_id: int, values: TargetInput):
    return _guard(purchases.set_target, todo_id, values.target_price)


# ---- budget et plan d'achat -------------------------------------------------------------------
class BudgetInput(BaseModel):
    period: Literal["mensuel", "annuel", "exceptionnel"]
    amount: float = Field(ge=0, le=1000000)
    scope: Literal["global", "series"] = "global"
    scope_id: Optional[str] = Field(default=None, max_length=80)
    label: Optional[str] = Field(default=None, max_length=100)
    carry_over: bool = False
    strict: bool = False


class PlanInput(BaseModel):
    budget: Optional[float] = Field(default=None, ge=0, le=1000000)
    strategy: Literal["equilibre", "sorties", "completer", "economies"] = "equilibre"
    include_shipping: bool = True
    cart: list[str] = Field(default_factory=list, max_length=5000)


@router.get("/api/budget/overview", dependencies=Auth)
def budget_overview(month: Optional[str] = None):
    return _guard(purchases.overview, month)


@router.get("/api/budgets", dependencies=Auth)
def budget_list():
    return purchases.budgets()


@router.post("/api/budgets", dependencies=Auth, status_code=201)
def budget_add(values: BudgetInput):
    return _guard(purchases.add_budget, **values.model_dump())


@router.delete("/api/budgets/{budget_id}", dependencies=Auth)
def budget_delete(budget_id: int):
    return _guard(purchases.delete_budget, budget_id)


@router.post("/api/plan", dependencies=Auth)
def purchase_plan(values: PlanInput):
    return _guard(purchases.plan, **values.model_dump())
