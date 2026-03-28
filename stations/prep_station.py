"""
Prep Station – salt shaking and extras selection.
Layout (top to bottom):
  Header
  Instruction text
  Salt shaker home (top-right area)
  Meat tray (pushed down so shaker fits above)
  Extras panel (below meat)
  Done button
"""

from __future__ import annotations
import pygame
import math
import random
from pathlib import Path
from typing import List, Optional, Dict

from core.constants import (
    C_PANEL, C_PANEL_LIGHT, C_ACCENT, C_TEXT, C_TEXT_DIM,
    C_WHITE, C_SALT_WHITE, C_TRAY, C_GREEN, C_RED, C_YELLOW,
    MEATS, EXTRAS, GRILL_MEATS, ALL_EXTRAS, ORDER_AREA_RECT,
    STATION_HEADER_H,
    SCORE_SALT_PER_CORRECT_SHAKE, SCORE_SALT_CORRECT_BONUS, SCORE_SALT_COVERAGE_MULT,
)
from core.ui import draw_text, draw_button, draw_panel, draw_rounded_rect
from core.order import OrderTicket
from core.ticket_holder import TicketHolder

_A = ORDER_AREA_RECT
HEADER_Y  = _A.y + 6
CONTENT_Y = _A.y + STATION_HEADER_H + 8   # ~126

# Shaker lives at top-right so it can be dragged down over the meat
SHAKER_HOME_X = _A.x + 780
SHAKER_HOME_Y = CONTENT_Y + 10            # ~136  – top of usable area

# Meat tray pushed well down so the shaker area is clear above it
MEAT_TRAY_Y  = CONTENT_Y + 120            # ~246  – plenty of room above for shaker
MEAT_SLOT_W  = 110
MEAT_SLOT_H  = 72
MEAT_GAP     = 12
MEAT_START_X = _A.x + 30

# Extras panel below the meat tray
EXTRAS_LABEL_Y = MEAT_TRAY_Y + MEAT_SLOT_H + 34   # nudged down to clear header overlap
EXTRAS_ROW_Y   = EXTRAS_LABEL_Y + 36
EXTRA_ICON_W   = 100
EXTRA_ICON_H   = 52
EXTRA_GAP      = 12

DONE_BTN_RECT  = pygame.Rect(_A.x + 700, EXTRAS_ROW_Y + 10, 148, 42)


class SaltParticle:
    def __init__(self, x, y):
        self.x    = float(x)
        self.y    = float(y)
        self.vx   = random.uniform(-55, 55)
        self.vy   = random.uniform(15, 70)
        # Shorter lifetime -> salt falls a shorter vertical distance (about half).
        self.life = random.uniform(0.25, 0.6)
        self.r    = random.randint(2, 4)
        self.landed = False
        self.land_x = x
        self.land_y = y

    def update(self, dt):
        if not self.landed:
            self.x   += self.vx * dt
            self.y   += self.vy * dt
            self.vy  += 160 * dt   # gravity
            self.life -= dt
            if self.life <= 0:
                self.landed = True
                self.land_x = self.x
                self.land_y = self.y


# ── Extra art ──────────────────────────────────────────────────────────────────

def _draw_chorizo(surface, rect: pygame.Rect):
    pygame.draw.ellipse(surface, (160, 60, 40), rect)
    pygame.draw.ellipse(surface, (120, 40, 20), rect, 2)
    for i in range(3):
        x1 = rect.x + 10 + i * 15
        pygame.draw.line(surface, (100, 30, 10),
                         (x1, rect.y + 6), (x1 + 8, rect.bottom - 6), 2)


def _draw_morcilla(surface, rect: pygame.Rect):
    pygame.draw.ellipse(surface, (40, 20, 30), rect)
    pygame.draw.ellipse(surface, (80, 40, 60), rect, 2)
    rng = random.Random(42)   # deterministic dots
    for _ in range(6):
        dx = rng.randint(rect.x + 6, rect.right - 6)
        dy = rng.randint(rect.y + 6, rect.bottom - 6)
        pygame.draw.circle(surface, (90, 50, 70), (dx, dy), 2)


