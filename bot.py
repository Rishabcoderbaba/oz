
import os
import time
import sqlite3
import logging
from datetime import datetime, timezone

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice
)

from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    PreCheckoutQueryHandler,
    MessageHandler,
    ContextTypes,
    filters
)

# =====================================
# CONFIGURATION
# =====================================

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip() or "9144733180:AAHs3eQAfvc38gaXCTdIczG21QYzYzYC6x0"

ADMIN_ID = 0

SECTION_PRICE = 100
ALL_ACCESS_PRICE = 250

# Monthly membership, paid as a Telegram Stars subscription.
MEMBERSHIP_PRICE = 899
MEMBERSHIP_PERIOD = 30 * 24 * 60 * 60  # Telegram only allows 30 days

logging.basicConfig(level=logging.INFO)


# =====================================
# DATABASE
# =====================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

db = sqlite3.connect(
    os.path.join(BASE_DIR, "users.db"),
    check_same_thread=False
)

db.execute("""
CREATE TABLE IF NOT EXISTS purchases (
    user_id INTEGER,
    section TEXT,
    PRIMARY KEY(user_id, section)
)
""")

db.execute("""
CREATE TABLE IF NOT EXISTS payments (
    charge_id TEXT PRIMARY KEY,
    user_id INTEGER,
    section TEXT,
    amount INTEGER
)
""")

# Older databases have a payments table without the "section" column.
payment_columns = [
    row[1] for row in db.execute("PRAGMA table_info(payments)")
]

if "section" not in payment_columns:
    db.execute("ALTER TABLE payments ADD COLUMN section TEXT")

db.execute("""
CREATE TABLE IF NOT EXISTS memberships (
    user_id INTEGER PRIMARY KEY,
    expires_at INTEGER,
    joined_at INTEGER
)
""")

db.commit()


# =====================================
# SECTIONS
# =====================================

SECTIONS = {

    "jobs": {
        "name": "💼 High Paying Jobs",
        "file": "documents/jobs.pdf",
        "price": SECTION_PRICE
    },

    "earn": {
        "name": "💸 Easy Ways to Earn",
        "file": "documents/earning.pdf",
        "price": SECTION_PRICE
    },

    "loan": {
        "name": "🏦 Loan Guide",
        "file": "documents/loan.pdf",
        "price": SECTION_PRICE
    },

    "courses": {
        "name": "🎓 Courses & Skills",
        "file": "documents/courses.pdf",
        "price": SECTION_PRICE
    }

}


# =====================================
# SECTION CHANNELS
# =====================================

# Fixed invite links, used until a channel is set up for one-time links.
# Kept in Railway variables (never in this public repo), e.g. CHANNEL_LINK_JOBS.
CHANNEL_LINKS = {
    key: os.environ.get(f"CHANNEL_LINK_{key.upper()}", "").strip()
    for key in ("jobs", "earn", "loan", "courses", "all")
}

# Channel IDs (like -1001234567890). Fill these in, or set CHANNEL_ID_JOBS etc.
# in Railway, or post "/setup jobs" in the channel with the bot as admin.
CHANNEL_IDS = {
    "jobs": os.environ.get("CHANNEL_ID_JOBS", "").strip(),
    "earn": os.environ.get("CHANNEL_ID_EARN", "").strip(),
    "loan": os.environ.get("CHANNEL_ID_LOAN", "").strip(),
    "courses": os.environ.get("CHANNEL_ID_COURSES", "").strip(),
    "all": os.environ.get("CHANNEL_ID_ALL", "").strip(),
}

ALL_CHANNEL_NAME = "👑 ONEZYRA All Access"

db.execute("""
CREATE TABLE IF NOT EXISTS channels (
    section TEXT PRIMARY KEY,
    chat_id INTEGER
)
""")

db.commit()


def channel_id(section):

    row = db.execute(
        "SELECT chat_id FROM channels WHERE section=?",
        (section,)
    ).fetchone()

    if row:
        return row[0]

    value = CHANNEL_IDS.get(section) or ""

    return int(value) if value.lstrip("-").isdigit() else None


# =====================================
# DATABASE FUNCTIONS
# =====================================

def register_user(user_id):

    for section in []:
        pass

    db.commit()


