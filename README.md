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
| `trigger_key` | Key that enables the bot |
| `process_name` | CS2 process name |
| `window_title` | Required foreground window title |
| `active_delay` | Delay between active checks |
| `idle_delay` | Delay while trigger key is not pressed |
| `focus_delay` | Delay while CS2 is not foreground |
| `error_retry_delay` | Delay after a memory read error |
| `max_errors_before_reconnect` | Consecutive errors before reattaching |
| `shot_delay_min` / `shot_delay_max` | Random delay before click |
| `release_delay_min` / `release_delay_max` | Random delay before mouse release |
| `request_timeout` | Offset download timeout in seconds |

Offsets are downloaded at startup and cached locally for offline fallback.

## Test

```powershell
py -m unittest discover -s tests
```

---

- UnknownCheats Release: [Here](https://www.unknowncheats.me/forum/counter-strike-2-releases/608773-cs2-triggerbot-python.html)

Developed with Python 3.11
