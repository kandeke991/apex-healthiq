"""Hypothetical daily stock ledger for one eligible packaged consumable."""

from dataclasses import asdict, dataclass
from math import isfinite
from numbers import Integral, Real

from .capacity_scenario import scenario_record
from .scenario import _consume


@dataclass(frozen=True)
class Delivery:
    day: int
    quantity: int


@dataclass(frozen=True)
class Procurement:
    horizon: int = 10
    inventory: int = 20
    daily_demand: int = 10
    lead_time: int = 4
    safety_stock: int = 10
    unit_cost: float = 3.25
    deliveries: tuple[Delivery, ...] = (Delivery(6, 10),)
    expiring_stock: int = 0
    expiry_day: int = 5
    planned_purchase: int | None = 100


@dataclass(frozen=True)
class Transfer:
    donor_inventory: int = 145
    donor_expiring: int = 95
    donor_demand: int = 5
    donor_reserve: int = 25
    expiry_day: int = 7
    dispatch_day: int = 0
    transit_days: int = 1
    quantity: int = 50
    transport_capacity: int = 50
    receiver_storage_capacity: int = 100
    handling_cost: float = 20.
    eligible: bool = True
    storage_compatible: bool = True
    transport_compatible: bool = True


FORMULAS = {
    "nominal coverage": "Opening on-hand units ÷ expected daily demand, when demand is positive",
    "reorder point": "Expected daily demand × lead time + safety stock",
    "recommended new order": "Smallest whole order arriving at lead time that covers demand from that day onward and leaves safety stock at horizon end",
    "potential excess": "max(0, proposed purchase − recommended new order), assuming identical delivery timing",
    "conditional new cost": "Recommended new units × unit cost + handling cost if a transfer is accepted",
    "inventory balance": "Opening inventory + received orders = fulfilled demand + expired stock + ending stock, across the modeled network",
}
UNITS = {"nominal_coverage_days": "days", "reorder_point": "units", "recommended_order": "units",
         "stockout_days": "days", "unmet_units": "units", "expired_units": "units", "transferred_units": "units",
         "potential_excess": "units", "conditional_cost": "USD"}
LIMITS = ("Hypothetical single-item, two-facility plan with constant daily demand and dated receipts. Missed demand is recorded as unmet; "
          "it is not backordered. Expiry is applied before demand on the expiry day. Orders and durable stock are assumed usable through the horizon. "
          "Safety stock is an end-of-horizon target. A transfer requires confirmed eligibility, transport and storage conditions "
          "and no loss of donor service or reserve. Costs cover new purchases and transfer handling only.")


def nonnegative(*values):
    if any(isinstance(v, bool) or not isinstance(v, Real) or not isfinite(v) or v < 0 for v in values):
        raise ValueError("Use finite nonnegative numeric inputs.")


def _whole(*values):
    nonnegative(*values)
    if any(not isinstance(v, Integral) for v in values):
        raise ValueError("Enter whole units and days.")


def _validate(plan, transfer):
    _whole(plan.horizon, plan.inventory, plan.daily_demand, plan.lead_time, plan.safety_stock,
           plan.expiring_stock, plan.expiry_day)
    nonnegative(plan.unit_cost)
    if plan.planned_purchase is not None:
        _whole(plan.planned_purchase)
    for order in plan.deliveries:
        _whole(order.day, order.quantity)
    if not 1 <= plan.horizon <= 365 or plan.expiring_stock > plan.inventory:
        raise ValueError("Use a 1–365 day horizon and expiring units within the opening inventory.")
    if transfer:
        _whole(transfer.donor_inventory, transfer.donor_expiring, transfer.donor_demand, transfer.donor_reserve,
               transfer.expiry_day, transfer.dispatch_day, transfer.transit_days, transfer.quantity,
               transfer.transport_capacity, transfer.receiver_storage_capacity)
        nonnegative(transfer.handling_cost)
        if transfer.donor_expiring > transfer.donor_inventory:
            raise ValueError("Donor expiring units cannot exceed donor opening inventory.")


def _simulate(inventory, demand, expiring, expiry_day, horizon, deliveries, *, outgoing=None, incoming=None):
    # Lots are (expiry day, source, units). The legacy consumer can allocate a sorted list in FEFO order.
    lots = [(expiry_day, "opening expiry", expiring), (horizon + 1, "opening durable", inventory - expiring)]
    by_day = {}
    for day, units, expires, source in deliveries:
        by_day.setdefault(day, []).append((expires, source, units))
    history = []
    removed = transfer_expired = transfer_end = 0
    for day in range(horizon):
        expired = sum(q for expiry, _, q in lots if expiry <= day)
        transfer_expired += sum(q for expiry, source, q in lots if expiry <= day and source == "transfer")
        lots = [lot for lot in lots if lot[0] > day and lot[2]]
        if outgoing and day == outgoing[0]:
            for index, (expiry, source, units) in enumerate(lots):
                if source == "opening expiry":
                    removed = min(units, outgoing[1])
                    lots[index] = (expiry, source, units - removed)
                    break
        lots.extend(by_day.get(day, ()))
        if incoming and day == incoming[0]:
            lots.append((incoming[2], "transfer", incoming[1]))
        lots.sort(key=lambda lot: lot[0])
        available = sum(q for _, _, q in lots)
        quantities = [q for _, _, q in lots]
        unmet = _consume(quantities, demand)
        lots = [(expiry, source, quantity) for (expiry, source, _), quantity in zip(lots, quantities, strict=True)]
        history.append({"day": day, "before_demand": available, "ending_inventory": sum(quantities),
                        "unmet_units": unmet, "expired_units": expired, "fulfilled_units": demand - unmet})
    transfer_end = sum(q for _, source, q in lots if source == "transfer")
    return history, removed, transfer_expired, transfer_end


