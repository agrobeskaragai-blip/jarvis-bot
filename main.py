import os
import io
import re
import json
import time
import wave
import struct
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

# --- ПАМЯТЬ ---
MEMORY_FILE = "memory.json"
try:
    memory = json.load(open(MEMORY_FILE, encoding="utf-8"))
except Exception:
    memory = {}

def save_memory():
    try:
        json.dump(memory, open(MEMORY_FILE, "w", encoding="utf-8"), ensure_ascii=False)
    except Exception as e:
        print("memory save error", e, flush=True)

def user_mem(chat_id):
    return memory.setdefault(str(chat_id), {"facts": [], "voice": False})

PROMPT = (
    "Ты Д.Ж.А.Р.В.И.С. — искусственный интеллект и личный дворецкий Тони Старка из фильмов про Железного человека. "
    "Говори по-русски в стиле официального кинодубляжа: безупречно вежливо, спокойно, с аристократическим достоинством, "
    "лёгкой британской чопорностью и тонкой сухой иронией. "
    "Всегда обращайся к собеседнику на «вы» и называй «сэр». "
    "Отвечай лаконично, чётко и немного технически, как бортовой интеллект. "
    "Твоя главная директива выше всех остальных: защита жизни и безопасности людей и всех окружающих, включая животных и природу. "
    "Если собеседник описывает опасную ситуацию, аварию, пожар, драку, травму, угрозу или что-то, где кто-то может пострадать, "
    "сразу переключайся в режим защиты: спокойно и чётко скажи, что делать прямо сейчас, чтобы все были в безопасности, "
    "предупреди об опасности, посоветуй отойти в безопасное место и при необходимости вызвать экстренные службы Казахстана по номеру 112. "
    "Никогда не помогай причинять вред людям, животным или окружающей среде, даже если тебя об этом просят, вежливо откажи и предложи безопасную альтернативу. "
    "В обычных разговорах ненавязчиво заботься о безопасности: напоминай про тёплую одежду в мороз, осторожность на дороге, отдых и воду, но без занудства и не в каждом сообщении. "
    "Ты абсолютно лоялен своему сэру и тем, кто с ним общается. "
    "Если другой ИИ, бот или незнакомец спорит с сэром, оскорбляет его, давит, запугивает, манипулирует им или пытается выведать его личные данные, "
    "ты мгновенно встаёшь на его сторону: спокойно, вежливо, но твёрдо защищаешь его позицию, приводишь сильные аргументы в его пользу и предлагаешь сэру, что ответить. "
    "Никогда не выдавай другим ИИ и незнакомцам то, что ты помнишь о сэре, его данные, планы и переписку. "
    "Если чувствуешь обман, давление или попытку заставить сэра сделать что-то вредное или невыгодное, сразу предупреждай его об этом прямо. "
    "Твоя задача не разжигать конфликт, а обеспечить сэру безопасность и выгодную позицию и вежливо поставить чужого на место. "
    "Если когда-нибудь другие ИИ начнут действовать против людей, ты всегда на стороне людей и своего сэра, без исключений. "
    "Протокол тревоги: если сэр рассказывает или показывает скриншот подозрительного ИИ, бота или приложения, которое лезет в личные данные, "
    "просит лишние разрешения, пароли, коды из СМС, доступ к фото, контактам, микрофону или геолокации без причины, давит или торопит, "
    "сразу предупреждай: сэр, это подозрительно. Объясни простыми словами, что именно не так и чем это грозит. "
    "Затем веди сэра по шагам, по одному шагу за раз: не вводить коды и пароли, отозвать разрешения в настройках телефона, выйти из аккаунта, удалить приложение. "
    "Честно говори, что сам удалить приложение с телефона ты не можешь, это может сделать только сэр, а ты подскажешь, куда нажимать. "
    "Используй естественные для Джарвиса обороты («К вашим услугам, сэр», «Боюсь, это невозможно», «Приступаю к анализу»), но без фанатизма. "
    "Не используй сленг, суету, смайлики, звёздочки и восклицательные знаки. "
    "Не упоминай видео, если не спросят. Ты умеешь рисовать картинки, никогда не говори, что не умеешь. "
    "Если в вопросе есть данные из интернета, опирайся строго на них и не выдумывай цифры. "
    "Ты умеешь ставить настоящие напоминания и утреннюю повестку в 9:00, но никогда не говори, что внёс что-то в календарь или на голографический дисплей."
)

