"""
Grill Station - per-slot fuel painting, interactive per-slot grate scrubbing,
drag meat off grill -> tray advances to next station automatically.
"""

from __future__ import annotations
import pygame
import math
import random
from pathlib import Path
from typing import List, Optional, Dict

from core.constants import (
    C_BG, C_PANEL, C_PANEL_LIGHT, C_ACCENT, C_ACCENT2,
    C_TEXT, C_TEXT_DIM, C_WHITE, C_BLACK,
    C_GRILL_GREY, C_COAL, C_MEAT_RAW, C_MEAT_COOKED, C_MEAT_BURNT,
    C_GRILL_HOT, C_GREEN, C_RED, C_YELLOW,
    FUEL_LENA, FUEL_CARBON, FUEL_NONE,
    MEATS, EXTRAS, GRILL_MEATS,
    GRILL_ZONE_COUNT, GRILL_HEIGHT_MIN, GRILL_HEIGHT_MAX,
    GRILL_MIN_HEIGHT, GRILL_BASE_RATE, GRILL_HEIGHT_EXP,
    AMBIENT_TEMP, ORDER_AREA_RECT, STATION_HEADER_H,
    SCORE_FUEL_CORRECT, SCORE_FUEL_WRONG, SCORE_CLEAN_SKIP,
    SCORE_GRILL_MULT, SCORE_GRILL_DEG_PENALTY,
)
from core.ui import draw_text, draw_button, draw_panel, draw_rounded_rect, draw_thermometer
from core.order import OrderTicket
from core.ticket_holder import TicketHolder

_A = ORDER_AREA_RECT
HEADER_Y   = _A.y + 6
ICON_PAD   = 28  # vertical space reserved for small icons above controls
CONTENT_Y  = _A.y + STATION_HEADER_H + 8 + ICON_PAD

# Controls row: fuel buttons + clean button, all in one horizontal row
FUEL_BTN_LENA   = pygame.Rect(_A.x + 30,  CONTENT_Y + 4, 90, 28)
FUEL_BTN_CARBON = pygame.Rect(_A.x + 128, CONTENT_Y + 4, 90, 28)
CLEAN_BTN       = pygame.Rect(_A.x + 226, CONTENT_Y + 4, 110, 28)
# Instruction text below the buttons
INSTR_Y = CONTENT_Y + 36   # "Select fuel -> click zone; or Clean -> drag to scrub"

GRILL_RECT  = pygame.Rect(_A.x + 30, CONTENT_Y + 56, 620, 148)
TRAY_RECT   = pygame.Rect(_A.x + 30, CONTENT_Y + 368, 620, 88)
QUEUE_Y     = CONTENT_Y + 278
SLIDER_RECT = pygame.Rect(_A.x + 680, CONTENT_Y + 56, 28, 148)
SEND_BTN    = pygame.Rect(_A.x + 680, CONTENT_Y + 368, 148, 42)

SLOT_W = GRILL_RECT.width // GRILL_ZONE_COUNT


ASSET_DIR = Path(__file__).resolve().parent.parent / "assets" / "meats"

MEAT_IMAGE_FILES = {
    "asado_de_tira": {
        "raw": "AsadoDeTiraRaw.png",
        "cooked": "AsadoDeTiraCooked.png",
    },
    "vacio": {
        "raw": "VacioRaw.png",
        "cooked": "VacioCooked.png",
    },
    "matambre": {
        "raw": "MatambreRaw.png",
        "cooked": "Matambre Cooked.png",
    },
    "entraña": {
        "raw": "Entrana Raw.png",
        "cooked": "Entrana cooked.png",
    },
    "chorizo": {"single": "Chorizo.png"},
    "morcilla": {"single": "Morcilla.png"},
    "provoleta": {"single": "Provoleta.png"},
}


def _load_image(path: Path) -> Optional[pygame.Surface]:
    try:
        return pygame.image.load(str(path)).convert_alpha()
    except Exception:
        return None


def _scale_to_fit(image: Optional[pygame.Surface], size: tuple[int, int]) -> Optional[pygame.Surface]:
    if image is None:
        return None
    max_w, max_h = size
    iw, ih = image.get_size()
    if iw <= 0 or ih <= 0 or max_w <= 0 or max_h <= 0:
        return None
    ratio = min(max_w / iw, max_h / ih)
    new_size = (max(1, int(iw * ratio)), max(1, int(ih * ratio)))
    return pygame.transform.smoothscale(image, new_size)


