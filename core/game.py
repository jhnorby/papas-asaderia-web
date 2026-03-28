"""
Main Game class
"""

from __future__ import annotations
import pygame
import math
import time
from typing import List, Optional

from core.constants import (
    C_BG, C_PANEL, C_PANEL_LIGHT, C_ACCENT, C_ACCENT2,
    C_TEXT, C_TEXT_DIM, C_WHITE, C_BLACK, C_GREEN, C_RED, C_YELLOW,
    WINDOW_WIDTH, WINDOW_HEIGHT, NAV_BAR_HEIGHT,
    STATION_ORDER, STATION_GRILL, STATION_PREP, STATION_SLICE,
    STATION_NAMES, STATION_COUNT, TICKET_HOLDER_RECT,
    SCORE_TIMING_START, SCORE_TIMING_SECONDS_PER_PT, SCORE_CUSTOMER_LEFT,
    CUSTOMER_FIRST_DELAY, CUSTOMER_BASE_INTERVAL,
    CUSTOMER_MIN_INTERVAL, CUSTOMER_INTERVAL_DECAY,
)
from core.ui import draw_text, draw_button, draw_panel, draw_rounded_rect
from core.order import OrderTicket
from core.ticket_holder import TicketHolder

from stations.order_station import OrderStation
from stations.grill_station import GrillStation
from stations.prep_station   import PrepStation
from stations.slice_station  import SliceStation