def is_purchased(user_id, section):

    result = db.execute(
        """
        SELECT 1 FROM purchases
        WHERE user_id=? AND section=?
        """,
        (user_id, section)
    ).fetchone()

    return result is not None


def purchase_section(user_id, section):

    db.execute(
        """
        INSERT OR IGNORE INTO purchases
        VALUES (?, ?)
        """,
        (user_id, section)
    )

    db.commit()


def record_payment(charge_id, user_id, section, amount):

    db.execute(
        """
        INSERT OR IGNORE INTO payments
        (charge_id, user_id, section, amount)
        VALUES (?, ?, ?, ?)
        """,
        (charge_id, user_id, section, amount)
    )

    keys = list(SECTIONS) if section == "all" else [section]

    for key in keys:

        purchase_section(user_id, key)

    db.commit()


def has_all_access(user_id):

    result = db.execute(
        """
        SELECT COUNT(*) FROM purchases
        WHERE user_id=?
        """,
        (user_id,)
    ).fetchone()

    return result[0] == 4


# =====================================
# MEMBERSHIP
# =====================================

def membership_expiry(user_id):

    row = db.execute(
        "SELECT expires_at FROM memberships WHERE user_id=?",
        (user_id,)
    ).fetchone()

    return row[0] if row else None


def is_member(user_id):

    expires = membership_expiry(user_id)

    return bool(expires and expires > time.time())


def save_membership(user_id, expires_at):

    db.execute(
        """
        INSERT INTO memberships (user_id, expires_at, joined_at)
        VALUES (?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET expires_at=excluded.expires_at
        """,
        (user_id, int(expires_at), int(time.time()))
    )

    db.commit()


def fmt_date(ts):

    return datetime.fromtimestamp(ts, timezone.utc).strftime("%d %b %Y")


MEMBERSHIP_TEXT = f"""
👑 ONEZYRA MEMBERSHIP

Ek membership, chaaron sections ka poora access:

💼 High Paying Jobs
💸 Easy Ways to Earn
🏦 Loan Guide
🎓 Courses & Skills

📅 Har week naya content:
• Naye earning apps
• Nayi jobs
• Naye courses
• Updated loan jaankari

━━━━━━━━━━━━━━━━━━

⭐ Price: {MEMBERSHIP_PRICE} Stars / month
(Regular price: 999 Stars)

Har mahine Telegram Stars se apne aap renew hota hai.
Cancel kabhi bhi kar sakte ho: Telegram Settings → My Stars.
"""


async def show_membership(chat_id, user_id, context, edit_query=None):

    if is_member(user_id):

        text = (
            "👑 You are an ONEZYRA Member!\n\n"
            f"✅ Active till: {fmt_date(membership_expiry(user_id))}\n\n"
            "Saare sections unlocked hain, aur har week naya content yahin aayega."
        )

        keyboard = [[InlineKeyboardButton("⬅️ BACK", callback_data="home")]]

    else:

        text = MEMBERSHIP_TEXT

        keyboard = [
            [InlineKeyboardButton(
                f"👑 JOIN – {MEMBERSHIP_PRICE} ⭐ / MONTH",
                callback_data="buy_member"
            )],
            [InlineKeyboardButton("⬅️ BACK", callback_data="home")]
        ]

    markup = InlineKeyboardMarkup(keyboard)

    if edit_query is not None:
        await edit_query.edit_message_text(text, reply_markup=markup)
    else:
        await context.bot.send_message(chat_id, text, reply_markup=markup)


async def send_membership_invoice(chat_id, context):

    # Subscriptions can only be paid through an invoice link.
    link = await context.bot.create_invoice_link(

        title="ONEZYRA Membership",

        description="All 4 sections + new content every week. Renews monthly.",

        payload=f"onezyra:{chat_id}:member",

        provider_token="",

        currency="XTR",

        prices=[LabeledPrice("ONEZYRA Membership", MEMBERSHIP_PRICE)],

        subscription_period=MEMBERSHIP_PERIOD

    )

    await context.bot.send_message(

        chat_id,

        f"👑 ONEZYRA Membership: {MEMBERSHIP_PRICE} ⭐ / month\n\n"
        "Neeche button dabao aur Telegram Stars se payment karo.",

        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton(f"⭐ PAY {MEMBERSHIP_PRICE} STARS", url=link)
        ]])

    )


