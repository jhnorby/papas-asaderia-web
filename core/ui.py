"""
UI utility helpers – drawing primitives, fonts, buttons, etc.
"""

from __future__ import annotations
import pygame
import math
from core.constants import (
    C_PANEL, C_PANEL_LIGHT, C_ACCENT, C_ACCENT2,
    C_TEXT, C_TEXT_DIM, C_BG, C_WHITE, C_BLACK,
    C_GREEN, C_RED, C_YELLOW,
)

# ── Font cache ────────────────────────────────────────────────────────────────
_fonts: dict[tuple, pygame.font.Font] = {}

def get_font(size: int, bold: bool = False) -> pygame.font.Font:
    key = (size, bold)
    if key not in _fonts:
        _fonts[key] = pygame.font.SysFont("Georgia" if not bold else "Georgia", size, bold=bold)
    return _fonts[key]


# ── Basic drawing helpers ─────────────────────────────────────────────────────

def draw_text(surface, text: str, x: int, y: int, size: int = 18,
              color=C_TEXT, bold: bool = False, center: bool = False):
    font = get_font(size, bold)
    surf = font.render(text, True, color)
    if center:
        rect = surf.get_rect(center=(x, y))
    else:
        rect = surf.get_rect(topleft=(x, y))
    surface.blit(surf, rect)
    return rect


def draw_rounded_rect(surface, rect: pygame.Rect, color, radius: int = 10,
                      border_color=None, border_width: int = 2):
    pygame.draw.rect(surface, color, rect, border_radius=radius)
    if border_color:
        pygame.draw.rect(surface, border_color, rect, border_width, border_radius=radius)


def draw_button(surface, rect: pygame.Rect, label: str, hovered: bool = False,
                active: bool = False, font_size: int = 18, disabled: bool = False):
    """Draw a styled button. Returns the rect."""
    if disabled:
        bg = C_PANEL
        fg = C_TEXT_DIM
        border = C_TEXT_DIM
    elif active:
        bg = C_ACCENT
        fg = C_WHITE
        border = C_ACCENT2
    elif hovered:
        bg = C_PANEL_LIGHT
        fg = C_TEXT
        border = C_ACCENT
    else:
        bg = C_PANEL
        fg = C_TEXT
        border = C_TEXT_DIM

    draw_rounded_rect(surface, rect, bg, radius=8, border_color=border, border_width=2)
    draw_text(surface, label, rect.centerx, rect.centery, size=font_size,
              color=fg, bold=True, center=True)
    return rect


def draw_panel(surface, rect: pygame.Rect, title: str = "", radius: int = 12):
    draw_rounded_rect(surface, rect, C_PANEL, radius=radius,
                      border_color=C_ACCENT, border_width=2)
    if title:
        draw_text(surface, title, rect.x + 12, rect.y + 8, size=15,
                  color=C_ACCENT, bold=True)


def draw_thermometer(surface, x: int, y: int, current: float, target: float,
                     label: str = "", width: int = 18, height: int = 80):
    """Draw a vertical thermometer bar for meat temperature."""
    max_temp = 120.0
    bg_rect = pygame.Rect(x, y, width, height)
    pygame.draw.rect(surface, C_PANEL, bg_rect, border_radius=9)
    pygame.draw.rect(surface, C_TEXT_DIM, bg_rect, 2, border_radius=9)

    # Fill
    fill_h = int(height * min(current / max_temp, 1.0))
    if fill_h > 0:
        pct = current / max(target, 1)
        if pct < 0.6:
            col = C_YELLOW
        elif pct < 0.9:
            col = C_GREEN
        elif pct < 1.1:
            col = (50, 200, 50)
        elif pct < 1.3:
            col = (220, 130, 20)
        else:
            col = C_RED
        fill_rect = pygame.Rect(x + 2, y + height - fill_h - 2, width - 4, fill_h)
        pygame.draw.rect(surface, col, fill_rect, border_radius=7)

    # Target marker
    target_y = y + height - int(height * min(target / max_temp, 1.0))
    pygame.draw.line(surface, C_ACCENT, (x - 4, target_y), (x + width + 4, target_y), 2)

    if label:
        draw_text(surface, label, x + width // 2, y + height + 14, size=12,
                  color=C_TEXT_DIM, center=True)
    draw_text(surface, f"{int(current)}°", x + width // 2, y - 16, size=12,
              color=C_TEXT, center=True)


def draw_patience_bar(surface, x: int, y: int, w: int, pct: float):
    """Horizontal patience bar for customer."""
    bg = pygame.Rect(x, y, w, 10)
    pygame.draw.rect(surface, C_PANEL, bg, border_radius=5)
    if pct > 0:
        col = C_GREEN if pct > 0.5 else C_YELLOW if pct > 0.25 else C_RED
        fill = pygame.Rect(x, y, int(w * pct), 10)
        pygame.draw.rect(surface, col, fill, border_radius=5)
    pygame.draw.rect(surface, C_TEXT_DIM, bg, 1, border_radius=5)


def score_color(val: float) -> tuple:
    if val >= 4:
        return C_GREEN
    if val >= 2:
        return C_YELLOW
    if val >= 0:
        return (200, 150, 50)
    return C_RED


def lerp_color(a: tuple, b: tuple, t: float) -> tuple:
    t = max(0.0, min(1.0, t))
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def draw_glow(surface, rect: pygame.Rect, color, alpha: int = 60, radius: int = 20):
    """Draw a soft glow around a rect."""
    glow_surf = pygame.Surface((rect.w + radius * 2, rect.h + radius * 2), pygame.SRCALPHA)
    r = (rect.w + radius * 2) // 2
    pygame.draw.ellipse(glow_surf, (*color, alpha),
                        pygame.Rect(0, 0, rect.w + radius * 2, rect.h + radius * 2))
    surface.blit(glow_surf, (rect.x - radius, rect.y - radius))
