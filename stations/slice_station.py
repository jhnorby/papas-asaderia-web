"""
Slice Station – draw knife strokes to make all required cuts, then arrange pieces.

For each meat the player must draw (n-1) cut lines to produce n slices.
After every cut the meat shows progress (cuts so far marked, remaining guides shown).
Once all cuts are made the pieces fan out into the staging area.
"""

from __future__ import annotations
import pygame
import math
from pathlib import Path
from typing import List, Optional, Dict, Tuple

from core.constants import (
    C_PANEL, C_PANEL_LIGHT, C_ACCENT, C_TEXT, C_TEXT_DIM,
    C_WHITE, C_TRAY, C_GREEN, C_RED, C_YELLOW, C_BLACK,
    MEATS, EXTRAS, ALL_EXTRAS, ORDER_AREA_RECT, STATION_HEADER_H,
    SCORE_SLICE_MAX, SCORE_SLICE_MIN,
    SCORE_ARRANGE_BASE, SCORE_ARRANGE_OVERLAP_MULT,
    SCORE_TIMING_START, SCORE_TIMING_SECONDS_PER_PT,
)
from core.ui import draw_text, draw_button, draw_panel, draw_rounded_rect
from core.order import OrderTicket
from core.ticket_holder import TicketHolder

_A = ORDER_AREA_RECT
HEADER_Y  = _A.y + 6
CONTENT_Y = _A.y + STATION_HEADER_H + 8

BOARD_RECT  = pygame.Rect(_A.x + 30, CONTENT_Y + 36, 430, 210)
STAGING_Y   = CONTENT_Y + 260   # staging row (pieces waiting to be placed)
TRAY_RECT   = pygame.Rect(_A.x + 30, CONTENT_Y + 338, _A.w - 60, 200)
SERVE_BTN   = pygame.Rect(_A.x + _A.w - 178, CONTENT_Y + 4, 148, 32)

SLICE_COLORS = [
    (148, 74, 44), (158, 84, 50), (128, 64, 34),
    (168, 90, 54), (140, 70, 40), (152, 80, 47),
    (122, 60, 30), (162, 87, 52),
]

# Ideal cut direction per meat (degrees, 0=horizontal, 90=vertical)
GRAIN_IDEAL = {
    "asado_de_tira": 0,
    "vacio"        : 90,
    "matambre"     : 90,
    "entraña"      : 90,
    "chorizo"      : 45,
    "morcilla"     : 45,
    "provoleta"    : 90,
}
SLICE_TOLERANCE = 22.0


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


def _best_fit_image(image: Optional[pygame.Surface], size: tuple[int, int]) -> Optional[pygame.Surface]:
    if image is None:
        return None
    candidates = [image, pygame.transform.rotate(image, 90)]
    best = None
    best_area = (-1, float("-inf"))
    max_w, max_h = size
    for cand in candidates:
        scaled = _scale_to_fit(cand, size)
        if scaled is None:
            continue
        sw, sh = scaled.get_size()
        fill = sw * sh
        spare_major = abs(max(max_w, max_h) - max(sw, sh))
        score = (fill, -spare_major)
        if best is None or score > best_area:
            best = scaled
            best_area = score
    return best



def _angle_of(p1, p2) -> float:
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    return math.degrees(math.atan2(dy, dx)) % 180


def _angle_diff(a: float, b: float) -> float:
    d = abs(a - b) % 180
    return min(d, 180 - d)


def _meat_block(board: pygame.Rect) -> pygame.Rect:
    """The meat rectangle inside the board."""
    pw = int(board.w * 0.74)
    ph = int(board.h * 0.60)
    bx = board.x + (board.w - pw) // 2
    by = board.y + (board.h - ph) // 2
    return pygame.Rect(bx, by, pw, ph)


def _build_polys(meat_id: str, n: int, board: pygame.Rect) -> List[List[Tuple[int,int]]]:
    """Return n polygon point-lists (world coords) for the final slices."""
    mb = _meat_block(board)
    across = MEATS[meat_id][2]   # True = cut across grain (horizontal slices)
    polys = []
    if across:
        sh = mb.h // n
        for i in range(n):
            y0 = mb.y + i * sh
            y1 = mb.y + (i + 1) * sh
            polys.append([(mb.x, y0), (mb.right, y0), (mb.right, y1), (mb.x, y1)])
    else:
        sw = mb.w // n
        for i in range(n):
            x0 = mb.x + i * sw
            x1 = mb.x + (i + 1) * sw
            polys.append([(x0, mb.y), (x1, mb.y), (x1, mb.bottom), (x0, mb.bottom)])
    return polys


