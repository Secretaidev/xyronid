# Telegram Userinfo Bot

Advanced Bot API based Telegram userinfo bot with MongoDB memory, owner panel, colorful buttons, force channel, maintenance mode, broadcasts, exports, and best-available lookup.

## Required Environment

Only these are required:

```env
BOT_TOKEN=123456:replace_me
ADMIN_IDS=8265364068
MONGODB_URI=mongodb+srv://user:password@cluster.example.mongodb.net/userinfobot
```

Optional:

```env
DEFAULT_WATERMARK=Default
SUPPORT_LINK=https://t.me/its_Xyron
PUBLIC_URL=https://your-render-service.onrender.com
RUN_MODE=webhook
LOOKUP_MEMORY_CACHE_SECONDS=300
FORCE_JOIN_CACHE_SECONDS=90
SEEN_WRITE_MIN_SECONDS=300
USER_RATE_LIMIT_PER_MINUTE=30
BROADCAST_DELAY_SECONDS=0.05
MONGODB_MAX_POOL_SIZE=50
```

## Local Run

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python bot.py
```

## Render or Railway

- Set `BOT_TOKEN`, `ADMIN_IDS`, and `MONGODB_URI`.
- For webhook mode, set `RUN_MODE=webhook` and `PUBLIC_URL` to the deployed app URL.
- For polling mode, set `RUN_MODE=polling` and leave `PUBLIC_URL` empty.

## Inline Mode

To use the bot from any chat, open BotFather and run `/setinline` for your bot. After that users can type:

```text
@your_bot_username @target_username
@your_bot_username 8265364068
```

## Main Commands

Users:

```text
/start
/help
/me
/id
/info <id or username>
/settings
/cancel
```

Owner:

```text
/owner
/users
/broadcast
/ban <user_id>
/unban <user_id>
/maintenance
/datefix <user_id> <year> <month>
/export
```

The owner panel also has buttons for maintenance, watermark, support link, force channels, admins, bans, all-user pagination, export, broadcasts, cache stats, date corrections, and button color picker.

## Low Load Controls

- `LOOKUP_MEMORY_CACHE_SECONDS` keeps repeated ID/username checks in RAM before touching MongoDB or Telegram.
- `LOOKUP_CACHE_SECONDS` controls MongoDB lookup-cache TTL.
- `SEEN_WRITE_MIN_SECONDS` throttles repeated user-seen writes.
- `FORCE_JOIN_CACHE_SECONDS` reduces repeated membership checks.
- `USER_RATE_LIMIT_PER_MINUTE` protects the bot from spam.
- `BROADCAST_DELAY_SECONDS` spaces broadcast sends to avoid traffic spikes.

## GitHub Push

```powershell
git add .
git commit -m "Build Telegram userinfo bot"
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO.git
git push -u origin master
```
