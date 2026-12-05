# CS2_TriggerBot

Simple CS2 TriggerBot without memory writing.

## Safety

Use at your own risk. Trigger bots can violate game rules and may cause a ban.

## Requirements

- Windows
- Python 3.11+
- Counter-Strike 2 running before the bot starts

## Setup

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
```

If `python` works on your machine, `python -m pip install -r requirements.txt` also works.

## Run

```powershell
py main.py
```

Hold the configured trigger key while an enemy is in the crosshair.

## Configuration

Edit `config.json`:

| Key | Description |
| --- | --- |
| `trigger_key` | Key that enables the bot (see key names below) |
| `process_name` | CS2 process name |
| `window_title` | Required foreground window title |
| `mode` | `tap` = click per shot, `hold` = keep LMB held while target is valid |
| `active_delay` | Delay between active checks while trigger is held (`0` = tight loop) |
| `idle_delay` | Delay while trigger key is not pressed |
| `focus_delay` | Delay while CS2 is not foreground |
| `error_retry_delay` | Delay after a memory read error |
| `reconnect_delay` | Delay between reattach attempts while CS2 is unavailable |
| `max_errors_before_reconnect` | Consecutive errors before reattaching |
| `shot_delay_min` / `shot_delay_max` | Random delay before click |
| `release_delay_min` / `release_delay_max` | Random delay before mouse release (`tap` mode) |
| `spray_guard` | Never fire while the user is physically holding LMB |
| `scoped_only` | Only fire with snipers when scoped in |
| `check_ammo` | Do not fire with an empty clip |
| `check_reload` | Do not fire while reloading |
| `check_flash` | Do not fire while flashed over `flash_limit` seconds |
| `check_visibility` | Only fire on targets spotted by you (`m_bSpottedByMask` bit) |
| `ping_compensation` | Subtract `ping_scale * ping` ms from shot delay |
| `ping_scale` | Fraction of ping subtracted from shot delay (1.0 = full) |
| `flash_limit` | Flash duration threshold in seconds |
| `max_distance` | Max target distance in game units (`0` = unlimited) |
| `ping_compensation` | Subtract `ping_ms * ping_scale` from shot delay (fires earlier on high ping) |
| `ping_scale` | Fraction of ping subtracted, e.g. `1.0` = full ping, `0.5` = half |
| `toggle_key` | Global hotkey that enables/disables the bot |
| `exit_key` | Global hotkey that stops the bot |
| `request_timeout` | Offset download timeout in seconds |
| `log_file` | Rotating log file (1 MB x 3) |

Valid key names: `shift`, `ctrl`, `alt`, `space`, `capslock`, `tab`, `x`, `c`, `y`, `v`, `mouse4`, `mouse5`, `f1`-`f12`.

Offsets are downloaded at startup and cached locally for offline fallback.

## Test

```powershell
py -m unittest discover -s tests
```

---

- UnknownCheats Release: [Here](https://www.unknowncheats.me/forum/counter-strike-2-releases/608773-cs2-triggerbot-python.html)

Developed with Python 3.11