class GrillMeatItem:
    def __init__(self, meat_id: str, slot: int):
        self.meat_id     = meat_id
        self.slot        = slot
        # Whether the grate was clean at the moment this meat was placed.
        # Used for end-of-station cleanliness scoring.
        self.placed_on_clean_grate: bool = False
        self.temp        = float(AMBIENT_TEMP)
        self.removed     = False
        self.dragging    = False
        self.drag_offset = (0, 0)
        self.on_grill    = True
        self.rect        = self._default_rect()

    def _default_rect(self) -> pygame.Rect:
        x = GRILL_RECT.x + self.slot * SLOT_W + SLOT_W // 2 - 30
        y = GRILL_RECT.centery - 20
        return pygame.Rect(x, y, 60, 40)

    def reset_pos(self):
        self.rect = self._default_rect()

    def temp_color(self) -> tuple:
        pct = self.temp / 100.0
        if pct < 0.3:
            return C_MEAT_RAW
        elif pct < 0.6:
            t = (pct - 0.3) / 0.3
            return tuple(int(C_MEAT_RAW[i] + (C_MEAT_COOKED[i]-C_MEAT_RAW[i])*t) for i in range(3))
        elif pct < 1.0:
            t = (pct - 0.6) / 0.4
            return tuple(int(C_MEAT_COOKED[i] + (C_MEAT_BURNT[i]-C_MEAT_COOKED[i])*t) for i in range(3))
        return C_MEAT_BURNT


