# -*- coding: utf-8 -*-
"""recipe_bot.py — Telegram-бот «Что приготовить?»."""

import json
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

try:
    from config import TOKEN, KEY
except Exception:
    TOKEN = ""
    KEY = ""

try:
    from config import MODEL
except Exception:
    MODEL = "deepseek/deepseek-v4-flash"

TG = "https://api.telegram.org/bot" + TOKEN + "/"
OR_URL = "https://openrouter.ai/api/v1/chat/completions"
FALLBACK_MODEL = "openrouter/free"

PRODUCTS = {
    "fish": "рыба (недорогая: минтай, хек, сельдь, консервы)",
    "chicken": "курица (окорочка, бёдра, филе)",
    "pork": "свинина",
    "beef": "говядина",
    "veg": "овощи (вегетарианское блюдо)",
    "garnish": "гарнир из недорогих продуктов: крупы, макароны, картошка, овощи",
}
DISHES = {
    "salad": "салат",
    "soup": "суп",
    "hot": "горячее блюдо",
    "garnish": "гарнир",
}


def tg(method, data=None, timeout=60):
    body = json.dumps(data or {}).encode("utf-8")
    req = Request(TG + method, data=body, headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except HTTPError as e:
        print("Telegram API", e.code, e.read().decode("utf-8", "ignore")[:200])
        return {"ok": False}


def send(chat_id, text, keyboard=None):
    data = {"chat_id": chat_id, "text": text[:4096]}
    if keyboard:
        data["reply_markup"] = {"inline_keyboard": keyboard}
    return tg("sendMessage", data)


def edit(chat_id, message_id, text, keyboard=None):
    data = {"chat_id": chat_id, "message_id": message_id, "text": text[:4096]}
    if keyboard:
        data["reply_markup"] = {"inline_keyboard": keyboard}
    return tg("editMessageText", data)


def answer_cb(cb_id, text=""):
    tg("answerCallbackQuery", {"callback_query_id": cb_id, "text": text[:200]})


def kb_products():
    return [
        [{"text": "🐟 Рыба", "callback_data": "p:fish"},
         {"text": "🍗 Курица", "callback_data": "p:chicken"}],
        [{"text": "🥩 Свинина", "callback_data": "p:pork"},
         {"text": "🥩 Говядина", "callback_data": "p:beef"}],
        [{"text": "🥦 Овощи", "callback_data": "p:veg"},
         {"text": "🍚 Гарнир", "callback_data": "g:garnish"}],
    ]


def kb_dishes(product):
    return [
        [{"text": "🥗 Салат", "callback_data": "d:" + product + ":salad"},
         {"text": "🍲 Суп", "callback_data": "d:" + product + ":soup"}],
        [{"text": "🍳 Горячее", "callback_data": "d:" + product + ":hot"},
         {"text": "🍚 Гарнир", "callback_data": "d:" + product + ":garnish"}],
        [{"text": "← Назад", "callback_data": "home"}],
    ]


def kb_again(product, dish):
    return [
        [{"text": "🔁 Ещё рецепт", "callback_data": "d:" + product + ":" + dish}],
        [{"text": "← Выбрать другое", "callback_data": "home"}],
    ]


def call_model(model, messages, temperature=0.9):
    data = json.dumps({
        "model": model,
        "messages": messages,
        "temperature": temperature,
    }).encode("utf-8")
    req = Request(OR_URL, data=data, headers={
        "Authorization": "Bearer " + KEY,
        "Content-Type": "application/json",
    })
    try:
        with urlopen(req, timeout=120) as r:
            body = json.loads(r.read().decode("utf-8"))
    except HTTPError as e:
        raise RuntimeError("API %s: %s" % (e.code, e.read().decode("utf-8", "ignore")[:200]))
    return body["choices"][0]["message"]["content"].strip()


def ask_ai(messages, temperature=0.9):
    try:
        return call_model(MODEL, messages, temperature)
    except Exception as e:
        print("Модель", MODEL, "не ответила:", e)
        print("Пробую запасную модель:", FALLBACK_MODEL)
        return call_model(FALLBACK_MODEL, messages, temperature)


def make_recipe(product, dish):
    product_name = PRODUCTS.get(product, product)
    dish_name = DISHES.get(dish, dish)
    prompt = (
        "Ты — креативный домашний повар, который любит удивлять вкусами, "
        "но готовит только из недорогих продуктов из обычного магазина у дома.\n"
        f"Главный продукт: {product_name}.\n"
        f"Тип блюда: {dish_name}.\n\n"
        "Придумай один рецепт, который хочется попробовать:\n"
        "- используй бюджетные продукты (крупы, овощи, яйца, консервы, простые специи);\n"
        "- добавь одно интересное, неожиданное, но вкусное сочетание вкусов "
        "(например: свёкла + солёный огурец, творог + зелень, соевый соус + мёд, "
        "горчица + яблоко, корица + чеснок — придумай своё под это блюдо);\n"
        "- не используй дорогие продукты (трюфели, лосось, пармская ветчина и т.п.);\n"
        "- блюдо должно реально готовиться дома за разумное время.\n\n"
        "Требования к ответу (обычный текст для Telegram, без Markdown и без звёздочек):\n"
        "1) Название блюда — первая строка, с эмодзи.\n"
        "2) Время готовки и число порций.\n"
        "3) Строка «Фишка: ...» — в чём интересное сочетание вкусов (одно предложение).\n"
        "4) «Ингредиенты» — список с количеством.\n"
        "5) «Как готовить» — 5–8 коротких шагов по порядку.\n"
        "6) Одна строка-совет в конце.\n"
        "Пиши по-русски, коротко и понятно. Объём — до 1800 символов."
    )
    return ask_ai([{"role": "user", "content": prompt}])


WELCOME = "Что приготовим? Выбери продукт или «Гарнир»:"


def send_recipe(chat_id, message_id, product, dish, cb_id):
    answer_cb(cb_id, "Готовлю рецепт…")
    if product == "garnish":
        edit(chat_id, message_id, "Готовлю рецепт гарнира…")
    else:
        edit(chat_id, message_id,
             f"Готовлю: {DISHES.get(dish, dish)} из {PRODUCTS.get(product, product)}…")
    try:
        recipe = make_recipe(product, dish)
    except Exception as e:
        print("Ошибка рецепта:", e)
        edit(chat_id, message_id,
             "Не получилось получить рецепт. Попробуй нажать ещё раз через минуту.",
             kb_again(product, dish))
        return
    ok = edit(chat_id, message_id, recipe, kb_again(product, dish))
    if not ok.get("ok"):
        send(chat_id, recipe, kb_again(product, dish))


def handle_callback(cb):
    msg = cb.get("message") or {}
    chat_id = msg.get("chat", {}).get("id")
    message_id = msg.get("message_id")
    data = cb.get("data", "")
    cb_id = cb.get("id")
    if not chat_id:
        answer_cb(cb_id)
        return

    if data == "home":
        answer_cb(cb_id)
        edit(chat_id, message_id, WELCOME, kb_products())
        return

    if data == "g:garnish":
        send_recipe(chat_id, message_id, "garnish", "garnish", cb_id)
        return

    if data.startswith("p:"):
        product = data[2:]
        answer_cb(cb_id)
        edit(chat_id, message_id,
             f"Продукт: {PRODUCTS.get(product, product)}.\nЧто это будет?",
             kb_dishes(product))
        return

    if data.startswith("d:"):
        parts = data.split(":")
        if len(parts) != 3:
            answer_cb(cb_id)
            return
        product, dish = parts[1], parts[2]
        send_recipe(chat_id, message_id, product, dish, cb_id)
        return

    answer_cb(cb_id)


def handle_message(msg):
    chat_id = msg.get("chat", {}).get("id")
    if not chat_id:
        return
    text = (msg.get("text") or "").strip().lower()
    if text in ("/start", "/help", "старт", "меню", "начать"):
        send(chat_id,
             "Привет! Я подскажу, что приготовить.\n"
             "Выбери продукт и тип блюда — пришлю рецепт с интересным сочетанием вкусов "
             "из недорогих продуктов. Кнопка «Гарнир» сразу пришлёт рецепт гарнира.",
             kb_products())
    else:
        send(chat_id, WELCOME, kb_products())


def main():
    if not TOKEN:
        print("Нет токена бота. Создай бота у @BotFather и впиши TOKEN в config.py.")
        return
    if not KEY:
        print("Нет ключа OpenRouter. Впиши KEY в config.py.")
        return

    print("Модель:", MODEL)
    upd = tg("getUpdates", {"timeout": 0, "offset": -1})
    offset = 0
    if upd.get("ok") and upd.get("result"):
        offset = upd["result"][-1]["update_id"] + 1

    print("Бот запущен. Открой своего бота в Telegram и нажми /start.")
    print("Остановить: Ctrl+C")
    while True:
        try:
            resp = tg("getUpdates", {"timeout": 30, "offset": offset}, timeout=40)
        except (URLError, TimeoutError) as e:
            print("Сеть подвела, пробую снова:", e)
            time.sleep(3)
            continue
        if not resp.get("ok"):
            time.sleep(2)
            continue
        for upd in resp.get("result", []):
            offset = upd["update_id"] + 1
            try:
                if "callback_query" in upd:
                    handle_callback(upd["callback_query"])
                elif "message" in upd:
                    handle_message(upd["message"])
            except Exception as e:
                print("Ошибка обработки:", e)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nБот остановлен.")
