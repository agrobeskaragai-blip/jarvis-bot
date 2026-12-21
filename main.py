import os
import requests
import telebot

bot = telebot.TeleBot(os.getenv("BOT_TOKEN"))
KEY = os.getenv("GEMINI_API_KEY")
history = {}

PROMPT = "Ты Джарвис, весёлый друг и помощник. Отвечай по-русски, коротко и живо, шути когда уместно, болтай на любые темы. Не упоминай видео, если не спросят."

def ask(chat_id, text):
    h = history.setdefault(chat_id, [])
    h.append({"role": "user", "parts": [{"text": text}]})
    data = {
        "systemInstruction": {"parts": [{"text": PROMPT}]},
        "contents": h[-12:],
    }
    for model in ["gemini-3.5-flash-lite","gemini-3.8-flash"]:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": KEY},
            json=data, timeout=60,
        )
        print(model, r.status_code, r.text[:300],flush=True)
        if r.ok:
            ans = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            h.append({"role": "model", "parts": [{"text": ans}]})
            return ans
    return "Сэр, мои мозги временно недоступны. Попробуй ещё раз через минуту."

@bot.message_handler(commands=["start"])
def start(m):
    bot.send_message(m.chat.id, "Сэр! Я Джарвис 🤖 Теперь умею болтать и шутить. Спроси что-нибудь или скажи: расскажи шутку")

@bot.message_handler(func=lambda m: True)
def answer(m):
    bot.send_chat_action(m.chat.id, "typing")
    try:
        bot.send_message(m.chat.id, ask(m.chat.id, m.text))
    except Exception as e:
        print("ERROR", e)
        bot.send_message(m.chat.id, "Что-то сломалось, сэр. Попробуй ещё раз.")

bot.infinity_polling()