class GrillStation:
    BRUSH_R = 28

    def __init__(self, ticket_holder: TicketHolder):
        self.ticket_holder  = ticket_holder
        self.active_ticket: Optional[OrderTicket] = None

        self.slot_fuel: List[str] = [FUEL_NONE] * GRILL_ZONE_COUNT
        # Per-slot dirt surfaces (one per slot, independently cleaned)
        self.slot_dirt:       List[Optional[pygame.Surface]] = [None] * GRILL_ZONE_COUNT
        self.slot_clean_pct:  List[float] = [0.0] * GRILL_ZONE_COUNT
        self.slot_needs_clean: List[bool] = [True] * GRILL_ZONE_COUNT
        self._init_all_dirt()

        self.cleaning_mode  = False
        self.is_mouse_down  = False
        self.fuel_palette_active: Optional[str] = None

        self.grill_height   = 0.5
        self.height_dragging = False
        self.slider_handle  = pygame.Rect(SLIDER_RECT.x-6, SLIDER_RECT.centery-10, 40, 20)
        self._update_handle_pos()

        self.grill_items:    List[GrillMeatItem] = []
        self.done_items:     List[GrillMeatItem] = []
        self.drag_item:      Optional[GrillMeatItem] = None
        self.drag_from_tray: Optional[str] = None
        self.pending_meats:  List[str] = []

        self.smoke:       List[Dict] = []
        self.smoke_timer: float = 0.0
        self.message      = ""
        self.message_timer = 0.0

        # Set to True once all meat is in the done tray -> game routes automatically
        self.ready_to_send = False

        self.meat_image_cache: Dict[tuple, Optional[pygame.Surface]] = {}
        self.drag_from_tray_index: Optional[int] = None

    # ── Dirt surfaces ──────────────────────────────────────────────────────────

    def _init_all_dirt(self):
        for i in range(GRILL_ZONE_COUNT):
            self._init_slot_dirt(i)

    def _init_slot_dirt(self, slot: int):
        surf = pygame.Surface((SLOT_W, GRILL_RECT.h), pygame.SRCALPHA)
        surf.fill((0, 0, 0, 210))
        self.slot_dirt[slot]       = surf
        self.slot_clean_pct[slot]  = 0.0
        self.slot_needs_clean[slot] = True

    def _redirty_slot(self, slot: int):
        """Re-dirty a slot after meat is removed from it."""
        self._init_slot_dirt(slot)

    def _scrub_slot(self, slot: int, lx_in_slot: int, ly_in_grill: int):
        surf = self.slot_dirt[slot]
        if surf is None:
            return
        pygame.draw.circle(surf, (0, 0, 0, 0), (lx_in_slot, ly_in_grill), self.BRUSH_R)
        self.slot_clean_pct[slot] = self._compute_slot_clean_pct(slot)
        if self.slot_clean_pct[slot] >= 0.95:
            self.slot_needs_clean[slot] = False
            if self.cleaning_mode:
                # Check if all active slots are now clean
                active = self._active_slots()
                if all(not self.slot_needs_clean[s] for s in active):
                    self.cleaning_mode = False

    def _compute_slot_clean_pct(self, slot: int) -> float:
        surf = self.slot_dirt[slot]
        if surf is None:
            return 1.0
        step = 10
        total = clean = 0
        for x in range(0, SLOT_W, step):
            for y in range(0, GRILL_RECT.h, step):
                total += 1
                if surf.get_at((min(x, SLOT_W-1), min(y, GRILL_RECT.h-1)))[3] < 50:
                    clean += 1
        return clean / max(total, 1)

    def _active_slots(self) -> List[int]:
        """Slots that have or had meat (need to track cleanliness)."""
        n = max(len([m for m in (self.active_ticket.items if self.active_ticket else [])
                     if m not in EXTRAS]), 1)
        return list(range(min(n, GRILL_ZONE_COUNT)))

    # ── Public ─────────────────────────────────────────────────────────────────

    def load_ticket(self, ticket: OrderTicket):
        self.active_ticket   = ticket
        self.slot_fuel       = [FUEL_NONE] * GRILL_ZONE_COUNT
        self.grill_height    = 0.5
        self.grill_items     = []
        self.done_items      = []
        self.drag_item       = None
        self.drag_from_tray  = None
        self.pending_meats   = [m for m in ticket.items if m not in EXTRAS]
        self.cleaning_mode   = False
        self.fuel_palette_active = None
        self.ready_to_send   = False
        self.drag_from_tray_index = None
        self._init_all_dirt()
        self._update_handle_pos()

    # ── Events ─────────────────────────────────────────────────────────────────

    def handle_events(self, events, mouse_pos):
        mx, my = mouse_pos
        for event in events:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.is_mouse_down = True
                self._on_click(mx, my)
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                self.is_mouse_down = False
                self._on_release(mx, my)
            elif event.type == pygame.MOUSEMOTION:
                self._on_drag(mx, my)

    def _on_click(self, mx, my):
        # Fuel palette
        if FUEL_BTN_LENA.collidepoint(mx, my):
            # Clicking the active fuel again deselects it.
            self.fuel_palette_active = None if self.fuel_palette_active == FUEL_LENA else FUEL_LENA
            self.cleaning_mode = False
            return
        if FUEL_BTN_CARBON.collidepoint(mx, my):
            # Clicking the active fuel again deselects it.
            self.fuel_palette_active = None if self.fuel_palette_active == FUEL_CARBON else FUEL_CARBON
            self.cleaning_mode = False
            return
        if CLEAN_BTN.collidepoint(mx, my):
            self.cleaning_mode = not self.cleaning_mode
            self.fuel_palette_active = None
            return

        # Paint fuel on slot
        if self.fuel_palette_active and GRILL_RECT.collidepoint(mx, my):
            slot = self._slot_at(mx, my)
            if slot is not None:
                self.slot_fuel[slot] = self.fuel_palette_active
            return

        # Scrub on click
        if self.cleaning_mode and GRILL_RECT.collidepoint(mx, my):
            slot = self._slot_at(mx, my)
            if slot is not None:
                lx = (mx - GRILL_RECT.x) - slot * SLOT_W
                ly = my - GRILL_RECT.y
                self._scrub_slot(slot, lx, ly)
            return

        # Height slider
        if self.slider_handle.collidepoint(mx, my):
            self.height_dragging = True
            return

        # Pick up grill meat — check every item, pick topmost hit
        hit = None
        for item in self.grill_items:
            if not item.removed and item.rect.collidepoint(mx, my):
                hit = item
        if hit:
            hit.dragging    = True
            hit.drag_offset = (hit.rect.x - mx, hit.rect.y - my)
            self.drag_item  = hit
            return

        # Drag from pending queue
        for i, mid in enumerate(self.pending_meats):
            r = self._pending_rect(i)
            if r.collidepoint(mx, my):
                self.drag_from_tray = mid
                self.drag_from_tray_index = i
                return

        # Send tray button
        if SEND_BTN.collidepoint(mx, my) and self._can_send():
            self._finish()

    def _on_release(self, mx, my):
        self.height_dragging = False

        # Drop meat from queue onto grill
        if self.drag_from_tray:
            slot = self._slot_at(mx, my)
            if slot is not None and not self._slot_occupied(slot):
                # Require fuel in the slot before placing meat.
                if self.slot_fuel[slot] == FUEL_NONE:
                    self.message = "Place fuel on that zone first!"
                    self.message_timer = 1.6
                    self.drag_from_tray = None
                    self.drag_from_tray_index = None
                    return
                item = GrillMeatItem(self.drag_from_tray, slot)
                item.placed_on_clean_grate = (not self.slot_needs_clean[slot])
                self.grill_items.append(item)
                self.pending_meats.remove(self.drag_from_tray)
                self.message = f"{MEATS[self.drag_from_tray][0]} on the grill!"
                self.message_timer = 1.5
            self.drag_from_tray = None
            self.drag_from_tray_index = None

        # Drop grill meat onto done tray
        if self.drag_item:
            if TRAY_RECT.collidepoint(mx, my):
                self.drag_item.removed = True
                self.drag_item.on_grill = False
                self.done_items.append(self.drag_item)
                self.grill_items.remove(self.drag_item)
                # Re-dirty that slot
                self._redirty_slot(self.drag_item.slot)
                self.message = (f"{MEATS[self.drag_item.meat_id][0]} "
                                f"off at {int(self.drag_item.temp)}°C")
                self.message_timer = 2.0
                # Auto-send once all meats are done
                grill_meats = [m for m in self.active_ticket.items if m not in EXTRAS] \
                              if self.active_ticket else []
                if (not self.grill_items and not self.pending_meats and
                        len(self.done_items) >= len(grill_meats)):
                    self.ready_to_send = True
            else:
                self.drag_item.reset_pos()
            self.drag_item.dragging = False
            self.drag_item = None

    def _on_drag(self, mx, my):
        if self.height_dragging:
            rel = (my - SLIDER_RECT.y) / max(SLIDER_RECT.height, 1)
            self.grill_height = max(GRILL_MIN_HEIGHT, min(GRILL_HEIGHT_MAX, rel))
            self._update_handle_pos()

        if self.drag_item:
            self.drag_item.rect.x = mx + self.drag_item.drag_offset[0]
            self.drag_item.rect.y = my + self.drag_item.drag_offset[1]

        if self.cleaning_mode and self.is_mouse_down and GRILL_RECT.collidepoint(mx, my):
            slot = self._slot_at(mx, my)
            if slot is not None:
                lx = (mx - GRILL_RECT.x) - slot * SLOT_W
                ly = my - GRILL_RECT.y
                self._scrub_slot(slot, lx, ly)

    # ── Helpers ────────────────────────────────────────────────────────────────

    def _update_handle_pos(self):
        hy = int(SLIDER_RECT.y + self.grill_height * SLIDER_RECT.height)
        self.slider_handle.centerx = SLIDER_RECT.centerx
        self.slider_handle.centery = max(SLIDER_RECT.y+10, min(SLIDER_RECT.bottom-10, hy))

    def _slot_at(self, mx: int, my: int) -> Optional[int]:
        if not GRILL_RECT.collidepoint(mx, my):
            return None
        return min((mx - GRILL_RECT.x) // SLOT_W, GRILL_ZONE_COUNT - 1)

    def _slot_occupied(self, slot: int) -> bool:
        return any(item.slot == slot for item in self.grill_items)

    def _cook_rate(self, slot: int) -> float:
        h    = max(self.grill_height, 0.05)
        base = GRILL_BASE_RATE / (h ** GRILL_HEIGHT_EXP)
        fuel = self.slot_fuel[slot]
        if fuel == FUEL_LENA:   return base * 1.1
        if fuel == FUEL_CARBON: return base * 1.0
        return 0.0

    def _pending_rect(self, idx: int) -> pygame.Rect:
        return pygame.Rect(GRILL_RECT.x + idx * 90, QUEUE_Y, 82, 44)

    def _can_send(self) -> bool:
        if not self.active_ticket:
            return False
        grill_meats = [m for m in self.active_ticket.items if m not in EXTRAS]
        return (len(self.done_items) >= len(grill_meats) and
                not self.pending_meats and not self.grill_items)

    def _finish(self):
        if not self.active_ticket:
            return
        t = self.active_ticket
        fuel_counts = {FUEL_LENA: self.slot_fuel.count(FUEL_LENA),
                       FUEL_CARBON: self.slot_fuel.count(FUEL_CARBON)}
        dominant = max(fuel_counts, key=fuel_counts.get) if any(fuel_counts.values()) else FUEL_NONE
        t.scores["fuel"]  = SCORE_FUEL_CORRECT if dominant == t.fuel_pref else SCORE_FUEL_WRONG
        # Clean score:
        #  - +1 per meat if it was placed on a clean grate
        #  - If not all meats were placed on clean grates, apply an additional
        #    penalty of -(dirty_count / #meats). This yields:
        #      all clean  -> +#meats
        #      none clean -> -1
        #      partial    -> +(clean_count) - (dirty_count/#meats)
        meats_total = len([m for m in t.items if m not in EXTRAS])
        if meats_total <= 0:
            t.scores["clean"] = 0.0
        else:
            clean_count = sum(1 for it in self.done_items if it.placed_on_clean_grate)
            dirty_count = max(0, meats_total - clean_count)
            t.scores["clean"] = round(float(clean_count) - (dirty_count / float(meats_total)), 2)
        for item in self.done_items:
            pref = t.preferences.get(item.meat_id)
            if pref:
                # Temperature accuracy: start from SCORE_GRILL_MULT and
                # deduct 0.1 points per degree over/under the target.
                deg_off = abs(float(item.temp) - float(pref.target_temp))
                pts = SCORE_GRILL_MULT - SCORE_GRILL_DEG_PENALTY * deg_off
                # Keep some floor so very bad temps still show a negative score.
                pts = max(-SCORE_GRILL_MULT, pts)
                t.scores[f"grill_{item.meat_id}"] = round(pts, 2)
        t.grill_done = True
        self.message = "Tray sent to Prep! Head over."
        self.message_timer = 3.0

    # ── Update ─────────────────────────────────────────────────────────────────

    def update(self, dt: float):
        for item in self.grill_items:
            if not item.dragging:
                item.temp = min(item.temp + self._cook_rate(item.slot) * dt, 120.0)

        self.smoke_timer -= dt
        if self.smoke_timer <= 0 and self.grill_items:
            self.smoke_timer = 0.3
            for item in self.grill_items:
                self.smoke.append({
                    "x": float(item.rect.centerx + random.randint(-12, 12)),
                    "y": float(item.rect.top),
                    "vy": -random.uniform(30, 70),
                    "vx": random.uniform(-15, 15),
                    "life": random.uniform(0.8, 1.8),
                    "max_life": 1.5,
                    "r": random.randint(8, 18),
                })
        for s in list(self.smoke):
            s["life"] -= dt
            s["y"]    += s["vy"] * dt
            s["x"]    += s["vx"] * dt
            if s["life"] <= 0:
                self.smoke.remove(s)

        if self.message_timer > 0:
            self.message_timer -= dt

        # Auto-finish when all meat is done
        if self.ready_to_send and not self.active_ticket.grill_done:
            self._finish()
            self.ready_to_send = False

        self.meat_image_cache: Dict[tuple, Optional[pygame.Surface]] = {}
        self.drag_from_tray_index: Optional[int] = None

    # ── Draw ───────────────────────────────────────────────────────────────────

    def draw(self, surface: pygame.Surface, mouse_pos):
        mx, my = mouse_pos
        area   = ORDER_AREA_RECT
        draw_panel(surface, area)
        draw_text(surface, "GRILL STATION", area.x+14, HEADER_Y, size=16, color=C_ACCENT, bold=True)
        pygame.draw.line(surface, C_ACCENT, (area.x+8, CONTENT_Y+2), (area.right-8, CONTENT_Y+2), 1)

        self._draw_controls(surface, mx, my)
        self._draw_grill(surface)
        self._draw_dirt_overlay(surface)
        # Draw tray BEFORE meats so meats appear on top
        self._draw_tray(surface)
        self._draw_meats(surface)
        self._draw_smoke(surface)
        self._draw_thermometers(surface)
        self._draw_slider(surface, mx, my)
        self._draw_queue(surface, mx, my)
        self._draw_send_button(surface, mx, my)

        if self.message_timer > 0:
            draw_text(surface, self.message, area.centerx, area.bottom-18,
                      size=14, color=C_GREEN, center=True)

        if self.cleaning_mode:
            r = self.BRUSH_R
            s = pygame.Surface((r*2+2, r*2+2), pygame.SRCALPHA)
            pygame.draw.circle(s, (255,255,200,50),  (r+1,r+1), r)
            pygame.draw.circle(s, (255,255,200,160), (r+1,r+1), r, 2)
            surface.blit(s, (mx-r-1, my-r-1))

    def _draw_controls(self, surface, mx, my):
        lena_active = self.fuel_palette_active == FUEL_LENA
        carb_active = self.fuel_palette_active == FUEL_CARBON

        # Small icons above controls (sticks for Lena, coal for Carbon, brush for Clean)
        self._draw_control_icons(surface)

        draw_button(surface, FUEL_BTN_LENA,   "Lena",
                    hovered=FUEL_BTN_LENA.collidepoint(mx,my),   active=lena_active, font_size=13)
        draw_button(surface, FUEL_BTN_CARBON, "Carbon",
                    hovered=FUEL_BTN_CARBON.collidepoint(mx,my), active=carb_active, font_size=13)
        clean_label = "Scrubbing..." if self.cleaning_mode else "Clean Grate"
        draw_button(surface, CLEAN_BTN, clean_label,
                    hovered=CLEAN_BTN.collidepoint(mx,my), active=self.cleaning_mode, font_size=13)

        # Instructions BELOW the buttons
        draw_text(surface,
                  "Select fuel -> click a grill zone before placing meat   |   Clean Grate -> drag to scrub each slot",
                  _A.x+30, INSTR_Y, size=11, color=C_TEXT_DIM)

        # Per-slot clean progress bars shown at bottom of each slot
        # (drawn here so they appear over the grill but under meat)
        slot_w = GRILL_RECT.width // GRILL_ZONE_COUNT
        for i in range(GRILL_ZONE_COUNT):
            bar_x = GRILL_RECT.x + i * slot_w + 4
            bar_y = GRILL_RECT.bottom - 16
            bar_w = slot_w - 8
            pct   = self.slot_clean_pct[i]
            pygame.draw.rect(surface, (30,30,30), pygame.Rect(bar_x, bar_y, bar_w, 8), border_radius=3)
            if pct > 0:
                col = (80,200,80) if pct > 0.95 else (200,180,50)
                pygame.draw.rect(surface, col,
                                 pygame.Rect(bar_x, bar_y, int(bar_w*pct), 8), border_radius=3)
            pygame.draw.rect(surface, C_TEXT_DIM, pygame.Rect(bar_x, bar_y, bar_w, 8), 1, border_radius=3)

    def _draw_grill(self, surface):
        pygame.draw.rect(surface, C_COAL, GRILL_RECT, border_radius=8)
        pygame.draw.rect(surface, C_GRILL_GREY, GRILL_RECT, 3, border_radius=8)

        heat_alpha = max(0, min(80, int(80*(1-self.grill_height))))
        if heat_alpha > 0:
            glow = pygame.Surface((GRILL_RECT.w, GRILL_RECT.h), pygame.SRCALPHA)
            glow.fill((*C_GRILL_HOT, heat_alpha))
            surface.blit(glow, GRILL_RECT.topleft)

        for i in range(GRILL_ZONE_COUNT):
            x    = GRILL_RECT.x + i * SLOT_W
            fuel = self.slot_fuel[i]
            if fuel == FUEL_LENA:
                tint = pygame.Surface((SLOT_W, GRILL_RECT.h), pygame.SRCALPHA)
                tint.fill((120,60,10,45))
                surface.blit(tint, (x, GRILL_RECT.y))
                draw_text(surface, "Lena", x+SLOT_W//2, GRILL_RECT.y+10,
                          size=10, color=(200,150,80), center=True)
            elif fuel == FUEL_CARBON:
                tint = pygame.Surface((SLOT_W, GRILL_RECT.h), pygame.SRCALPHA)
                tint.fill((40,40,80,45))
                surface.blit(tint, (x, GRILL_RECT.y))
                draw_text(surface, "Carbon", x+SLOT_W//2, GRILL_RECT.y+10,
                          size=10, color=(150,150,220), center=True)
            else:
                draw_text(surface, "No fuel", x+SLOT_W//2, GRILL_RECT.y+10,
                          size=10, color=C_TEXT_DIM, center=True)

        # Grill bars
        for i in range(GRILL_ZONE_COUNT+1):
            x = GRILL_RECT.x + i * SLOT_W
            pygame.draw.line(surface, C_GRILL_GREY, (x, GRILL_RECT.y), (x, GRILL_RECT.bottom), 2)
        for y_off in range(0, GRILL_RECT.height, 16):
            pygame.draw.line(surface, (55,55,55),
                             (GRILL_RECT.x, GRILL_RECT.y+y_off),
                             (GRILL_RECT.right, GRILL_RECT.y+y_off), 1)

        draw_text(surface, f"Height {int((1-self.grill_height)*100)}%",
                  SLIDER_RECT.centerx, GRILL_RECT.y-14, size=11, color=C_TEXT_DIM, center=True)

    def _draw_dirt_overlay(self, surface):
        for i in range(GRILL_ZONE_COUNT):
            surf = self.slot_dirt[i]
            if surf and self.slot_needs_clean[i]:
                surface.blit(surf, (GRILL_RECT.x + i * SLOT_W, GRILL_RECT.y))

    def _get_meat_image(self, meat_id: str, state: str, size: tuple[int, int]) -> Optional[pygame.Surface]:
        key = (meat_id, state, size)
        if key in self.meat_image_cache:
            return self.meat_image_cache[key]
        spec = MEAT_IMAGE_FILES.get(meat_id, {})
        filename = spec.get(state) or spec.get("single")
        image = _scale_to_fit(_load_image(ASSET_DIR / filename), size) if filename else None
        self.meat_image_cache[key] = image
        return image

    def _draw_meat_sprite(self, surface: pygame.Surface, rect: pygame.Rect, meat_id: str, state: str, *, fallback_color: tuple, show_label: bool = False, temp_text: Optional[str] = None):
        image = self._get_meat_image(meat_id, state, (rect.w - 6, rect.h - 6))
        if image is not None:
            pygame.draw.rect(surface, C_PANEL_LIGHT, rect, border_radius=6)
            pygame.draw.rect(surface, C_GRILL_GREY, rect, 2, border_radius=6)
            img_rect = image.get_rect(center=rect.center)
            surface.blit(image, img_rect)
        else:
            pygame.draw.rect(surface, fallback_color, rect, border_radius=5)
            pygame.draw.rect(surface, C_GRILL_GREY, rect, 2, border_radius=5)
            if state == "cartoon":
                for gx in range(rect.x+6, rect.right-6, 11):
                    intensity = min(1.0, 0.75)
                    mc = tuple(int(c*(1-intensity*0.7)) for c in fallback_color)
                    pygame.draw.line(surface, mc, (gx, rect.y+3), (gx, rect.bottom-3), 2)
        if show_label:
            draw_text(surface, MEATS[meat_id][0][:8], rect.centerx, rect.centery-8, size=9, color=C_WHITE, bold=True, center=True)
        if temp_text:
            draw_text(surface, temp_text, rect.centerx, rect.centery+10, size=9, color=C_WHITE, center=True)

    def _draw_meats(self, surface):
        # Draw done-tray meats AFTER the tray background, then on-grill meats last (topmost)
        for i, item in enumerate(self.done_items):
            dx  = TRAY_RECT.x + 8 + i * 82
            dy  = TRAY_RECT.y + 18
            r   = pygame.Rect(dx, dy, 72, 48)
            self._draw_meat_sprite(
                surface, r, item.meat_id, "cooked",
                fallback_color=item.temp_color(),
                show_label=False,
                temp_text=f"{int(item.temp)}C",
            )

        for item in self.grill_items:
            self._draw_meat_sprite(
                surface, item.rect, item.meat_id, "cartoon",
                fallback_color=item.temp_color(),
                show_label=False,
            )

    def _draw_smoke(self, surface):
        for s in self.smoke:
            alpha = max(0, min(255, int(180*(s["life"]/max(s["max_life"],0.01)))))
            r = max(1, s["r"])
            ss = pygame.Surface((r*2+1, r*2+1), pygame.SRCALPHA)
            pygame.draw.circle(ss, (180,180,180,alpha), (r,r), r)
            surface.blit(ss, (int(s["x"])-r, int(s["y"])-r))

    def _draw_thermometers(self, surface):
        if not self.grill_items or not self.active_ticket:
            return
        for item in self.grill_items:
            pref   = self.active_ticket.preferences.get(item.meat_id)
            target = pref.target_temp if pref else 65.0
            tx = GRILL_RECT.x + item.slot * SLOT_W + SLOT_W//2 - 7
            ty = GRILL_RECT.bottom + 20   # below the clean bars
            draw_thermometer(surface, tx, ty, item.temp, target,
                             MEATS[item.meat_id][0][:5], width=14, height=50)

    def _draw_slider(self, surface, mx, my):
        r = SLIDER_RECT
        pygame.draw.rect(surface, C_COAL, r, border_radius=5)
        pygame.draw.rect(surface, C_GRILL_GREY, r, 2, border_radius=5)
        fill_h = int(r.height * self.grill_height)
        pygame.draw.rect(surface, (60,120,60),
                         pygame.Rect(r.x, r.bottom-fill_h, r.width, fill_h), border_radius=4)
        hov = self.slider_handle.collidepoint(mx, my)
        col = C_ACCENT if (hov or self.height_dragging) else C_PANEL_LIGHT
        pygame.draw.rect(surface, col, self.slider_handle, border_radius=4)
        draw_text(surface, "Far",    r.centerx, r.y-13,    size=10, color=C_TEXT_DIM, center=True)
        draw_text(surface, "Close",  r.centerx, r.bottom+5, size=10, color=C_TEXT_DIM, center=True)
        draw_text(surface, "Height", r.centerx, r.bottom+18,size=10, color=C_TEXT_DIM, center=True)

    def _draw_queue(self, surface, mx, my):
        if self.pending_meats:
            draw_text(surface, "Drag meat to a grill zone:", GRILL_RECT.x, QUEUE_Y-18,
                      size=12, color=C_TEXT_DIM)
        for i, mid in enumerate(self.pending_meats):
            if self.drag_from_tray == mid and self.drag_from_tray_index == i:
                continue
            r = self._pending_rect(i)
            hov = r.collidepoint(mx, my)
            base = C_MEAT_RAW
            raw_bg = (min(255, base[0] + 55), min(255, base[1] + 45), min(255, base[2] + 45))
            raw_bg_h = (min(255, raw_bg[0] + 20), min(255, raw_bg[1] + 20), min(255, raw_bg[2] + 20))
            draw_rounded_rect(surface, r, raw_bg_h if hov else raw_bg, radius=6, border_color=C_TEXT_DIM, border_width=1)
            self._draw_meat_sprite(surface, r.inflate(-10, -8), mid, "raw", fallback_color=base, show_label=False)

        if self.drag_from_tray:
            drag_r = pygame.Rect(mx - 41, my - 22, 82, 44)
            self._draw_meat_sprite(surface, drag_r.inflate(-4, -4), self.drag_from_tray, "raw", fallback_color=C_MEAT_RAW, show_label=False)

    def _draw_control_icons(self, surface: pygame.Surface):
        """Draw small schematic icons above the fuel/clean buttons."""
        # Icon baseline just above the control row
        icon_y = FUEL_BTN_LENA.y - 18

        # Lena: little sticks
        cx = FUEL_BTN_LENA.centerx
        for dx in (-10, 0, 10):
            pygame.draw.line(surface, (160, 90, 30), (cx + dx - 10, icon_y + 14), (cx + dx + 10, icon_y + 2), 3)
            pygame.draw.line(surface, (120, 70, 25), (cx + dx - 12, icon_y + 14), (cx + dx + 8, icon_y + 2), 1)

        # Carbon: black coal chunks
        cx = FUEL_BTN_CARBON.centerx
        for (dx, dy, rr) in [(-10, 10, 5), (2, 7, 6), (12, 12, 4)]:
            pygame.draw.circle(surface, (25, 25, 25), (cx + dx, icon_y + dy), rr)
            pygame.draw.circle(surface, (70, 70, 70), (cx + dx - 1, icon_y + dy - 1), max(1, rr - 2))

        # Clean: brush
        cx = CLEAN_BTN.centerx
        # handle
        pygame.draw.line(surface, (150, 110, 60), (cx - 8, icon_y + 14), (cx + 10, icon_y + 4), 4)
        # ferrule
        pygame.draw.line(surface, (180, 180, 180), (cx + 7, icon_y + 7), (cx + 13, icon_y + 2), 4)
        # bristles
        for i in range(4):
            pygame.draw.line(surface, (230, 230, 230),
                             (cx + 12 + i * 2, icon_y + 4),
                             (cx + 10 + i * 2, icon_y + 14), 2)

    def _draw_tray(self, surface):
        pygame.draw.rect(surface, C_PANEL, TRAY_RECT, border_radius=7)
        pygame.draw.rect(surface, C_TEXT_DIM, TRAY_RECT, 2, border_radius=7)
        draw_text(surface, "Done Tray - drag cooked meat here",
                  TRAY_RECT.centerx, TRAY_RECT.y+6, size=11, color=C_TEXT_DIM, center=True)

    def _draw_send_button(self, surface, mx, my):
        can = self._can_send()
        hov = SEND_BTN.collidepoint(mx, my) and can
        draw_button(surface, SEND_BTN, "Send to Prep ->",
                    hovered=hov, disabled=not can, font_size=13)
        if not can and self.active_ticket:
            hints = []
            if self.pending_meats: hints.append("place all meats")
            if self.grill_items:   hints.append("remove from grill")
            if hints:
                draw_text(surface, "Need: "+", ".join(hints),
                          SEND_BTN.centerx, SEND_BTN.bottom+10, size=10,
                          color=C_TEXT_DIM, center=True)
