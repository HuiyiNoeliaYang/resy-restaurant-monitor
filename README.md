# Resy Restaurant Monitor

An automated Python bot that monitors Resy restaurant reservations and sends Telegram notifications when tables become available at your target restaurant.

## Features

- **Real-time Monitoring**: Continuously checks for table availability on Resy
- **Telegram Notifications**: Instant alerts with direct reservation links when slots open up
- **Smart Scheduling**:
  - Sleep window to avoid monitoring during off-hours
  - Blackout periods to skip known high-traffic times
  - Configurable polling intervals with randomization
- **Notification Cooldown**: Prevents spam by limiting repeated notifications for the same slot
- **LRU History Cache**: Efficiently tracks notified slots with automatic cleanup
- **HTTP/2 Support**: Fast API requests with connection pooling
- **Auto-restart**: Resilient execution with automatic recovery from crashes

## Prerequisites

- Python 3.7+
- Resy account with API credentials
- Telegram bot token and chat ID

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd charles_bot
```

2. Create and activate a virtual environment:
```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install httpx pytz
```

## Configuration

### Environment Variables

Set the following environment variables in [run_monitor.sh](run_monitor.sh):

```bash
export RESY_API_KEY='your_resy_api_key'
export RESY_AUTH_TOKEN='your_resy_auth_token'
export TG_TOKEN='your_telegram_bot_token'
export TG_CHAT_ID='your_telegram_chat_id'
```

### Monitoring Parameters

Edit [resy_pro_monitor.py](resy_pro_monitor.py) to configure:

```python
# Target restaurant
CITY_SLUG = "new-york-ny"
VENUE_SLUG = "4-charles-prime-rib"
VENUE_ID = 834

# Target dates to monitor
TARGET_DATES = ["2025-12-30", "2025-12-31", "2026-01-01"]

# Desired time window (HH:MM)
TIME_WINDOW_STR = ("11:30", "22:30")

# Polling interval in seconds (min, max)
POLL_INTERVAL = (45, 90)

# Cooldown before re-notifying same slot (seconds)
NOTIFY_COOLDOWN = 600

# Sleep window - no monitoring (NY time)
SLEEP_WINDOW_STR = ("02:00", "07:00")

# Blackout windows - skip monitoring during these times
BLACKOUT_WINDOWS_STR = [("08:58", "09:15")]
```

## Usage

### Run with Auto-restart

The recommended way to run the monitor with automatic crash recovery:

```bash
chmod +x run_monitor.sh
./run_monitor.sh
```

This script will:
- Set environment variables
- Run the monitor continuously
- Automatically restart if it crashes
- Keep your computer awake during monitoring (macOS)

### Run Directly

For testing or one-time runs:

```bash
python resy_pro_monitor.py
```

Stop with `Ctrl+C`.

## How It Works

1. **Initialization**: Validates credentials and configuration
2. **Monitoring Loop**:
   - Checks current NY time against sleep/blackout windows
   - Queries Resy API for each target date
   - Filters slots within your desired time window
   - Checks notification history to avoid duplicates
   - Sends Telegram alert with reservation link if new slots found
3. **Smart Throttling**: Random delays between requests to avoid rate limiting
4. **History Management**: LRU cache automatically removes old entries

## Telegram Notification Format

When a table is found, you'll receive:

```
🎯 Restaurant Found!
📅 Date: 2025-12-31
🍴 Slots: 19:00 [Indoor], 20:30 [Indoor]

🔗 Click Here to Reserve
```

## Finding Your Restaurant Details

To monitor a different restaurant:

1. Visit the restaurant on Resy website
2. Extract from URL: `https://resy.com/cities/{CITY_SLUG}/venues/{VENUE_SLUG}`
3. Use browser DevTools Network tab to find `venue_id` from API calls
4. Update the configuration in [resy_pro_monitor.py](resy_pro_monitor.py)

## Troubleshooting

### Rate Limiting
If you see 429 errors, the script automatically waits 60 seconds before retrying.

### No Notifications
- Verify environment variables are set correctly
- Check that target dates are in the future
- Ensure time window matches typical restaurant hours
- Test Telegram bot token with a manual message

### Missing Dependencies
```bash
pip install httpx pytz
```

## License

MIT License - feel free to modify and use for personal purposes.

## Disclaimer

This tool is for personal use only. Respect Resy's terms of service and rate limits. The author is not responsible for any account restrictions or violations.