async def membership_command(update, context):

    user = update.effective_user

    await check_past_purchases(user.id, context)

    await show_membership(user.id, user.id, context)


async def show_section_offer(user_id, section, context):

    """Offer for a section the visitor picked on the website."""

    if section == "all":

        text = (
            "🔓 ALL 4 SECTIONS (ONE-TIME)\n\n"
            "💼 High Paying Jobs\n💸 Easy Ways to Earn\n🏦 Loan Guide\n🎓 Courses & Skills\n\n"
            f"⭐ One-time: {ALL_ACCESS_PRICE} Stars\n"
            f"👑 Ya membership: {MEMBERSHIP_PRICE} Stars / month (har week naya content)"
        )

        buy = [InlineKeyboardButton(f"🔓 BUY ALL - {ALL_ACCESS_PRICE} STARS", callback_data="buy_all")]

    else:

        text = (
            f"{SECTIONS[section]['name']}\n\n"
            f"⭐ One-time: {SECTION_PRICE} Stars\n"
            "Payment ke baad aapko is section ka private channel link milega.\n\n"
            f"👑 Saare 4 sections chahiye? Membership: {MEMBERSHIP_PRICE} Stars / month"
        )

        buy = [InlineKeyboardButton(f"⭐ BUY FOR {SECTION_PRICE} STARS", callback_data=f"buy_{section}")]

    keyboard = [
        buy,
        [InlineKeyboardButton(f"👑 MEMBERSHIP - {MEMBERSHIP_PRICE} ⭐ / MONTH", callback_data="member")],
        [InlineKeyboardButton("🏠 MAIN MENU", callback_data="home")],
    ]

    await context.bot.send_message(user_id, text, reply_markup=InlineKeyboardMarkup(keyboard))


# =====================================
# MAIN MENU
# =====================================

def main_menu(user_id):

    if is_member(user_id):
        member_label = "👑 MEMBERSHIP | ✅ ACTIVE"
    else:
        member_label = f"👑 MEMBERSHIP – {MEMBERSHIP_PRICE} ⭐ / MONTH"

    keyboard = [[
        InlineKeyboardButton(member_label, callback_data="member")
    ]]

    for key, section in SECTIONS.items():

        purchased = is_purchased(user_id, key)

        status = "✅" if purchased else f"{section['price']} ⭐"

        keyboard.append([
            InlineKeyboardButton(
                f"{section['name']} | {status}",
                callback_data=key
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "🔓 UNLOCK ALL (ONE-TIME) - 250 ⭐",
            callback_data="buy_all"
        )
    ])

    return InlineKeyboardMarkup(keyboard)


# =====================================
# START
# =====================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    user = update.effective_user

    arg = context.args[0].lower() if context.args else ""

    # Website form: /start jobs (one section) or /start all (one-time, all four).
    if arg in SECTIONS or arg == "all":

        await update.message.reply_text(
            f"🔥 Welcome to ONEZYRA, {user.first_name}!"
        )

        await show_section_offer(user.id, arg, context)

        return

    # Visitors from the website form arrive with /start membership.
    if arg in ("membership", "member"):

        await update.message.reply_text(
            f"🔥 Welcome to ONEZYRA, {user.first_name}!"
        )

        await show_membership(user.id, user.id, context)

        return

    await update.message.reply_text(

        f"""
🔥 WELCOME TO ONEZYRA

Hello {user.first_name}!

Your Career & Earning Platform.

━━━━━━━━━━━━━━━━━━

💼 High Paying Jobs
💸 Easy Ways to Earn
🏦 Loan Guide
🎓 Courses & Skills

━━━━━━━━━━━━━━━━━━

👑 MEMBERSHIP: 899 STARS / MONTH
(all sections + new content every week)

⭐ INDIVIDUAL ACCESS: 100 STARS
🔓 ALL ACCESS (ONE-TIME): 250 STARS

Choose your section below.
""",

        reply_markup=main_menu(user.id)

    )


# =====================================
# PAYMENT INVOICE
# =====================================

