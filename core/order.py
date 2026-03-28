"""
Order and Customer data models for Papa's Asaderia.
"""

from __future__ import annotations
import random
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from core.constants import (
    MEATS, EXTRAS, GRILL_MEATS, ALL_EXTRAS,
    FUEL_LENA, FUEL_CARBON,
    MIN_ITEMS_PER_ORDER, MAX_ITEMS_PER_ORDER,
    CUSTOMER_NAMES, CUSTOMER_PATIENCE,
)


@dataclass
class ItemPreference:
    meat_id: str
    target_temp: float = 65.0   # only used for grill meats
    salt_shakes: int   = 3
    quantity: int      = 1


@dataclass
class OrderTicket:
    customer_name: str
    items: List[str]                       # grill meat ids
    preferences: Dict[str, ItemPreference] # meat_id -> preference
    fuel_pref: str
    extras: List[str]                      # which extras + how many
    extras_qty: Dict[str, int]             # extra_id -> qty ordered (1 or 2)
    # What the player actually added in Prep Station (used to spawn placeable tokens).
    extras_added_qty: Dict[str, int] = field(default_factory=dict)
    scores: Dict[str, float] = field(default_factory=dict)
    grill_done:  bool = False
    prep_done:   bool = False
    slice_done:  bool = False
    served:      bool = False
    # Order timing (set when the player clicks "Take Order")
    order_start_ts: Optional[float] = None
    # Prefer pygame ticks for timing (robust vs system clock).
    order_start_ticks: Optional[int] = None
    order_duration_sec: Optional[float] = None
    # Number of slices per grill meat
    slice_counts: Dict[str, int] = field(default_factory=dict)

    @staticmethod
    def generate(
        name: str,
        *,
        meat_count: Optional[int] = None,
        extras_types: Optional[int] = None,
        cuts_per_meat: Optional[int] = None,
    ) -> "OrderTicket":
        """Generate an order.

        If the optional parameters are provided, the order will be generated
        with that exact complexity; otherwise it uses the old random ranges.
        """

        if meat_count is None:
            meat_count = random.randint(
                MIN_ITEMS_PER_ORDER,
                min(MAX_ITEMS_PER_ORDER, len(GRILL_MEATS))
            )
        meat_count = max(1, min(int(meat_count), min(4, len(GRILL_MEATS))))
        chosen_meats = random.sample(sorted(GRILL_MEATS), meat_count)

        if extras_types is None:
            extras_types = random.randint(0, min(2, len(ALL_EXTRAS)))
        extras_types = max(0, min(int(extras_types), len(ALL_EXTRAS)))
        chosen_extras = random.sample(ALL_EXTRAS, extras_types) if extras_types else []
        extras_qty: Dict[str, int] = {}
        for ex in chosen_extras:
            extras_qty[ex] = random.randint(1, 2)

        if cuts_per_meat is None:
            cuts_per_meat = random.randint(1, 8)
        cuts_per_meat = max(1, min(int(cuts_per_meat), 8))

        prefs: Dict[str, ItemPreference] = {}
        slice_counts: Dict[str, int] = {}
        for mid in chosen_meats:
            base_temp = MEATS[mid][1]
            target_temp = max(50, min(90, base_temp + random.randint(-10, 10)))
            prefs[mid] = ItemPreference(
                meat_id=mid,
                target_temp=float(target_temp),
                salt_shakes=random.randint(1, 6),
            )
            slice_counts[mid] = cuts_per_meat

        fuel = random.choice([FUEL_LENA, FUEL_CARBON])

        return OrderTicket(
            customer_name=name,
            items=chosen_meats,
            preferences=prefs,
            fuel_pref=fuel,
            extras=chosen_extras,
            extras_qty=extras_qty,
            slice_counts=slice_counts,
        )


class Customer:
    def __init__(self, name: str, x: float, y: float):
        self.name    = name
        self.y       = y
        self.order: Optional[OrderTicket] = None
        self.patience_timer = CUSTOMER_PATIENCE
        self.order_taken    = False
        self.patience_max   = CUSTOMER_PATIENCE
        self.arriving       = True
        self.target_x       = x
        self.start_x        = x - 300
        self.anim_t         = 0.0
        self.anim_dur       = 0.8
        self.x              = self.start_x

    def generate_order(
        self,
        *,
        meat_count: Optional[int] = None,
        extras_types: Optional[int] = None,
        cuts_per_meat: Optional[int] = None,
    ):
        self.order = OrderTicket.generate(
            self.name,
            meat_count=meat_count,
            extras_types=extras_types,
            cuts_per_meat=cuts_per_meat,
        )

    def update(self, dt: float) -> bool:
        """Returns True if customer leaves without being served."""
        if self.arriving:
            self.anim_t += dt
            t = min(self.anim_t / self.anim_dur, 1.0)
            t_ease = 1 - (1 - t) ** 3
            self.x = self.start_x + (self.target_x - self.start_x) * t_ease
            if t >= 1.0:
                self.arriving = False
            return False

        if not self.order_taken:
            self.patience_timer -= dt
            if self.patience_timer <= 0:
                return True
        else:
            # Walk away after order taken
            self.patience_timer -= dt * 3
            if self.patience_timer <= 0:
                return True
        return False

    @property
    def patience_pct(self) -> float:
        return max(0.0, self.patience_timer / self.patience_max)