def _plan(plan, incoming=None):
    existing = [(d.day, d.quantity, plan.horizon + 1, "existing order") for d in plan.deliveries]
    def run(order):
        deliveries = [*existing, (plan.lead_time, order, plan.horizon + 1, "new order")]
        return _simulate(plan.inventory, plan.daily_demand, plan.expiring_stock, plan.expiry_day, plan.horizon,
                         deliveries, incoming=incoming)

    before, _, _, _ = run(0)
    if plan.lead_time >= plan.horizon:
        return None, before, run(0)

    def sufficient(rows):
        return (rows[-1]["ending_inventory"] >= plan.safety_stock and
                all(not row["unmet_units"] for row in rows[plan.lead_time:]))

    low, high = 0, plan.horizon * plan.daily_demand + plan.safety_stock
    while low < high:
        mid = (low + high) // 2
        if sufficient(run(mid)[0]):
            high = mid
        else:
            low = mid + 1
    return low, before, run(low)


def plan_procurement(plan=Procurement(), transfer=Transfer()):
    _validate(plan, transfer)
    base, before, execution = _plan(plan)
    donor = []
    transfer_qty, reason = 0, "No transfer requested."
    candidate = None
    if transfer:
        donor = _simulate(transfer.donor_inventory, transfer.donor_demand, transfer.donor_expiring,
                          transfer.expiry_day, plan.horizon, [])[0]
    if transfer and transfer.quantity:
        arrival = transfer.dispatch_day + transfer.transit_days
        reason = "Transfer conditions met."
        if not (transfer.eligible and transfer.storage_compatible and transfer.transport_compatible):
            reason = "Eligibility, storage and transport compatibility must all be confirmed."
        elif not (arrival < min(transfer.expiry_day, plan.horizon) and transfer.expiry_day <= plan.horizon):
            reason = "Arrival must precede expiry, with expiry inside or at the end of the modeled horizon."
        elif transfer.quantity > transfer.transport_capacity:
            reason = "Requested units exceed transport capacity."
        else:
            donor_rows, available, _, _ = _simulate(
                transfer.donor_inventory, transfer.donor_demand, transfer.donor_expiring, transfer.expiry_day,
                plan.horizon, [], outgoing=(transfer.dispatch_day, transfer.quantity))
            if available != transfer.quantity:
                reason = "Requested units exceed the eligible lot remaining at dispatch."
            elif any(row["unmet_units"] for row in donor_rows) or donor_rows[-1]["ending_inventory"] < transfer.donor_reserve:
                reason = "Transfer would put donor demand or its end-of-horizon reserve at risk."
            else:
                amount, _, candidate = _plan(plan, (arrival, transfer.quantity, transfer.expiry_day))
                receiving, _, expired, remaining = candidate
                if expired or remaining:
                    reason = "The receiving facility cannot use all transferred units before expiry."
                elif any(row["before_demand"] > transfer.receiver_storage_capacity for row in receiving[arrival:]):
                    reason = "The receiving plan would exceed compatible storage capacity."
                else:
                    candidate = (amount, receiving, donor_rows)
                    transfer_qty = transfer.quantity
    existing_received = sum(order.quantity for order in plan.deliveries if order.day < plan.horizon)

    def summarize(order, receiving, sending, moved):
        expiry = sum(r["expired_units"] for r in (*receiving, *sending))
        fulfilled = sum(r["fulfilled_units"] for r in (*receiving, *sending))
        ending = receiving[-1]["ending_inventory"] + (sending[-1]["ending_inventory"] if sending else 0)
        opening = plan.inventory + (transfer.donor_inventory if transfer else 0)
        purchased = order or 0
        if opening + existing_received + purchased != expiry + fulfilled + ending:
            raise ValueError("Inventory balance did not reconcile.")
        return {"recommended_order": order, "existing_receipts": existing_received, "transferred_units": moved,
                "stockout_days": sum(row["unmet_units"] > 0 for row in receiving),
                "unmet_units": sum(row["unmet_units"] for row in receiving), "expired_units": expiry,
                "receiver_expired_units": sum(r["expired_units"] for r in receiving),
                "donor_expired_units": sum(r["expired_units"] for r in sending),
                "donor_unmet_units": sum(r["unmet_units"] for r in sending),
                "receiver_ending_inventory": receiving[-1]["ending_inventory"],
                "donor_ending_inventory": sending[-1]["ending_inventory"] if sending else 0,
                "fulfilled_units": fulfilled, "ending_inventory": ending,
                "potential_excess": max(0, plan.planned_purchase - order)
                if plan.planned_purchase is not None and order is not None else None,
                "conditional_cost": purchased * plan.unit_cost + (transfer.handling_cost if moved else 0.),
                "daily_receiver": receiving, "daily_donor": sending}

    result = {"nominal_coverage_days": plan.inventory / plan.daily_demand if plan.daily_demand else None,
              "reorder_point": plan.daily_demand * plan.lead_time + plan.safety_stock,
              "shortage_without_new_order": sum(row["unmet_units"] for row in before),
              "transfer_decision": reason, "adding_purchase_within_horizon": base is not None,
              "Purchase only": summarize(base, execution[0], donor, 0)}
    if transfer_qty:
        amount, receiving, donor_rows = candidate
        result["Transfer plus purchase"] = summarize(amount, receiving, donor_rows, transfer_qty)
    return result


def procurement_record(plan, transfer):
    return scenario_record("Illustrative medical supply plan", None, {},
                           {"procurement": asdict(plan), "transfer": asdict(transfer) if transfer else None},
                           plan_procurement(plan, transfer), formulas=FORMULAS, limitations=LIMITS,
                           sources={"inventory and demand": "Illustrative defaults or user-entered assumptions"}, units=UNITS)
