"""
TicketHolder – the persistent order ticket panel visible at every station.
"""

from __future__ import annotations
import pygame
from typing import Optional, List
from core.constants import (
    C_PANEL, C_PANEL_LIGHT, C_ACCENT, C_TEXT, C_TEXT_DIM,
    C_MEAT_RAW, C_MEAT_COOKED, MEATS, EXTRAS,
    FUEL_LENA, TICKET_HOLDER_RECT,
)
from core.ui import draw_text, draw_rounded_rect, draw_panel
from core.order import OrderTicket


class TicketHolder:
    """
    Renders the current active order ticket on the right side of the screen.
    Always visible regardless of which station is active.
    """

    def __init__(self):
        self.orders: List[OrderTicket] = []   # queued orders
        self.rect = TICKET_HOLDER_RECT.copy()

    def add_order(self, ticket: OrderTicket):
        self.orders.append(ticket)

    def remove_order(self, ticket: OrderTicket):
        if ticket in self.orders:
            self.orders.remove(ticket)

    def draw(self, surface: pygame.Surface):
        draw_panel(surface, self.rect, title="ORDER TICKETS")

        if not self.orders:
            draw_text(surface, "No active orders", self.rect.centerx,
                      self.rect.centery, size=14, color=C_TEXT_DIM, center=True)
            return

        y = self.rect.y + 30
        for ticket in self.orders:
            if y + 120 > self.rect.bottom - 10:
                break
            self._draw_ticket(surface, ticket, self.rect.x + 8, y, self.rect.width - 16)
            y += self._ticket_height(ticket) + 8

    def _ticket_height(self, ticket: OrderTicket) -> int:
        # Items (meats) + extras as separate lines.
        lines = len(ticket.items) + len(ticket.extras)
        return 28 + lines * 17 + 22

    def _draw_ticket(self, surface, ticket: OrderTicket, x: int, y: int, w: int):
        h = self._ticket_height(ticket)
        rect = pygame.Rect(x, y, w, h)
        draw_rounded_rect(surface, rect, C_PANEL_LIGHT, radius=6,
                          border_color=C_ACCENT, border_width=1)

        # Customer name + fuel
        fuel_icon = "🪵" if ticket.fuel_pref == FUEL_LENA else "🔥"
        draw_text(surface, f"{ticket.customer_name}", x + 6, y + 4,
                  size=14, color=C_ACCENT, bold=True)
        draw_text(surface, f"Fuel: {ticket.fuel_pref}", x + w - 90, y + 4,
                  size=12, color=C_TEXT_DIM)

        # Items
        iy = y + 20
        for mid in ticket.items:
            pref = ticket.preferences[mid]
            name = MEATS[mid][0]
            temp_str = f"{int(pref.target_temp)}°C"
            salt_str = f"~{pref.salt_shakes} salt" if mid not in EXTRAS else "extra"
            draw_text(surface, f"• {name}", x + 8, iy, size=13, color=C_TEXT)
            draw_text(surface, temp_str, x + w - 80, iy, size=12, color=C_TEXT_DIM)
            iy += 17

        # Extras as explicit ticket lines
        for ex in ticket.extras:
            qty = ticket.extras_qty.get(ex, 1)
            name = MEATS.get(ex, (ex,))[0]
            draw_text(surface, f"+ {qty}x {name}", x + 18, iy, size=12, color=C_TEXT_DIM)
            iy += 17

        # Status dots
        statuses = [
            ("O", True),
            ("G", ticket.grill_done),
            ("P", ticket.prep_done),
            ("S", ticket.slice_done),
        ]
        sx = x + 6
        for label, done in statuses:
            col = (80, 200, 80) if done else C_TEXT_DIM
            pygame.draw.circle(surface, col, (sx + 7, y + h - 12), 6)
            draw_text(surface, label, sx + 7, y + h - 12, size=9,
                      color=(20, 20, 20) if done else C_TEXT_DIM, center=True)
            sx += 18
