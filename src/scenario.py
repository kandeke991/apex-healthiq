from dataclasses import asdict, dataclass

import pandas as pd

from .evidence import SCENARIO, Study


@dataclass(frozen=True)
class Assumptions:
    horizon_days: int = 10
    receiver_daily_demand: int = 10
    donor_daily_demand: int = 5
    receiver_opening_stock: int = 20
    donor_expiring_stock: int = 95
    donor_durable_stock: int = 50
    expiry_day: int = 7
    transfer_day: int = 1
    planned_transfer: int = 50
    emergency_order_arrival_day: int = 4
    donor_reserve_days: int = 5
    price_usd_per_pack: float = 3.25
    transfer_cost_usd: float = 20.0
    gross_kg_per_pack: float = 0.08


def _consume(lots, demand):
    for index, quantity in enumerate(lots):
        take = min(quantity, demand)
        lots[index] -= take
        demand -= take
    return demand


def simulate(assumptions: Assumptions, transfer: int) -> dict:
    a = assumptions
    donor = [a.donor_expiring_stock, a.donor_durable_stock]
    receiver = [0, a.receiver_opening_stock]
    order = max(0, a.horizon_days * a.receiver_daily_demand - a.receiver_opening_stock - transfer)
    expired = buyer_days = buyer_unfilled = donor_days = donor_unfilled = 0
    if transfer < 0 or transfer > a.receiver_daily_demand * (a.expiry_day - a.transfer_day):
        raise ValueError("Transfer must be nonnegative and usable before expiry")
    if transfer and not 0 <= a.transfer_day < a.expiry_day < a.horizon_days:
        raise ValueError("Transfer must be delivered before expiry and within the simulation")
    if not 0 <= a.emergency_order_arrival_day < a.horizon_days:
        raise ValueError("Purchase arrival must be within the simulation")
    for day in range(a.horizon_days):
        if day == a.expiry_day:
            expired += donor[0] + receiver[0]
            donor[0] = receiver[0] = 0
        if day == a.transfer_day and transfer:
            if (donor[0] < transfer
                    or donor[1] < a.donor_daily_demand * a.donor_reserve_days):
                raise ValueError("Available near-expiry stock or durable donor reserve is insufficient")
            donor[0] -= transfer
            receiver[0] += transfer
        if day == a.emergency_order_arrival_day:
            receiver[1] += order
        unmet = _consume(receiver, a.receiver_daily_demand)
        buyer_days += unmet > 0
        buyer_unfilled += unmet
        unmet = _consume(donor, a.donor_daily_demand)
        donor_days += unmet > 0
        donor_unfilled += unmet
    opening_and_purchased = a.donor_expiring_stock + a.donor_durable_stock + a.receiver_opening_stock + order
    fulfilled = a.horizon_days * (a.receiver_daily_demand + a.donor_daily_demand) - buyer_unfilled - donor_unfilled
    if opening_and_purchased != sum(donor) + sum(receiver) + fulfilled + expired:
        raise ValueError("Simulated stock movement failed the mass-balance check")
    if transfer and donor_unfilled:
        raise ValueError("Transfer would leave donor demand unfilled")
    return {
        "transferred_packs": transfer, "purchased_packs": order, "expired_packs": expired,
        "receiver_stockout_days": buyer_days, "receiver_unfilled_packs": buyer_unfilled,
        "donor_stockout_days": donor_days, "donor_unfilled_packs": donor_unfilled,
        "ending_stock_packs": sum(donor) + sum(receiver), "fulfilled_packs": fulfilled,
        "total_procurement_and_transfer_usd": order * a.price_usd_per_pack + (a.transfer_cost_usd if transfer else 0),
        "discarded_pack_mass_kg": expired * a.gross_kg_per_pack,
    }


def resource_scenario(study: Study) -> None:
    a = Assumptions()
    baseline, transfer = simulate(a, 0), simulate(a, a.planned_transfer)
    study.save_table("resource_scenario", pd.DataFrame([
        {"strategy": "Emergency order only", **baseline},
        {"strategy": "Transfer plus smaller order", **transfer},
    ]))
    source = "Hypothetical two-hospital assumptions in src/scenario.py. Challenge CSVs contain no inventory or environmental measurements."
    for finding, requirement, description, fields, unit, formula in [
        ("F-21", "BR-21", f"The transfer scenario reduced the receiving hospital's stockout days from "
         f"{baseline['receiver_stockout_days']} to {transfer['receiver_stockout_days']}.",
         ["receiver_stockout_days", "receiver_unfilled_packs", "donor_stockout_days", "donor_unfilled_packs"],
         "days and packs", "Day counts when modeled demand exceeds available stock and sum of the unfilled demand"),
        ("F-22", "BR-22", f"Expired packs fell from {baseline['expired_packs']} to {transfer['expired_packs']} "
         f"and purchased packs fell from {baseline['purchased_packs']} to {transfer['purchased_packs']} in the transfer scenario.",
         ["expired_packs", "purchased_packs", "total_procurement_and_transfer_usd"], "packs and USD",
         "Count expired lots and new orders. Multiply order quantity by pack price and add any transfer cost."),
        ("F-23", "BR-23", f"Modeled discarded pack mass fell from {baseline['discarded_pack_mass_kg']:.1f} "
         f"to {transfer['discarded_pack_mass_kg']:.1f} kg.",
         ["discarded_pack_mass_kg"], "kg of discarded packaged stock",
         f"Expired packs × {a.gross_kg_per_pack:g} gross kilograms per pack, an explicit hypothetical factor."),
    ]:
        study.add(finding, requirement, description,
                  {"order_only": {field: baseline[field] for field in fields},
                   "transfer_plus_order": {field: transfer[field] for field in fields},
                   **({"gross_kg_per_pack_assumption": a.gross_kg_per_pack} if requirement == "BR-23" else {})},
                  unit, tier=SCENARIO, formula=formula, source=source,
                  period=f"Hypothetical {a.horizon_days}-day window",
                  filters="Two facilities, one eligible supply item, first-expiry-first-out",
                  aggregation="Daily facility simulation totaled by policy", n=2,
                  function="src.scenario.resource_scenario", assumptions=str(asdict(a)),
                  limitations="Illustrative inputs. No directly observed procurement, waste, energy, water or emissions. "
                  "A real transfer requires stock-condition, usable shelf life and clinical safety approval.")