class SlicePiece:
    def __init__(self, meat_id: str, poly: List[Tuple[int,int]], color: tuple, image_state: Optional[str] = None):
        self.meat_id     = meat_id
        self.poly        = list(poly)
        self.color       = color
        self.image_state = image_state
        self.dragging    = False
        self.drag_offset = (0, 0)
        self.on_tray     = False
        self.outline_idx: Optional[int] = None
        self.tray_scaled = False

    @property
    def rect(self) -> pygame.Rect:
        xs = [p[0] for p in self.poly]
        ys = [p[1] for p in self.poly]
        return pygame.Rect(min(xs), min(ys),
                           max(xs) - min(xs), max(ys) - min(ys))

    def move(self, dx: int, dy: int):
        self.poly = [(x + dx, y + dy) for x, y in self.poly]

    def scale_about(self, factor: float, cx: int, cy: int):
        if factor <= 0:
            return
        new_poly = []
        for x, y in self.poly:
            nx = int(cx + (x - cx) * factor)
            ny = int(cy + (y - cy) * factor)
            new_poly.append((nx, ny))
        self.poly = new_poly

    def draw(self, surface: pygame.Surface, image: Optional[pygame.Surface] = None):
        if len(self.poly) < 3:
            return
        rect = self.rect
        if image is not None and rect.w > 0 and rect.h > 0:
            mask = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
            local_poly = [(x - rect.x, y - rect.y) for x, y in self.poly]
            pygame.draw.polygon(mask, (255, 255, 255, 255), local_poly)

            frame = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
            scaled = _best_fit_image(image, (max(1, rect.w - 4), max(1, rect.h - 4)))
            if scaled is not None:
                frame.blit(scaled, scaled.get_rect(center=(rect.w // 2, rect.h // 2)))
            frame.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            surface.blit(frame, rect.topleft)
        else:
            pygame.draw.polygon(surface, self.color, self.poly)
            if MEATS.get(self.meat_id, (None, None, False))[2]:
                xs = [p[0] for p in self.poly]
                ys = [p[1] for p in self.poly]
                dc = tuple(max(0, c - 22) for c in self.color)
                for gy in range(min(ys) + 5, max(ys) - 5, 8):
                    pygame.draw.line(surface, dc, (min(xs) + 3, gy), (max(xs) - 3, gy), 1)
        pygame.draw.polygon(surface, (75, 38, 12), self.poly, 2)


class SliceStation:
    def __init__(self, ticket_holder: TicketHolder):
        self.ticket_holder  = ticket_holder
        self.active_ticket: Optional[OrderTicket] = None

        # All meat ids from the order (incl. extras that may need "slicing" = placing)
        self.meat_queue: List[str] = []   # remaining meats to slice
        self.current_meat: Optional[str] = None

        # Per-meat cut tracking
        self.cuts_made: int = 0           # cuts made so far for current_meat
        self.cuts_needed: int = 0         # n-1 cuts needed
        self.cut_angles: List[float] = [] # recorded angles for scoring
        # Which guide indices (1..n-1) have been matched by user cuts. Used to
        # show the green guide line closest to each user-made slice (not fixed order).
        self.matched_guides: List[int] = []

        # Knife stroke
        self.knife_start: Optional[Tuple[int,int]] = None
        self.knife_end:   Optional[Tuple[int,int]] = None
        self.slicing      = False
        # Persist cut paths on the board (for current meat)
        self.cut_paths: List[Tuple[Tuple[int,int], Tuple[int,int]]] = []

        # Pieces
        self.staging_pieces: List[SlicePiece] = []
        self.tray_pieces:    List[SlicePiece] = []
        self.drag_piece:     Optional[SlicePiece] = None

        # Tray outlines
        self.tray_outlines:    List[pygame.Rect] = []
        self.outline_labels:   List[str]         = []
        self.outline_occupied: List[bool]        = []
        # Enforce correct placement per-slot (meat vs extras).
        self.outline_expected: List[str]         = []
        self.outline_is_meat:  List[bool]        = []

        self.slice_scores: Dict[str, float] = {}
        self.message       = ""
        self.message_timer = 0.0
        self.served        = False
        self.score_summary: List[str] = []
        self._new_order_btn: Optional[pygame.Rect] = None
        self.meat_image_cache: Dict[tuple, Optional[pygame.Surface]] = {}

    # ── Setup ──────────────────────────────────────────────────────────────────

    def load_ticket(self, ticket: OrderTicket):
        self.active_ticket   = ticket
        self.meat_queue      = list(ticket.items)
        self.staging_pieces  = []
        self.tray_pieces     = []
        self.drag_piece      = None
        self.knife_start     = None
        self.knife_end       = None
        self.slicing         = False
        self.cut_paths       = []
        self.served          = False
        self.score_summary   = []
        self.slice_scores    = {}
        self._build_tray_outlines()
        self._spawn_extra_tokens()
        self._start_next_meat()

    def _spawn_extra_tokens(self):
        """Create draggable tokens for extras the player added in Prep Station."""
        if not self.active_ticket:
            return
        t = self.active_ticket

        # Remove any previously spawned extra tokens from staging.
        self.staging_pieces = [p for p in self.staging_pieces if p.meat_id not in EXTRAS]

        added = getattr(t, "extras_added_qty", {}) or {}
        x = BOARD_RECT.x + 10
        y = STAGING_Y + 62
        gap = 10
        token_w, token_h = 46, 28

        for ex in ALL_EXTRAS:
            qty = int(added.get(ex, 0))
            for _ in range(qty):
                poly = [(x, y), (x + token_w, y), (x + token_w, y + token_h), (x, y + token_h)]
                col = (190, 110, 90)
                if ex == "provoleta":
                    col = (210, 190, 110)
                elif ex == "morcilla":
                    col = (120, 80, 110)
                piece = SlicePiece(ex, poly, col, image_state="single")
                self.staging_pieces.append(piece)
                x += token_w + gap
                if x > BOARD_RECT.right - 80:
                    x = BOARD_RECT.x + 10
                    y += token_h + 10

    def _start_next_meat(self):
        if self.meat_queue:
            self.current_meat = self.meat_queue[0]
            n = (self.active_ticket.slice_counts.get(self.current_meat, 1)
                 if self.active_ticket else 1)
            self.cuts_needed = max(0, n - 1)
            self.cuts_made   = 0
            self.cut_angles  = []
            self.cut_paths   = []
            self.matched_guides = []
        else:
            self.current_meat = None
            self.cuts_needed  = 0
            self.cuts_made    = 0
            self.cut_paths    = []
            self.matched_guides = []

    def _build_tray_outlines(self):
        if not self.active_ticket:
            return
        items = list(self.active_ticket.items)
        # Extras ordered also require a physical placement slot (one per unit).
        extras_units: List[str] = []
        for ex, qty in (self.active_ticket.extras_qty or {}).items():
            for _ in range(int(qty)):
                extras_units.append(ex)

        n_meat = len(items)
        n_extra = len(extras_units)

        cols  = min(max(1, n_meat), 6)
        rows  = max(1, math.ceil(n_meat / cols))

        pad_x = 10
        pad_top = 18
        pad_bottom = 18
        gap = 6
        usable_w = TRAY_RECT.w - 2 * pad_x
        # Reserve a strip at the bottom for extras (if any).
        extras_strip_h = 44 if n_extra else 0
        usable_h = TRAY_RECT.h - pad_top - pad_bottom - extras_strip_h
        ow = max(60, int((usable_w - (cols - 1) * gap) / cols))
        oh = max(56, int((usable_h - (rows - 1) * gap) / rows))
        self.tray_outlines    = []
        self.outline_labels   = []
        self.outline_occupied = []
        self.outline_expected = []
        self.outline_is_meat  = []

        for i, mid in enumerate(items):
            c   = i % cols
            row = i // cols
            ox  = TRAY_RECT.x + pad_x + c * (ow + gap)
            oy  = TRAY_RECT.y + pad_top + row * (oh + gap)
            self.tray_outlines.append(pygame.Rect(ox, oy, ow, oh))
            self.outline_labels.append(MEATS[mid][0])
            self.outline_occupied.append(False)
            self.outline_expected.append(mid)
            self.outline_is_meat.append(True)

        if n_extra:
            strip_y = TRAY_RECT.bottom - pad_bottom - extras_strip_h + 8
            strip_h = extras_strip_h - 16
            e_cols = min(max(1, n_extra), 8)
            e_rows = max(1, math.ceil(n_extra / e_cols))
            e_gap = 6
            e_usable_w = TRAY_RECT.w - 2 * pad_x
            ew = max(44, int((e_usable_w - (e_cols - 1) * e_gap) / e_cols))
            eh = max(24, int((strip_h - (e_rows - 1) * e_gap) / e_rows))
            for ei, ex in enumerate(extras_units):
                r = ei // e_cols
                c = ei % e_cols
                ox = TRAY_RECT.x + pad_x + c * (ew + e_gap)
                oy = strip_y + r * (eh + e_gap)
                self.tray_outlines.append(pygame.Rect(ox, oy, ew, eh))
                self.outline_labels.append(f"+{MEATS.get(ex, (ex,))[0]}")
                self.outline_occupied.append(False)
                self.outline_expected.append(ex)
                self.outline_is_meat.append(False)

    # ── Events ─────────────────────────────────────────────────────────────────

    def handle_events(self, events, mouse_pos):
        mx, my = mouse_pos
        for event in events:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                # Serve button
                if SERVE_BTN.collidepoint(mx, my) and self._can_serve():
                    self._serve()
                    return

                # Start knife stroke on board
                if BOARD_RECT.collidepoint(mx, my) and self.current_meat is not None:
                    self.knife_start = (mx, my)
                    self.slicing     = True
                    return

                # Grab staging piece
                for piece in reversed(self.staging_pieces):
                    if not piece.dragging and piece.rect.collidepoint(mx, my):
                        piece.dragging    = True
                        r = piece.rect
                        piece.drag_offset = (r.x - mx, r.y - my)
                        self.drag_piece   = piece
                        return

                # Grab tray piece
                for piece in reversed(self.tray_pieces):
                    if piece.rect.collidepoint(mx, my):
                        piece.dragging = True
                        r = piece.rect
                        piece.drag_offset = (r.x - mx, r.y - my)
                        piece.on_tray  = False
                        if piece.outline_idx is not None:
                            self.outline_occupied[piece.outline_idx] = False
                            piece.outline_idx = None
                        self.tray_pieces.remove(piece)
                        self.staging_pieces.append(piece)
                        self.drag_piece = piece
                        return

            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                # Finish knife stroke
                if self.slicing and self.knife_start:
                    self.knife_end = (mx, my)
                    self._record_cut(self.knife_start, self.knife_end)
                    self.knife_start = None
                    self.slicing     = False

                # Drop dragged piece
                if self.drag_piece:
                    pr = self.drag_piece.rect
                    for i, outline in enumerate(self.tray_outlines):
                        if (not self.outline_occupied[i] and
                                outline.collidepoint(pr.centerx, pr.centery) and
                                (not self.outline_expected or self.outline_expected[i] == self.drag_piece.meat_id)):
                            # Pieces are already scaled down at slice-time.
                            self.drag_piece.move(outline.centerx - pr.centerx,
                                                 outline.centery - pr.centery)
                            self.drag_piece.on_tray    = True
                            self.drag_piece.outline_idx = i
                            self.outline_occupied[i]   = True
                            self.tray_pieces.append(self.drag_piece)
                            if self.drag_piece in self.staging_pieces:
                                self.staging_pieces.remove(self.drag_piece)
                            break
                    self.drag_piece.dragging = False
                    self.drag_piece = None

            elif event.type == pygame.MOUSEMOTION:
                if self.slicing and self.knife_start:
                    self.knife_end = (mx, my)
                if self.drag_piece:
                    r  = self.drag_piece.rect
                    self.drag_piece.move(
                        mx + self.drag_piece.drag_offset[0] - r.x,
                        my + self.drag_piece.drag_offset[1] - r.y,
                    )

    # ── Cutting logic ──────────────────────────────────────────────────────────

    def _record_cut(self, p1: Tuple[int,int], p2: Tuple[int,int]):
        """Record one knife stroke for the current meat."""
        if not self.current_meat:
            return
        # Require the stroke to be on the cutting board, and to INTERSECT the meat.
        if not (BOARD_RECT.collidepoint(*p1) and BOARD_RECT.collidepoint(*p2)):
            self.message = "Keep your cut on the cutting board!"
            self.message_timer = 1.2
            return

        mb = _meat_block(BOARD_RECT)

        def _seg_intersects_rect(a, b, r: pygame.Rect) -> bool:
            # Fast accept: either endpoint inside meat
            if r.collidepoint(*a) or r.collidepoint(*b):
                return True
            # Otherwise, check intersection with each rect edge
            rx0, ry0, rx1, ry1 = r.left, r.top, r.right, r.bottom
            edges = [
                ((rx0, ry0), (rx1, ry0)),
                ((rx1, ry0), (rx1, ry1)),
                ((rx1, ry1), (rx0, ry1)),
                ((rx0, ry1), (rx0, ry0)),
            ]

            def _ccw(p, q, s):
                return (s[1]-p[1]) * (q[0]-p[0]) > (q[1]-p[1]) * (s[0]-p[0])

            def _intersects(p, q, s, t):
                return (_ccw(p, s, t) != _ccw(q, s, t)) and (_ccw(p, q, s) != _ccw(p, q, t))

            for e1, e2 in edges:
                if _intersects(a, b, e1, e2):
                    return True
            return False

        if not _seg_intersects_rect(p1, p2, mb):
            self.message = "Cut must cross the meat!"
            self.message_timer = 1.2
            return

        # Persist this cut path (visible until the current meat is finished)
        self.cut_paths.append((p1, p2))

        # Mark the closest guide line as "done" (green), not a fixed first->last order.
        n = self.cuts_needed + 1
        across = MEATS[self.current_meat][2]
        if n > 1:
            if across:
                step = mb.h // n
                guides = {i: mb.y + i * step for i in range(1, n)}
                coord = (p1[1] + p2[1]) / 2.0
            else:
                step = mb.w // n
                guides = {i: mb.x + i * step for i in range(1, n)}
                coord = (p1[0] + p2[0]) / 2.0

            remaining = [i for i in guides.keys() if i not in self.matched_guides]
            if remaining:
                best_i = min(remaining, key=lambda i: abs(guides[i] - coord))
                self.matched_guides.append(best_i)

        angle = _angle_of(p1, p2)
        self.cut_angles.append(angle)
        self.cuts_made += 1

        still_needed = self.cuts_needed - self.cuts_made
        if still_needed > 0:
            self.message = (f"Cut {self.cuts_made}/{self.cuts_needed} done – "
                            f"{still_needed} more to go")
            self.message_timer = 1.4
        else:
            # All cuts made – spawn pieces
            self._finalise_meat()

    def _finalise_meat(self):
        mid = self.current_meat
        if not mid:
            return
        n      = self.cuts_needed + 1    # number of slices
        polys  = _build_polys(mid, n, BOARD_RECT)

        # Score: each cut is graded by angle closeness.
        # Full points when the cut is exactly on the target angle; -0.1 per degree off.
        across = MEATS[mid][2]
        target_angle = 0.0 if across else 90.0
        if self.cut_angles:
            cut_scores = [max(SCORE_SLICE_MIN, SCORE_SLICE_MAX - 0.1 * _angle_diff(a, target_angle))
                          for a in self.cut_angles]
            score = sum(cut_scores) / len(cut_scores)
            avg_diff = sum(_angle_diff(a, target_angle) for a in self.cut_angles) / len(self.cut_angles)
        else:
            score = SCORE_SLICE_MAX
            avg_diff = 0.0
        self.slice_scores[mid] = round(score, 2)

        # Fan pieces out into staging row (pieces are scaled down right after slicing).
        SLICE_SCALE = 0.55
        piece_gap = max(4, (BOARD_RECT.w - 20) // max(n, 1))
        for si, poly in enumerate(polys):
            col   = SLICE_COLORS[si % len(SLICE_COLORS)]
            piece = SlicePiece(mid, poly, col, image_state="cooked")
            # Shrink all daughter slices right away (so every piece is consistently smaller).
            cx, cy = piece.rect.center
            piece.scale_about(SLICE_SCALE, cx, cy)
            piece.tray_scaled = True
            r     = piece.rect
            tx    = BOARD_RECT.x + 10 + si * piece_gap
            ty    = STAGING_Y
            piece.move(tx - r.x, ty - r.y)
            self.staging_pieces.append(piece)

        quality = "great" if avg_diff < SLICE_TOLERANCE else "adjust angle next time"
        self.message = (f"{MEATS[mid][0]}: {n} slices! "
                        f"Angle score {score:+.1f} ({quality})")
        self.message_timer = 2.5

        self.meat_queue.remove(mid)
        self._start_next_meat()

    # ── Serve ──────────────────────────────────────────────────────────────────

    def _can_serve(self) -> bool:
        if not self.active_ticket:
            return False
        # Allow serving even if not all pieces are placed.
        return (not self.meat_queue and self.current_meat is None)

    def _serve(self):
        if not self.active_ticket:
            return
        t = self.active_ticket
        for mid, sc in self.slice_scores.items():
            t.scores[f"slice_{mid}"] = sc

        # Arrangement overlap
        overlap = self._compute_overlap()
        t.scores["arrange"] = round(
            max(-3.0, SCORE_ARRANGE_BASE - SCORE_ARRANGE_OVERLAP_MULT * overlap), 2)

        # Reset station-owned scoring buckets so re-serving cannot duplicate penalties.
        t.scores.pop("missing_meat", None)
        t.scores.pop("extras", None)
        t.scores.pop("wrong_section", None)

        # Missing placement penalty: -1 per missing MEAT only (extras are handled by extras scoring).
        missing_meat = 0
        for i, occ in enumerate(self.outline_occupied):
            if self.outline_is_meat and i < len(self.outline_is_meat) and self.outline_is_meat[i]:
                if not occ:
                    missing_meat += 1
        if missing_meat:
            t.scores["missing_meat"] = float(-missing_meat)

        # Section validation: every occupied tray slot already enforces item identity,
        # but keep an explicit penalty in case anything ever lands in the wrong slot.
        wrong_section = 0
        for p in self.tray_pieces:
            if p.outline_idx is None:
                continue
            expected = self.outline_expected[p.outline_idx] if p.outline_idx < len(self.outline_expected) else None
            if expected is not None and expected != p.meat_id:
                wrong_section += 1
        if wrong_section:
            t.scores["wrong_section"] = float(-wrong_section)

        # Extras scoring:
        #   +2 per correctly completed extra unit
        #   -3 per missing or extra unit in Prep selection and on the plated tray
        selected_counts = {ex: int((getattr(t, "extras_added_qty", {}) or {}).get(ex, 0)) for ex in ALL_EXTRAS}
        placed_counts: Dict[str, int] = {ex: 0 for ex in ALL_EXTRAS}
        for p in self.tray_pieces:
            if p.meat_id in placed_counts:
                placed_counts[p.meat_id] += 1

        extras_penalty_units = 0
        extras_bonus_units = 0
        for ex in ALL_EXTRAS:
            ordered = int((t.extras_qty or {}).get(ex, 0))
            selected = int(selected_counts.get(ex, 0))
            placed = int(placed_counts.get(ex, 0))
            if selected != ordered:
                extras_penalty_units += abs(selected - ordered)
            if placed != ordered:
                extras_penalty_units += abs(placed - ordered)
            extras_bonus_units += min(ordered, selected, placed)
        t.scores["extras"] = float((2 * extras_bonus_units) - (3 * extras_penalty_units))

        # Timing: compute at serve-time so it is available for the summary.
        # Start time is captured when the player clicks "Take Order".
        if t.order_start_ticks is not None:
            now_ticks = pygame.time.get_ticks()
            elapsed = max(0.0, (now_ticks - t.order_start_ticks) / 1000.0)
        else:
            elapsed = 0.0
        t.order_duration_sec = elapsed
        # Timing: max 10 points, -1 point every 30 seconds.
        timing_pts = max(0.0, SCORE_TIMING_START - (elapsed / max(1.0, SCORE_TIMING_SECONDS_PER_PT)))
        t.scores["timing"] = round(timing_pts, 2)

        t.slice_done = True
        t.served     = True
        self.served  = True
        self.score_summary = self._build_summary(t)
        self.message = "Served!"
        self.message_timer = 99

    def _compute_overlap(self) -> float:
        if len(self.tray_pieces) < 2:
            return 0.0
        # Use a pairwise overlap ratio (relative to the smaller piece) so small overlaps
        # still count and don't get diluted when there are many pieces.
        pair_scores = []
        for i in range(len(self.tray_pieces)):
            ri = self.tray_pieces[i].rect
            ai = max(1, ri.w * ri.h)
            for j in range(i + 1, len(self.tray_pieces)):
                rj = self.tray_pieces[j].rect
                aj = max(1, rj.w * rj.h)
                inter = ri.clip(rj)
                ov = max(0, inter.w * inter.h)
                if ov > 0:
                    pair_scores.append(ov / float(min(ai, aj)))
        if not pair_scores:
            return 0.0
        return min(1.0, sum(pair_scores) / len(pair_scores))

    def _build_summary(self, t: OrderTicket) -> List[str]:
        lines = [f"=== {t.customer_name}'s Order ==="]
        total = 0.0
        def row(label, val):
            nonlocal total
            total += val
            return f"  {label:<26} {val:+.2f}"
        def info(label, text):
            return f"  {label:<26} {text}"
        lines.append(row("Waiting",      t.scores.get("waiting", 0)))
        lines.append(row("Fuel",         t.scores.get("fuel", 0)))
        lines.append(row("Grate",        t.scores.get("clean", 0)))
        for mid in [m for m in t.items if m not in EXTRAS]:
            k = f"grill_{mid}"
            if k in t.scores:
                lines.append(row(f"  Grill {MEATS[mid][0][:14]}", t.scores[k]))
        lines.append(row("Salt shakes",   t.scores.get("salt_shake", 0)))
        lines.append(row("Salt coverage", t.scores.get("salt_coverage", 0)))
        lines.append(row("Extras",        t.scores.get("extras", 0)))
        for mid in t.items:
            k = f"slice_{mid}"
            if k in t.scores:
                lines.append(row(f"  Slice {MEATS[mid][0][:14]}", t.scores[k]))
        lines.append(row("Arrangement",  t.scores.get("arrange", 0)))
        if "missing_meat" in t.scores:
            lines.append(row("Missing meats", t.scores["missing_meat"]))
        if "wrong_section" in t.scores:
            lines.append(row("Wrong section", t.scores["wrong_section"]))
        lines.append(row("Timing",       t.scores.get("timing", 0)))
        # Sub-point under Timing.
        if t.order_duration_sec is not None:
            sec = int(round(t.order_duration_sec))
            mm = sec // 60
            ss = sec % 60
            lines.append(info("  Time taken", f"{mm}:{ss:02d}"))
        if "customer_left" in t.scores:
            lines.append(row("Customer left", t.scores["customer_left"]))
        lines.append("-" * 36)
        lines.append(f"  {'TOTAL':<26} {total:+.2f}")
        return lines

    @property
    def new_order_btn(self) -> Optional[pygame.Rect]:
        return self._new_order_btn

    # ── Update / Draw ──────────────────────────────────────────────────────────

    def update(self, dt: float):
        if self.message_timer > 0:
            self.message_timer -= dt
        # If current meat needs 0 cuts (n=1), finalise it right away
        if (self.current_meat is not None and
                self.cuts_needed == 0 and self.cuts_made == 0):
            self.cut_angles = []   # no angle to score – give full angle score
            self._finalise_meat()

    def draw(self, surface: pygame.Surface, mouse_pos):
        mx, my = mouse_pos
        draw_panel(surface, _A)
        draw_text(surface, "SLICE & SERVE STATION", _A.x + 14, HEADER_Y,
                  size=16, color=C_ACCENT, bold=True)
        pygame.draw.line(surface, C_ACCENT,
                         (_A.x + 8, CONTENT_Y + 2), (_A.right - 8, CONTENT_Y + 2), 1)

        if self.served:
            self._draw_summary(surface)
            return

        self._draw_board(surface)
        self._draw_knife(surface)
        self._draw_tray(surface)
        self._draw_pieces(surface)
        self._draw_side_info(surface)
        self._draw_serve_button(surface, mx, my)

        if self.message_timer > 0:
            draw_text(surface, self.message, _A.centerx, _A.bottom - 18,
                      size=13, color=C_GREEN, center=True)

    def _get_meat_image(self, meat_id: str, state: Optional[str]) -> Optional[pygame.Surface]:
        if not state:
            return None
        key = (meat_id, state)
        if key in self.meat_image_cache:
            return self.meat_image_cache[key]
        spec = MEAT_IMAGE_FILES.get(meat_id, {})
        filename = spec.get(state) or spec.get("single")
        image = _load_image(ASSET_DIR / filename) if filename else None
        self.meat_image_cache[key] = image
        return image

    def _piece_image(self, piece: SlicePiece) -> Optional[pygame.Surface]:
        return self._get_meat_image(piece.meat_id, piece.image_state)

    def _draw_board(self, surface):
        pygame.draw.rect(surface, (175, 128, 78), BOARD_RECT, border_radius=10)
        pygame.draw.rect(surface, (138, 98, 58),  BOARD_RECT, 3, border_radius=10)
        draw_text(surface, "CUTTING BOARD", BOARD_RECT.centerx, BOARD_RECT.y + 6,
                  size=11, color=(100, 70, 30), center=True)

        if self.current_meat is None:
            draw_text(surface, "All meats sliced! Arrange on tray ->",
                      BOARD_RECT.centerx, BOARD_RECT.centery,
                      size=16, color=C_GREEN, center=True)
            return

        mid = self.current_meat
        n   = self.cuts_needed + 1
        mb  = _meat_block(BOARD_RECT)
        across = MEATS[mid][2]

        # Draw meat block
        pygame.draw.rect(surface, (138, 73, 38), mb, border_radius=5)

        # Grain texture
        if across:
            for gx in range(mb.x + 8, mb.right - 8, 13):
                pygame.draw.line(surface, (108, 53, 22),
                                 (gx, mb.y + 4), (gx, mb.bottom - 4), 2)
        else:
            for gy in range(mb.y + 8, mb.bottom - 8, 13):
                pygame.draw.line(surface, (108, 53, 22),
                                 (mb.x + 4, gy), (mb.right - 4, gy), 2)

        # Guide lines for remaining cuts (dashed, yellow)
        remaining_cuts = self.cuts_needed - self.cuts_made
        if across:
            total_guides = n - 1
            step = mb.h // n
            for i in range(1, n):
                gy = mb.y + i * step
                if i in self.matched_guides:
                    # Already cut – solid green line
                    pygame.draw.line(surface, (80, 200, 80),
                                     (mb.x, gy), (mb.right, gy), 2)
                else:
                    # Still to cut – dashed yellow
                    for dx in range(0, mb.w, 14):
                        if dx % 28 < 14:
                            pygame.draw.line(surface, (220, 200, 80),
                                             (mb.x + dx, gy),
                                             (min(mb.x + dx + 11, mb.right), gy), 2)
        else:
            step = mb.w // n
            for i in range(1, n):
                gx = mb.x + i * step
                if i in self.matched_guides:
                    pygame.draw.line(surface, (80, 200, 80),
                                     (gx, mb.y), (gx, mb.bottom), 2)
                else:
                    for dy in range(0, mb.h, 14):
                        if dy % 28 < 14:
                            pygame.draw.line(surface, (220, 200, 80),
                                             (gx, mb.y + dy),
                                             (gx, min(mb.y + dy + 11, mb.bottom)), 2)

        # Persisted cut paths (user strokes) – visible after releasing
        for (p1, p2) in self.cut_paths[-max(self.cuts_needed, 1):]:
            pygame.draw.line(surface, (235, 235, 250), p1, p2, 3)
            pygame.draw.circle(surface, (250, 250, 255), p2, 4)

        # Progress label
        cuts_left = self.cuts_needed - self.cuts_made
        if self.cuts_needed == 0:
            status = "No cuts needed – just place on tray"
            # If 0 cuts needed (n=1), finalise immediately on first visit
        elif cuts_left > 0:
            status = f"Draw cut {self.cuts_made + 1} of {self.cuts_needed} across the meat"
        else:
            status = "All cuts done!"

        draw_text(surface, f"{MEATS[mid][0]}  –  {n} slice{'s' if n != 1 else ''}",
                  BOARD_RECT.centerx, BOARD_RECT.bottom + 14,
                  size=12, color=C_TEXT, center=True)
        draw_text(surface, status,
                  BOARD_RECT.centerx, BOARD_RECT.bottom + 28,
                  size=11, color=C_TEXT_DIM, center=True)

    def _draw_knife(self, surface):
        if self.knife_start and self.knife_end:
            pygame.draw.line(surface, (220, 220, 245), self.knife_start, self.knife_end, 3)
            pygame.draw.circle(surface, (240, 240, 255), self.knife_end, 5)

    def _draw_tray(self, surface):
        pygame.draw.rect(surface, C_TRAY, TRAY_RECT, border_radius=10)
        pygame.draw.rect(surface, C_ACCENT, TRAY_RECT, 2, border_radius=10)
        draw_text(surface, "SERVING TRAY – drag slices into outlines",
                  TRAY_RECT.centerx, TRAY_RECT.y - 14,
                  size=11, color=C_TEXT_DIM, center=True)
        for i, (outline, label) in enumerate(zip(self.tray_outlines, self.outline_labels)):
            col = (55, 115, 55) if self.outline_occupied[i] else (78, 52, 28)
            pygame.draw.rect(surface, col, outline, 2, border_radius=4)
            draw_text(surface, label, outline.centerx, outline.bottom + 3,
                      size=9, color=C_TEXT_DIM, center=True)

    def _draw_pieces(self, surface):
        for piece in self.staging_pieces:
            if not piece.dragging:
                piece.draw(surface, self._piece_image(piece))
        for piece in self.tray_pieces:
            piece.draw(surface, self._piece_image(piece))
        if self.drag_piece:
            self.drag_piece.draw(surface, self._piece_image(self.drag_piece))

    def _draw_side_info(self, surface):
        x = BOARD_RECT.right + 18
        y = BOARD_RECT.y
        draw_text(surface, "Still to slice:", x, y, size=12, color=C_TEXT_DIM)
        for i, mid in enumerate(self.meat_queue):
            n = (self.active_ticket.slice_counts.get(mid, 1)
                 if self.active_ticket else 1)
            label = MEATS[mid][0]
            col   = C_ACCENT if (i == 0) else C_TEXT
            draw_text(surface, f"  {label}  x{n}", x, y + 18 + i * 16,
                      size=11, color=col)

        # Pieces in staging
        if self.staging_pieces:
            draw_text(surface, "Staging (drag to tray):",
                      BOARD_RECT.x, STAGING_Y - 16, size=11, color=C_TEXT_DIM)

    def _draw_serve_button(self, surface, mx, my):
        can = self._can_serve()
        hov = SERVE_BTN.collidepoint(mx, my) and can
        draw_button(surface, SERVE_BTN, "Serve!", hovered=hov, disabled=not can, font_size=14)

    def _draw_summary(self, surface):
        panel = pygame.Rect(_A.x + 20, _A.y + 20, _A.w - 40, _A.h - 40)
        draw_rounded_rect(surface, panel, C_PANEL, radius=12,
                          border_color=C_ACCENT, border_width=2)
        draw_text(surface, "ORDER COMPLETE!", panel.centerx, panel.y + 14,
                  size=20, color=C_ACCENT, bold=True, center=True)
        y = panel.y + 44
        line_h = 18
        font_sz = 12
        # Fit as many lines as possible; if too many, show the head and tail.
        max_lines = max(6, int((panel.bottom - 60 - y) / line_h))
        lines = list(self.score_summary)
        if len(lines) > max_lines:
            # Keep enough tail lines so that Timing + Time taken + TOTAL
            # remain visible even for long orders.
            tail_n = 6
            head_n = max(2, max_lines - (tail_n + 1))
            lines = lines[:head_n] + ["  ..."] + lines[-tail_n:]

        for line in lines:
            col = C_ACCENT if ("TOTAL" in line or "===" in line or "---" in line) else C_TEXT
            draw_text(surface, line, panel.x + 18, y, size=font_sz, color=col)
            y += line_h
        btn = pygame.Rect(panel.centerx - 80, panel.bottom - 46, 160, 36)
        draw_button(surface, btn, "Next Order",
                    hovered=btn.collidepoint(pygame.mouse.get_pos()), font_size=14)
        self._new_order_btn = btn
