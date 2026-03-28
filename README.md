# 🔥 Papa's Asaderia

A Papa's-style time-management game about running an Argentine asado restaurant.  
Built with Python 3.12 + pygame.

---

## Setup (PyCharm / venv)

1. **Create a new PyCharm project** named `papas_asaderia`
2. Set the interpreter to **Python 3.12** with a new **virtual environment**
3. Copy all project files into the project root
4. Open the terminal in PyCharm and install pygame:
   ```
   pip install pygame
   ```
5. Run `main.py`

---

## How to Play

### Navigation
Click the **station tabs** at the top to move freely between stations at any time:
`📋 Order` | `🔥 Grill` | `🧂 Prep` | `🔪 Slice`

A **red badge** on a tab shows how many items are waiting there.

---

### 📋 Order Station
- Customers arrive automatically.
- Watch the **patience bar** (green → yellow → red) under each customer.
- **Click "Take Order"** before they leave.
- Their order appears in the **ticket panel** (always visible on the right).

---

### 🔥 Grill Station
1. **Choose Fuel** – click `Leña` or `Carbón`  
   *(scored: +1 if matches customer preference)*
2. **Clean the Grate** – click the checkbox  
   *(scored: −1 if skipped)*
3. **Set Grill Height** – drag the slider on the right  
   - **Lower = hotter = cooks faster** (but risks burning)
   - Height < 15% is blocked (minimum 30 s cook time)
4. **Place Meat** – drag meat tiles from the queue below onto grill slots
5. **Watch Thermometers** – coloured bars show internal temperature vs. the target line
6. **Remove Meat** – drag from grill down into the **Done Tray** when at desired temperature
7. **Click "Grill Done ✓"** when all meats are removed

**Grill score per meat:** `5 × (1 − |error| / target)` — negative if >100% off

---

### 🧂 Prep Station
1. **Drag the salt shaker** over a piece of meat
2. **Left-click** while hovering to shake salt
   - Particles fall and may land on meat or fall in the gaps
   - Aim to match the customer's preferred shake count
3. **Add extras** (chorizo, morcilla, provoleta) by clicking their buttons
4. **Click "Prep Done ✓"**

**Salt scores:**
- Coverage: `2 × (% of salt landing on meat)`
- Shake accuracy: `+1` if exact, `−0.25` per shake over/under

---

### 🔪 Slice & Serve Station
1. **Draw a slice line** across the meat on the cutting board (click + drag)
   - Yellow dashed guide shows the ideal cut direction (across the grain)
   - Most cuts require a **horizontal** line to be across-grain
2. Sliced pieces appear below the board — **drag them into outline spots** on the serving tray
   - Outlines should not overlap; score is penalised for overlapping pieces
3. **Click "Serve! 🍽"** when all pieces are placed

**Slice score:** `3 × (1 − angle_error/90°)` (min −0.5)  
**Arrangement score:** `3 − 3 × (overlap fraction)`

---

### Scoring Summary
After serving, a full **per-station breakdown** is shown with your total score.

| Category | Max pts | Min pts |
|---|---|---|
| Waiting (speed) | 5 | 0 |
| Fuel choice | 1 | 0 |
| Grate cleaning | 0 | −1 |
| Grill temp (per meat) | 5 | −∞ |
| Salt coverage | 2 | 0 |
| Salt shakes | 1 | −∞ |
| Slice angle (per meat) | 3 | −0.5 |
| Arrangement | 3 | −3 |

---

## Project Structure

```
papas_asaderia/
├── main.py                   # Entry point
├── requirements.txt
├── core/
│   ├── constants.py          # All tunable game constants
│   ├── game.py               # Main game loop & station orchestration
│   ├── order.py              # Customer & OrderTicket data models
│   ├── ticket_holder.py      # Persistent order panel widget
│   └── ui.py                 # Drawing helpers & fonts
└── stations/
    ├── order_station.py      # Customer arrival & order taking
    ├── grill_station.py      # Fuel, height, cooking, thermometers
    ├── prep_station.py       # Salt shaking & extras
    └── slice_station.py      # Knife slicing & tray arrangement
```

---

## Tuning

All gameplay constants live in `core/constants.py`:
- `CUSTOMER_ARRIVE_INTERVAL` – how fast new customers appear
- `CUSTOMER_PATIENCE` – how long they wait
- `GRILL_BASE_RATE` / `GRILL_HEIGHT_EXP` – cooking speed curve
- `SCORE_*` constants – scoring multipliers
