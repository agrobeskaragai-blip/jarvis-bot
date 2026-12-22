import os
import io
import re
import time
import base64
import random
import threading
import urllib.parse
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
import requests
import telebot

bot = telebot.TeleBot(os.getenv("BOT_TOKEN"))
KEY = os.getenv("GEMINI_API_KEY")
history = {}

PROMPT = "Ты Джарвис, весёлый друг и помощник. Отвечай по-русски, коротко и живо, шути когда уместно, болтай на любые темы. Не упоминай видео, если не спросят. Не используй звёздочки. Ты умеешь рисовать картинки, никогда не говори что не умеешь. Если в вопросе есть данные из интернета, отвечай по ним, не выдумывай цифры."

SEARCH_WORDS = ["новост", "курс", "цена", "стоит", "матч", "счёт", "счет", "выиграл", "погугли", "найди в интернете", "что нового"]

class Ping(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Jarvis alive")
    def log_message(self, *a):
        pass

threading.Thread(
    target=lambda: HTTPServer(("0.0.0.0", int(os.getenv("PORT", 10000))), Ping).serve_forever(),
    daemon=True,
).start()

def weather(text):
    m = re.search(r"\bв(?:о)?\s+([А-Яа-яЁё\- ]+?)(?:\?|$| завтра| сегодня| сейчас)", text)
    city = m.group(1).strip() if m else "Семей"
    variants = [city, city[:-1], city[:-1] + "а", city[:-1] + "й", city[:-2] + "ей"]
    try:
        place = None
        for name in variants:
            g = requests.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": name, "count": 1, "language": "ru"}, timeout=15).json()
            if g.get("results"):
                place = g["results"][0]
                break
        if not place:
            print("weather: city not found", city, flush=True)
            return None
        f = requests.get("https://api.open-meteo.com/v1/forecast", params={
            "latitude": place["latitude"], "longitude": place["longitude"],
            "current": "temperature_2m,apparent_temperature,wind_speed_10m,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "timezone": "auto", "forecast_days": 3,
        }, timeout=15).json()
        cur, day = f["current"], f["daily"]
        info = (f"Город: {place['name']}. Сейчас {cur['temperature_2m']}°C, ощущается как {cur['apparent_temperature']}°C, "
                f"ветер {cur['wind_speed_10m']} км/ч. Сегодня от {day['temperature_2m_min'][0]} до {day['temperature_2m_max'][0]}°C, "
                f"шанс осадков {day['precipitation_probability_max'][0]}%. Завтра от {day['temperature_2m_min'][1]} до {day['temperature_2m_max'][1]}°C, "
                f"шанс осадков {day['precipitation_probability_max'][1]}%.")
        print("weather:", info, flush=True)
        return info
    except Exception as e:
        print("weather error", e, flush=True)
        return None

def ask(chat_id, text, media=None, mime="image/jpeg"):
    h = history.setdefault(chat_id, [])
    extra = ""
    if not media and "погод" in text.lower():
        w = weather(text)
        if w:
            extra = f"\n\nДанные о погоде из интернета: {w} Ответь по ним."
    parts = [{"text": text + extra}]
    if media:
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(media).decode()}})
    today = datetime.now(timezone(timedelta(hours=5))).strftime("%d.%m.%Y %H:%M")
    base = {
        "systemInstruction": {"parts": [{"text": PROMPT + f" Сейчас {today} по времени Казахстана."}]},
        "contents": h[-12:] + [{"role": "user", "parts": parts}],
    }
    variants = []
    if not media and any(w in text.lower() for w in SEARCH_WORDS):
        with_search = dict(base)
        with_search["tools"] = [{"googleSearch": {}}]
        variants.append(with_search)
    variants.append(base)
    for data in variants:
        for model in ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash", "gemini-3.6-flash"]:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": KEY},
                json=data, timeout=60,
            )
            print(model, "search" if "tools" in data else "plain", r.status_code, r.text[:200], flush=True)
            if r.ok:
                cand = r.json()["candidates"][0]
                ans = "".join(p.get("text", "") for p in cand["content"]["parts"])
                h.append({"role": "user", "parts": [{"text": text}]})
                h.append({"role": "model", "parts": [{"text": ans}]})
                chunks = cand.get("groundingMetadata", {}).get("groundingChunks", [])
                links = []
                for c in chunks:
                    web = c.get("web", {})
                    if web.get("uri") and web["uri"] not in links:
                        links.append(web["uri"])
                if links:
                    ans += "\n\nИсточники:\n" + "\n".join(links[:3])
                return ans.replace("*", "")
    return "Сэр, мои мозги временно недоступны. Попробуй ещё раз через минуту."

def translate(prompt):
    for model in ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite"]:
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": KEY},
                json={"contents": [{"parts": [{"text": "Rewrite this as a detailed English prompt for an image generator. Keep every attribute, clothing and object. If the main subject is an animal, its head, face, ears and whiskers must be clearly visible and there must be no human in the image. Start the prompt with the main subject. Reply with the prompt only: " + prompt}]}]},
                timeout=30,
            )
            print("translate", model, r.status_code, flush=True)
            if r.ok:
                return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception as e:
            print("translate error", e, flush=True)
    return prompt

def draw(m, prompt):
    bot.send_chat_action(m.chat.id, "upload_photo")
    prompt = translate(prompt)
    print("prompt:", prompt, flush=True)
    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt) + f"?width=768&height=768&model=flux&seed={random.randint(1, 999999)}&nologo=true"
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=120)
            print("image", attempt, r.status_code, len(r.content), flush=True)
            if r.ok and len(r.content) > 10000:
                bot.send_photo(m.chat.id, io.BytesIO(r.content), caption="Готово, сэр. Как вам?")
                return
        except Exception as e:
            print("image error", e, flush=True)
        if attempt < 2:
            bot.send_chat_action(m.chat.id, "upload_photo")
            time.sleep(45)
    bot.reply_to(m, "Сэр, художник временно недоступен. Попробуй ещё раз через минуту.")

@bot.message_handler(commands=["start"])
def start(m):
    bot.reply_to(m, "Сэр, Джарвис на связи. Пиши, скидывай фото или голосовые. Могу сказать погоду и нарисовать картинку, просто скажи: нарисуй кота.")

@bot.message_handler(content_types=["photo"])
def photo(m):
    bot.send_chat_action(m.chat.id, "typing")
    file = bot.get_file(m.photo[-1].file_id)
    img = bot.download_file(file.file_path)
    bot.reply_to(m, ask(m.chat.id, m.caption or "Что на фото? Опиши коротко и живо.", img))

@bot.message_handler(content_types=["voice", "audio"])
def voice(m):
    bot.send_chat_action(m.chat.id, "typing")
    v = m.voice or m.audio
    file = bot.get_file(v.file_id)
    audio = bot.download_file(file.file_path)
    bot.reply_to(m, ask(m.chat.id, "Это моё голосовое сообщение. Послушай и ответь на него, как в обычном разговоре.", audio, "audio/ogg"))

@bot.message_handler(func=lambda m: True)
def chat(m):
    text = (m.text or "").strip()
    low = text.lower()
    for word in ["нарисуй", "сгенерируй", "нарисовать"]:
        if word in low:
            prompt = text[low.index(word) + len(word):].strip(" :,-") or "красивый робот Джарвис"
            draw(m, prompt)
            return
    bot.send_chat_action(m.chat.id, "typing")
    bot.reply_to(m, ask(m.chat.id, text))

print("Jarvis started", flush=True)
bot.infinity_polling()
