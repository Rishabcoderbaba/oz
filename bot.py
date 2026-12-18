
import os
import sqlite3
import logging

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

BOT_TOKEN = "9144733180:AAHs3eQAfvc38gaXCTdIczG21QYzYzYC6x0"

ADMIN_ID = 0

SECTION_PRICE = 100
ALL_ACCESS_PRICE = 250

logging.basicConfig(level=logging.INFO)


# =====================================
# DATABASE
# =====================================

db = sqlite3.connect(
    "users.db",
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
# MAIN MENU
# =====================================

def main_menu(user_id):

    keyboard = []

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
            "👑 UNLOCK ALL - 250 ⭐",
            callback_data="buy_all"
        )
    ])

    return InlineKeyboardMarkup(keyboard)


# =====================================
# START
# =====================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    user = update.effective_user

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

⭐ INDIVIDUAL ACCESS: 100 STARS
👑 ALL ACCESS: 250 STARS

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

async def send_pdf(chat_id, section, context):

    filepath = SECTIONS[section]["file"]

    if not os.path.isfile(filepath):

        await context.bot.send_message(
            chat_id,
            f"⚠️ {SECTIONS[section]['name']} PDF is unavailable. Contact support."
        )

        return False

    with open(filepath, "rb") as pdf:

        await context.bot.send_document(

            chat_id=chat_id,

            document=pdf,

            caption=f"""
🔥 ONEZYRA PREMIUM

{SECTIONS[section]['name']}

Thank you for purchasing!
"""

        )

    return True


async def send_all_pdfs(chat_id, context):

    for section in SECTIONS:

        await send_pdf(chat_id, section, context)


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

    if data == "buy_all":

        if has_all_access(user_id):

            await query.message.reply_text(
                "✅ You already have access to all sections!"
            )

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
                "✅ You already own this section."
            )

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
                    "👑 BUY ALL - 250 STARS",
                    callback_data="buy_all"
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

        if is_purchased(user_id, section):

            await query.message.reply_text(
                "✅ Already purchased!"
            )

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

        db.execute(
            """
            INSERT INTO payments
            VALUES (?, ?, ?, ?)
            """,
            (charge_id, user_id, section, expected_price)
        )

        if section == "all":

            for key in SECTIONS:

                purchase_section(user_id, key)

        else:

            purchase_section(user_id, section)

        db.commit()

        await update.message.reply_text(
            """
🎉 PAYMENT SUCCESSFUL!

⭐ Payment verified.

📂 Sending your purchased PDF documents...
"""
        )

        if section == "all":

            await send_all_pdfs(user_id, context)

        else:

            await send_pdf(user_id, section, context)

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
"""
            )

    except Exception:

        logging.exception("Payment processing failed")

        await update.message.reply_text(
            "Payment received, but delivery needs support assistance. Please contact the administrator."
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
        "📞 ONEZYRA SUPPORT\n\nContact the administrator for help."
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