async def send_invoice(chat_id, section, context):

    if section == "all":

        price = ALL_ACCESS_PRICE
        title = "ONEZYRA All Access"
        description = "Unlock all 4 premium PDF guides."

    else:

        price = SECTION_PRICE
        title = SECTIONS[section]["name"]
        description = "Unlock your selected premium PDF guide."

    await context.bot.send_invoice(

        chat_id=chat_id,

        title=title,

        description=description,

        payload=f"onezyra:{chat_id}:{section}",

        provider_token="",

        currency="XTR",

        prices=[
            LabeledPrice(title, price)
        ]

    )


# =====================================
# SEND PDF
# =====================================

async def send_pdf(chat_id, section, context, with_link=True):

    name = SECTIONS[section]["name"]

    if with_link:
        await send_channel_link(chat_id, section, context)

    filepath = os.path.join(BASE_DIR, SECTIONS[section]["file"])

    try:

        with open(filepath, "rb") as pdf:

            await context.bot.send_document(

                chat_id=chat_id,

                document=pdf,

                caption=f"""
🔥 ONEZYRA PREMIUM

{name}

Thank you for purchasing!
""",

                read_timeout=120,
                write_timeout=120

            )

        return True

    except Exception:

        logging.exception("Sending %s to %s failed", section, chat_id)

    try:

        await context.bot.send_message(
            chat_id,
            f"⚠️ {name} PDF could not be sent. "
            "Your purchase is safe. Send /restore to get it again."
        )

    except Exception:

        logging.exception("Could not notify %s", chat_id)

    return False


async def send_channel_link(chat_id, section, context):

    """Send the buyer a link to the section's private channel."""

    name = ALL_CHANNEL_NAME if section == "all" else SECTIONS[section]["name"]
    link = None
    cid = channel_id(section)

    if cid:

        try:

            invite = await context.bot.create_chat_invite_link(
                chat_id=cid,
                member_limit=1,
                name=f"{section}-{chat_id}"[:32]
            )

            link = invite.invite_link

        except Exception:

            logging.exception("Could not create invite link for %s", section)

    if not link:
        link = CHANNEL_LINKS.get(section)

    if not link:
        logging.error("No channel set up for %s: add CHANNEL_LINK_%s or /setup", section, section.upper())
        return False

    try:

        await context.bot.send_message(
            chat_id,
            f"🔓 {name}\n\nAapka private channel ready hai. Neeche button dabao aur join karo:",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(f"➡️ JOIN {name}", url=link)
            ]])
        )

        return True

    except Exception:

        logging.exception("Could not send channel link to %s", chat_id)

        return False


async def setup_channel(update, context):

    """An admin posts "/setup jobs" in a section channel to link it."""

    post = update.channel_post

    parts = (post.text or "").split()

    section = parts[1].lower() if len(parts) > 1 else ""

    section = {"loans": "loan", "course": "courses", "job": "jobs"}.get(section, section)

    if section not in SECTIONS and section != "all":

        await post.reply_text("Use: /setup jobs | earn | loan | courses | all")

        return

    db.execute(
        "INSERT OR REPLACE INTO channels (section, chat_id) VALUES (?, ?)",
        (section, post.chat_id)
    )

    db.commit()

    try:
        await post.delete()
    except Exception:
        pass

    await context.bot.send_message(
        post.chat_id,
        f"✅ Channel linked to {ALL_CHANNEL_NAME if section == 'all' else SECTIONS[section]['name']}.\n"
        f"Channel ID: {post.chat_id}\n\n"
        "Buyers will now get a one-time join link. "
        "Send this ID to your developer so it is kept after a redeploy."
    )


async def send_all_pdfs(chat_id, context):

    # All access and members get the one combined channel, if it is set up.
    has_all_channel = bool(channel_id("all") or CHANNEL_LINKS.get("all"))

    if has_all_channel:
        await send_channel_link(chat_id, "all", context)

    results = []

    for section in SECTIONS:

        results.append(
            await send_pdf(chat_id, section, context, with_link=not has_all_channel)
        )

    return all(results)


# =====================================
# RESTORE PURCHASES FROM TELEGRAM
# =====================================

