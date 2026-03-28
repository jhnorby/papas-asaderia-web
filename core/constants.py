"""
Constants for Papa's Asaderia
"""

import pygame

# ─── Window ───────────────────────────────────────────────────────────────────
WINDOW_WIDTH  = 1280
WINDOW_HEIGHT = 720
WINDOW_TITLE  = "Papa's Asaderia"
FPS           = 60

# ─── Colours ──────────────────────────────────────────────────────────────────
C_BG            = (42,  30,  18)
C_PANEL         = (62,  44,  28)
C_PANEL_LIGHT   = (88,  64,  40)
C_ACCENT        = (210, 100,  30)
C_ACCENT2       = (180, 60,  20)
C_TEXT          = (245, 230, 200)
C_TEXT_DIM      = (160, 140, 110)
C_GREEN         = ( 80, 160,  60)
C_RED           = (200,  50,  40)
C_YELLOW        = (220, 190,  50)
C_WHITE         = (255, 255, 255)
C_BLACK         = (  0,   0,   0)
C_GRILL_GREY    = ( 80,  80,  80)
C_COAL          = ( 45,  45,  45)
C_MEAT_RAW      = (180,  90,  80)
C_MEAT_COOKED   = (110,  55,  25)
C_MEAT_BURNT    = ( 40,  20,  10)
C_SALT_WHITE    = (230, 230, 220)
C_TRAY          = (140, 100,  50)
C_GRILL_HOT     = (200,  80,  10)

# ─── UI Geometry ──────────────────────────────────────────────────────────────
NAV_BAR_HEIGHT   = 60
NAV_BTN_W        = 200
NAV_BTN_H        = 48
STATION_NAMES    = ["Order", "Grill", "Prep", "Slice"]
STATION_COUNT    = 4
STATION_HEADER_H = 38   # vertical buffer at top of each station for the title

# ─── Station Indices ──────────────────────────────────────────────────────────
STATION_ORDER  = 0
STATION_GRILL  = 1
STATION_PREP   = 2
STATION_SLICE  = 3

# ─── Meat catalogue ───────────────────────────────────────────────────────────
# id : (display_name, target_internal_C, slice_across_grain)
MEATS = {
    "asado_de_tira" : ("Asado de Tira",  70,  False),
    "vacio"         : ("Vacio",          65,  True),
    "matambre"      : ("Matambre",       72,  True),
    "entraña"       : ("Entrana",        60,  True),
    "chorizo"       : ("Chorizo",         0,  False),
    "morcilla"      : ("Morcilla",        0,  False),
    "provoleta"     : ("Provoleta",       0,  False),
}

EXTRAS     = {"chorizo", "morcilla", "provoleta"}
ALL_EXTRAS = ["chorizo", "morcilla", "provoleta"]
EXTRA_ICONS = {
    "chorizo"  : "Chorizo",
    "morcilla" : "Morcilla",
    "provoleta": "Provoleta",
}
GRILL_MEATS = {k for k in MEATS if k not in EXTRAS}

# ─── Grill Parameters ─────────────────────────────────────────────────────────
GRILL_ZONE_COUNT   = 4
GRILL_HEIGHT_MIN   = 0.0
GRILL_HEIGHT_MAX   = 1.0
GRILL_MIN_COOK_S   = 30.0
GRILL_BASE_RATE    = 0.6
GRILL_HEIGHT_EXP   = 2.0
GRILL_MIN_HEIGHT   = 0.15
AMBIENT_TEMP       = 20.0

FUEL_LENA   = "lena"
FUEL_CARBON = "carbon"
FUEL_NONE   = "none"

# ─── Scoring ──────────────────────────────────────────────────────────────────
SCORE_SALT_PER_CORRECT_SHAKE = -0.25
SCORE_SALT_CORRECT_BONUS     = 1.0
SCORE_SALT_COVERAGE_MULT     = 2.0
SCORE_GRILL_MULT             = 5.0
# Grilling temperature penalty: -0.1 points per degree over/under target.
SCORE_GRILL_DEG_PENALTY      = 0.1
SCORE_FUEL_CORRECT           = 1.0
SCORE_FUEL_WRONG             = 0.0
SCORE_CLEAN_SKIP             = -1.0
SCORE_SLICE_MAX              = 3.0
SCORE_SLICE_MIN              = -0.5
SCORE_ARRANGE_BASE           = 3.0
SCORE_ARRANGE_OVERLAP_MULT   = 3.0
# Timing score: max 10 points.
# Deduct 1 point every 30 seconds elapsed (measured from Take Order -> Serve).
SCORE_TIMING_START           = 10.0
SCORE_TIMING_SECONDS_PER_PT  = 30.0
SCORE_CUSTOMER_LEFT          = -2.0

# ─── Customer spawn timing ─────────────────────────────────────────────────────
CUSTOMER_FIRST_DELAY     = 4.0
CUSTOMER_BASE_INTERVAL   = 120.0
# Customer appearance pacing should never become faster than
# 1 customer per 3 minutes.
CUSTOMER_MIN_INTERVAL    = 180.0
CUSTOMER_INTERVAL_DECAY  = 0.85
CUSTOMER_PATIENCE        = 90.0
MIN_ITEMS_PER_ORDER      = 1
MAX_ITEMS_PER_ORDER      = 4

CUSTOMER_NAMES = [
    "Carlos", "Valentina", "Marcos", "Lucia",
    "Diego", "Sofia", "Rodrigo", "Camila",
    "Facundo", "Florencia", "Hernan", "Agustina",
]

# ─── Layout ───────────────────────────────────────────────────────────────────
TICKET_HOLDER_RECT = pygame.Rect(980, 70, 280, 580)
ORDER_AREA_RECT    = pygame.Rect(50, 80, 880, 580)
