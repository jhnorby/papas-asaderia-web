"""
Order Station
"""

from __future__ import annotations
import pygame
import random
import math
import time
from typing import List, Optional

from core.constants import (
    C_BG, C_PANEL, C_PANEL_LIGHT, C_ACCENT, C_TEXT, C_TEXT_DIM,
    C_GREEN, C_RED, C_YELLOW, C_WHITE,
    MEATS, EXTRAS, GRILL_MEATS,
    CUSTOMER_FIRST_DELAY, CUSTOMER_BASE_INTERVAL,
    CUSTOMER_MIN_INTERVAL, CUSTOMER_INTERVAL_DECAY,
    CUSTOMER_NAMES, ORDER_AREA_RECT,
)
from core.ui import draw_text, draw_button, draw_panel, draw_patience_bar, draw_rounded_rect
from core.order import Customer, OrderTicket
from core.ticket_holder import TicketHolder


class OrderStation:
    MAX_CUSTOMERS   = 3
    CUSTOMER_SLOT_X = [150, 370, 590]
    CUSTOMER_Y      = 340

    def __init__(self, ticket_holder: TicketHolder):
        self.ticket_holder = ticket_holder
        self.customers: List[Customer] = []
        self.name_pool  = CUSTOMER_NAMES.copy()
        random.shuffle(self.name_pool)
        self.name_idx   = 0

        self.spawn_timer    = CUSTOMER_FIRST_DELAY
        self.spawn_interval = CUSTOMER_BASE_INTERVAL
        self.orders_served  = 0   # set by game each frame

        # Progressive difficulty: start simple and slowly increase.
        # Start: 1 meat, 0 extras, 2 cuts. Each successive customer:
        # each of these increases randomly by 0 or 1.
        self._prog_meats  = 1
        self._prog_extras = 0
        self._prog_cuts   = 2

        # Count customers spawned so we can apply special one-time ramps.
        self._spawned_customers = 0

        self.message       = ""
        self.message_timer = 0.0
        self.bubble_timer: dict = {}
        self._penalties: List[float] = []   # penalties to be consumed by game

    def consume_penalties(self) -> List[float]:
        p = list(self._penalties)
        self._penalties.clear()
        return p

    def _next_name(self) -> str:
        name = self.name_pool[self.name_idx % len(self.name_pool)]
        self.name_idx += 1
        return name

    def handle_events(self, events, mouse_pos):
        for event in events:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for i, customer in enumerate(self.customers):
                    btn_rect = self._take_order_btn_rect(i)
                    if btn_rect and btn_rect.collidepoint(mouse_pos) and not customer.order_taken:
                        self._take_order(i)

    def _take_order_btn_rect(self, idx: int) -> Optional[pygame.Rect]:
        if idx >= len(self.customers):
            return None
        c = self.customers[idx]
        if c.order_taken or c.arriving:
            return None
        cx = int(c.x)
        cy = int(c.y)
        return pygame.Rect(cx - 50, cy + 58, 100, 30)

    def _take_order(self, idx: int):
        c = self.customers[idx]
        c.order.scores["waiting"] = round(c.patience_pct * 5, 2)
        # Start timing from the moment the order is taken.
        c.order.order_start_ts = time.time()
        c.order.order_start_ticks = pygame.time.get_ticks()
        c.order_taken = True
        self.ticket_holder.add_order(c.order)
        self.bubble_timer[c.name] = 2.5
        self.message = f"Order taken from {c.name}!"
        self.message_timer = 2.0

    def update(self, dt: float):
        # Dynamic spawn interval: starts slow, speeds up with orders served
        # but never faster than CUSTOMER_MIN_INTERVAL (1 per 3 minutes cap).
        interval = CUSTOMER_BASE_INTERVAL * (
            CUSTOMER_INTERVAL_DECAY ** self.orders_served)
        effective_interval = max(CUSTOMER_MIN_INTERVAL, interval)
        self.spawn_interval = effective_interval

        if len(self.customers) < self.MAX_CUSTOMERS:
            self.spawn_timer -= dt
            if self.spawn_timer <= 0:
                self._spawn_customer()
                self.spawn_timer = effective_interval + random.uniform(-5, 5)

        for c in list(self.customers):
            left = c.update(dt)
            if left:
                self.customers.remove(c)
                if not c.order_taken:
                    self.message = f"{c.name} left without ordering!"
                    self.message_timer = 2.5
                    self._penalties.append(-2.0)
                else:
                    pass  # walked away normally after order taken

        for name in list(self.bubble_timer):
            self.bubble_timer[name] -= dt
            if self.bubble_timer[name] <= 0:
                del self.bubble_timer[name]

        if self.message_timer > 0:
            self.message_timer -= dt

    def _spawn_customer(self):
        used_xs = {int(c.target_x) for c in self.customers}
        slots = [x for x in self.CUSTOMER_SLOT_X if x not in used_xs]
        if not slots:
            return
        x = random.choice(slots)
        name = self._next_name()
        c = Customer(name, x, self.CUSTOMER_Y)

        # One-time bump: on the 2nd customer, increase the meat ceiling by +1
        # (still capped at 4).
        if self._spawned_customers == 1:
            self._prog_meats = min(4, self._prog_meats + 1)

        # Generate order using the current progressive *ceilings*.
        # Within each ceiling, choose a random complexity for this order.
        meat_count = random.randint(1, max(1, self._prog_meats))
        extras_types = random.randint(0, max(0, self._prog_extras))
        # Cuts are per meat; minimum starts at 2, cap at 8.
        cuts_lo = 2
        cuts_hi = max(cuts_lo, min(8, self._prog_cuts))
        cuts_per_meat = random.randint(cuts_lo, cuts_hi)

        c.generate_order(
            meat_count=meat_count,
            extras_types=extras_types,
            cuts_per_meat=cuts_per_meat,
        )
        self.customers.append(c)
        self._spawned_customers += 1

        # Increase ceilings for the *next* customer.
        self._prog_meats  = min(4, self._prog_meats  + random.choice([0, 1]))
        self._prog_extras = min(3, self._prog_extras + random.choice([0, 1]))
        # Slicing complexity ramps a bit faster (0/1/2 per customer) but caps at 8.
        self._prog_cuts   = min(8, self._prog_cuts   + random.choice([0, 1, 2]))

    def draw(self, surface: pygame.Surface, mouse_pos):
        area = ORDER_AREA_RECT
        draw_panel(surface, area, title="ORDER STATION")

        # Counter line
        counter_y = area.y + area.h - 160
        pygame.draw.line(surface, C_ACCENT,
                         (area.x + 20, counter_y), (area.x + area.w - 20, counter_y), 3)
        draw_text(surface, "COUNTER", area.x + 30, counter_y + 6, size=13, color=C_TEXT_DIM)

        for i, customer in enumerate(self.customers):
            self._draw_customer(surface, customer, i, mouse_pos)

        if not self.customers:
            draw_text(surface, "Waiting for customers...",
                      area.centerx, area.centery, size=20, color=C_TEXT_DIM, center=True)

        if self.message_timer > 0:
            draw_text(surface, self.message, area.centerx, area.bottom - 18,
                      size=16, color=C_GREEN, center=True)

    def _draw_customer(self, surface, customer: Customer, idx: int, mouse_pos):
        cx = int(customer.x)
        cy = int(customer.y)

        h = hash(customer.name)
        body_col = (
            max(60, min(220, abs(h) % 160 + 60)),
            max(60, min(220, (abs(h) >> 8) % 160 + 60)),
            max(60, min(220, (abs(h) >> 16) % 120 + 60)),
        )

        # Head
        pygame.draw.circle(surface, body_col, (cx, cy - 50), 22)
        pygame.draw.circle(surface, C_TEXT_DIM, (cx, cy - 50), 22, 2)
        # Eyes
        for ex in [-7, 7]:
            pygame.draw.circle(surface, (255,255,255), (cx+ex, cy-52), 5)
            pygame.draw.circle(surface, (40,30,20), (cx+ex, cy-52), 2)
        # Body
        pygame.draw.rect(surface, body_col,
                         pygame.Rect(cx-18, cy-28, 36, 45), border_radius=8)
        draw_text(surface, customer.name, cx, cy+22, size=13, color=C_TEXT, center=True)

        if not customer.order_taken:
            draw_patience_bar(surface, cx-35, cy+38, 70, customer.patience_pct)

        if customer.name in self.bubble_timer and customer.order:
            self._draw_speech_bubble(surface, customer, cx, cy)
        elif not customer.order_taken and customer.order:
            t = pygame.time.get_ticks() / 400
            alpha = max(0, min(255, int(abs(math.sin(t)) * 200 + 55)))
            s = pygame.Surface((20, 20), pygame.SRCALPHA)
            pygame.draw.circle(s, (*C_ACCENT, alpha), (10, 10), 9)
            draw_text(s, "!", 10, 10, size=13, color=(255,255,255), bold=True, center=True)
            surface.blit(s, (cx - 10, cy - 90))

        if not customer.order_taken and not customer.arriving:
            btn_rect = pygame.Rect(cx - 50, cy + 58, 100, 30)
            hov = btn_rect.collidepoint(mouse_pos)
            draw_button(surface, btn_rect, "Take Order", hovered=hov, font_size=13)

        if customer.order_taken:
            draw_text(surface, "Taken", cx, cy + 60, size=13, color=C_GREEN, center=True)

    def _draw_speech_bubble(self, surface, customer: Customer, cx: int, cy: int):
        if not customer.order:
            return
        lines = [f"Fuel: {customer.order.fuel_pref}"]
        for m in customer.order.items:
            lines.append(f"  {MEATS[m][0]}")
        for ex in customer.order.extras:
            qty = customer.order.extras_qty.get(ex, 1)
            lines.append(f"  +{qty}x {MEATS[ex][0]}")
        bw = 160
        bh = 16 * len(lines) + 16
        bx = cx - bw // 2
        by = cy - 110 - bh
        bubble = pygame.Rect(bx, by, bw, bh)
        draw_rounded_rect(surface, bubble, C_PANEL_LIGHT, radius=8,
                          border_color=C_ACCENT, border_width=2)
        pts = [(cx, cy-95), (cx-8, by+bh), (cx+8, by+bh)]
        pygame.draw.polygon(surface, C_PANEL_LIGHT, pts)
        pygame.draw.lines(surface, C_ACCENT, False, [pts[0], pts[1]], 2)
        pygame.draw.lines(surface, C_ACCENT, False, [pts[0], pts[2]], 2)
        for i, line in enumerate(lines):
            draw_text(surface, line, bx + 8, by + 8 + i * 16, size=12, color=C_TEXT)
