import os, json, logging, threading, time, random, re
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo
from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ChatPermissions
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters
from telegram.constants import ParseMode

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

flask_app = Flask(__name__)

@flask_app.route('/')
@flask_app.route('/health')
def health():
    return "BOT RUNNING", 200

def run_flask():
    try:
        port = int(os.environ.get('PORT', 5000))
        flask_app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)
    except Exception as e:
        logger.error(f"Flask error: {e}")

BOT_TOKEN = os.environ.get('BOT_TOKEN')
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable is not set.")

OWNER_ID = 8471373583
CHANNEL_INVITE_LINK = "https://t.me/+5Z_XCSm-BzE4YTJl"
ADMINS_FILE = "admins.json"
GROUPS_FILE = "groups.json"
MUTED_FILE = "muted.json"
BANNED_FILE = "banned.json"
MAX_ADMINS = 25
IST = ZoneInfo("Asia/Kolkata")

def load_json(fp, default):
    if os.path.exists(fp):
        try:
            with open(fp, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Failed to load {fp}: {e}")
    return default

def save_json(fp, data):
    try:
        with open(fp, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"Failed to save {fp}: {e}")

admins = load_json(ADMINS_FILE, {})
groups = load_json(GROUPS_FILE, {})
muted = load_json(MUTED_FILE, [])
banned = load_json(BANNED_FILE, [])

START_TIME = datetime.now()

STYLISH = {
    'A': '𝐀', 'B': '𝐁', 'C': '𝐂', 'D': '𝐃', 'E': '𝐄', 'F': '𝐅',
    'G': '𝐆', 'H': '𝐇', 'I': '𝐈', 'J': '𝐉', 'K': '𝐊', 'L': '𝐋',
    'M': '𝐌', 'N': '𝐍', 'O': '𝐎', 'P': '𝐏', 'Q': '𝐐', 'R': '𝐑',
    'S': '𝐒', 'T': '𝐓', 'U': '𝐔', 'V': '𝐕', 'W': '𝐖', 'X': '𝐗',
    'Y': '𝐘', 'Z': '𝐙', '0': '𝟎', '1': '𝟏', '2': '𝟐', '3': '𝟑',
    '4': '𝟒', '5': '𝟓', '6': '𝟔', '7': '𝟕', '8': '𝟖', '9': '𝟗'
}

def stylish(text):
    result = ""
    for char in text:
        if 'A' <= char.upper() <= 'Z' or '0' <= char <= '9':
            upper = char.upper()
            if upper in STYLISH:
                styled = STYLISH[upper]
                result += styled.lower() if char.islower() else styled
            else:
                result += char
        else:
            result += char
    return result

PLAIN_EMOJIS = {
    "check": "✅", "cross": "❌", "wave": "👋", "lock": "🔒", "unlock": "🔓",
    "clock": "🕒", "megaphone": "📢", "fire": "🔥", "heart": "❤️", "star": "⭐",
    "sparkle": "✨", "crown": "👑", "bolt": "⚡", "warning": "⚠️", "info": "ℹ️",
}
EMOJI_NAMES = list(PLAIN_EMOJIS.keys())

def get_emoji():
    return PLAIN_EMOJIS.get(random.choice(EMOJI_NAMES), "✨")

def get_specific_emoji(name):
    return PLAIN_EMOJIS.get(name, "✨")

def decorate(text):
    lines = text.split('\n')
    out = []
    for line in lines:
        out.append(f"{get_emoji()} {line}" if line.strip() else line)
    return '\n'.join(out)

def is_owner(uid):
    return uid == OWNER_ID

def is_bot_admin(uid):
    return is_owner(uid) or str(uid) in admins

def group_entry(chat_id):
    cid = str(chat_id)
    if cid not in groups:
        groups[cid] = {"locked": False, "lock_time": None, "unlock_time": None, "speeches": []}
        save_json(GROUPS_FILE, groups)
    return groups[cid]

def parse_hhmm(text):
    try:
        parts = text.strip().split(":")
        if len(parts) != 2:
            return None
        h, m = int(parts[0]), int(parts[1])
        if 0 <= h <= 23 and 0 <= m <= 59:
            return dtime(hour=h, minute=m)
    except ValueError:
        pass
    return None

async def is_group_admin_or_bot_admin(update, context):
    uid = update.effective_user.id
    if is_bot_admin(uid):
        return True
    try:
        member = await context.bot.get_chat_member(update.effective_chat.id, uid)
        return member.status in ["administrator", "creator"]
    except Exception:
        return False

LOCKED_PERMS = ChatPermissions(
    can_send_messages=False, can_send_audios=False, can_send_documents=False,
    can_send_photos=False, can_send_videos=False, can_send_video_notes=False,
    can_send_voice_notes=False, can_send_polls=False, can_send_other_messages=False,
    can_add_web_page_previews=False,
)
UNLOCKED_PERMS = ChatPermissions(
    can_send_messages=True, can_send_audios=True, can_send_documents=True,
    can_send_photos=True, can_send_videos=True, can_send_video_notes=True,
    can_send_voice_notes=True, can_send_polls=True, can_send_other_messages=True,
    can_add_web_page_previews=True,
)

async def lock_cmd(update, context):
    if update.effective_chat.type not in ("group", "supergroup"):
        await update.message.reply_text(decorate("Group only."), parse_mode=ParseMode.HTML)
        return
    if not await is_group_admin_or_bot_admin(update, context):
        await update.message.reply_text(decorate(f"{get_specific_emoji('cross')} Admins only!"), parse_mode=ParseMode.HTML)
        return
    try:
        await context.bot.set_chat_permissions(update.effective_chat.id, LOCKED_PERMS)
        group_entry(update.effective_chat.id)["locked"] = True
        save_json(GROUPS_FILE, groups)
        await update.message.reply_text(decorate(f"{get_specific_emoji('lock')} {stylish('LOCKED')}"), parse_mode=ParseMode.HTML)
    except Exception as e:
        logger.warning(f"Lock failed: {e}")
        await update.message.reply_text(decorate(f"{get_specific_emoji('warning')} Failed."), parse_mode=ParseMode.HTML)

async def unlock_cmd(update, context):
    if update.effective_chat.type not in ("group", "supergroup"):
        await update.message.reply_text(decorate("Group only."), parse_mode=ParseMode.HTML)
        return
    if not await is_group_admin_or_bot_admin(update, context):
        await update.message.reply_text(decorate(f"{get_specific_emoji('cross')} Admins only!"), parse_mode=ParseMode.HTML)
        return
    try:
        await context.bot.set_chat_permissions(update.effective_chat.id, UNLOCKED_PERMS)
        group_entry(update.effective_chat.id)["locked"] = False
        save_json(GROUPS_FILE, groups)
        await update.message.reply_text(decorate(f"{get_specific_emoji('unlock')} {stylish('UNLOCKED')}"), parse_mode=ParseMode.HTML)
    except Exception as e:
        logger.warning(f"Unlock failed: {e}")
        await update.message.reply_text(decorate(f"{get_specific_emoji('warning')} Failed."), parse_mode=ParseMode.HTML)

async def time_cmd(update, context):
    now = datetime.now(IST)
    uptime = datetime.now() - START_TIME
    hours, rem = divmod(int(uptime.total_seconds()), 3600)
    minutes, seconds = divmod(rem, 60)
    msg = f"{get_specific_emoji('clock')} {stylish('TIME')}\n\n{now.strftime('%H:%M:%S IST')}\nUptime: {hours}h {minutes}m"
    await update.message.reply_text(decorate(msg), parse_mode=ParseMode.HTML)

async def setlock_cmd(update, context):
    if update.effective_chat.type not in ("group", "supergroup"):
        return
    if not await is_group_admin_or_bot_admin(update, context):
        await update.message.reply_text(decorate(f"{get_specific_emoji('cross')} Admins only!"), parse_mode=ParseMode.HTML)
        return
    if not context.args:
        await update.message.reply_text(decorate("Usage: /setlock HH:MM"), parse_mode=ParseMode.HTML)
        return
    t = parse_hhmm(context.args[0])
    if not t:
        await update.message.reply_text(decorate("Invalid time format."), parse_mode=ParseMode.HTML)
        return
    entry = group_entry(update.effective_chat.id)
    entry["lock_time"] = context.args[0]
    save_json(GROUPS_FILE, groups)
    await update.message.reply_text(decorate(f"{get_specific_emoji('clock')} Auto-lock set to {context.args[0]} IST"), parse_mode=ParseMode.HTML)

async def setunlock_cmd(update, context):
    if update.effective_chat.type not in ("group", "supergroup"):
        return
    if not await is_group_admin_or_bot_admin(update, context):
        await update.message.reply_text(decorate(f"{get_specific_emoji('cross')} Admins only!"), parse_mode=ParseMode.HTML)
        return
    if not context.args:
        await update.message.reply_text(decorate("Usage: /setunlock HH:MM"), parse_mode=ParseMode.HTML)
        return
    t = parse_hhmm(context.args[0])
    if not t:
        await update.message.reply_text(decorate("Invalid time format."), parse_mode=ParseMode.HTML)
        return
    entry = group_entry(update.effective_chat.id)
    entry["unlock_time"] = context.args[0]
    save_json(GROUPS_FILE, groups)
    await update.message.reply_text(decorate(f"{get_specific_emoji('clock')} Auto-unlock set to {context.args[0]} IST"), parse_mode=ParseMode.HTML)

async def setspeech_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    if update.effective_chat.type == "private":
        await update.message.reply_text(decorate("Usage: /setspeech HH:MM <text>"), parse_mode=ParseMode.HTML)
        return
    if not context.args or len(context.args) < 2:
        await update.message.reply_text(decorate("Usage: /setspeech HH:MM <speech>"), parse_mode=ParseMode.HTML)
        return
    t = parse_hhmm(context.args[0])
    if not t:
        await update.message.reply_text(decorate("Invalid time."), parse_mode=ParseMode.HTML)
        return
    text = " ".join(context.args[1:])
    entry = group_entry(update.effective_chat.id)
    if "speeches" not in entry:
        entry["speeches"] = []
    entry["speeches"].append({"time": context.args[0], "text": text})
    save_json(GROUPS_FILE, groups)
    await update.message.reply_text(decorate(f"{get_specific_emoji('clock')} Speech set for {context.args[0]} IST"), parse_mode=ParseMode.HTML)

async def viewspeech_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    if update.effective_chat.type == "private":
        await update.message.reply_text(decorate("Group only."), parse_mode=ParseMode.HTML)
        return
    entry = group_entry(update.effective_chat.id)
    speeches = entry.get("speeches", [])
    if not speeches:
        await update.message.reply_text(decorate("No speeches."), parse_mode=ParseMode.HTML)
        return
    body = "\n".join([f"{get_specific_emoji('clock')} {s['time']} — {s['text'][:40]}..." for s in speeches])
    msg = f"{get_specific_emoji('megaphone')} {stylish('SPEECHES')}\n\n{body}"
    await update.message.reply_text(decorate(msg), parse_mode=ParseMode.HTML)

async def sendphoto_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    if update.effective_chat.type == "private":
        await update.message.reply_text(decorate("Usage: /sendphoto <link1> [link2] [link3] [link4]"), parse_mode=ParseMode.HTML)
        return
    if not context.args:
        return
    links = context.args[:4]
    for link in links:
        try:
            await context.bot.send_photo(update.effective_chat.id, photo=link)
        except Exception as e:
            logger.warning(f"Photo send failed: {e}")
    await update.message.reply_text(decorate(f"{get_specific_emoji('check')} Photos sent."), parse_mode=ParseMode.HTML)

async def sendgif_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    if update.effective_chat.type == "private":
        await update.message.reply_text(decorate("Usage: /sendgif <link1> [link2] [link3] [link4]"), parse_mode=ParseMode.HTML)
        return
    if not context.args:
        return
    links = context.args[:4]
    for link in links:
        try:
            await context.bot.send_animation(update.effective_chat.id, animation=link)
        except Exception as e:
            logger.warning(f"GIF send failed: {e}")
    await update.message.reply_text(decorate(f"{get_specific_emoji('check')} GIFs sent."), parse_mode=ParseMode.HTML)

async def sendaudio_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    if update.effective_chat.type == "private":
        await update.message.reply_text(decorate("Usage: /sendaudio <link1> [link2] [link3] [link4]"), parse_mode=ParseMode.HTML)
        return
    if not context.args:
        return
    links = context.args[:4]
    for link in links:
        try:
            await context.bot.send_audio(update.effective_chat.id, audio=link)
        except Exception as e:
            logger.warning(f"Audio send failed: {e}")
    await update.message.reply_text(decorate(f"{get_specific_emoji('check')} Audio sent to group."), parse_mode=ParseMode.HTML)

async def speech_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    if update.effective_chat.type == "private":
        await update.message.reply_text(decorate("Usage: /speech <text>"), parse_mode=ParseMode.HTML)
        return
    if not context.args:
        return
    text = " ".join(context.args)
    msg = f"{get_specific_emoji('megaphone')} {stylish('MESSAGE')}\n\n{text}"
    await context.bot.send_message(update.effective_chat.id, decorate(msg), parse_mode=ParseMode.HTML)

async def addadmin_cmd(update, context):
    if not is_owner(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text(decorate("Usage: /addadmin USER_ID"), parse_mode=ParseMode.HTML)
        return
    if len(admins) >= MAX_ADMINS:
        return
    target = context.args[0]
    try:
        chat = await context.bot.get_chat(int(target))
        name = chat.first_name or chat.username or target
    except Exception:
        name = target
    admins[target] = name
    save_json(ADMINS_FILE, admins)
    await update.message.reply_text(decorate(f"{get_specific_emoji('check')} {name} added."), parse_mode=ParseMode.HTML)

async def removeadmin_cmd(update, context):
    if not is_owner(update.effective_user.id):
        return
    if not context.args:
        return
    target = context.args[0]
    if target in admins:
        admins.pop(target)
        save_json(ADMINS_FILE, admins)
        await update.message.reply_text(decorate(f"{get_specific_emoji('check')} Removed."), parse_mode=ParseMode.HTML)

async def adminlist_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    body = "\n".join([f"{get_specific_emoji('check')} {name} ({uid})" for uid, name in admins.items()]) or "No admins."
    msg = f"{get_specific_emoji('crown')} {stylish('ADMINS')} ({len(admins)}/{MAX_ADMINS})\n\n{body}"
    await update.message.reply_text(decorate(msg), parse_mode=ParseMode.HTML)

async def broadcast_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    if not context.args:
        return
    text = " ".join(context.args)
    sent = 0
    for chat_id in list(groups.keys()):
        try:
            await context.bot.send_message(int(chat_id), decorate(f"{get_specific_emoji('megaphone')} {text}"), parse_mode=ParseMode.HTML)
            sent += 1
        except Exception:
            pass
    await update.message.reply_text(decorate(f"{get_specific_emoji('check')} Sent to {sent} groups."), parse_mode=ParseMode.HTML)

async def mute_cmd(update, context):
    if not is_owner(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        return
    uid = context.args[0]
    if uid not in muted:
        muted.append(uid)
        save_json(MUTED_FILE, muted)
        await update.message.reply_text(decorate(f"{get_specific_emoji('check')} Muted."), parse_mode=ParseMode.HTML)

async def unmute_cmd(update, context):
    if not is_owner(update.effective_user.id):
        return
    if not context.args:
        return
    uid = context.args[0]
    if uid in muted:
        muted.remove(uid)
        save_json(MUTED_FILE, muted)
        await update.message.reply_text(decorate(f"{get_specific_emoji('check')} Unmuted."), parse_mode=ParseMode.HTML)

async def ban_cmd(update, context):
    if not is_owner(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        return
    uid = context.args[0]
    if uid not in banned:
        banned.append(uid)
        save_json(BANNED_FILE, banned)
        await update.message.reply_text(decorate(f"{get_specific_emoji('check')} Banned."), parse_mode=ParseMode.HTML)

async def unban_cmd(update, context):
    if not is_owner(update.effective_user.id):
        return
    if not context.args:
        return
    uid = context.args[0]
    if uid in banned:
        banned.remove(uid)
        save_json(BANNED_FILE, banned)
        await update.message.reply_text(decorate(f"{get_specific_emoji('check')} Unbanned."), parse_mode=ParseMode.HTML)

async def message_handler(update, context):
    if not update.message or not update.message.text:
        return
    
    uid = str(update.effective_user.id)
    if uid in banned:
        return
    
    text = update.message.text.lower()
    bad_words = ["gali", "gaali", "abuse", "badword"]
    if any(word in text for word in bad_words):
        await update.message.reply_text(decorate(f"{get_specific_emoji('warning')} Please avoid bad words."), parse_mode=ParseMode.HTML)

async def track_group(update, context):
    if update.effective_chat and update.effective_chat.type in ("group", "supergroup"):
        group_entry(update.effective_chat.id)

async def start_cmd(update, context):
    uid = update.effective_user.id
    u = update.effective_user
    if update.effective_chat.type == "private":
        if is_owner(uid):
            msg = (
                f"{get_specific_emoji('wave')} {stylish('OWNER PANEL')}\n\n"
                f"/lock, /unlock, /setlock, /setunlock\n"
                f"/setspeech, /viewspeech\n"
                f"/sendphoto, /sendgif, /sendaudio, /speech\n"
                f"/addadmin, /removeadmin, /adminlist\n"
                f"/broadcast, /mute, /unmute, /ban, /unban"
            )
        else:
            keyboard = [[InlineKeyboardButton("✅ Join Channel", url=CHANNEL_INVITE_LINK)]]
            msg = f"{get_specific_emoji('wave')} {stylish('WELCOME')}\n\nWelcome to KALYUG ESCROW SERVICE\nJoin channel for updates"
            await update.message.reply_text(decorate(msg), reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.HTML)
            return
        await update.message.reply_text(decorate(msg), parse_mode=ParseMode.HTML)
    else:
        await track_group(update, context)
        await update.message.reply_text(decorate(f"{get_specific_emoji('wave')} Bot active."), parse_mode=ParseMode.HTML)

async def error_handler(update, context):
    logger.error(f"Error: {context.error}", exc_info=context.error)

def main():
    logger.info("Starting bot...")
    threading.Thread(target=run_flask, daemon=True).start()
    logger.info(f"Flask started on port {os.environ.get('PORT', '5000')}")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("time", time_cmd))
    app.add_handler(CommandHandler("lock", lock_cmd))
    app.add_handler(CommandHandler("unlock", unlock_cmd))
    app.add_handler(CommandHandler("setlock", setlock_cmd))
    app.add_handler(CommandHandler("setunlock", setunlock_cmd))
    app.add_handler(CommandHandler("setspeech", setspeech_cmd))
    app.add_handler(CommandHandler("viewspeech", viewspeech_cmd))
    app.add_handler(CommandHandler("sendphoto", sendphoto_cmd))
    app.add_handler(CommandHandler("sendgif", sendgif_cmd))
    app.add_handler(CommandHandler("sendaudio", sendaudio_cmd))
    app.add_handler(CommandHandler("speech", speech_cmd))
    app.add_handler(CommandHandler("addadmin", addadmin_cmd))
    app.add_handler(CommandHandler("removeadmin", removeadmin_cmd))
    app.add_handler(CommandHandler("adminlist", adminlist_cmd))
    app.add_handler(CommandHandler("broadcast", broadcast_cmd))
    app.add_handler(CommandHandler("mute", mute_cmd))
    app.add_handler(CommandHandler("unmute", unmute_cmd))
    app.add_handler(CommandHandler("ban", ban_cmd))
    app.add_handler(CommandHandler("unban", unban_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))
    app.add_error_handler(error_handler)

    logger.info(f"Owner: {OWNER_ID}")
    logger.info(f"Channel: {CHANNEL_INVITE_LINK}")

    while True:
        try:
            app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)
        except Exception as e:
            logger.error(f"Crash: {e}")
            time.sleep(5)

if __name__ == "__main__":
    main()