def _draw_provoleta(surface, rect: pygame.Rect):
    cx, cy = rect.centerx, rect.centery
    r = min(rect.w, rect.h) // 2 - 2
    pygame.draw.circle(surface, (230, 200, 100), (cx, cy), r)
    pygame.draw.circle(surface, (190, 160, 60), (cx, cy), r, 2)
    for dx, dy in [(-6, -4), (4, -6), (0, 6), (-4, 4), (6, 2)]:
        pygame.draw.circle(surface, (200, 170, 70), (cx + dx, cy + dy), 3)


EXTRA_DRAW_FNS = {
    "chorizo"  : _draw_chorizo,
    "morcilla" : _draw_morcilla,
    "provoleta": _draw_provoleta,
}

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets" / "meats"
MEAT_IMAGE_FILES = {
    "asado_de_tira": {"cooked": "AsadoDeTiraCooked.png"},
    "vacio": {"cooked": "VacioCooked.png"},
    "matambre": {"cooked": "Matambre Cooked.png"},
    "entraña": {"cooked": "Entrana cooked.png"},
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


# ── Station class ──────────────────────────────────────────────────────────────

class PrepStation:
    def __init__(self, ticket_holder: TicketHolder):
        self.ticket_holder = ticket_holder
        self.active_ticket: Optional[OrderTicket] = None

        self.meat_ids: List[str] = []
        self.extras_chosen: Dict[str, int] = {ex: 0 for ex in ALL_EXTRAS}

        self.shaker_rect   = pygame.Rect(SHAKER_HOME_X, SHAKER_HOME_Y, 36, 80)
        self.shaker_held   = False
        self.shaker_offset = (0, 0)
        # Click-vs-drag tracking: salt should only dispense on click release.
        self._shaker_press_pos = (0, 0)
        self._shaker_moved = False

        self.salt_on_meat: Dict[str, int] = {}
        self.salt_total_grains = 0
        self.shakes_done = 0
        # Per-meat shake counts (orders can ask for different shake amounts).
        self.shakes_by_meat: Dict[str, int] = {}

        self.particles:    List[SaltParticle] = []
        self.landed_grains: List[tuple] = []

        self.message       = ""
        self.message_timer = 0.0
        self.done          = False
        self.meat_image_cache: Dict[tuple, Optional[pygame.Surface]] = {}

    def load_ticket(self, ticket: OrderTicket):
        self.active_ticket    = ticket
        self.meat_ids         = [m for m in ticket.items if m not in EXTRAS]
        self.extras_chosen    = {ex: 0 for ex in ALL_EXTRAS}
        self.salt_on_meat     = {m: 0 for m in self.meat_ids}
        self.salt_total_grains = 0
        self.shakes_done      = 0
        self.shakes_by_meat   = {m: 0 for m in self.meat_ids}
        self.particles        = []
        self.landed_grains    = []
        self.shaker_rect.topleft = (SHAKER_HOME_X, SHAKER_HOME_Y)
        self.done             = False

    # ── Layout helpers ─────────────────────────────────────────────────────────

    def _meat_rect(self, idx: int) -> pygame.Rect:
        x = MEAT_START_X + idx * (MEAT_SLOT_W + MEAT_GAP)
        return pygame.Rect(x, MEAT_TRAY_Y, MEAT_SLOT_W, MEAT_SLOT_H)

    def _extra_icon_rect(self, ei: int) -> pygame.Rect:
        x = _A.x + 30 + ei * (EXTRA_ICON_W + EXTRA_GAP)
        return pygame.Rect(x, EXTRAS_ROW_Y, EXTRA_ICON_W, EXTRA_ICON_H)

    def _qty_btn_rect(self, ei: int, qi: int) -> pygame.Rect:
        icon_r = self._extra_icon_rect(ei)
        x = icon_r.x + qi * 32
        # Move qty buttons lower so they don't cover the extra name label.
        y = icon_r.bottom + 20
        return pygame.Rect(x, y, 28, 24)

    # ── Events ─────────────────────────────────────────────────────────────────

    def handle_events(self, events, mouse_pos):
        mx, my = mouse_pos
        for event in events:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                # Grab shaker
                if self.shaker_rect.collidepoint(mx, my):
                    self.shaker_held   = True
                    self.shaker_offset = (self.shaker_rect.x - mx,
                                         self.shaker_rect.y - my)
                    self._shaker_press_pos = (mx, my)
                    self._shaker_moved = False

                # Extra qty buttons
                for ei, ex in enumerate(ALL_EXTRAS):
                    for qi in range(3):
                        if self._qty_btn_rect(ei, qi).collidepoint(mx, my):
                            self.extras_chosen[ex] = qi

                # Done button
                if DONE_BTN_RECT.collidepoint(mx, my) and self._can_finish():
                    self._finish()

            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                # Salt dispenses ONLY on click release (not while dragging).
                if self.shaker_held and not self._shaker_moved:
                    nozzle_x = self.shaker_rect.centerx
                    nozzle_y = self.shaker_rect.bottom
                    # Allow shaking in the space ABOVE the meat as well.
                    over = False
                    for i in range(len(self.meat_ids)):
                        r = self._meat_rect(i).inflate(16, 110)
                        r.y -= 55
                        if r.collidepoint(nozzle_x, nozzle_y):
                            over = True
                            break
                    if over:
                        self._do_shake()
                self.shaker_held = False

            elif event.type == pygame.MOUSEMOTION:
                if self.shaker_held:
                    # Mark as "drag" if the mouse moved meaningfully while held.
                    if not self._shaker_moved:
                        dx = mx - self._shaker_press_pos[0]
                        dy = my - self._shaker_press_pos[1]
                        if (dx*dx + dy*dy) > (6*6):
                            self._shaker_moved = True
                    self.shaker_rect.x = mx + self.shaker_offset[0]
                    self.shaker_rect.y = my + self.shaker_offset[1]

    def _do_shake(self):
        sx = self.shaker_rect.centerx
        sy = self.shaker_rect.bottom
        # Attribute this shake to the meat area under the nozzle (if any).
        shook_mid = None
        for i, mid in enumerate(self.meat_ids):
            r = self._meat_rect(i).inflate(16, 110)
            r.y -= 55
            if r.collidepoint(sx, sy):
                shook_mid = mid
                break
        for _ in range(random.randint(8, 14)):
            self.particles.append(SaltParticle(sx + random.randint(-6, 6), sy))
        self.shakes_done += 1
        if shook_mid is not None:
            self.shakes_by_meat[shook_mid] = int(self.shakes_by_meat.get(shook_mid, 0)) + 1

    # ── Logic ──────────────────────────────────────────────────────────────────

    def _can_finish(self) -> bool:
        return self.active_ticket is not None

    def _finish(self):
        if not self.active_ticket:
            return
        t = self.active_ticket

        on_meat  = sum(self.salt_on_meat.values())
        coverage = on_meat / max(self.salt_total_grains, 1)
        t.scores["salt_coverage"] = round(SCORE_SALT_COVERAGE_MULT * coverage, 2)

        # Salt shake scoring is PER-MEAT, not averaged across meats.
        if self.meat_ids:
            total_err = 0
            all_correct = True
            for mid in self.meat_ids:
                if mid not in t.preferences:
                    continue
                target = int(t.preferences[mid].salt_shakes)
                actual = int(self.shakes_by_meat.get(mid, 0))
                diff = abs(actual - target)
                if diff != 0:
                    all_correct = False
                total_err += diff
            t.scores["salt_shake"] = round(
                SCORE_SALT_CORRECT_BONUS if all_correct
                else SCORE_SALT_PER_CORRECT_SHAKE * float(total_err), 2)
        else:
            t.scores["salt_shake"] = 0.0

        # Store the player's chosen extras so Slice Station can require physical placement.
        t.extras_added_qty = {ex: int(self.extras_chosen.get(ex, 0)) for ex in ALL_EXTRAS}

        t.prep_done = True
        self.done   = True
        self.message = "Prep done! Head to Slice Station."
        self.message_timer = 3.0

    # ── Update ─────────────────────────────────────────────────────────────────

    def update(self, dt: float):
        for p in list(self.particles):
            p.update(dt)
            if p.landed:
                for i, mid in enumerate(self.meat_ids):
                    if self._meat_rect(i).collidepoint(p.land_x, p.land_y):
                        self.salt_on_meat[mid] += 1
                        break
                self.salt_total_grains += 1
                self.landed_grains.append((int(p.land_x), int(p.land_y)))
                self.particles.remove(p)
        if self.message_timer > 0:
            self.message_timer -= dt

    # ── Draw ───────────────────────────────────────────────────────────────────

    def draw(self, surface: pygame.Surface, mouse_pos):
        mx, my = mouse_pos
        draw_panel(surface, _A)
        draw_text(surface, "PREP STATION", _A.x + 14, HEADER_Y,
                  size=16, color=C_ACCENT, bold=True)
        pygame.draw.line(surface, C_ACCENT, (_A.x+8, CONTENT_Y+2), (_A.right-8, CONTENT_Y+2), 1)

        # Instruction at top-left
        draw_text(surface, "Drag shaker down over meat & click to season",
                  _A.x + 30, CONTENT_Y + 8, size=12, color=C_TEXT_DIM)

        self._draw_meat_tray(surface)
        self._draw_salt_grains(surface)
        # Draw shaker LAST so it stays visible on top of meat + tray
        self._draw_shaker(surface)
        self._draw_extras_panel(surface, mx, my)
        self._draw_stats(surface)
        self._draw_done_button(surface, mx, my)

        if self.message_timer > 0:
            draw_text(surface, self.message, _A.centerx, _A.bottom - 18,
                      size=14, color=C_GREEN, center=True)

    def _get_meat_image(self, meat_id: str, state: str, size: tuple[int, int]) -> Optional[pygame.Surface]:
        key = (meat_id, state, size)
        if key in self.meat_image_cache:
            return self.meat_image_cache[key]
        spec = MEAT_IMAGE_FILES.get(meat_id, {})
        filename = spec.get(state) or spec.get("single")
        image = _scale_to_fit(_load_image(ASSET_DIR / filename), size) if filename else None
        self.meat_image_cache[key] = image
        return image

    def _draw_card_image(self, surface: pygame.Surface, rect: pygame.Rect, meat_id: str, state: str, fallback_color: tuple):
        image = self._get_meat_image(meat_id, state, (rect.w - 8, rect.h - 8))
        if image is not None:
            pygame.draw.rect(surface, C_PANEL_LIGHT, rect, border_radius=6)
            pygame.draw.rect(surface, (80, 45, 20), rect, 2, border_radius=6)
            surface.blit(image, image.get_rect(center=rect.center))
        else:
            pygame.draw.rect(surface, fallback_color, rect, border_radius=5)
            pygame.draw.rect(surface, (80, 45, 20), rect, 2, border_radius=5)

    def _draw_shaker(self, surface):
        r = self.shaker_rect
        body = (230, 225, 215) if not self.shaker_held else (255, 245, 230)
        pygame.draw.rect(surface, body, r, border_radius=10)
        pygame.draw.rect(surface, (180, 170, 150), r, 2, border_radius=10)
        cap = pygame.Rect(r.x + 4, r.y, r.w - 8, 18)
        pygame.draw.rect(surface, (200, 190, 175), cap, border_radius=8)
        for hx in range(r.x + 8, r.right - 8, 7):
            pygame.draw.circle(surface, (140, 130, 115), (hx, r.y + 9), 2)
        draw_text(surface, "SAL", r.centerx, r.centery + 8,
                  size=11, color=(80, 70, 60), bold=True, center=True)
        # Arrow hint
        if not self.shaker_held:
            draw_text(surface, "drag me down ->", r.x - 110, r.centery,
                      size=11, color=C_TEXT_DIM)

    def _draw_meat_tray(self, surface):
        if not self.meat_ids:
            return
        tray_w = len(self.meat_ids) * (MEAT_SLOT_W + MEAT_GAP) - MEAT_GAP
        tray_r = pygame.Rect(MEAT_START_X - 8, MEAT_TRAY_Y - 8,
                             tray_w + 16, MEAT_SLOT_H + 42)
        pygame.draw.rect(surface, C_TRAY, tray_r, border_radius=8)
        pygame.draw.rect(surface, C_ACCENT, tray_r, 2, border_radius=8)
        for i, mid in enumerate(self.meat_ids):
            r = self._meat_rect(i)
            self._draw_card_image(surface, r, mid, "cooked", (130, 70, 35))
            pref = self.active_ticket.preferences.get(mid) if self.active_ticket else None
            draw_text(surface, MEATS[mid][0], r.centerx, r.bottom + 6,
                      size=11, color=C_WHITE, bold=True, center=True)
            if pref:
                draw_text(surface, f"{pref.salt_shakes} shakes",
                          r.centerx, r.bottom + 22, size=10,
                          color=(220, 200, 150), center=True)

    def _draw_salt_grains(self, surface):
        for gx, gy in self.landed_grains[-600:]:
            pygame.draw.circle(surface, C_SALT_WHITE, (gx, gy), 2)
        for p in self.particles:
            alpha = max(0, min(255, int(200 * max(p.life / 1.1, 0.05))))
            r = max(1, p.r)
            s = pygame.Surface((r * 2 + 1, r * 2 + 1), pygame.SRCALPHA)
            pygame.draw.circle(s, (*C_SALT_WHITE, alpha), (r, r), r)
            surface.blit(s, (int(p.x) - r, int(p.y) - r))

    def _draw_extras_panel(self, surface, mx, my):
        draw_text(surface, "Extras – choose correct quantities:",
                  _A.x + 30, EXTRAS_LABEL_Y, size=13, color=C_TEXT_DIM)
        # Order hint
        if self.active_ticket:
            if self.active_ticket.extras_qty:
                hint = "Order wants: " + ", ".join(
                    f"{v}x {MEATS[k][0]}"
                    for k, v in self.active_ticket.extras_qty.items()
                )
            else:
                hint = "Order wants: no extras"
        else:
            hint = ""
        draw_text(surface, hint, _A.x + 30, EXTRAS_LABEL_Y + 16,
                  size=11, color=C_YELLOW)

        for ei, ex in enumerate(ALL_EXTRAS):
            icon_r = self._extra_icon_rect(ei)
            pygame.draw.rect(surface, C_PANEL, icon_r, border_radius=6)
            pygame.draw.rect(surface, C_TEXT_DIM, icon_r, 1, border_radius=6)
            img = self._get_meat_image(ex, "single", (icon_r.w - 8, icon_r.h - 8))
            if img is not None:
                surface.blit(img, img.get_rect(center=icon_r.center))
            else:
                fn = EXTRA_DRAW_FNS.get(ex)
                if fn:
                    fn(surface, icon_r.inflate(-8, -8))
            draw_text(surface, MEATS[ex][0], icon_r.centerx, icon_r.bottom + 4,
                      size=10, color=C_TEXT, center=True)

            chosen = self.extras_chosen.get(ex, 0)
            for qi in range(3):
                qr     = self._qty_btn_rect(ei, qi)
                active  = (qi == chosen)
                hovered = qr.collidepoint(mx, my) and not active
                draw_button(surface, qr, str(qi),
                            hovered=hovered, active=active, font_size=12)

    def _draw_stats(self, surface):
        on_meat = sum(self.salt_on_meat.values())
        total   = max(self.salt_total_grains, 1)
        sx = _A.x + 10
        sy = _A.bottom - 52
        draw_text(surface, f"Shakes: {self.shakes_done}", sx, sy,
                  size=13, color=C_TEXT)
        draw_text(surface, f"Coverage: {int(100*on_meat/total)}%",
                  sx, sy + 18, size=13, color=C_TEXT)

    def _draw_done_button(self, surface, mx, my):
        can = self._can_finish()
        hov = DONE_BTN_RECT.collidepoint(mx, my) and can
        draw_button(surface, DONE_BTN_RECT, "Prep Done",
                    hovered=hov, disabled=not can, font_size=14)