async def restore_purchases(user_id, context):

    """Re-add this user's paid sections from Telegram's own Stars history."""

    paid = {}
    refunded = set()
    member_until = 0
    offset = 0

    while True:

        page = (
            await context.bot.get_star_transactions(
                offset=offset, limit=100
            )
        ).transactions

        for tx in page:

            # A refund is an outgoing transaction with the same id.
            if tx.receiver is not None:
                refunded.add(tx.id)
                continue

            payload = getattr(tx.source, "invoice_payload", None) or ""
            buyer = getattr(tx.source, "user", None)
            parts = payload.split(":")

            if (
                buyer is not None
                and buyer.id == user_id
                and len(parts) == 3
                and parts[0] == "onezyra"
                and parts[1] == str(user_id)
                and parts[2] == "member"
            ):
                # Each membership payment covers 30 days from its date.
                until = int(tx.date.timestamp()) + MEMBERSHIP_PERIOD
                member_until = max(member_until, until)
                continue

            if (
                buyer is not None
                and buyer.id == user_id
                and len(parts) == 3
                and parts[0] == "onezyra"
                and parts[1] == str(user_id)
                and (parts[2] == "all" or parts[2] in SECTIONS)
            ):
                paid[tx.id] = (parts[2], tx.amount)

        if len(page) < 100:
            break

        offset += len(page)

    for charge_id, (section, amount) in paid.items():

        if charge_id not in refunded:

            record_payment(charge_id, user_id, section, amount)

    if member_until > time.time() and member_until > (membership_expiry(user_id) or 0):

        save_membership(user_id, member_until)

        for key in SECTIONS:
            purchase_section(user_id, key)


async def check_past_purchases(user_id, context):

    """Before charging, make sure the user has not already paid."""

    try:

        await restore_purchases(user_id, context)

    except Exception:

        logging.exception("Could not check past purchases")


async def restore(update, context):

    user_id = update.effective_user.id

    try:

        await restore_purchases(user_id, context)

    except Exception:

        logging.exception("Restore lookup failed")

    owned = [key for key in SECTIONS if is_purchased(user_id, key)]

    if not owned:

        await update.message.reply_text(
            "No purchase found for this Telegram account."
        )

        return

    await update.message.reply_text("📂 Sending your purchased PDFs...")

    for key in owned:

        await send_pdf(user_id, key, context)


# =====================================
# BUTTON HANDLER
# =====================================

async def button_handler(update, context):

    query = update.callback_query

    await query.answer()

    user_id = query.from_user.id

    data = query.data

    if data == "home":

        await query.edit_message_text(
            "🔥 ONEZYRA MAIN MENU",
            reply_markup=main_menu(user_id)
        )

        return

    if data == "member":

        await check_past_purchases(user_id, context)

        await show_membership(user_id, user_id, context, edit_query=query)

        return

    if data == "buy_member":

        await check_past_purchases(user_id, context)

        if is_member(user_id):

            await query.message.reply_text(
                f"✅ You are already a member till {fmt_date(membership_expiry(user_id))}."
            )

            return

        await send_membership_invoice(user_id, context)

        return

    if data == "buy_all":

        await check_past_purchases(user_id, context)

        if has_all_access(user_id):

            await query.message.reply_text(
                "✅ You already have access to all sections! Sending your PDFs..."
            )

            await send_all_pdfs(user_id, context)

            return

        await send_invoice(
            user_id,
            "all",
            context
        )

        return

    if data in SECTIONS:

        if is_purchased(user_id, data):

            await query.message.reply_text(
                "✅ You already own this section. Sending your PDF..."
            )

            await send_pdf(user_id, data, context)

            return

        keyboard = [

            [
                InlineKeyboardButton(
                    f"⭐ BUY FOR 100 STARS",
                    callback_data=f"buy_{data}"
                )
            ],

            [
                InlineKeyboardButton(
                    "🔓 BUY ALL (ONE-TIME) - 250 STARS",
                    callback_data="buy_all"
                )
            ],

            [
                InlineKeyboardButton(
                    f"👑 MEMBERSHIP - {MEMBERSHIP_PRICE} ⭐ / MONTH",
                    callback_data="member"
                )
            ],

            [
                InlineKeyboardButton(
                    "⬅️ BACK",
                    callback_data="home"
                )
            ]

        ]

        await query.edit_message_text(

            f"""
{SECTIONS[data]['name']}

⭐ Price: 100 Stars

Unlock this section to receive
your premium PDF on Telegram.

🔒 Currently Locked.
""",

            reply_markup=InlineKeyboardMarkup(keyboard)

        )

        return

    if data.startswith("buy_"):

        section = data.replace("buy_", "", 1)

        if section not in SECTIONS:
            return

        await check_past_purchases(user_id, context)

        if is_purchased(user_id, section):

            await query.message.reply_text(
                "✅ Already purchased! Sending your PDF..."
            )

            await send_pdf(user_id, section, context)

            return

        await send_invoice(
            user_id,
            section,
            context
        )