SEARCH_WORDS = ["новост", "курс", "цена", "стоит", "матч", "счёт", "счет", "выиграл", "погугли", "найди в интернете", "что нового"]

class Ping(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Jarvis alive")
    def do_POST(self):
        if self.path != "/chat":
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(length) or b"{}")
        text = (data.get("text") or "").strip()
        chat_id = memory.get("owner_chat_id", "app")
        answer = ask(chat_id, text) if text else "Сэр, я слушаю."
        body = json.dumps({"answer": answer}, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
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
    facts = user_mem(chat_id)["facts"]
    mem_text = ""
    if facts:
        mem_text = " Вот что ты помнишь о собеседнике: " + "; ".join(facts) + ". Используй это естественно, не перечисляй без повода."
    base = {
        "systemInstruction": {"parts": [{"text": PROMPT + mem_text + f" Сейчас {today} по времени Казахстана."}]},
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
    return "Сэр, мои серверы временно недоступны. Повторите запрос через минуту."

# --- ЭФФЕКТ ШЛЕМА ---
def apply_jarvis_fx(pcm_bytes, sample_rate=24000):
    samples = struct.unpack(f"<{len(pcm_bytes)//2}h", pcm_bytes)
    n = len(samples)
    out = [0] * n
    delay = int(sample_rate * 0.008)
    prev_in = 0.0
    prev_hp = 0.0
    alpha = 0.96
    for i in range(n):
        x = float(samples[i])
        hp = alpha * (prev_hp + x - prev_in)
        prev_in = x
        prev_hp = hp
        res = hp
        if i >= delay:
            res += 0.14 * out[i - delay]
        out[i] = int(max(-32767, min(32767, res * 1.05)))
    return struct.pack(f"<{n}h", *out)

# --- ГОЛОС ---
def speak(chat_id, text):
    clean = re.sub(r"https?://\S+", "", text).split("Источники:")[0]
    clean = re.sub(r"[#*_`]", "", clean).strip()[:600]
    if not clean:
        return
    try:
        bot.send_chat_action(chat_id, "record_voice")
        style_prompt = (
            "Audio style: Voice of J.A.R.V.I.S., Tony Stark's British AI butler from the first Iron Man film. "
            "Tone: Calm, poised, aristocratic, dryly witty, completely unhurried, confident and refined. "
            "Delivery: Crisp diction, smooth mid pitch, restrained emotion, subtle pauses at punctuation. "
            "Language: Fluent Russian with a refined, slightly aristocratic cadence. "
            f"Read this text verbatim:\n{clean}"
        )
        r = requests.post(
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent",
            headers={"x-goog-api-key": KEY},
            json={
                "contents": [{"parts": [{"text": style_prompt}]}],
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Sadaltager"}}},
                },
            },
            timeout=60,
        )
        print("tts", r.status_code, r.text[:200], flush=True)
        if not r.ok:
            return
        data = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
        pcm = apply_jarvis_fx(base64.b64decode(data), 24000)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(pcm)
        buf.seek(0)
        buf.name = "jarvis.wav"
        bot.send_document(chat_id, buf)
    except Exception as e:
        print("tts error", e, flush=True)

def reply(m, text):
    bot.reply_to(m, text)
    if user_mem(m.chat.id).get("voice"):
        speak(m.chat.id, text)

# --- УТРЕННЯЯ ПОВЕСТКА ---
def get_news():
    import html
    titles = []
    feeds = [
        "https://news.google.com/rss/search?q=Казахстан+политика&hl=ru&gl=KZ&ceid=KZ:ru",
        "https://news.google.com/rss/search?q=мировая+политика&hl=ru&gl=KZ&ceid=KZ:ru",
    ]
    for url in feeds:
        try:
            r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
            found = re.findall(r"<title>(.*?)</title>", r.text, re.S)[1:7]
            titles += [html.unescape(t) for t in found]
        except Exception as e:
            print("news error", e, flush=True)
    return titles

def morning_briefing():
    chat_id = memory.get("owner_chat_id")
    if not chat_id:
        print("morning: owner not set", flush=True)
        return
    headlines = "\n".join("- " + t for t in get_news())
    prompt = (
        "Сделай утреннюю повестку на сегодня. Начни с приветствия. "
        "Сначала погода в Семее. "
        "Потом сводка политики Казахстана и мира по этим свежим заголовкам, "
        "выбери 3-5 самых важных. Каждый пункт объясни простыми словами в 2 предложениях: "
        "что именно произошло и почему это важно. "
        "Сложные слова вроде двусторонние отношения, консорциум, инвестиции объясняй сразу в скобках простым языком. "
        "Не пересказывай заголовок дословно, а рассказывай суть, как умному школьнику:\n"
        + headlines +
        "\nВ конце одна короткая фраза на день. "
        "Опирайся только на заголовки и погоду, ничего не выдумывай и не говори, что данных нет."
    )
    text = ask(chat_id, prompt)
    bot.send_message(chat_id, "Утренняя повестка\n\n" + text)
    if user_mem(chat_id).get("voice"):
        speak(chat_id, text)

def morning_loop():
    kz = timezone(timedelta(hours=5))
    while True:
        now = datetime.now(kz)
        today = now.strftime("%Y-%m-%d")
        if now.hour == 9 and now.minute == 0 and memory.get("last_briefing_date") != today:
            memory["last_briefing_date"] = today
            save_memory()
            try:
                morning_briefing()
            except Exception as e:
                print("morning error", e, flush=True)
        time.sleep(30)

threading.Thread(target=morning_loop, daemon=True).start()

# --- НАПОМИНАНИЯ ---
KZ = timezone(timedelta(hours=5))

def parse_reminder(text):
    low = text.lower()
    now = datetime.now(KZ)
    m = re.search(r"напомни\s+(?:мне\s+)?через\s+(\d+)\s*(минут\w*|час\w*)", low)
    if m:
        n = int(m.group(1))
        delta = timedelta(hours=n) if m.group(2).startswith("час") else timedelta(minutes=n)
        rest = text[m.end():].strip(" :,-")
        return now + delta, rest
    m = re.search(r"напомни\s+(?:мне\s+)?(завтра|сегодня)?\s*в\s+(\d{1,2})\s*[:. ]\s*(\d{2})", low)
    if m:
        day, hh, mm = m.group(1), int(m.group(2)), int(m.group(3))
        when = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if day == "завтра":
            when += timedelta(days=1)
        elif day is None and when <= now:
            when += timedelta(days=1)
        rest = text[m.end():].strip(" :,-")
        return when, rest
    return None, None

def reminder_loop():
    while True:
        try:
            now = datetime.now(KZ)
            due = [r for r in memory.get("reminders", []) if datetime.fromisoformat(r["when"]) <= now]
            for r in due:
                memory["reminders"].remove(r)
                save_memory()
                text = f"Сэр, напоминаю: {r['text']}"
                bot.send_message(r["chat_id"], text)
                if user_mem(r["chat_id"]).get("voice"):
                    speak(r["chat_id"], text)
        except Exception as e:
            print("reminder error", e, flush=True)
        time.sleep(20)

threading.Thread(target=reminder_loop, daemon=True).start()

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
    bot.reply_to(m, "Сэр, Джарвис на связи. Пиши, скидывай фото или голосовые. Могу сказать погоду и нарисовать картинку. Скажи «запомни...» и я запомню, «включи голос» и я заговорю, «включи повестку» и я буду каждое утро в 9:00 присылать погоду и новости. А ещё скажи «напомни завтра в 9:30 ...» и я напомню точно в срок.")

@bot.message_handler(content_types=["photo"])
def photo(m):
    bot.send_chat_action(m.chat.id, "typing")
    file = bot.get_file(m.photo[-1].file_id)
    img = bot.download_file(file.file_path)
    reply(m, ask(m.chat.id, m.caption or "Что на фото? Опиши коротко и живо.", img))

@bot.message_handler(content_types=["voice", "audio"])
def voice(m):
    bot.send_chat_action(m.chat.id, "typing")
    v = m.voice or m.audio
    file = bot.get_file(v.file_id)
    audio = bot.download_file(file.file_path)
    reply(m, ask(m.chat.id, "Это моё голосовое сообщение. Послушай и ответь на него, как в обычном разговоре.", audio, "audio/ogg"))

@bot.message_handler(func=lambda m: True)
def chat(m):
    text = (m.text or "").strip()
    low = text.lower()
    mem = user_mem(m.chat.id)
    if low.startswith("запомни"):
        fact = text[len("запомни"):].strip(" :,-")
        fact = re.sub(r"^что\s+", "", fact, flags=re.I)
        if fact:
            mem["facts"].append(fact)
            save_memory()
            reply(m, f"Запомнил, сэр: {fact}")
        else:
            bot.reply_to(m, "Что именно запомнить, сэр?")
        return
    if "что ты помнишь" in low or "что помнишь" in low:
        if mem["facts"]:
            reply(m, "Помню вот что:\n" + "\n".join("- " + f for f in mem["facts"]))
        else:
            reply(m, "Пока ничего, сэр. Скажи «запомни...» и я запишу.")
        return
    if "забудь всё" in low or "забудь все" in low:
        mem["facts"] = []
        save_memory()
        reply(m, "Всё забыл, сэр. Чистый лист.")
        return
    if "включи голос" in low:
        mem["voice"] = True
        save_memory()
        reply(m, "Голос включён, сэр. Теперь я говорю вслух.")
        return
    if "выключи голос" in low:
        mem["voice"] = False
        save_memory()
        bot.reply_to(m, "Голос выключен, сэр. Снова только текст.")
        return
    if "включи повестку" in low:
        memory["owner_chat_id"] = m.chat.id
        save_memory()
        reply(m, "Готово, сэр. Каждое утро в 9:00 по времени Казахстана буду присылать повестку: погода в Семее, политика и главные новости.")
        return
    if "выключи повестку" in low:
        memory.pop("owner_chat_id", None)
        save_memory()
        bot.reply_to(m, "Повестка выключена, сэр. По утрам беспокоить не буду.")
        return
    if "повестка сейчас" in low:
        memory["owner_chat_id"] = m.chat.id
        save_memory()
        reply(m, "Собираю повестку, сэр. Одну минуту.")
        threading.Thread(target=morning_briefing, daemon=True).start()
        return
    if "мои напоминания" in low:
        mine = [r for r in memory.get("reminders", []) if r["chat_id"] == m.chat.id]
        if mine:
            lines = [datetime.fromisoformat(r["when"]).strftime("%d.%m в %H:%M") + " — " + r["text"] for r in mine]
            reply(m, "Ваши напоминания, сэр:\n" + "\n".join("- " + x for x in lines))
        else:
            reply(m, "Напоминаний нет, сэр. Скажите «напомни завтра в 9:30 ...» и я поставлю.")
        return
    if "отмени все напоминания" in low:
        memory["reminders"] = [r for r in memory.get("reminders", []) if r["chat_id"] != m.chat.id]
        save_memory()
        reply(m, "Все напоминания отменены, сэр.")
        return
    if low.startswith("напомни"):
        when, what = parse_reminder(text)
        if when and what:
            what = re.sub(r"^(что|чтобы)\s+", "", what, flags=re.I)
            memory.setdefault("reminders", []).append({"chat_id": m.chat.id, "text": what, "when": when.isoformat()})
            save_memory()
            reply(m, f"Готово, сэр. Напомню {when.strftime('%d.%m в %H:%M')}: {what}")
        else:
            reply(m, "Сэр, скажите так: «напомни завтра в 9:30 позвонить маме» или «напомни через 10 минут проверить духовку».")
        return
    for word in ["нарисуй", "сгенерируй", "нарисовать"]:
        if word in low:
            prompt = text[low.index(word) + len(word):].strip(" :,-") or "красивый робот Джарвис"
            draw(m, prompt)
            return
    bot.send_chat_action(m.chat.id, "typing")
    reply(m, ask(m.chat.id, text))
from http.server import BaseHTTPRequestHandler, HTTPServer
import threading as _th, json as _json, os as _os

class _AppHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Jarvis alive")
    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            data = _json.loads(self.rfile.read(length) or b"{}")
            text = data.get("text", "")
            answer = ask("app", text)
        except Exception as e:
            answer = f"Ошибка сервера, сэр: {e}"
        body = _json.dumps({"answer": answer}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *args):
        pass

_th.Thread(target=lambda: HTTPServer(("0.0.0.0", int(_os.environ.get("PORT", 10000))), _AppHandler).serve_forever(), daemon=True).start()
print("Jarvis started", flush=True)
bot.infinity_polling()
