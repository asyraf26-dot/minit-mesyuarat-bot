import os
from dotenv import load_dotenv

from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ConversationHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

from openai import OpenAI

load_dotenv()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

if not TELEGRAM_BOT_TOKEN:
    raise RuntimeError("Missing TELEGRAM_BOT_TOKEN in .env")
if not OPENAI_API_KEY:
    raise RuntimeError("Missing OPENAI_API_KEY in .env")

client = OpenAI(api_key=OPENAI_API_KEY)

# Conversation state
WAIT_TRANSCRIPT = 1

SYSTEM_STYLE = """Anda ialah pembantu yang menulis MINIT MESYUARAT dalam Bahasa Melayu yang kemas, profesional, ringkas.
Jika maklumat seperti tarikh/masa/peserta tidak ada dalam teks, letak sebagai 'Tidak dinyatakan'.
Sentiasa keluarkan struktur:
1) Ringkasan (2-5 bullet)
2) Butiran Perbincangan (ikut agenda/topik)
3) Keputusan (bullet)
4) Tindakan Susulan (jadual: Tindakan | Pemilik | Tarikh Siap)
5) Isu/Risiko (jika ada)
"""

def build_prompt(transcript: str) -> str:
    return f"""Transkrip/Nota mesyuarat (teks mentah) di bawah. Hasilkan minit mesyuarat ikut format yang diminta:

---MULA TEKS---
{transcript}
---AKHIR TEKS---
"""

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Hai! Saya bot *Minit Mesyuarat*.\n\n"
        "Guna /minit untuk mula, kemudian paste transkrip/nota mesyuarat.\n"
        "Guna /cancel untuk batal.",
        parse_mode="Markdown",
    )

async def minit_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text(
        "Ok. Sila *paste transkrip/nota mesyuarat* dalam satu mesej (atau beberapa mesej).\n"
        "Bila dah habis, taip: `SELESAI`",
        parse_mode="Markdown",
    )
    context.user_data["chunks"] = []
    return WAIT_TRANSCRIPT

async def collect_transcript(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = (update.message.text or "").strip()

    if text.upper() == "SELESAI":
        chunks = context.user_data.get("chunks", [])
        transcript = "\n\n".join(chunks).strip()

        if not transcript:
            await update.message.reply_text("Belum ada teks. Paste dulu, kemudian taip `SELESAI`.", parse_mode="Markdown")
            return WAIT_TRANSCRIPT

        await update.message.reply_text("Baik, saya proses minit mesyuarat…")

        try:
            # Responses API (disyorkan oleh OpenAI)
            resp = client.responses.create(
                model="gpt-4o",
                instructions=SYSTEM_STYLE,
                input=build_prompt(transcript),
                temperature=0.2,
            )
            minutes_text = resp.output_text.strip() or "(Tiada output)"

        except Exception as e:
            await update.message.reply_text(f"Maaf, ada ralat masa generate minit: {e}")
            return ConversationHandler.END

        # Telegram had message length limits; split if needed
        MAX_LEN = 3500
        for i in range(0, len(minutes_text), MAX_LEN):
            await update.message.reply_text(minutes_text[i : i + MAX_LEN])

        return ConversationHandler.END

    # collect normal transcript chunk
    context.user_data.setdefault("chunks", []).append(text)
    await update.message.reply_text("Diterima. Teruskan paste, atau taip `SELESAI` bila siap.", parse_mode="Markdown")
    return WAIT_TRANSCRIPT

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop("chunks", None)
    await update.message.reply_text("Dibatalkan. Guna /minit untuk mula semula.")
    return ConversationHandler.END

def main() -> None:
    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[CommandHandler("minit", minit_command)],
        states={
            WAIT_TRANSCRIPT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, collect_transcript)
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv)

    app.run_polling()

if __name__ == "__main__":
    main()