class Game:
    def __init__(self, screen: pygame.Surface):
        self.screen = screen
        self.current_station = STATION_ORDER
        self.ticket_holder   = TicketHolder()

        self.order_station = OrderStation(self.ticket_holder)
        self.grill_station = GrillStation(self.ticket_holder)
        self.prep_station  = PrepStation(self.ticket_holder)
        self.slice_station = SliceStation(self.ticket_holder)

        self.grill_queue: List[OrderTicket] = []
        self.prep_queue:  List[OrderTicket] = []
        self.slice_queue: List[OrderTicket] = []

        # Timing score
        self.game_time_elapsed = 0.0   # seconds since game start
        # (Per-order timing is computed from "Take Order" to "Serve";
        # this is only used for overall stats.)
        self.timing_score = SCORE_TIMING_START

        # Total score / stats
        self.total_score:   float = 0.0
        self.orders_served: int   = 0

        # Embers
        self.embers: List[dict] = []
        self._spawn_embers(30)

        self.hud_msg   = ""
        self.hud_msg_t = 0.0

    # ── Ember background ───────────────────────────────────────────────────────

    def _spawn_embers(self, n: int):
        import random
        for _ in range(n):
            self.embers.append({
                "x": random.randint(0, WINDOW_WIDTH),
                "y": random.randint(0, WINDOW_HEIGHT),
                "vx": random.uniform(-15, 15),
                "vy": random.uniform(-25, -5),
                "r": random.randint(1, 3),
                "life": random.uniform(0.5, 4.0),
                "max_life": random.uniform(2.0, 5.0),
                "col": random.choice([(210,90,20),(180,60,10),(240,140,20)]),
            })

    def _update_embers(self, dt: float):
        import random
        for e in list(self.embers):
            e["x"]   += e["vx"] * dt
            e["y"]   += e["vy"] * dt
            e["life"] -= dt
            if e["life"] <= 0 or e["y"] < -10:
                self.embers.remove(e)
                self.embers.append({
                    "x": random.randint(0, WINDOW_WIDTH),
                    "y": WINDOW_HEIGHT + 5,
                    "vx": random.uniform(-15, 15),
                    "vy": random.uniform(-30, -10),
                    "r": random.randint(1, 3),
                    "life": random.uniform(1.0, 4.0),
                    "max_life": random.uniform(2.0, 5.0),
                    "col": random.choice([(210,90,20),(180,60,10),(240,140,20)]),
                })

    # ── Events ─────────────────────────────────────────────────────────────────

    def handle_events(self, events: List[pygame.event.Event]):
        mouse_pos = pygame.mouse.get_pos()

        for event in events:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for i in range(STATION_COUNT):
                    btn = self._nav_btn_rect(i)
                    if btn.collidepoint(mouse_pos):
                        self.current_station = i
                        break

                if self.current_station == STATION_SLICE:
                    btn = self.slice_station.new_order_btn
                    if btn and btn.collidepoint(mouse_pos) and self.slice_station.served:
                        self._complete_order()

        if self.current_station == STATION_ORDER:
            self.order_station.handle_events(events, mouse_pos)
        elif self.current_station == STATION_GRILL:
            self.grill_station.handle_events(events, mouse_pos)
        elif self.current_station == STATION_PREP:
            self.prep_station.handle_events(events, mouse_pos)
        elif self.current_station == STATION_SLICE:
            self.slice_station.handle_events(events, mouse_pos)

    # ── Update ─────────────────────────────────────────────────────────────────

    def update(self, dt: float):
        self.game_time_elapsed += dt
        # Keep a global timing indicator for the HUD (not used for scoring).
        self.timing_score = max(0.0, SCORE_TIMING_START
                                - (self.game_time_elapsed / max(1.0, SCORE_TIMING_SECONDS_PER_PT)))

        self._update_embers(dt)

        # Pass timing info to order station so it can scale spawn interval
        self.order_station.orders_served = self.orders_served
        self.order_station.update(dt)
        self.grill_station.update(dt)
        self.prep_station.update(dt)
        self.slice_station.update(dt)

        # Handle customer-left penalty
        for penalty in self.order_station.consume_penalties():
            if self.grill_station.active_ticket:
                self.grill_station.active_ticket.scores["customer_left"] = \
                    self.grill_station.active_ticket.scores.get("customer_left", 0) \
                    + SCORE_CUSTOMER_LEFT
                self.hud_msg   = f"Customer left! -{abs(SCORE_CUSTOMER_LEFT)} pts penalty"
                self.hud_msg_t = 3.0

        self._route_orders()

        if self.hud_msg_t > 0:
            self.hud_msg_t -= dt

    def _route_orders(self):
        # Order -> Grill
        for ticket in list(self.ticket_holder.orders):
            if not ticket.grill_done and ticket not in self.grill_queue:
                self.grill_queue.append(ticket)
                if self.grill_station.active_ticket is None:
                    self.grill_station.load_ticket(ticket)

        # Grill done -> Prep
        if (self.grill_station.active_ticket and
                self.grill_station.active_ticket.grill_done and
                self.grill_station.active_ticket not in self.prep_queue):
            done = self.grill_station.active_ticket
            self.prep_queue.append(done)
            if self.prep_station.active_ticket is None:
                self.prep_station.load_ticket(done)
            remaining = [t for t in self.grill_queue
                         if not t.grill_done and t != done]
            self.grill_station.active_ticket = None
            if remaining:
                self.grill_station.load_ticket(remaining[0])

        # Prep queue fill
        for ticket in list(self.prep_queue):
            if ticket.grill_done and not ticket.prep_done:
                if self.prep_station.active_ticket is None:
                    self.prep_station.load_ticket(ticket)
                break

        # Prep done -> Slice
        if (self.prep_station.active_ticket and
                self.prep_station.done and
                self.prep_station.active_ticket not in self.slice_queue):
            done = self.prep_station.active_ticket
            done.prep_done = True
            self.slice_queue.append(done)
            if self.slice_station.active_ticket is None:
                self.slice_station.load_ticket(done)
            self.prep_station.active_ticket = None
            self.prep_station.done = False
            remaining = [t for t in self.prep_queue
                         if t.grill_done and not t.prep_done]
            if remaining:
                self.prep_station.load_ticket(remaining[0])

    def _complete_order(self):
        ticket = self.slice_station.active_ticket
        if ticket:
            # Timing: start counting at "Take Order" time.
            # Prefer pygame ticks to avoid system-clock jumps.
            if ticket.order_start_ticks is not None:
                now_ticks = pygame.time.get_ticks()
                elapsed = max(0.0, (now_ticks - ticket.order_start_ticks) / 1000.0)
            else:
                now = time.time()
                if ticket.order_start_ts is None:
                    elapsed = 0.0
                else:
                    elapsed = max(0.0, now - ticket.order_start_ts)

            # Timing is already computed at serve-time in the Slice Station.
            # Keep this as a fallback in case the ticket was completed elsewhere.
            ticket.order_duration_sec = elapsed
            if "timing" not in ticket.scores:
                timing_pts = max(0.0, SCORE_TIMING_START - (elapsed / max(1.0, SCORE_TIMING_SECONDS_PER_PT)))
                ticket.scores["timing"] = round(timing_pts, 2)
            total = sum(ticket.scores.values())
            self.total_score += total
            self.orders_served += 1
            self.ticket_holder.remove_order(ticket)
            pts_per_min = (self.total_score / max(self.game_time_elapsed / 60.0, 0.01))
            self.hud_msg   = (f"Order complete! +{total:.1f} pts  "
                              f"(Total: {self.total_score:.1f})")
            self.hud_msg_t = 4.0

        self.slice_station.active_ticket = None
        self.slice_station.served = False

        remaining = [t for t in self.slice_queue if not t.served]
        if remaining:
            self.slice_station.load_ticket(remaining[0])

        self.current_station = STATION_ORDER

        # If the player is back at the order station and there are no customers,
        # spawn the next customer immediately.
        if self.current_station == STATION_ORDER and not self.order_station.customers:
            self.order_station.spawn_timer = 0.0

    # ── Draw ───────────────────────────────────────────────────────────────────

    def draw(self, screen: pygame.Surface):
        screen.fill(C_BG)
        self._draw_embers(screen)
        self._draw_nav(screen)
        self._draw_score_bar(screen)

        mouse_pos = pygame.mouse.get_pos()

        if self.current_station == STATION_ORDER:
            self.order_station.draw(screen, mouse_pos)
        elif self.current_station == STATION_GRILL:
            if self.grill_station.active_ticket:
                self.grill_station.draw(screen, mouse_pos)
            else:
                self._draw_waiting(screen, "No ticket in grill queue.")
        elif self.current_station == STATION_PREP:
            if self.prep_station.active_ticket:
                self.prep_station.draw(screen, mouse_pos)
            else:
                self._draw_waiting(screen, "Waiting for grilled meat...")
        elif self.current_station == STATION_SLICE:
            if self.slice_station.active_ticket:
                self.slice_station.draw(screen, mouse_pos)
            else:
                self._draw_waiting(screen, "Waiting for prepped meat...")

        self.ticket_holder.draw(screen)

        if self.hud_msg_t > 0:
            draw_text(screen, self.hud_msg, 60, WINDOW_HEIGHT - 28,
                      size=14, color=C_ACCENT)

    def _draw_embers(self, surface):
        for e in self.embers:
            alpha = max(0, min(255, int(200 * (e["life"] / max(e["max_life"], 0.001)))))
            r = max(1, e["r"])
            s = pygame.Surface((r * 2 + 1, r * 2 + 1), pygame.SRCALPHA)
            pygame.draw.circle(s, (*e["col"], alpha), (r, r), r)
            surface.blit(s, (int(e["x"]) - r, int(e["y"]) - r))

    def _nav_btn_rect(self, idx: int) -> pygame.Rect:
        btn_w = 155
        x = 10 + idx * (btn_w + 6)
        y = 8
        return pygame.Rect(x, y, btn_w, NAV_BAR_HEIGHT - 14)

    def _draw_nav(self, surface):
        nav_bar = pygame.Rect(0, 0, WINDOW_WIDTH, NAV_BAR_HEIGHT)
        pygame.draw.rect(surface, C_PANEL, nav_bar)
        pygame.draw.line(surface, C_ACCENT, (0, NAV_BAR_HEIGHT),
                         (WINDOW_WIDTH, NAV_BAR_HEIGHT), 2)

        draw_text(surface, "Papa's Asaderia", WINDOW_WIDTH - 230, 18,
                  size=20, color=C_ACCENT, bold=True)

        mouse_pos = pygame.mouse.get_pos()
        icons = ["Order", "Grill", "Prep", "Slice"]
        symbols = ["[O]", "[G]", "[P]", "[S]"]
        for i, name in enumerate(STATION_NAMES):
            btn = self._nav_btn_rect(i)
            active  = (i == self.current_station)
            hovered = btn.collidepoint(mouse_pos) and not active
            bg     = C_ACCENT if active else (C_PANEL_LIGHT if hovered else C_PANEL)
            fg     = C_WHITE  if active else (C_TEXT if hovered else C_TEXT_DIM)
            border = C_ACCENT if active else C_TEXT_DIM
            draw_rounded_rect(surface, btn, bg, radius=6,
                              border_color=border, border_width=2)
            draw_text(surface, f"{symbols[i]} {name}", btn.centerx, btn.centery,
                      size=15, color=fg, bold=active, center=True)

            count = self._station_pending_count(i)
            if count > 0:
                bx, by = btn.right - 12, btn.y - 4
                pygame.draw.circle(surface, C_ACCENT2, (bx, by), 10)
                draw_text(surface, str(count), bx, by, size=11,
                          color=C_WHITE, bold=True, center=True)

    def _station_pending_count(self, idx: int) -> int:
        if idx == STATION_ORDER:
            return len([c for c in self.order_station.customers if not c.order_taken])
        if idx == STATION_GRILL:
            return len([t for t in self.grill_queue if not t.grill_done])
        if idx == STATION_PREP:
            return len([t for t in self.prep_queue if not t.prep_done])
        if idx == STATION_SLICE:
            return len([t for t in self.slice_queue if not t.served])
        return 0

    def _draw_score_bar(self, surface):
        elapsed_min = self.game_time_elapsed / 60.0
        pts_per_min = self.total_score / max(elapsed_min, 0.01)
        # Keep this tucked just left of the station tabs (avoid overlapping the title or tabs).
        draw_text(surface,
                  f"{pts_per_min:.1f} pts/min  |  Total: {self.total_score:.1f}  |  Orders: {self.orders_served}",
                  WINDOW_WIDTH - 625, 20, size=14, color=C_TEXT_DIM)

    def _draw_waiting(self, surface, msg: str):
        from core.constants import ORDER_AREA_RECT
        draw_panel(surface, ORDER_AREA_RECT)
        draw_text(surface, msg, ORDER_AREA_RECT.centerx,
                  ORDER_AREA_RECT.centery, size=20, color=C_TEXT_DIM, center=True)