# =====================================
# PAYMENT VERIFICATION
# =====================================

async def precheckout(update, context):

    query = update.pre_checkout_query

    try:

        payload = query.invoice_payload.split(":")

        if len(payload) != 3:
            raise ValueError("Invalid payload")

        prefix, owner_id, section = payload

        owner_id = int(owner_id)

        if owner_id != query.from_user.id:
            raise ValueError("Wrong user")

        if prefix != "onezyra":
            raise ValueError("Invalid payment")

        if section == "all":

            expected_price = ALL_ACCESS_PRICE

        elif section == "member":

            expected_price = MEMBERSHIP_PRICE

        elif section in SECTIONS:

            expected_price = SECTION_PRICE

        else:

            raise ValueError("Invalid section")

        if (
            query.currency != "XTR"
            or query.total_amount != expected_price
        ):

            raise ValueError("Incorrect price")

        await query.answer(ok=True)

    except Exception:

        await query.answer(
            ok=False,
            error_message="Invalid payment details."
        )


# =====================================
# SUCCESSFUL PAYMENT
# =====================================

async def successful_payment(update, context):

    user_id = update.effective_user.id

    payment = update.message.successful_payment

    try:

        prefix, owner_id, section = (
            payment.invoice_payload.split(":")
        )

        owner_id = int(owner_id)

        if (
            prefix != "onezyra"
            or owner_id != user_id
            or payment.currency != "XTR"
        ):
            raise ValueError("Invalid payment")

        if section == "all":

            expected_price = ALL_ACCESS_PRICE

        elif section == "member":

            expected_price = MEMBERSHIP_PRICE

        elif section in SECTIONS:

            expected_price = SECTION_PRICE

        else:

            raise ValueError("Invalid section")

        if payment.total_amount != expected_price:

            raise ValueError("Incorrect amount")

        charge_id = payment.telegram_payment_charge_id

        existing = db.execute(
            "SELECT 1 FROM payments WHERE charge_id=?",
            (charge_id,)
        ).fetchone()

        if existing:

            await update.message.reply_text(
                "This payment was already processed."
            )

            return

        if section == "member":

            await membership_paid(update, context, payment, charge_id)

            return

        # A database problem must never stop a paid PDF from being sent.
        try:

            record_payment(charge_id, user_id, section, expected_price)

        except Exception:

            logging.exception("Saving payment %s failed", charge_id)

        await update.message.reply_text(
            """
🎉 PAYMENT SUCCESSFUL!

⭐ Payment verified.

📂 Sending your purchased PDF documents...
"""
        )

        if section == "all":

            delivered = await send_all_pdfs(user_id, context)

        else:

            delivered = await send_pdf(user_id, section, context)

        await update.message.reply_text(
            """
🚀 THANK YOU FOR CHOOSING ONEZYRA!

Your purchase has been activated.
Your purchased content is now unlocked.
""",
            reply_markup=main_menu(user_id)
        )

        if ADMIN_ID:

            await context.bot.send_message(
                ADMIN_ID,
                f"""
💰 NEW ONEZYRA PURCHASE

User ID: {user_id}
Product: {section}
Amount: {expected_price} Stars
Payment: Verified
PDF delivered: {"Yes" if delivered else "NO - use /resend"}
"""
            )

    except Exception:

        logging.exception("Payment processing failed")

        await update.message.reply_text(
            "Payment received, but delivery needs support assistance. Send /restore to get your PDF."
        )


async def membership_paid(update, context, payment, charge_id):

    """First membership payment or a monthly renewal."""

    user_id = update.effective_user.id

    expires = payment.subscription_expiration_date
    expires = int(expires.timestamp()) if expires else int(time.time()) + MEMBERSHIP_PERIOD

    try:

        db.execute(
            """
            INSERT OR IGNORE INTO payments
            (charge_id, user_id, section, amount)
            VALUES (?, ?, ?, ?)
            """,
            (charge_id, user_id, "member", MEMBERSHIP_PRICE)
        )

        save_membership(user_id, expires)

        for key in SECTIONS:
            purchase_section(user_id, key)

    except Exception:

        logging.exception("Saving membership %s failed", charge_id)

    if payment.is_recurring and not payment.is_first_recurring:

        await update.message.reply_text(
            f"👑 Membership renewed! Active till {fmt_date(expires)}.\n"
            "Is week ka naya content jaldi aa raha hai."
        )

        return

    await update.message.reply_text(
        f"""
🎉 WELCOME TO ONEZYRA MEMBERSHIP!

✅ Active till: {fmt_date(expires)}

📂 Sending all 4 section PDFs...
Har week naya content yahin milega.
"""
    )

    delivered = await send_all_pdfs(user_id, context)

    await update.message.reply_text(
        "🚀 Thank you for joining ONEZYRA!",
        reply_markup=main_menu(user_id)
    )

    if ADMIN_ID:

        await context.bot.send_message(
            ADMIN_ID,
            f"👑 NEW MEMBER\n\nUser ID: {user_id}\nAmount: {MEMBERSHIP_PRICE} Stars\n"
            f"Active till: {fmt_date(expires)}\nPDFs delivered: {'Yes' if delivered else 'NO'}"
        )


# =====================================
# RESEND PDF - ADMIN
# =====================================

async def resend(update, context):

    if not ADMIN_ID or update.effective_user.id != ADMIN_ID:

        await update.message.reply_text(
            "Unauthorized."
        )

        return

    if len(context.args) != 2:

        await update.message.reply_text(
            "Usage: /resend USER_ID SECTION\n"
            "Example: /resend 123456789 jobs\n"
            "Use all to resend all PDFs."
        )

        return

    try:

        user_id = int(context.args[0])

        section = context.args[1].lower()

        if section == "all":

            if not has_all_access(user_id):

                await update.message.reply_text(
                    "User does not own all sections."
                )

                return

            await send_all_pdfs(user_id, context)

        elif section in SECTIONS:

            if not is_purchased(user_id, section):

                await update.message.reply_text(
                    "User has not purchased this section."
                )

                return

            await send_pdf(user_id, section, context)

        else:

            await update.message.reply_text(
                "Invalid section."
            )

            return

        await update.message.reply_text(
            "✅ Documents sent successfully."
        )

    except Exception:

        logging.exception("Admin resend failed")

        await update.message.reply_text(
            "❌ Failed to send documents."
        )


# =====================================
# SUPPORT
# =====================================

async def support(update, context):

    await update.message.reply_text(
        "📞 ONEZYRA SUPPORT\n\nPaid but did not get your PDF? Send /restore\n\nFor anything else, contact the administrator."
    )


# =====================================
# MAIN
# =====================================

def main():

    if not BOT_TOKEN or BOT_TOKEN == "YOUR_BOT_TOKEN":

        raise ValueError("Please add your BotFather token.")

    app = Application.builder().token(
        BOT_TOKEN
    ).build()

    app.add_handler(
        CommandHandler("start", start)
    )

    app.add_handler(
        CommandHandler("support", support)
    )

    app.add_handler(
        CommandHandler("resend", resend)
    )

    app.add_handler(
        CommandHandler("restore", restore)
    )

    app.add_handler(
        CommandHandler("membership", membership_command)
    )

    app.add_handler(
        MessageHandler(
            filters.UpdateType.CHANNEL_POST & filters.Regex(r"^/setup\b"),
            setup_channel
        )
    )

    app.add_handler(
        CallbackQueryHandler(button_handler)
    )

    app.add_handler(
        PreCheckoutQueryHandler(precheckout)
    )

    app.add_handler(
        MessageHandler(
            filters.SUCCESSFUL_PAYMENT,
            successful_payment
        )
    )

    print("🔥 ONEZYRA BOT RUNNING!")

    app.run_polling(
        allowed_updates=Update.ALL_TYPES
    )


if __name__ == "__main__":
    main()
