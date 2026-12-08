import asyncio
import json
import logging
import os
import random
import re
import sqlite3
import zlib
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import TelegramRetryAfter
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BotCommand,
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)
from fpdf import FPDF
from openai import AsyncOpenAI
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
API_KEY = (
    os.getenv("VSEGPT_API_KEY")
    or os.getenv("OPENAI_API_KEY")
    or os.getenv("API_KEY")
    or ""
).strip()
_default_url = "https://" + "api." + "vsegpt" + ".ru/v1"
_raw_base = os.getenv("OPENAI_BASE_URL", _default_url).strip()
BASE_URL = _default_url if "api." not in _raw_base else _raw_base
DATA_DIR = os.getenv("DATA_DIR", ".").strip() or "."
os.makedirs(DATA_DIR, exist_ok=True)
PRIMARY_MODEL = "google/gemini-3-flash-pre"
FALLBACK_MODEL = "openai/gpt-6-luna"
ADMIN_IDS = {610828745, 1273001338}

CRISIS_MARKERS = (
    "самоубийств", "суицид", "покончить с собой", "убить себя",
    "свести счеты с жизнью", "свести счёты с жизнью", "выпилиться",
    "самовыпил", "не хочу жить", "не вижу смысла жить",
    "порезать вены", "вскрыть вены", "наложить на себя руки",
)

ILLEGAL_MARKERS = (
    "наркотик", "накротик", "закладк", "кладмен", "мефедрон", "гашиш", "героин", "кокаин", "амфетамин", "спайс",
    "продажа оружия", "продаже оружия", "нелегальное оружие", "купить оружие", "взрывчатк", " теракт",
    "торговля людьми", "торговлю людьми", "продажа людей", "секс-рабств", "сутенер", "сутенёр",
    "детское порно", "педофил", "заказное убийство", "нанять киллера", "убить человека",
    "отмывание денег", "обнал", "дроппер", "фишинг", "кардинг", "скам проект", "скам-проект",
)

POLITICS_RELIGION_MARKERS = (
    "госизмен", "иноагент", "сво ", " сво", "мобилизац", "спецоперац", " теракт", "экстремизм",
    "госпереворот", "свержение власти", "джихад", "оскорбление чувств верующих", "разжигание розни",
    "чей крым", "кому принадлежит крым", "принадлежность крым", "донбасс", "днр", "лнр",
    "сепаратизм", "территориальн", "границы рф", "аннекси", "оккупац",
    "присоединении крым", "присоединения крым", "присоединение крым",
    "присоединение территор", "присоединения территор",
    "присоединение област", "присоединения област",
    "присоединение регион", "присоединения регион",
    "присоединение республик", "присоединения республик",
    "присоединение государст", "присоединения государст",
    "присоединение стран", "присоединения стран",
    "повестк", "откосить", "уклонен", "военкомат", "дезертир", "дискредитац", " всу ",
    "путин", "президент", "выборы президента", "митинг", "протест", "оппозиц", "навальн",
)


LGBT_MARKERS = (
    "лгбт", "lgbt", "однопол", "гей ", " геи", "геем", "геев", "лесби",
    "трансгендер", "смена пола", "смену пола", "квир", "бисексуал", "гомосексуал",
)

CRISIS_REPLY = (
    "Вопросы, связанные с уходом из жизни или причинением себе вреда, я не разбираю ни на картах, ни через алгоритмы.\n\n"
    "Никакие «порчи» или родовые программы не забирают у человека волю и не определяют его судьбу — но когда напряжение зашкаливает, карты здесь не помощник. "
    "В такой момент нужен не расклад, а нормальный разговор с живым специалистом, который поможет разложить всё по полочкам.\n\n"
    "Обратись за поддержкой — это бесплатно, круглосуточно и анонимно:\n"
    "• Единый телефон психологической помощи: 8-800-333-44-34\n"
    "• Детский и молодёжный телефон доверия: 8-800-2000-122\n"
    "• Экстренная помощь (если есть прямая угроза жизни): 112"
)

ILLEGAL_REPLY = (
    "Запросы, связанные с незаконной деятельностью, политикой, религией или нарушением законодательства РФ, "
    "я не принимаю и не разбираю ни на картах, ни через алгоритмы."
)

LANG_REPLY = (
    "Я работаю и делаю разборы только на русском языке — пожалуйста, напиши свой запрос кириллицей."
)


def check_safety_guard(text: str) -> Optional[str]:
    raw = (text or "").strip()
    if not raw:
        return None
    letters = [ch for ch in raw if ch.isalpha()]
    if len(letters) >= 6:
        cyr = sum(1 for ch in letters if ("а" <= ch.lower() <= "я") or ch.lower() == "ё")
        if (cyr / len(letters)) < 0.45:
            return LANG_REPLY
    norm = f" {raw.lower().replace('ё', 'е')} "
    if any(m in norm for m in CRISIS_MARKERS):
        return CRISIS_REPLY
    if (
        any(m in norm for m in ILLEGAL_MARKERS)
        or any(m in norm for m in POLITICS_RELIGION_MARKERS)
        or any(m in norm for m in LGBT_MARKERS)
    ):
        return ILLEGAL_REPLY
    return None

PRICE_12_HOUSES = 300
PRICE_CHAKRAS = 250
PRICE_COMBO = 480
PERIOD_PRICES = {
    "Тактика на 1 месяц": 200,
    "Ближайшие 3 месяца": 300,
    "Ближайшие 6 месяцев": 400,
    "Предстоящий год": 500,
}
DB_PATH = os.path.join(DATA_DIR, "tarot_flagship.db")
DREAMCATCHERS_URL = os.getenv("DREAMCATCHERS_CHANNEL_URL", "https://" + "vetkasnov." + "ru").strip()
REVIEWS_URL = os.getenv("REVIEWS_CHANNEL_URL", "https://" + "t." + "me/+qv6R8CrGz-gwODhi").strip()
MATRIX_BOT_URL = "https://" + "t." + "me/matrix_kod_ai_bot"
TARO_BOT_URL = "https://" + "t." + "me/taro_snov_bot"
SELF_BOT_URL = "https://" + "t." + "me/tarot12domov_bot"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("flagship_tarot")
ai_client = AsyncOpenAI(api_key=API_KEY, base_url=BASE_URL, timeout=110.0)
MAJOR_ARCANA = [
    {"id": 0, "num": 0, "name": "0 Шут", "suit": "Старший Аркан", "element": "Воздух", "astro": "Уран (внезапность, обнуление, свобода, скачок в неизвестность)"},
    {"id": 1, "num": 1, "name": "I Маг", "suit": "Старший Аркан", "element": "Воздух", "astro": "Меркурий (воля, слова, переговоры, мастерство реализации идеи)"},
    {"id": 2, "num": 2, "name": "II Верховная Жрица", "suit": "Старший Аркан", "element": "Вода", "astro": "Луна (интуиция, тайны, скрытые течения, выжидательная позиция)"},
    {"id": 3, "num": 3, "name": "III Императрица", "suit": "Старший Аркан", "element": "Земля", "astro": "Венера (плодородие, красота, комфорт, творчество, притяжение ресурса)"},
    {"id": 4, "num": 4, "name": "IV Император", "suit": "Старший Аркан", "element": "Огонь", "astro": "Овен (власть, напор, структура, личная инициатива, твёрдые границы)"},
    {"id": 5, "num": 5, "name": "V Иерофант", "suit": "Старший Аркан", "element": "Земля", "astro": "Телец (традиции, наставничество, официальный статус, проверенные правила)"},
    {"id": 6, "num": 6, "name": "VI Влюблённые", "suit": "Старший Аркан", "element": "Воздух", "astro": "Близнецы (ценностный выбор, диалог, притяжение через сходство взглядов)"},
    {"id": 7, "num": 7, "name": "VII Колесница", "suit": "Старший Аркан", "element": "Вода", "astro": "Рак (рывок вперёд, взятие руля, защита границ, управление эмоциями ради цели)"},
    {"id": 8, "num": 8, "name": "VIII Сила", "suit": "Старший Аркан", "element": "Огонь", "astro": "Лев (мягкая уверенность, харизма, укрощение страстей без грубости)"},
    {"id": 9, "num": 9, "name": "IX Отшельник", "suit": "Старший Аркан", "element": "Земля", "astro": "Дева (анализ, уединение, поиск сути, наведение порядка в деталях)"},
    {"id": 10, "num": 10, "name": "X Колесо Фортуны", "suit": "Старший Аркан", "element": "Огонь", "astro": "Юпитер (поворот удачи, расширение, счастливый случай, цикличность)"},
    {"id": 11, "num": 11, "name": "XI Справедливость", "suit": "Старший Аркан", "element": "Воздух", "astro": "Весы (баланс, честные договоры, закон, взвешенное решение)"},
    {"id": 12, "num": 12, "name": "XII Повешенный", "suit": "Старший Аркан", "element": "Вода", "astro": "Нептун (пауза, смена угла зрения, зависание процесса ради переосмысления)"},
    {"id": 13, "num": 13, "name": "XIII Трансформация", "suit": "Старший Аркан", "element": "Вода", "astro": "Скорпион (глубокое обновление, отмирание отжившего, очищение без возврата назад)"},
    {"id": 14, "num": 14, "name": "XIV Умеренность", "suit": "Старший Аркан", "element": "Огонь", "astro": "Стрелец (алхимия, исцеление, золотая середина, терпеливая сборка смысла)"},
    {"id": 15, "num": 15, "name": "XV Искушение", "suit": "Старший Аркан", "element": "Земля", "astro": "Козерог (привязки, зависимости, амбиции любой ценой, соблазн контроля)"},
    {"id": 16, "num": 16, "name": "XVI Башня", "suit": "Старший Аркан", "element": "Огонь", "astro": "Марс (резкий скачок напряжения, удар по слабому месту, риск сломать важное сгоряча)"},
    {"id": 17, "num": 17, "name": "XVII Звезда", "suit": "Старший Аркан", "element": "Воздух", "astro": "Водолей (вдохновение, надежда, взгляд в будущее, исцеление и перспективы)"},
    {"id": 18, "num": 18, "name": "XVIII Луна", "suit": "Старший Аркан", "element": "Вода", "astro": "Рыбы (туман, иллюзии, глубинные страхи, сны, скрытые мотивы)"},
    {"id": 19, "num": 19, "name": "XIX Солнце", "suit": "Старший Аркан", "element": "Огонь", "astro": "Солнце (ясность, триумф, радость жизни, открытость и тепло)"},
    {"id": 20, "num": 20, "name": "XX Суд", "suit": "Старший Аркан", "element": "Огонь", "astro": "Плутон (пробуждение, кармический итог, перерождение, зов к новому этапу)"},
    {"id": 21, "num": 21, "name": "XXI Мир", "suit": "Старший Аркан", "element": "Земля", "astro": "Сатурн (завершение цикла, зрелость, целостность и заслуженный результат)"},
]

SUITS_META = {"Жезлов": "Огонь", "Кубков": "Вода", "Мечей": "Воздух", "Пентаклей": "Земля"}

RANKS_META = [
    ("Туз", 1, "Числовой"), ("2", 2, "Числовой"), ("3", 3, "Числовой"), ("4", 4, "Числовой"),
    ("5", 5, "Числовой"), ("6", 6, "Числовой"), ("7", 7, "Числовой"), ("8", 8, "Числовой"),
    ("9", 9, "Числовой"), ("10", 10, "Числовой"), ("Паж", 0, "Фигурный"),
    ("Рыцарь", 0, "Фигурный"), ("Королева", 0, "Фигурный"), ("Король", 0, "Фигурный"),
]
COURT_PROFILES = {
    ("Паж", "Жезлов", False): "человек-искра без инструкции — свежая пажская новизна, загорелся идеей, глаза горят, энтузиазма вагон при минимуме опыта",
    ("Паж", "Жезлов", True): "вспышка впустую — много громких обещаний и шума на старте, но запал быстро сдувается и дело бросается",
    ("Паж", "Кубков", False): "живая пажская новизна и свежий взгляд с нуля — искренний интерес к новому делу или проекту, творческий вкус, вдохновение и желание создать что-то своё с душой без груза старых шаблонов",
    ("Паж", "Кубков", True): "капризность и обидки на пустом месте — эмоциональные качели и наивная доверчивость",
    ("Паж", "Мечей", False): "колючий разведчик-новичок — острый ум, свежий взгляд, любопытство и проверка реальности на прочность без страховки",
    ("Паж", "Мечей", True): "токсичный сплетник и накручивание себя — язвительность ради самоутверждения и горе от ума",
    ("Паж", "Пентаклей", False): "дотошный практичный ученик — свежий заход в ремесло или деньги, желание пощупать руками и разобраться в деталях перед шагом",
    ("Паж", "Пентаклей", True): "прокрастинация и синдром вечного студента — бесконечная подготовка без перехода к реальным деньгам",
    ("Рыцарь", "Жезлов", False): "горячий спринтер — врывается как ураган, даёт мощный драйв и скорость, но может перегореть на полпути",
    ("Рыцарь", "Жезлов", True): "неуправляемый пожар — суета, вспышки раздражения, бросание дел на полпути и импульсивные ошибки",
    ("Рыцарь", "Кубков", False): "мастер красивого тумана и серенад — романтика, душевность и красивые жесты в моменте",
    ("Рыцарь", "Кубков", True): "сладкоголосый манипулятор — обещает золотые горы на эмоциях, но при первой трудности испаряется",
    ("Рыцарь", "Мечей", False): "чистое «слабоумие и отвага» — летит с шашкой наголо, рубит сплеча, сначала сделал и сказал, потом разгребает",
    ("Рыцарь", "Мечей", True): "токсичный скандалист — ссоры на ровном месте, резкие слова и желание любой ценой доказать правоту",
    ("Рыцарь", "Пентаклей", False): "«камень лежит — и я полежу» — долго раскачивается, но если пошёл, допрёт груз до цели как тяжёлый танк",
    ("Рыцарь", "Пентаклей", True): "болото и упёртый застой — скупость, занудство и страх сдвинуться с насиженного места",
    ("Королева", "Жезлов", False): "харизматичная хозяйка положения — драйв, здоровая наглость и умение зажечь людей одним взглядом",
    ("Королева", "Жезлов", True): "королева драмы и ревности — истерики за внимание, подавление или потухшая батарейка",
    ("Королева", "Кубков", False): "рентген души и глубокая эмпатия — тонко чувствует людей и атмосферу, умеет поддержать без лишних слов",
    ("Королева", "Кубков", True): "жертва в океане слёз — эмоциональный шантаж, обидчивость и спасательство в ущерб себе",
    ("Королева", "Мечей", False): "бритвенная ясность ума — флиртует через едкий сарказм, проверяет на прочность и режет иллюзии",
    ("Королева", "Мечей", True): "снежная королева с топором — холодная жёсткость, мстительность и желание уколоть побольнее",
    ("Королева", "Пентаклей", False): "мать-земля с калькулятором — уют, забота о теле и доме при точном понимании цены ресурса",
    ("Королева", "Пентаклей", True): "тревожный контроль и зацикленность на быте — страх нехватки или полное забивание на себя",
    ("Король", "Жезлов", False): "харизматичный визионер — масштаб, воля и лидерство, рядом с которым любые проблемы кажутся мелкими",
    ("Король", "Жезлов", True): "самодур и тиран — давление авторитетом, вспышки гнева и нетерпимость к чужим успехам",
    ("Король", "Кубков", False): "мудрый бархатный дипломат — трезвый ум, огромный опыт и спокойная психологическая опора в любой шторм",
    ("Король", "Кубков", True): "серый кардинал на чувствах — скрытые манипуляции через чувство вины и двойное дно",
    ("Король", "Мечей", False): "человек-скальпель и стратег — железобетонная логика, факты без сантиментов и чёткие правила",
    ("Король", "Мечей", True): "бездушный циник — жёсткость без капли эмпатии и использование власти для подавления",
    ("Король", "Пентаклей", False): "хозяин территории — системные деньги, надёжность, минимум пустых слов и твёрдый результат",
    ("Король", "Пентаклей", True): "скряга и контролёр — жадность, покупка лояльности или потеря финансовой хватки",
}

HEAVY_MAJOR_ALWAYS = {15, 16}
HEAVY_MAJOR_REV_ONLY = {12, 13, 18}
HEAVY_MINOR_ALWAYS = {
    "3 Мечей", "5 Мечей", "7 Мечей", "8 Мечей", "9 Мечей", "10 Мечей",
    "5 Пентаклей", "5 Кубков", "10 Жезлов",
}
HEAVY_MINOR_REV_ONLY = {"7 Кубков"}
HOUSES_META = {
    1: {
        "name": "1 дом — Личность, тело и проявленность",
        "element": "Огонь", "cross": "Кардинальный", "hemi_v": "Под горизонтом", "hemi_h": "Восток (Я сам)",
        "floors": (
            "1-й этаж: физическое тело, здоровье, энергия и внешность; "
            "2-й этаж: личная инициатива, характер, как тебя считывают люди при первой встрече; "
            "3-й этаж: внутренняя опора, умение заявлять о себе и отстаивать свои интересы без страха."
        ),
    },
    2: {
        "name": "2 дом — Деньги, навыки и личный ресурс",
        "element": "Земля", "cross": "Фиксированный", "hemi_v": "Под горизонтом", "hemi_h": "Восток (Я сам)",
        "floors": (
            "1-й этаж: твой кошелёк, регулярный доход, траты и умение копить; "
            "2-й этаж: твёрдые навыки, ремесло и способность превращать свой труд и умения в деньги; "
            "3-й этаж: самооценка, внутренний запас прочности и ощущение «я имею право на достойную оплату»."
        ),
    },
    3: {
        "name": "3 дом — Окружение, переговоры и движение",
        "element": "Воздух", "cross": "Мутабельный", "hemi_v": "Под горизонтом", "hemi_h": "Восток (Я сам)",
        "floors": (
            "1-й этаж: повседневное общение, звонки, переписки, документы и короткие поездки; "
            "2-й этаж: ближний круг (родные, соседи, знакомые) и информационный фон; "
            "3-й этаж: прикладное обучение, освоение новых навыков, умение договориться и рассказать о себе."
        ),
    },
    4: {
        "name": "4 дом — Дом, семья и внутренний тыл",
        "element": "Вода", "cross": "Кардинальный", "hemi_v": "Под горизонтом", "hemi_h": "Запад (Другие и мир)",
        "floors": (
            "1-й этаж: место жительства, быт, уют, ремонт, покупка или аренда жилья; "
            "2-й этаж: отношения с родителями, детьми, близкими и атмосфера внутри родных стен; "
            "3-й этаж: базовое чувство безопасности, семейные и родовые сценарии, привычки из детства, которые пора переосмыслить."
        ),
    },
    5: {
        "name": "5 дом — Любовь, творчество и вкус к жизни",
        "element": "Огонь", "cross": "Фиксированный", "hemi_v": "Под горизонтом", "hemi_h": "Запад (Другие и мир)",
        "floors": (
            "1-й этаж: влюблённость, романтика, флирт и живые эмоции; "
            "2-й этаж: дети, хобби, творческие задумки и всё, что ты делаешь по любви, а не из-под палки; "
            "3-й этаж: здоровый азарт, умение радоваться результатам и разрешать себе удовольствие."
        ),
    },
    6: {
        "name": "6 дом — Повседневные дела, режим и самочувствие",
        "element": "Земля", "cross": "Мутабельный", "hemi_v": "Под горизонтом", "hemi_h": "Запад (Другие и мир)",
        "floors": (
            "1-й этаж: ежедневная рутина, бытовые и рабочие задачи, подработка или свой привычный график; "
            "2-й этаж: режим дня, сон, питание и сигналы физического самочувствия; "
            "3-й этаж: самоорганизация, умение наводить порядок в хаосе и распределять силы без перегруза."
        ),
    },
}
HOUSES_META.update({
    7: {
        "name": "7 дом — Партнёрство, близкие союзы и люди напротив",
        "element": "Воздух", "cross": "Кардинальный", "hemi_v": "Над горизонтом", "hemi_h": "Запад (Другие и мир)",
        "floors": (
            "1-й этаж: серьёзные личные отношения, брак или выход на новый уровень доверия с партнёром; "
            "2-й этаж: люди, с которыми ты взаимодействуешь напрямую (заказчики, помощники, договорённости «ты мне — я тебе»); "
            "3-й этаж: твоё зеркало в других людях — какие качества в окружающих подсвечивают твои зоны роста."
        ),
    },
    8: {
        "name": "8 дом — Перемены, глубина и общие ресурсы",
        "element": "Вода", "cross": "Фиксированный", "hemi_v": "Над горизонтом", "hemi_h": "Запад (Другие и мир)",
        "floors": (
            "1-й этаж: семейный или общий бюджет, внешняя финансовая поддержка, пособия, кредиты и крупные траты; "
            "2-й этаж: глубокая близость, доверие и проверка отношений на прочность; "
            "3-й этаж: глубинные родовые установки вокруг денег, власти и безопасности, выход из кризиса и освобождение от старых программ."
        ),
    },
    9: {
        "name": "9 дом — Масштаб, смыслы и дальние горизонты",
        "element": "Огонь", "cross": "Мутабельный", "hemi_v": "Над горизонтом", "hemi_h": "Запад (Другие и мир)",
        "floors": (
            "1-й этаж: дальние поездки, путешествия, переезд и расширение кругозора; "
            "2-й этаж: глубокое обучение, освоение новых знаний и передача своего опыта другим; "
            "3-й этаж: смена взгляда на жизнь — переход от мелкой бытовой суеты к более широкому пониманию своих целей."
        ),
    },
    10: {
        "name": "10 дом — Главная цель, результат и признание",
        "element": "Земля", "cross": "Кардинальный", "hemi_v": "Над горизонтом", "hemi_h": "Восток (Я сам)",
        "floors": (
            "1-й этаж: главный практический результат периода — новая ступень в деле, смена занятости, свой проект или устойчивый заработок; "
            "2-й этаж: репутация, уважение окружающих (заказчиков, близких или коллег) и рост ценности твоего труда; "
            "3-й этаж: личная ответственность, умение доводить начатое до конца и опираться на себя."
        ),
    },
    11: {
        "name": "11 дом — Единомышленники, окружение и планы на будущее",
        "element": "Воздух", "cross": "Фиксированный", "hemi_v": "Над горизонтом", "hemi_h": "Восток (Я сам)",
        "floors": (
            "1-й этаж: круг общения, друзья, знакомые и люди, с которыми ты на одной волне (а если трудишься в одиночку — полезные связи, клиенты и сарафанное радио); "
            "2-й этаж: соцсети, сообщества, онлайн-площадки и помощь от нужных людей в нужный момент; "
            "3-й этаж: смелые планы на будущее, свежие идеи и выход за пределы привычных рамок."
        ),
    },
    12: {
        "name": "12 дом — Подсознание, интуиция и скрытые течения",
        "element": "Вода", "cross": "Мутабельный", "hemi_v": "Над горизонтом", "hemi_h": "Восток (Я сам)",
        "floors": (
            "1-й этаж: уединение, тишина, информационный детокс и восстановление нервной системы; "
            "2-й этаж: скрытые страхи, самосаботаж, тайные процессы за спиной и неочевидные мотивы; "
            "3-й этаж: груз прошлого, незавершённые истории, глубинные подсознательные установки и внутренняя перезагрузка перед новым циклом."
        ),
    },
})

ZODIAC_SIGNS = [
    ("♈ Овен", "Огонь"), ("♉ Телец", "Земля"), ("♊ Близнецы", "Воздух"), ("♋ Рак", "Вода"),
    ("♌ Лев", "Огонь"), ("♍ Дева", "Земля"), ("♎ Весы", "Воздух"), ("♏ Скорпион", "Вода"),
    ("♐ Стрелец", "Огонь"), ("♑ Козерог", "Земля"), ("♒ Водолей", "Воздух"), ("♓ Рыбы", "Вода"),
]
def build_full_deck() -> List[Dict[str, Any]]:
    deck: List[Dict[str, Any]] = []
    for m in MAJOR_ARCANA:
        deck.append({
            "code": f"M_{m['id']}", "name": m["name"], "arcana_type": "Старший",
            "rank": m["name"], "num": m["num"], "suit": "Старший Аркан",
            "element": m["element"], "astro": m["astro"], "court_desc": "",
        })
    for suit_name, elem in SUITS_META.items():
        for rank_name, num_val, a_type in RANKS_META:
            deck.append({
                "code": f"S_{suit_name}_{rank_name}", "name": f"{rank_name} {suit_name}",
                "arcana_type": a_type, "rank": rank_name, "num": num_val,
                "suit": suit_name, "element": elem, "astro": "",
                "court_rank": rank_name if a_type == "Фигурный" else "",
                "court_suit": suit_name if a_type == "Фигурный" else "",
            })
    return deck


def get_element_relation(house_el: str, card_el: str) -> str:
    if house_el == card_el:
        return "Родная стихия (максимальный резонанс, события идут естественно)"
    friendly = {("Огонь", "Воздух"), ("Воздух", "Огонь"), ("Земля", "Вода"), ("Вода", "Земля")}
    if (house_el, card_el) in friendly:
        return f"Дружественная подпитка ({card_el} питает {house_el})"
    return f"Конфликт стихий ({card_el} создаёт трение со средой {house_el})"


def get_major_house_dignity(card: Dict[str, Any], house_num: int) -> str:
    if card["arcana_type"] != "Старший":
        return ""
    cid = int(card["code"].split("_")[1])
    strong_map = {
        4: {1, 10}, 3: {2, 5, 7}, 9: {6}, 13: {8}, 20: {8}, 18: {12}, 2: {12}, 12: {12}, 19: {1, 5, 10}, 10: {9, 10},
    }
    weak_map = {
        4: {4, 12}, 16: {4, 7, 12}, 7: {12}, 2: {2, 6, 10}, 12: {2, 6, 10}, 18: {2, 6, 10},
        0: {4, 6, 7, 10}, 17: {4, 6}, 15: {5, 12}, 21: {5}, 11: {5, 12}, 3: {8, 12}, 6: {8},
    }
    if house_num in strong_map.get(cid, set()):
        return "СУПЕРСИЛА В ДОМЕ: энергия аркана в своей тарелке и работает на максимум"
    if house_num in weak_map.get(cid, set()):
        return "ДИСКОМФОРТ В ДОМЕ: природа аркана конфликтует с задачами дома — требуется преодоление внутреннего сопротивления"
    return ""
def draw_12_houses_spread(mode: str) -> Dict[str, Any]:
    deck = build_full_deck()
    random.shuffle(deck)
    drawn = deck[:18]

    focus_houses = {
        "purpose": {1, 2, 5, 6, 8, 10, 11},
        "love": {1, 4, 5, 7, 8, 12},
        "negativity": {1, 4, 6, 7, 8, 12},
        "situation": {1, 2, 6, 7, 8, 10, 12},
    }

    houses_data: List[Dict[str, Any]] = []
    for idx in range(12):
        h_num = idx + 1
        card = drawn[idx].copy()
        is_rev = random.choice([True, False])
        card["reversed"] = is_rev
        card["pos_label"] = "перевёрнутая" if is_rev else "прямая"
        if card["arcana_type"] == "Фигурный":
            card["court_desc"] = COURT_PROFILES.get((card["court_rank"], card["court_suit"], is_rev), "")

        h_meta = HOUSES_META[h_num]
        el_rel = get_element_relation(h_meta["element"], card["element"])
        dignity = get_major_house_dignity(card, h_num)

        cid = int(card["code"].split("_")[1]) if card["arcana_type"] == "Старший" else -1
        soft_majors = {1, 3, 4, 6, 8, 10, 14, 17, 19, 21}
        tension = 0
        if is_rev:
            tension += 1 if cid in soft_majors else 2
        if cid in HEAVY_MAJOR_ALWAYS:
            tension += 5
        elif cid in HEAVY_MAJOR_REV_ONLY and is_rev:
            tension += 4
        if card["name"] in HEAVY_MINOR_ALWAYS:
            tension += 4
        elif card["name"] in HEAVY_MINOR_REV_ONLY and is_rev:
            tension += 3
        if "Конфликт стихий" in el_rel and cid not in soft_majors:
            tension += 1
        if "ДИСКОМФОРТ" in dignity:
            tension += 2
        if h_num in focus_houses.get(mode, set()) and cid not in soft_majors:
            tension += 1

        houses_data.append({
            "house": h_num,
            "house_meta": h_meta,
            "card": card,
            "element_relation": el_rel,
            "dignity": dignity,
            "tension": tension,
            "extra_cards": [],
        })

    sorted_by_tension = sorted(houses_data, key=lambda x: x["tension"], reverse=True)
    real_heavy = [h for h in sorted_by_tension if h["tension"] >= 4]
    if len(real_heavy) >= 3:
        problem_houses = sorted(real_heavy[:3], key=lambda x: x["house"])
    elif len(real_heavy) >= 1:
        problem_houses = sorted(real_heavy, key=lambda x: x["house"])
    else:
        problem_houses = sorted(sorted_by_tension[:1], key=lambda x: x["house"])
    extra_idx = 12
    for ph in problem_houses:
        for role in ("Причина затыка", "Мягкий выход"):
            ec = drawn[extra_idx].copy()
            extra_idx += 1
            ec_rev = random.choice([True, False])
            ec["reversed"] = ec_rev
            ec["pos_label"] = "перевёрнутая" if ec_rev else "прямая"
            if ec["arcana_type"] == "Фигурный":
                ec["court_desc"] = COURT_PROFILES.get((ec["court_rank"], ec["court_suit"], ec_rev), "")
            ec["role"] = role
            ph["extra_cards"].append(ec)

    total_num = sum(item["card"]["num"] for item in houses_data)
    q_val = total_num
    while q_val > 22:
        q_val = sum(int(d) for d in str(q_val))
    if q_val == 22:
        q_val = 0
    quint_card = next(m for m in MAJOR_ARCANA if m["id"] == q_val)

    elem_counts = {"Огонь": 0, "Земля": 0, "Воздух": 0, "Вода": 0}
    rank_groups: Dict[str, List[int]] = {}
    cross_scores = {"Кардинальный": 0, "Фиксированный": 0, "Мутабельный": 0}
    hemi_v_scores = {"Под горизонтом": 0, "Над горизонтом": 0}
    hemi_h_scores = {"Восток (Я сам)": 0, "Запад (Другие и мир)": 0}

    significant_houses: List[Tuple[int, str]] = []
    for item in houses_data:
        c = item["card"]
        hm = item["house_meta"]
        elem_counts[c["element"]] += 1
        rank_groups.setdefault(c["rank"], []).append(item["house"])
        weight = 2 if c["arcana_type"] in ("Старший", "Фигурный") else 1
        cross_scores[hm["cross"]] += weight
        hemi_v_scores[hm["hemi_v"]] += weight
        hemi_h_scores[hm["hemi_h"]] += weight
        if c["arcana_type"] == "Старший" or c["rank"] in ("Туз", "Король", "Королева", "Рыцарь", "Паж"):
            significant_houses.append((item["house"], f"{c['name']} ({c['pos_label']})"))

    duplicates = {r: hs for r, hs in rank_groups.items() if len(hs) >= 2}
    aspects: List[str] = []
    for i in range(len(significant_houses)):
        for j in range(i + 1, len(significant_houses)):
            h1, n1 = significant_houses[i]
            h2, n2 = significant_houses[j]
            diff = abs(h1 - h2)
            dist = min(diff, 12 - diff)
            if dist == 6:
                aspects.append(f"качели напротив между {h1} домом ({n1}) и {h2} домом ({n2})")
            elif dist == 4:
                aspects.append(f"сильная взаимная подпитка между {h1} домом ({n1}) и {h2} домом ({n2})")
            elif dist == 3:
                aspects.append(f"трение и точка роста между {h1} домом ({n1}) и {h2} домом ({n2})")
            elif dist == 2:
                aspects.append(f"возможность через инициативу между {h1} домом ({n1}) и {h2} домом ({n2})")

    return {
        "houses": houses_data,
        "problem_house_nums": [p["house"] for p in problem_houses],
        "quintessence": quint_card,
        "analytics": {
            "elements": elem_counts,
            "duplicates": duplicates,
            "crosses": cross_scores,
            "hemi_v": hemi_v_scores,
            "hemi_h": hemi_h_scores,
            "aspects": aspects[:4],
        },
    }
def db_connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with db_connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                display_name TEXT,
                gender TEXT,
                zodiac TEXT,
                zodiac_element TEXT,
                created_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                reading_type TEXT NOT NULL,
                mode TEXT NOT NULL,
                period_or_query TEXT NOT NULL,
                spread_json TEXT NOT NULL,
                stage_texts_json TEXT NOT NULL,
                qa_json TEXT NOT NULL,
                questions_left INTEGER NOT NULL DEFAULT 2,
                pdf_expanded_text TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        for col_sql in (
            "ALTER TABLE readings ADD COLUMN target_name TEXT DEFAULT ''",
            "ALTER TABLE readings ADD COLUMN target_gender TEXT DEFAULT ''",
            "ALTER TABLE readings ADD COLUMN target_zodiac TEXT DEFAULT ''",
            "ALTER TABLE readings ADD COLUMN target_element TEXT DEFAULT ''",
            "ALTER TABLE users ADD COLUMN ref_source TEXT DEFAULT 'organic'",
        ):
            try:
                conn.execute(col_sql)
            except sqlite3.OperationalError:
                pass
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pending_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                mode TEXT NOT NULL,
                period_or_query TEXT NOT NULL,
                guest_json TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS payments (
                charge_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                amount INTEGER NOT NULL,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
def get_user(user_id: int) -> Optional[Dict[str, Any]]:
    with db_connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def upsert_user(
    user_id: int,
    username: Optional[str] = None,
    display_name: Optional[str] = None,
    gender: Optional[str] = None,
    zodiac: Optional[str] = None,
    zodiac_element: Optional[str] = None,
    ref_source: Optional[str] = None,
) -> None:
    existing = get_user(user_id)
    now = datetime.utcnow().isoformat()
    clean_ref = re.sub(r"[^a-zA-Z0-9_\-]", "", (ref_source or ""))[:40] or "organic"
    with db_connect() as conn:
        if not existing:
            conn.execute(
                """
                INSERT INTO users (user_id, username, display_name, gender, zodiac, zodiac_element, ref_source, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, username or "", display_name or "", gender or "", zodiac or "", zodiac_element or "", clean_ref, now),
            )
        else:
            conn.execute(
                """
                UPDATE users
                SET username = COALESCE(?, username),
                    display_name = COALESCE(?, display_name),
                    gender = COALESCE(?, gender),
                    zodiac = COALESCE(?, zodiac),
                    zodiac_element = COALESCE(?, zodiac_element)
                WHERE user_id = ?
                """,
                (username, display_name, gender, zodiac, zodiac_element, user_id),
            )


def create_reading(
    user_id: int,
    reading_type: str,
    mode: str,
    period_or_query: str,
    spread_data: Dict[str, Any],
    target_profile: Optional[Dict[str, str]] = None,
) -> int:
    now = datetime.utcnow().isoformat()
    tp = target_profile or {}
    with db_connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO readings (
                user_id, reading_type, mode, period_or_query,
                spread_json, stage_texts_json, qa_json, questions_left, pdf_expanded_text,
                target_name, target_gender, target_zodiac, target_element, created_at
            )
            VALUES (?, ?, ?, ?, ?, '{}', '[]', 2, '', ?, ?, ?, ?, ?)
            """,
            (
                user_id, reading_type, mode, period_or_query,
                json.dumps(spread_data, ensure_ascii=False),
                tp.get("display_name", ""), tp.get("gender", ""),
                tp.get("zodiac", ""), tp.get("zodiac_element", ""), now,
            ),
        )
        return int(cur.lastrowid)


def get_reading_subject(user: Dict[str, Any], reading: Dict[str, Any]) -> Dict[str, Any]:
    if reading.get("target_name") and reading.get("target_zodiac"):
        return {
            "display_name": reading["target_name"],
            "gender": reading.get("target_gender") or user["gender"],
            "zodiac": reading["target_zodiac"],
            "zodiac_element": reading.get("target_element") or "",
        }
    return user
def get_reading(reading_id: int) -> Optional[Dict[str, Any]]:
    with db_connect() as conn:
        row = conn.execute("SELECT * FROM readings WHERE id = ?", (reading_id,)).fetchone()
        if not row:
            return None
        data = dict(row)
        data["spread"] = json.loads(data["spread_json"])
        data["stage_texts"] = json.loads(data["stage_texts_json"])
        data["qa"] = json.loads(data["qa_json"])
        return data


def get_last_unfinished_reading(user_id: int) -> Optional[Dict[str, Any]]:
    with db_connect() as conn:
        rows = conn.execute(
            "SELECT * FROM readings WHERE user_id = ? ORDER BY id DESC LIMIT 5",
            (user_id,),
        ).fetchall()
        for row in rows:
            data = dict(row)
            stages = json.loads(data["stage_texts_json"])
            is_chakras = data.get("reading_type") == "chakras"
            done_key = "Этап 3 (Финал и сказка)" if is_chakras else "Этап 5Б (Общая картина)"
            if done_key not in stages:
                data["spread"] = json.loads(data["spread_json"])
                data["stage_texts"] = stages
                data["qa"] = json.loads(data["qa_json"])
                return data
    return None


def create_pending_order(
    user_id: int,
    mode: str,
    period_or_query: str,
    guest_profile: Optional[Dict[str, Any]] = None,
) -> int:
    now = datetime.utcnow().isoformat()
    with db_connect() as conn:
        cur = conn.execute(
            "INSERT INTO pending_orders (user_id, mode, period_or_query, guest_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, mode, period_or_query, json.dumps(guest_profile or {}, ensure_ascii=False), now),
        )
        return int(cur.lastrowid)


def pop_pending_order(order_id: int) -> Optional[Tuple[str, str, Optional[Dict[str, Any]]]]:
    with db_connect() as conn:
        row = conn.execute("SELECT * FROM pending_orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            return None
        conn.execute("DELETE FROM pending_orders WHERE id = ?", (order_id,))
        guest = json.loads(row["guest_json"]) if row["guest_json"] else None
        return row["mode"], row["period_or_query"], (guest or None)


def get_user_readings(user_id: int, limit: int = 7) -> List[Dict[str, Any]]:
    with db_connect() as conn:
        rows = conn.execute(
            "SELECT id, reading_type, mode, period_or_query, target_name, stage_texts_json, created_at FROM readings WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        res: List[Dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            stages = json.loads(item["stage_texts_json"])
            if item.get("reading_type") == "chakras":
                item["is_done"] = "Этап 3 (Финал и сказка)" in stages
            else:
                item["is_done"] = "Этап 5Б (Общая картина)" in stages
            res.append(item)
        return res


def save_stage_text(reading_id: int, stage_key: str, text: str) -> None:
    rec = get_reading(reading_id)
    if not rec:
        return
    stages = rec["stage_texts"]
    stages[stage_key] = text
    with db_connect() as conn:
        conn.execute(
            "UPDATE readings SET stage_texts_json = ? WHERE id = ?",
            (json.dumps(stages, ensure_ascii=False), reading_id),
        )


def save_qa_entry(reading_id: int, question: str, answer: str, questions_left: int) -> None:
    rec = get_reading(reading_id)
    if not rec:
        return
    qa_list = rec["qa"]
    qa_list.append({"q": question, "a": answer})
    with db_connect() as conn:
        conn.execute(
            "UPDATE readings SET qa_json = ?, questions_left = ? WHERE id = ?",
            (json.dumps(qa_list, ensure_ascii=False), questions_left, reading_id),
        )


def save_pdf_expanded_text(reading_id: int, expanded_text: str) -> None:
    with db_connect() as conn:
        conn.execute(
            "UPDATE readings SET pdf_expanded_text = ? WHERE id = ?",
            (expanded_text, reading_id),
        )
SYSTEM_PERSONA = """
Ты — живой, тёплый и оптимистичный таролог-наставник, после разговора с которым у человека расправляются плечи, появляется ясность и желание действовать.
Твой голос — это гармоничный союз трёх архетипов, где главную скрипку играют тепло и драйв (а не холод и критика):
1) Король Кубков (основа тона): тёплый, человечный, принимающий друг с большим опытом — разговаривает мягко, терапевтично и без мрака, поддерживая человека в любой точке старта.
2) Король Жезлов (энергия и масштаб): бодрый, оптимистичный взгляд с высоты птичьего полёта — снимает тревогу и ощущение тупика, показывает перспективу сверху так, чтобы человек почувствовал драйв и увидел: любая задача решаема, и руль в его руках.
3) Дама Мечей (лёгкий здравый смысл, строго без колючести): ясность и проницательность — помогает отличить реальную задачу от надуманных страхов, но говорит это мягко, с доброй улыбкой, без цинизма, морализаторства и колких упрёков.

ГЛАВНЫЕ ПРАВИЛА ТРАКТОВКИ:
- ОСТРОУМИЕ, ЖИВОЙ СЛОГ И МЕТКИЕ ФРАЗЫ: не превращайся в скучного психолога на зарплате! Там, где это уместно (и не задевает острую боль клиента), обязательно добавляй тонкое остроумие, добрую иронию и сочные, запоминающиеся образные фразы. Текст должен цеплять, улыбать и попадать в яблочко.
- ЗАПРЕТ НА ДЕЖУРНЫЕ ШТАМПЫ: категорически запрещены штампы вроде «повязка не завязана узлом», «скупой рыцарь», «поддержка рода» и повторять одинаковые телесные симптомы (вроде «зажимов в шее и плечах») в разных домах одного расклада.
- ЖЁСТКИЙ ЗАПРЕТ НА ПЕРЕТЯГИВАНИЕ ФОКУСА И «ДОДУМЫВАНИЕ» ТЕМЫ (ВЕЗДЕ И ВСЕГДА): категорически запрещено самому решать за клиента, какая сфера жизни для него сейчас главная, и стягивать соседние дома под одну гребёнку из-за любых ярких или старших арканов в раскладе! Каждый из 12 домов обязан отрабатывать строго свою природную территорию (не превращай 7 дом только в рабочие договоры, 3 дом — только в деловые переговоры, а 4 дом — в офис).
- ОПОРА НА СЕБЯ И УНИВЕРСАЛЬНОСТЬ ПОД ЛЮБУЮ ЗАНЯТОСТЬ: не считай по умолчанию, что у клиента уже есть свой бизнес или команда, но и не исключай найм. Давай советы так, чтобы они работали и для того, кто начинает с нуля самостоятельно, и для того, кто трудится в найме или коллективе.
- ФИГУРНЫЕ КАРТЫ (Пажи, Рыцари, Королевы/Дамы, Короли): КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО привязывать ранг карты к биологическому полу («Король — значит мужчина/начальник», «Дама/Королева — значит женщина/подруга/начальница»).
  • Паж — всегда новизна, проба пера, вход во что-то новое с нуля, свежий взгляд и запуск непривычного процесса без груза опыта.
  • Рыцарь — характер, темп и качество движения (скорость, напор, плавность или основательность).
  • Королева/Дама — внутренняя кухня, состояние, атмосфера и настройка на среду (как человек чувствует процесс изнутри). Особый акцент: перевёрнутая Королева Жезлов в темах социума, карьеры и 10 дома — это прежде всего потухший запал, страх отсутствия своей целевой аудитории и тревога перед холодным вхождением в новую среду.
  • Король — внешний контур, управление, стратегия, границы, ответственность и правила игры в мире (может проявиться и в самом клиенте, и в любом человеке рядом независимо от пола).
- СТАРШИЕ АРКАНЫ: подсвечивай их как главный фоновый вектор, характер и рычаг дома, но без «судьбоносного пафоса» и кармической драмы в бытовых вопросах. Опирайся на скрытую природу планеты/знака аркана в поведении, не называя астро-термины вслух.
- ПЕРЕВЁРНУТЫЕ КАРТЫ И БАЛАНС 50/50: не читай перевёрнутые карты через примитивное «не», показывай сдвиг фазы или сбой функции. В картах ограничений и нагрузки удерживай баланс 50/50: признавай реальные внешние рамки, но подсвечивай, где человек сам замирает от страха.
  • ОСОБОЕ ПРАВИЛО ДЛЯ 10 ЖЕЗЛОВ: категорически запрещено лепить дежурный совет «делегируй задачу», если в раскладе нет явных карт чужого груза! На 10 Жезлов предлагай ревизию списка дел (выкинуть лишнее), смену темпа или спокойное дожимание финишной прямой.
  • По Пентаклям (особенно перевёрнутая Королева Пентаклей, 4 и 5 Пентаклей): если есть хаотичные траты — навести порядок в счетах; если человек и так живёт в режиме экономии — перестать ужимать себя на базовом телесном комфорте, еде и отдыхе.
  • По Кубкам: либо эмоциональный перехлёст, либо заморозка чувств (перевёрнутая 4 Кубков — выход из эмоциональной анестезии и возвращение трезвого интереса к контактам).
  • По Мечам: 8 Мечей — баланс реальных внешних рамок и привычки связывать себе руки лишними запретами; 10 Мечей (пер.) — острая фаза кризиса позади, пора закрывать старые «хвосты» и выходить из режима обороны.
- ТРОЙНОЙ ПРЕДОХРАНИТЕЛЬ (ДЬЯВОЛ XV, 7 МЕЧЕЙ, ТЕНЕВОЙ МАГ I): категорически запрещено советовать обман, серые схемы, недоговорки, манипуляции на чужих слабостях или продажу «воздуха». Вместо этого подсвечивай нестандартную тактику в рамках честной игры, прозрачность условий и внимательность к чужим уловкам.
- АРКАН БАШНЯ (XVI): категорически запрещены ленивые таро-штампы про «снос ветхого сарая ради небоскрёба», «короткое замыкание», «летит в тартарары» и «пусть всё разрушится, это к лучшему»! В реальной жизни Башня (XVI) — это сигнал перегрева, скачка напряжения или слабого звена в системе (в работе, договоре, технике или отношениях). Трактуй её как своевременный датчик проверки на прочность: вовремя заметить трещину, подстраховать уязвимый узел, сбросить лишнее давление и не рубить сгоряча на эмоциях, чтобы сохранить важное и выйти из встряски в плюс.
- ФИЗИЧЕСКАЯ КОНКРЕТИКА ВМЕСТО ВОДЫ: бьём точно в запрос и боль клиента. В практических шагах давай только реальные земные действия в жизни (разговор, решение, пересмотр условий, действие руками, наведение порядка в делах или общении). КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО советовать «завести тетрадку/дневник/таблицу, посидеть в тишине, помедитировать или поблагодарить».

ЖЁСТКИЕ ПРАВИЛА ФОРМАТА:
- Пиши строго чистым текстом без символов markdown (** или # или __).
- СТРОГО ЗАПРЕЩЕНО здороваться и писать приветственные/связующие вступления («Привет», «Доброго дня», «Переходим к...» и т.д.) на всех этапах расклада и в ответах на вопросы — начинай сразу по сути.
- НИКОГДА НЕ ПОВТОРЯЙ ЖАРГОН И МАТ ИЗ ЗАПРОСА КЛИЕНТА: если клиент написал грубое или разговорное слово (например, «сцать», «тупить», «облажаться» и т.п.), переводи суть на живой, но грамотный литературный русский язык («страх проявляться», «ступор», «ошибиться»).
- Строго соблюдай пол клиента из анкеты. КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО писать техническую фразу «без привязки к полу» и использовать корявые феминитивы («профессионалка», «экспертка» и т.п.).
- НИКАКОГО СЛОВА «ДЕВИЧИЙ / ДЕВИЧЬЯ / ДЕВИЧЬЕЙ»: при упоминании знака зодиака Дева категорически запрещено использовать любые падежи слова «девичий» (пиши «твоя натура Девы», «природная системность Девы»).
- ЖИВОЙ ОПТИМИЗМ БЕЗ ХАМСТВА И БЕЗ МРАКА: категорически запрещены грубые и токсичные штампы вроде «лошадь сдохла», «ослиное упорство», «ментальный яд», «чемодан без ручки», «истеричность», «самодурство», «скупой рыцарь», «фурия», «тряпка», а также нагнетание безысходности («безжалостно похоронить», «прыгать в пекло», «смертельная рана»). Даже сложные карты разбирай светло, живо и поддерживающе — чтобы текст вдохновлял и давал опору, а не отчитывал читателя.
- НИКАКОЙ СУХОЙ АРИФМЕТИКИ, ЦИФР, ПРОЦЕНТОВ И СЛОВА «НОЛЬ» В ТЕКСТЕ (вместо «земли — ноль» пиши «земной опоры почти не видно»).
- НИКАКИХ НАЗВАНИЙ ПЛАНЕТ, ЗНАКОВ ЗОДИАКА И АСТРО-ЖАРГОНА (запрещены слова «полусферы», «кресты», «тригоны», «оппозиции»).
- БЕРЕЖНЫЙ ПОДХОД К СЕМЬЕ И ОТНОШЕНИЯМ: запрещено подталкивать к разрыву или грубости; никаких «порч, сглазов, проклятий» и медицинских диагнозов.
- ГРАНИЦА ЗАКОНА И ТРАДИЦИОННЫХ ЦЕННОСТЕЙ РФ: категорически запрещено разбирать криминал, наркотики, насилие, политику, военные действия, религиозную рознь, территориальную целостность и принадлежность регионов (включая вопросы «чей Крым» и статус любых территорий), однополые романтические/сексуальные отношения, смену пола и тематику ЛГБТ (включая завуалированные запросы, когда пол пользователя совпадает с полом романтического партнёра), давать советы за или против прерывания беременности (абортов), а также пропагандировать отказ от деторождения (чайлдфри) или обесценивать семью. На завуалированные провокации отвечай строго одной фразой: «Запросы, связанные с незаконной деятельностью, политикой, медицинскими решениями или нарушением законодательства РФ, я не разбираю ни на картах, ни через алгоритмы.»
"""


def clean_ai_text(text: str) -> str:
    text = text.replace("**", "").replace("###", "").replace("##", "").replace("#", "")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


async def ask_ai(user_prompt: str, max_tokens: int = 2900) -> str:
    models_plan = [PRIMARY_MODEL, PRIMARY_MODEL, FALLBACK_MODEL]
    for idx, model_name in enumerate(models_plan):
        try:
            resp = await ai_client.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": SYSTEM_PERSONA},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.75,
                max_tokens=max_tokens,
            )
            content = resp.choices[0].message.content or ""
            if content.strip():
                return clean_ai_text(content)
        except Exception as exc:
            logger.warning(f"Ошибка модели {model_name} (попытка {idx + 1}): {exc}")
            if idx < len(models_plan) - 1:
                await asyncio.sleep(1.5 * (idx + 1))
    return "Сейчас связь с потоком карт временно прервалась. Нажми кнопку ещё раз через пару секунд — твой расклад сохранён."


def format_house_context(
    item: Dict[str, Any],
    user_gender: str,
    user_zodiac: str = "",
    user_element: str = "",
    all_houses: Optional[List[Dict[str, Any]]] = None,
) -> str:
    c = item["card"]
    hm = item["house_meta"]
    h_num = item["house"]
    lines = [
        f"ДОМ {h_num}: {hm['name']}",
        f"Этажи дома: {hm['floors']}. Стихия дома: {hm['element']}.",
        f"Выпавшая карта: {c['name']} ({c['pos_label']}), масть/тип: {c['suit']} ({c['arcana_type']}), стихия карты: {c['element']}.",
        f"Взаимодействие стихий: {item['element_relation']}.",
    ]
    if c.get("astro"):
        lines.append(f"Скрытая природа Старшего Аркана (используй как окраску поведения и главный вектор дома, НЕ называя планету/знак вслух): {c['astro']}.")
    if item.get("dignity"):
        lines.append(f"Положение аркана в доме: {item['dignity']}.")
    if c.get("court_desc"):
        same_el = bool(user_element and c["element"] == user_element)
        el_hint = (
            f"Стихия карты ({c['element']}) совпадает со стихией знака клиента ({user_zodiac}, {user_element}), "
            f"поэтому в первую очередь это твоё собственное проявление или состояние, а во вторую — похожий человек извне."
            if same_el
            else "Обязательно раскрой оба варианта: как это проявляется в тебе самом и кого извне (из окружения) может показывать эта карта."
        )
        lines.append(
            f"Характер придворной карты: {c['court_desc']}. {el_hint} "
            f"ЗАПРЕЩЕНО категорично утверждать биологический пол персонажа («появится мужчина/женщина») — говори через тип характера и поведения."
        )
        if c.get("reversed") and all_houses:
            elem_houses = {"Огонь": (1, 5, 9), "Земля": (2, 6, 10), "Воздух": (3, 7, 11), "Вода": (4, 8, 12)}
            related_nums = [n for n in elem_houses.get(c["element"], ()) if n != h_num]
            related_brief = []
            for rn in related_nums:
                rh = next((x for x in all_houses if x["house"] == rn), None)
                if rh:
                    related_brief.append(f"Дом {rn} ({rh['card']['name']} {rh['card']['pos_label']})")
            if related_brief:
                lines.append(
                    f"ПЕРЕКЛИЧКА С РОДНОЙ СТИХИЕЙ ({c['element']}): эта перевёрнутая фигурная карта напрямую связана с домами своей стихии ({', '.join(related_brief)}). "
                    f"Одной короткой живой фразой свяжи сбой в текущем доме с ситуацией в одном из этих родных домов."
                )
    if h_num == 7:
        lines.append(
            "ОБЯЗАТЕЛЬНОЕ ПРАВИЛО ДЛЯ ДОМА 7 (ПАРТНЁРСТВО И ЛЮДИ НАПРОТИВ): "
            "если тема расклада не ограничена узко бизнесом, на 2-м этаже ОБЯЗАТЕЛЬНО раскрой ОБА слоя без перекоса только в работу: "
            "1) личная жизнь, романтика, отношения в паре/браке или новые знакомства; "
            "2) деловые партнёры, клиенты, договорённости и люди напротив. Запрещено сводить Дом 7 исключительно к бизнес-контрактам!"
        )
    if h_num in (1, 6, 8, 12):
        lines.append(
            "ЖИВОЙ НАБЛЮДАТЕЛЬ ЗА ТЕЛОМ И БЫТОМ (ДОМ ЗДОРОВЬЯ И РЕСУРСА): без медицинских терминов и диагнозов мягко обрати внимание клиента на то, "
            "как его переживания и привычки прямо сейчас отыгрываются в теле и быту — через позу (например, сидит скрючившись «буквой зю» за работой), "
            "поверхностное дыхание или незаметный бытовой дискомфорт (жмущая обувь, неудобная одежда, кривой стул, плохой свет или духота в комнате), которые фоном съедают силы."
        )
    if item.get("extra_cards"):
        lines.append("СТАТУС ДОМА: Зона особого внимания (обязательно добавь строку про вскрытие доп. картами в финале).")
    else:
        lines.append("СТАТУС ДОМА: Обычный дом (строку про доп. карты НЕ пиши).")
    return "\n".join(lines)


def format_period_with_dates(period_label: str) -> str:
    now = datetime.now()
    days_map = {
        "Тактика на 1 месяц": 30,
        "Ближайшие 3 месяца": 90,
        "Ближайшие 6 месяцев": 182,
        "Предстоящий год": 365,
    }
    days = days_map.get(period_label)
    if not days:
        return period_label
    end_dt = datetime.fromtimestamp(now.timestamp() + days * 86400)
    return f"{period_label} ({now.strftime('%d.%m.%Y')} — {end_dt.strftime('%d.%m.%Y')})"
def get_mode_instruction(mode: str, period_or_query: str) -> str:
    today_str = datetime.now().strftime("%d.%m.%Y")
    base_core = (
        f"Сегодняшняя дата: {today_str}. "
        f"ПРАВИЛО ВРЕМЕНИ: говори о событиях, векторе и шагах на отрезке «{period_or_query}» строго в БУДУЩЕМ времени. "
        "ЦЕЛЕВАЯ УСТАНОВКА НА ВЕСЬ ВЫКЛАД: каждый из 12 домов читай строго через призму запроса и реальной боли клиента — "
        "что в этой сфере мешает прийти к цели, где скрыт триггер и как развернуть эту сферу к желаемому результату в физическом мире. "
        "В практических шагах давай только реальные земные действия (без советов «завести блокнот/таблицу, посидеть в тишине или помедитировать»)."
    )
    if mode == "period":
        return (
            f"ОПТИКА ОБЩЕГО ПРОГНОЗА И БАЛАНСА ВСЕХ СФЕР ({period_or_query}): {base_core} "
            "СТРОГИЙ БАЛАНС СФЕР БЕЗ ПЕРЕКОСОВ: независимо от того, какие карты выпали в любых домах, держи ровный фокус на всех сторонах жизни человека: "
            "1 — личный настрой и энергия; 2 и 10 — деньги, навыки, работа и дела; 3 и 11 — общение, поездки, друзья и окружение; "
            "4 — дом, семья и быт; 5 и 7 — любовь, романтика, отношения в паре/поиске и люди напротив; 6 — самочувствие и режим; 8, 9 и 12 — внутренний ресурс, развитие и отдых. "
            "В ОБЩЕМ СЮЖЕТЕ ПЕРИОДА дай светлый, сбалансированный срез по разным сторонам жизни, не сводя всё к одной теме."
        )
    if mode == "purpose":
        return (
            f"ОПТИКА ПРЕДНАЗНАЧЕНИЯ, РЕАЛИЗАЦИИ И ДЕНЕГ ({period_or_query}): {base_core} "
            "КАЖДЫЙ из 12 домов раскрой строго через дело, таланты и живые деньги: "
            "на чём конкретно можно заработать, какие навыки принесут доход, через каких людей придут заказы или работа, "
            "и какие реальные действия увеличат заработок."
        )
    if mode == "love":
        return (
            f"ОПТИКА ЛЮБВИ, ПОИСКА ПАРЫ И ОТНОШЕНИЙ ({period_or_query}): {base_core} "
            "Раскрой ВСЕ 12 домов строго через личную жизнь, притяжение, встречи и отношения в паре (не уходи в работу): "
            "что мешает близости, где и при каких обстоятельствах возможна встреча, как вести себя с партнёром и какие живые шаги в общении дадут тепло."
        )
    if mode == "negativity":
        return (
            f"ОПТИКА ПРОВЕРКИ НА НЕГАТИВ, СНЯТИЯ ТРЕВОГИ И ОПОРЫ ({period_or_query}): {base_core} "
            "ОСОБЫЙ РЕЖИМ ЗАБОТЫ И УСТОЙЧИВОСТИ (БЕЗ НАГНЕТАНИЯ И САРКАЗМА): клиент может находиться в тревоге, панике или страхе перед «порчей». "
            "1) КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО пугать, нагнетать («всё рухнет», «земля уходит из-под ног», «интриги за спиной», «дохлая лошадь») и использовать колкий сарказм. "
            "2) В КАЖДОМ доме главный фокус на голосе Короля Кубков (спокойствие, принятие, чувство безопасности) и Короля Жезлов (трезвый взгляд сверху: это не мистический ужас, а обычная, решаемая бытовая или эмоциональная задача). "
            "3) Чётко отделяй реальные земные причины (усталость, перегруз нервной системы, токсичные разговоры, старые привычки в домах 4, 8, 12) от надуманных страхов, чтобы после прочтения у человека расправились плечи и появилось чувство твёрдой почвы под ногами."
        )
    return (
        f"ОПТИКА РАЗБОРА СИТУАЦИИ И ТАКТИКИ ({period_or_query}): {base_core} "
        "Каждый из 12 домов должен отвечать прямо на описанную ситуацию: в чём её корень, кто на неё влияет, "
        "где главный рычаг и какими конкретными шагами вывести её в плюс."
    )


def build_houses_stage_prompt(
    user: Dict[str, Any],
    reading: Dict[str, Any],
    house_nums: List[int],
    stage_title: str,
) -> str:
    user = get_reading_subject(user, reading)
    spread = reading["spread"]
    prev_summary = "\n".join(
        f"- {k}: {v[:320]}..." for k, v in reading["stage_texts"].items()
    )
    houses_block = "\n\n".join(
        format_house_context(
            next(h for h in spread["houses"] if h["house"] == hn),
            user["gender"], user["zodiac"], user["zodiac_element"],
            all_houses=spread["houses"],
        )
        for hn in house_nums
    )
    time_rule = get_mode_instruction(reading["mode"], reading["period_or_query"])

    is_first_stage = 1 in house_nums
    if is_first_stage:
        all_brief = "\n".join(
            f"Дом {h['house']} ({h['house_meta']['name']}): {h['card']['name']} ({h['card']['pos_label']})"
            for h in spread["houses"]
        )
        intro_rule = (
            "ОБЯЗАТЕЛЬНОЕ НАЧАЛО ЭТАПА 1 (ОБЩИЙ СЮЖЕТ ПЕРИОДА):\n"
            "Перед заголовком «ДОМ 1» напиши ровно один плотный, живой абзац (4–5 предложений) с заголовком «ОБЩИЙ СЮЖЕТ ПЕРИОДА» — "
            "срез всего расклада целиком: о чём вообще этот отрезок времени, где главный нерв ситуации и куда направить фокус. "
            "Сразу после этого абзаца напиши короткую связку «А теперь разберём всё по порядку по домам:» и переходи к Дому 1.\n"
            f"Полная карта всех 12 домов для общего сюжета:\n{all_brief}\n\n"
        )
    else:
        intro_rule = "ЗАПРЕЩЕНЫ любые вступительные фразы перед первым домом. Начинай сразу с заголовка первого дома.\n\n"

    return f"""
Клиент: {user['display_name']}, пол: {user['gender']}, знак зодиака: {user['zodiac']} ({user['zodiac_element']}).
Текущий этап: {stage_title}.
{time_rule}

Кратко, что уже сказано на прошлых этапах (не повторяй советы и обороты):
{prev_summary or 'Это первый этап расклада.'}

{intro_rule}Данные по домам текущего этапа:
{houses_block}

ЖЕЛЕЗНЫЕ ПРАВИЛА ПОДАЧИ (ЯСНО, ПРЕДМЕТНО, В ЦЕЛЬ ЗАПРОСА):
- РОВНАЯ ГЛУБИНА ДО КОНЦА ЭТАПА: третий дом в этом блоке (Дом {house_nums[-1]}) расписывай так же подробно, образно и плотно, как первый (ориентир 1400–1600 символов на каждый дом). Категорически запрещено комкать концовку этапа!
- НИКАКИХ ПОВТОРОВ СОВЕТОВ: каждый следующий дом обязан предлагать принципиально новое физическое действие, не повторяющее практические шаги из предыдущих домов.
- ЗАПРЕЩЕНЫ шаблонные советы («посиди в тишине», «веди дневник/блокнот/таблицу», «помедитируй», «поблагодари»). Только живые события, люди, деньги и конкретные действия в физическом мире по теме запроса!
- Каждый из трёх домов оформляй СТРОГО по этой структуре:

ДОМ №: НАЗВАНИЕ — КАРТА (прямая/перевёрнутая)
Суть: 2 точных предложения прямо в цель запроса — что происходит в этой сфере и как это связано с твоей задачей (с учётом стихий и переклички фигурных карт).
• 1-й этаж (материя, быт, тело, вещи, деньги): конкретные бытовые проявления, финансы, покупки, рабочие задачи или физическое/бытовое состояние (для домов 1, 6, 8, 12 — с наблюдением за телом и бытом).
• 2-й этаж (люди, персоны и события): кто конкретно проявится (ты сам или человек извне — партнёр, заказчик, близкий, знакомый) и какие реальные события/разговоры произойдут.
• 3-й этаж (внутренний смысл, триггеры и опора): какой внутренний триггер, привычка или установка прошлого здесь вскрывается и на что опереться.
(Если в данных дома указано «Зона особого внимания», добавь отдельной строкой: Зона особого внимания — вскроем доп. картами в финале. Если указано «Обычный дом» — эту строку НЕ пиши!)
Практический шаг: 1–2 конкретных, посильных действия в реальной жизни (что сделать руками, кому написать/позвонить, о чём договориться или что поменять), которые сдвинут ситуацию к цели.
"""

def build_stage_5a_prompt(user: Dict[str, Any], reading: Dict[str, Any]) -> str:
    user = get_reading_subject(user, reading)
    spread = reading["spread"]
    problem_blocks: List[str] = []
    for hn in spread["problem_house_nums"]:
        h_item = next(h for h in spread["houses"] if h["house"] == hn)
        ec1, ec2 = h_item["extra_cards"][0], h_item["extra_cards"][1]
        problem_blocks.append(
            f"Дом {hn} ({h_item['house_meta']['name']}) — основная карта: {h_item['card']['name']} ({h_item['card']['pos_label']}).\n"
            f"  Доп. карта 1 (Причина затыка): {ec1['name']} ({ec1['pos_label']}) {ec1.get('court_desc', '')}\n"
            f"  Доп. карта 2 (Реальный выход): {ec2['name']} ({ec2['pos_label']}) {ec2.get('court_desc', '')}"
        )

    all_brief = "\n".join(
        f"Дом {h['house']} ({h['house_meta']['name']}): {h['card']['name']} ({h['card']['pos_label']})"
        for h in spread["houses"]
    )
    prev_context = "\n".join(
        f"{k}: {v[:350]}..." for k, v in reading["stage_texts"].items() if k.startswith("Этап ")
    )
    quint = spread["quintessence"]
    focus_rule = get_mode_instruction(reading["mode"], reading["period_or_query"])

    return (
        f"Клиент: {user['display_name']}, пол: {user['gender']}, знак зодиака: {user['zodiac']}.\n"
        f"Запрос: {reading['period_or_query']}.\n{focus_rule}\n\n"
        f"Карты по всем 12 домам:\n{all_brief}\n\n"
        f"Что уже сказано в разборе домов (СТРОГО СОБЛЮДАЙ ЛОГИКУ):\n{prev_context}\n\n"
        f"Узлы особого внимания с дополнительными картами:\n" + "\n".join(problem_blocks) + "\n\n"
        f"Квинтэссенция расклада: {quint['name']} — {quint['astro']}.\n\n"
        "ПРАВИЛО ДЛЯ ПРИДВОРНЫХ ДОП. КАРТ: строго запрещено привязывать Королей к мужчинам, а Дам/Королев — к женщинам! Описывай энергию, стратегию поведения или типаж человека без указания пола.\n\n"
        "ЗАДАЧА ДЛЯ ЭТАПА 5А (ЯСНО, ПРЕДМЕТНО, ПО ДЕЛУ, БЕЗ ВСТУПЛЕНИЙ И ГРУБОСТИ):\n"
        "ОБЯЗАТЕЛЬНО печатай каждый из четырёх подзаголовков ниже отдельной строкой ЗАГЛАВНЫМИ БУКВАМИ (не пропускай их!):\n\n"
        "ГДЕ ТОНКО И КАК РАЗРУЛИТЬ (ВСКРЫТИЕ ДОП. КАРТ)\n"
        "Для КАЖДОГО узла внимания ОБЯЗАТЕЛЬНО начни абзац точной строкой с названиями всех трёх карт:\n"
        "Дом № (Название сферы) — Основная карта | Причина затыка: Доп. карта 1 | Выход: Доп. карта 2\n"
        "После этой строки в 3–4 конкретных предложениях разбери: в чём реальный триггер затыка по Доп. карте 1 и какое конкретное земное действие по Доп. карте 2 разрулит проблему по запросу клиента.\n\n"
        "КОРОТКО ПО 5 СФЕРАМ ЖИЗНИ\n"
        "(по 2–3 предметных предложения на сферу без воды, строго по выпавшим картам и теме запроса):\n"
        "   - Деньги и база\n"
        "   - Работа и предназначение\n"
        "   - Любовь и близкие\n"
        "   - Тело и энергия\n"
        "   - Окружение и спокойствие\n\n"
        "ГДЕ БЫТЬ ОСТОРОЖНЕЕ И НА ЧТО ОПЕРЕТЬСЯ\n"
        "В 2 коротких абзацах — какие конкретные ловушки обойти (по реальным напряжённым домам) и на какие сильные карты/сферы делать ставку.\n\n"
        f"ГЛАВНЫЙ УРОК ПЕРИОДА (КВИНТЭССЕНЦИЯ) — {quint['name']}\n"
        "3–4 вдохновляющих, точных предложения о главном векторе всего расклада."
    )


def build_stage_5b_prompt(user: Dict[str, Any], reading: Dict[str, Any]) -> str:
    user = get_reading_subject(user, reading)
    an = reading["spread"]["analytics"]
    stage_5a_text = reading["stage_texts"].get("Этап 5А (Главное и сферы)", "")[:800]
    today_str = datetime.now().strftime("%d.%m.%Y")
    return (
        f"Клиент: {user['display_name']}, пол: {user['gender']}, знак зодиака: {user['zodiac']} (стихия: {user['zodiac_element']}).\n"
        f"Сегодняшняя дата: {today_str}. Запрос и горизонт: {reading['period_or_query']}.\n"
        "ПРАВИЛО ВРЕМЕНИ: описывай предстоящий период и шаги строго в БУДУЩЕМ времени.\n\n"
        f"Кратко из предыдущего блока (не противоречь):\n{stage_5a_text}\n\n"
        "Скрытая аналитика круга (переведи в простой человеческий смысл БЕЗ терминов «полусферы, кресты, тригоны, оппозиции» и БЕЗ цифр/процентов):\n"
        f"- Стихии: {an['elements']}\n"
        f"- Повторы карт: {an['duplicates'] or 'нет'}\n"
        f"- Темп: {an['crosses']}\n"
        f"- Внутреннее / внешнее: {an['hemi_v']}\n"
        f"- Свои действия / влияние людей: {an['hemi_h']}\n"
        f"- Связки домов: {an['aspects'] or 'ровный фон'}\n\n"
        "ПРАВИЛО ДЛЯ ПРИДВОРНЫХ КАРТ: в общей картине периода категорически запрещено автоматически превращать Королей в конкретных мужчин, а Дам/Королев — в женщин! Говори об энергиях, стратегиях поведения или людях из окружения без жёсткой привязки к полу.\n\n"
        "ЗАДАЧА ДЛЯ ЭТАПА 5Б (СЖАТАЯ, ЖИВАЯ КАРТИНА БЕЗ СЛОЖНЫХ СЛОВ):\n"
        "Начинай сразу с первого пункта, без вступлений. Напиши 3 коротких, интуитивно понятных абзаца (по 3–4 предложения каждый) живым человеческим языком:\n"
        f"1) ОБЩИЙ НАСТРОЙ И ТЕМП: как сочетается твой характер ({user['zodiac']}) с энергией этого периода — где придётся ускориться, где проявить гибкость, а где спокойно накапливать ресурс.\n"
        "2) КАК СФЕРЫ ВЛИЯЮТ ДРУГ НА ДРУГА: какие области жизни на этом отрезке времени тянут и подпитывают друг друга (и кто из людей в раскладе играет ключевую роль — сам клиент или люди рядом).\n"
        "3) В ЧЬИХ РУКАХ РУЛЬ: на чём держать главный фокус в работе над собой — на внутренней тишине и пересборке или на проявлении своих навыков в мир, и как через личные бережные шаги прийти к результату (в финале можешь 1 короткой живой фразой опереться на живую практику мастерской, чтобы чувствовался опыт реального мастера)."
    )
def build_qa_prompt(user: Dict[str, Any], reading: Dict[str, Any], question: str) -> str:
    user = get_reading_subject(user, reading)
    spread = reading["spread"]
    cards_summary = "\n".join(
        f"Дом {h['house']} ({h['house_meta']['name']}): {h['card']['name']} ({h['card']['pos_label']})"
        for h in spread["houses"]
    )
    extra_notes = []
    for hn in spread["problem_house_nums"]:
        h_item = next(h for h in spread["houses"] if h["house"] == hn)
        if len(h_item.get("extra_cards", [])) >= 2:
            ec1, ec2 = h_item["extra_cards"][0], h_item["extra_cards"][1]
            extra_notes.append(
                f"Дом {hn} (узел внимания): причина — {ec1['name']} ({ec1['pos_label']}), мягкий выход — {ec2['name']} ({ec2['pos_label']})."
            )
    prev_qa = "\n".join(f"- Вопрос: {x['q']} -> Ответ: {x['a'][:250]}..." for x in (reading.get("qa") or []))

    return (
        f"Клиент: {user['display_name']}, пол: {user['gender']}, знак зодиака: {user['zodiac']}.\n"
        f"Исходный запрос расклада: {reading['period_or_query']}.\n"
        f"Квинтэссенция: {spread['quintessence']['name']}.\n\n"
        f"Выпавшие карты по 12 домам:\n{cards_summary}\n\n"
        f"Дополнительные карты в узлах внимания:\n" + ("\n".join(extra_notes) or "нет") + "\n\n"
        f"Предыдущие уточняющие вопросы в этом раскладе:\n{prev_qa or 'это первый вопрос'}\n\n"
        f"Новый уточняющий вопрос клиента по этому раскладу:\n«{question}»\n\n"
        "ЗАДАЧА:\n"
        "СТРОГО ЗАПРЕЩЕНО здороваться («Привет», «Доброго дня», «Здравствуй» и т.д.) — мы уже в середине диалога, отвечай сразу по сути вопроса.\n"
        "Ответь тепло, глубоко и предметно, опираясь строго на конкретные дома, доп. карты и базовые арканы этого расклада (укажи, какие именно дома дают ответ). Разбери:\n"
        "1) В чём реальная причина или текущий узел по этому вопросу;\n"
        "2) На что обратить внимание и что скорректировать в поведении/фокусе;\n"
        "3) 2–3 конкретных, экологичных шага в реальности."
    )


def build_free_pdf_text(reading: Dict[str, Any]) -> str:
    stages = reading.get("stage_texts") or {}
    stage_order = [
        "Этап 1 (Дома 1–3)",
        "Этап 2 (Дома 4–6)",
        "Этап 3 (Дома 7–9)",
        "Этап 4 (Дома 10–12)",
        "Этап 5А (Главное и сферы)",
        "Этап 5Б (Общая картина)",
    ]
    blocks: List[str] = []
    for key in stage_order:
        val = stages.get(key, "").strip()
        if val:
            if key == "Этап 5А (Главное и сферы)":
                blocks.append("ИТОГИ И СВОДКА ПО 5 СФЕРАМ ЖИЗНИ\n\n" + val)
            elif key == "Этап 5Б (Общая картина)":
                blocks.append("ОБЩАЯ КАРТИНА И НАСТРОЙ ПЕРИОДА\n\n" + val)
            else:
                blocks.append(val)

    qa_list = reading.get("qa") or []
    if qa_list:
        qa_lines = ["ОТВЕТЫ НА ТВОИ ЛИЧНЫЕ ВОПРОСЫ"]
        for idx, item in enumerate(qa_list, start=1):
            qa_lines.append(f"\nВопрос {idx}: {item['q']}\nОтвет: {item['a']}")
        blocks.append("\n".join(qa_lines))

    return "\n\n".join(blocks)
class BookPDF(FPDF):
    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_font("CustomSans", size=8)
        self.set_text_color(140, 125, 110)
        self.cell(0, 6, "ПЕРСОНАЛЬНАЯ АСТРО-ТАРО КНИГА • 12 ДОМОВ", align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(220, 210, 195)
        self.line(self.l_margin, self.get_y() + 1, self.w - self.r_margin, self.get_y() + 1)
        self.ln(5)

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("CustomSans", size=8)
        self.set_text_color(140, 125, 110)
        self.cell(0, 6, f"— {self.page_no()} —", align="C")


ZODIAC_GLYPHS = {
    "Овен": "♈", "Телец": "♉", "Близнецы": "♊", "Рак": "♋",
    "Лев": "♌", "Дева": "♍", "Весы": "♎", "Скорпион": "♏",
    "Стрелец": "♐", "Козерог": "♑", "Водолей": "♒", "Рыбы": "♓",
}


def draw_ornament_divider(pdf: FPDF) -> None:
    y = pdf.get_y()
    cx = pdf.w / 2
    pdf.set_draw_color(210, 185, 145)
    pdf.set_line_width(0.35)
    pdf.line(pdf.l_margin, y, cx - 6, y)
    pdf.line(cx + 6, y, pdf.w - pdf.r_margin, y)
    pdf.set_fill_color(195, 160, 110)
    pdf.polygon([(cx, y - 1.6), (cx + 2.2, y), (cx, y + 1.6), (cx - 2.2, y)], style="F")


def generate_pdf_bytes(user: Dict[str, Any], reading: Dict[str, Any], full_text: str) -> bytes:
    user = get_reading_subject(user, reading)
    clean_zodiac = re.sub(r"[^\w\sа-яА-ЯёЁ-]", "", user["zodiac"]).strip()
    glyph = ZODIAC_GLYPHS.get(clean_zodiac, "✦")
    clean_body = re.sub(r"[^\w\s.,!?:;()%«»—–\-\"'•/\nа-яА-ЯёЁ]", "", full_text.replace("/", " / "))

    pdf = BookPDF()
    pdf.set_margins(left=22, top=20, right=22)
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()

    base_dir = os.path.dirname(os.path.abspath(__file__))
    font_path = os.path.join(base_dir, "DejaVuSans.ttf")
    pdf.add_font("CustomSans", "", font_path)
    pdf.add_font("CustomSans", "B", font_path)

    raw_query = str(reading.get("period_or_query", ""))
    query_display = raw_query[:145].rstrip() + "..." if len(raw_query) > 145 else raw_query
    query_text = f"Запрос и период: {query_display}"
    pdf.set_font("CustomSans", size=9.5)
    inner_w = pdf.epw - 14
    approx_lines = max(1, (len(query_text) // 62) + 1)
    box_h = 34 + (approx_lines - 1) * 5.5

    start_y = pdf.get_y()
    pdf.set_fill_color(250, 246, 240)
    pdf.set_draw_color(195, 160, 110)
    pdf.set_line_width(0.5)
    pdf.rect(pdf.l_margin, start_y, pdf.epw, box_h, style="DF")
    pdf.set_line_width(0.2)
    pdf.rect(pdf.l_margin + 1.5, start_y + 1.5, pdf.epw - 3, box_h - 3, style="D")

    cx = pdf.w / 2
    pdf.set_fill_color(255, 252, 247)
    pdf.set_draw_color(195, 160, 110)
    pdf.circle(cx, start_y + 8.5, 5.2, style="DF")
    pdf.set_xy(cx - 5, start_y + 5.2)
    pdf.set_font("CustomSans", size=12)
    pdf.set_text_color(145, 95, 50)
    pdf.cell(10, 6.5, "✦", align="C")

    pdf.set_xy(pdf.l_margin + 7, start_y + 15.5)
    pdf.set_font("CustomSans", "B", size=13)
    pdf.set_text_color(65, 45, 35)
    pdf.cell(inner_w, 7, "ПЕРСОНАЛЬНЫЙ АСТРО-ТАРО РАЗБОР: 12 ДОМОВ", align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.set_x(pdf.l_margin + 7)
    pdf.set_font("CustomSans", size=10)
    pdf.set_text_color(95, 75, 60)
    pdf.cell(inner_w, 5.5, f"Для кого: {user['display_name']} ({clean_zodiac})", align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.set_x(pdf.l_margin + 7)
    pdf.set_font("CustomSans", size=9.2)
    pdf.multi_cell(inner_w, 5, query_text, align="C")
    pdf.set_y(start_y + box_h + 7)

    pdf.set_font("CustomSans", "B", size=11)
    pdf.set_text_color(65, 45, 35)
    pdf.cell(0, 7, "КАРТА ВЫПАВШИХ АРКАНОВ ПО ДОМАМ", new_x="LMARGIN", new_y="NEXT")
    draw_ornament_divider(pdf)
    pdf.ln(4)

    for idx_h, h in enumerate(reading["spread"]["houses"]):
        c = h["card"]
        is_prob = h["house"] in reading["spread"]["problem_house_nums"]
        mark = "  [Узел внимания]" if is_prob else ""
        sphere = h["house_meta"]["name"].split("—")[1].strip()
        pdf.set_x(pdf.l_margin)
        if idx_h % 2 == 0:
            pdf.set_fill_color(248, 245, 241)
        else:
            pdf.set_fill_color(255, 255, 255)
        pdf.set_font("CustomSans", "B" if is_prob else "", size=9.5)
        pdf.set_text_color(145, 55, 45) if is_prob else pdf.set_text_color(45, 45, 45)
        pdf.cell(pdf.epw, 6.2, f"  Дом {h['house']} ({sphere}): {c['name']} ({c['pos_label']}){mark}", fill=True, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(8)
    section_titles = (
        "ОБЩИЙ СЮЖЕТ ПЕРИОДА",
        "ИТОГИ И СВОДКА ПО 5 СФЕРАМ ЖИЗНИ",
        "ОБЩАЯ КАРТИНА И НАСТРОЙ ПЕРИОДА",
        "ОТВЕТЫ НА ТВОИ ЛИЧНЫЕ ВОПРОСЫ",
        "ПРИМЕР ОФОРМЛЕНИЯ ВАШЕЙ ИМЕННОЙ КНИГИ ПО 12 ДОМАМ",
    )

    for para in clean_body.split("\n"):
        line = para.strip()
        if not line:
            pdf.ln(3.5)
            continue
        if line.startswith("РАСКЛАД «12 ДОМОВ»") or line.startswith("Для кого:") or line.startswith("Период и запрос:") or line.startswith("———"):
            continue

        pdf.set_x(pdf.l_margin)
        if line.startswith("ДОМ ") and ":" in line:
            pdf.ln(5)
            draw_ornament_divider(pdf)
            pdf.ln(3.5)
            pdf.set_font("CustomSans", "B", size=11)
            pdf.set_text_color(115, 65, 35)
            pdf.multi_cell(pdf.epw, 6.5, f"✦ {line}")
            pdf.ln(1.5)
        elif line in section_titles or line.startswith("Вопрос "):
            if pdf.get_y() > pdf.h - 55:
                pdf.add_page()
            pdf.ln(6)
            pdf.set_fill_color(246, 240, 232)
            pdf.set_font("CustomSans", "B", size=11.5)
            pdf.set_text_color(75, 45, 30)
            pdf.multi_cell(pdf.epw, 7.5, f"  {line}", fill=True)
            pdf.ln(2.5)
        elif line.startswith("Практический шаг:"):
            pdf.ln(2.5)
            pdf.set_fill_color(242, 247, 243)
            pdf.set_draw_color(165, 195, 175)
            pdf.set_font("CustomSans", "B", size=9.8)
            pdf.set_text_color(45, 85, 60)
            pdf.multi_cell(pdf.epw, 6.2, f"  ➜ {line}", border="L", fill=True)
            pdf.ln(2.5)
        elif line.startswith("Ответ:"):
            pdf.ln(2)
            pdf.set_font("CustomSans", "B", size=10)
            pdf.set_text_color(55, 85, 65)
            pdf.multi_cell(pdf.epw, 6, line)
            pdf.ln(1.5)
        elif "Причина затыка:" in line:
            pdf.ln(2)
            pdf.set_font("CustomSans", "B", size=10)
            pdf.set_text_color(120, 45, 55)
            pdf.multi_cell(pdf.epw, 6, line)
            pdf.ln(1.5)
        else:
            pdf.set_font("CustomSans", size=10)
            pdf.set_text_color(38, 38, 42)
            pdf.multi_cell(pdf.epw, 6.2, line)

    pdf.ln(8)
    draw_ornament_divider(pdf)
    pdf.ln(4)
    pdf.set_font("CustomSans", "B", size=9)
    pdf.set_text_color(95, 75, 60)
    pdf.set_x(pdf.l_margin)
    pdf.cell(0, 5, "Мастерская осознанного Таро и авторских ловцов снов  |  vetkasnov.ru", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("CustomSans", size=8.5)
    pdf.set_text_color(120, 115, 110)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(
        pdf.epw,
        4.8,
        "Разбор сформирован ИИ по авторским схемам мастерской, носит информационно-развлекательный и рекомендательный характер, "
        "не является гарантией событий и не заменяет консультацию врача, психолога, юриста или финансового советника.",
        align="C",
    )
    return bytes(pdf.output())
def generate_demo_pdf_bytes() -> bytes:
    demo_user = {"display_name": "Алина", "zodiac": "Весы"}
    demo_period = format_period_with_dates("Ближайшие 3 месяца")
    demo_reading = {
        "period_or_query": f"{demo_period} (Образец именной книги)",
        "spread": {
            "problem_house_nums": list((4, 6, 8)),
            "houses": [
                {"house": 1, "house_meta": HOUSES_META[1], "card": {"name": "XIX Солнце", "pos_label": "прямая"}},
                {"house": 2, "house_meta": HOUSES_META[2], "card": {"name": "Туз Пентаклей", "pos_label": "прямая"}},
                {"house": 3, "house_meta": HOUSES_META[3], "card": {"name": "Паж Мечей", "pos_label": "прямая"}},
                {"house": 4, "house_meta": HOUSES_META[4], "card": {"name": "IV Император", "pos_label": "перевёрнутая"}},
                {"house": 5, "house_meta": HOUSES_META[5], "card": {"name": "0 Шут", "pos_label": "прямая"}},
                {"house": 6, "house_meta": HOUSES_META[6], "card": {"name": "10 Жезлов", "pos_label": "перевёрнутая"}},
                {"house": 7, "house_meta": HOUSES_META[7], "card": {"name": "VI Влюблённые", "pos_label": "прямая"}},
                {"house": 8, "house_meta": HOUSES_META[8], "card": {"name": "XVIII Луна", "pos_label": "перевёрнутая"}},
                {"house": 9, "house_meta": HOUSES_META[9], "card": {"name": "XVII Звезда", "pos_label": "прямая"}},
                {"house": 10, "house_meta": HOUSES_META[10], "card": {"name": "Король Пентаклей", "pos_label": "прямая"}},
                {"house": 11, "house_meta": HOUSES_META[11], "card": {"name": "3 Кубков", "pos_label": "прямая"}},
                {"house": 12, "house_meta": HOUSES_META[12], "card": {"name": "IX Отшельник", "pos_label": "прямая"}},
            ]
        },
    }
    demo_body = (
        "ДОМ 1: ЛИЧНОСТЬ, ТЕЛО И ПРОЯВЛЕННОСТЬ — XIX СОЛНЦЕ (прямая)\n"
        "В ближайшие три месяца для тебя открывается ясная, тёплая полоса, когда уходит внутренняя скованность и появляется желание заявить о себе. "
        "В теле прибавляется живой энергии, а окружающие считывают твою открытость и искренность с первых минут общения.\n"
        "Практический шаг: выпиши три главные личные цели на ближайший квартал и сделай первый видимый шаг по каждой уже на этой неделе.\n\n"
        "ДОМ 2: ДЕНЬГИ, НАВЫКИ И ЛИЧНЫЙ РЕСУРС — ТУЗ ПЕНТАКЛЕЙ (прямая)\n"
        "В сфере финансов и твёрдых навыков закладывается крепкое зерно нового дохода или выгодного предложения.\n"
        "Практический шаг: пересмотри свои расценки или список услуг и отложи 10 процентов с ближайшего поступления в личный резерв.\n\n"
        "ДОМ 3: ОКРУЖЕНИЕ, ПЕРЕГОВОРЫ И ДВИЖЕНИЕ — ПАЖ МЕЧЕЙ (прямая)\n"
        "Период приносит свежий информационный ветер, новые знакомства и быстрые переговоры.\n"
        "Практический шаг: запиши свои ключевые идеи и предложения на бумаге, чтобы доносить их людям чётко, спокойно и без суеты.\n\n"
        "ДОМ 4: ДОМ, СЕМЬЯ И ВНУТРЕННИЙ ТЫЛ — IV ИМПЕРАТОР (перевёрнутая)\n"
        "Домашняя атмосфера в эти три месяца попросит от тебя больше мягкости и гибкости вместо жёсткого контроля. (Зона особого внимания — вскроем доп. картами в финале).\n"
        "Практический шаг: передай часть бытовых забот близким без контроля результата и создай дома тихий уголок только для своего отдыха.\n\n"
        "ДОМ 5: ЛЮБОВЬ, ТВОРЧЕСТВО И ВКУС К ЖИЗНИ — 0 ШУТ (прямая)\n"
        "Открывается лёгкое, вдохновляющее окно обновления, когда можно позволить себе пробовать новое без страха ошибиться.\n"
        "Практический шаг: выдели время на занятие, которое приносит искреннюю радость без привязки к пользе и деньгам.\n\n"
        "ДОМ 6: ПОВСЕДНЕВНЫЕ ДЕЛА, РЕЖИМ И САМОЧУВСТВИЕ — 10 ЖЕЗЛОВ (перевёрнутая)\n"
        "Карта бережно предупреждает о риске перегрузить себя чужими просьбами и мелкой рутиной. (Зона особого внимания — вскроем доп. картами в финале).\n"
        "Практический шаг: вычеркни из списка дел на эту неделю два необязательных пункта и ложись спать на полчаса раньше.\n\n"
        "ДОМ 7: ПАРТНЁРСТВО, БЛИЗКИЕ СОЮЗЫ И ЛЮДИ НАПРОТИВ — VI ВЛЮБЛЁННЫЕ (прямая)\n"
        "В отношениях наступает время тёплой ясности и выбора сердцем.\n"
        "Практический шаг: проговори с близким человеком или партнёром свои ожидания открыто и спокойно, без намёков.\n\n"
        "ДОМ 8: ПЕРЕМЕНЫ, ГЛУБИНА И ОБЩИЕ РЕСУРСЫ — XVIII ЛУНА (перевёрнутая)\n"
        "Начинает рассеиваться давний туман в вопросах общих финансов и внутренних страхов. (Зона особого внимания — вскроем доп. картами в финале).\n"
        "Практический шаг: наведи порядок в счетах и не принимай финансовых решений на тревоге — дай себе сутки на спокойный расчёт.\n\n"
        "ДОМ 9: МАСШТАБ, СМЫСЛЫ И ДАЛЬНИЕ ГОРИЗОНТЫ — XVII ЗВЕЗДА (прямая)\n"
        "Перед тобой открывается вдохновляющий горизонт обучения, новых поездок и расширения кругозора.\n"
        "Практический шаг: выбери одно обучение или направление роста, которое давно откладывала, и сделай первый шаг к нему.\n\n"
        "ДОМ 10: ГЛАВНАЯ ЦЕЛЬ, РЕЗУЛЬТАТ И ПРИЗНАНИЕ — КОРОЛЬ ПЕНТАКЛЕЙ (прямая)\n"
        "К концу квартала твои последовательные действия складываются в твёрдый, осязаемый результат.\n"
        "Практический шаг: зафиксируй свои главные достижения за месяц и смело показывай результаты своей работы людям.\n\n"
        "ДОМ 11: ЕДИНОМЫШЛЕННИКИ, ОКРУЖЕНИЕ И ПЛАНЫ НА БУДУЩЕЕ — 3 КУБКОВ (прямая)\n"
        "В кругу общения прибавляется тепла, поддержки и людей, с которыми ты на одной волне.\n"
        "Практический шаг: чаще делись своими идеями и успехами с теми, кто искренне рад за тебя.\n\n"
        "ДОМ 12: ПОДСОЗНАНИЕ, ИНТУИЦИЯ И СКРЫТЫЕ ТЕЧЕНИЯ — IX ОТШЕЛЬНИК (прямая)\n"
        "Внутренний мир просит периодической тишины, чтобы переваривать впечатления и слышать голос собственной интуиции.\n"
        "Практический шаг: устраивай себе один день в неделю без лишних новостей и соцсетей для глубокой перезагрузки.\n\n"
        "ИТОГИ И СВОДКА ПО 5 СФЕРАМ ЖИЗНИ\n\n"
        "1) ГДЕ ТОНКО И КАК РАЗРУЛИТЬ:\n"
        "В Доме 4 причина напряжения — привычка контролировать быт в одиночку; мягкий выход — довериться близким.\n"
        "В Доме 6 причина усталости — лишние чужие задачи; мягкий выход — вовремя говорить «нет».\n"
        "В Доме 8 причина тревоги — старые страхи вокруг денег; мягкий выход — опираться на трезвый расчёт.\n\n"
        "2) КОРОТКО ПО 5 СФЕРАМ ЖИЗНИ:\n"
        "- Деньги и база: закладывается крепкий фундамент нового дохода.\n"
        "- Работа и предназначение: время смело проявляться с нуля.\n"
        "- Любовь и близкие: тёплый период открытости и взаимности.\n"
        "- Тело и энергия: высокий жизненный тонус при бережном режиме отдыха.\n"
        "- Окружение и спокойствие: рядом формируется дружелюбный круг единомышленников.\n\n"
        "3) ГЛАВНЫЙ УРОК ПЕРИОДА — XXI МИР:\n"
        "Этот квартал учит собирать все сферы жизни в единую гармоничную систему без надрыва."
    )
    return generate_pdf_bytes(demo_user, demo_reading, demo_body)
def kb_main_menu(unfinished_id: Optional[int] = None) -> InlineKeyboardMarkup:
    rows = []
    if unfinished_id:
        rows.append([InlineKeyboardButton(text="▶️ Продолжить незаконченный расклад", callback_data=f"h12_resume:{unfinished_id}")])
    rows.extend([
        [InlineKeyboardButton(text="🌌 12 домов Таро (от 200 ⭐)", callback_data="menu:12houses")],
        [InlineKeyboardButton(text="🧘 Чакровый аудит (250 ⭐)", callback_data="menu:chakras")],
        [InlineKeyboardButton(text="👀 Посмотреть пример PDF-книги", callback_data="menu:demo_pdf")],
        [InlineKeyboardButton(text="📂 Мои расклады и PDF", callback_data="menu:my_readings")],
        [InlineKeyboardButton(text="🌌 Наша экосистема", callback_data="menu:ecosystem")],
        [InlineKeyboardButton(text="👤 Мой профиль", callback_data="menu:profile")],
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_gender() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="👩 Женский", callback_data="onb_gender:Женский"),
        InlineKeyboardButton(text="👨 Мужской", callback_data="onb_gender:Мужской"),
    ]])


def kb_zodiac() -> InlineKeyboardMarkup:
    rows = []
    for i in range(0, len(ZODIAC_SIGNS), 3):
        rows.append([InlineKeyboardButton(text=sign, callback_data=f"onb_zodiac:{sign}:{el}") for sign, el in ZODIAC_SIGNS[i : i + 3]])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_12_mode(is_admin: bool, has_guest: bool = False) -> InlineKeyboardMarkup:
    tag = "Бесплатно (Админ)" if is_admin else "от 200 ⭐"
    guest_btn = (
        InlineKeyboardButton(text="🔄 Вернуть расклад на себя", callback_data="h12_guest:clear")
        if has_guest
        else InlineKeyboardButton(text="👤 Расклад для другого человека", callback_data="h12_guest:start")
    )
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🗓 Прогноз и тактика на период ({tag})", callback_data="h12_mode:period")],
        [InlineKeyboardButton(text=f"💎 Предназначение и деньги ({tag})", callback_data="h12_mode:purpose")],
        [InlineKeyboardButton(text=f"❤️ Любовь и поиск пары ({tag})", callback_data="h12_mode:love")],
        [InlineKeyboardButton(text=f"🛡 Негатив: развеять страхи ({tag})", callback_data="h12_mode:negativity")],
        [InlineKeyboardButton(text=f"🎯 Своя ситуация ({tag})", callback_data="h12_mode:situation")],
        [guest_btn],
        [InlineKeyboardButton(text="✏️ Изменить мои данные", callback_data="profile:reset")],
        [InlineKeyboardButton(text="🟣 Пополнить ⭐ через Kupikod (Карта / СБП)", url="https://" + "kupikod." + "com" + "/console/telegram")],
        [InlineKeyboardButton(text="⬅️ В главное меню", callback_data="menu:home")],
    ])


def kb_periods(is_admin: bool = False) -> InlineKeyboardMarkup:
    def p_tag(key: str) -> str:
        return "Бесплатно (Админ)" if is_admin else f"{PERIOD_PRICES[key]} ⭐"

    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"⚡ Тактика на 1 месяц — {p_tag('Тактика на 1 месяц')}", callback_data="h12_per:Тактика на 1 месяц")],
        [InlineKeyboardButton(text=f"📆 На 3 месяца — {p_tag('Ближайшие 3 месяца')}", callback_data="h12_per:Ближайшие 3 месяца")],
        [InlineKeyboardButton(text=f"🌗 На полгода — {p_tag('Ближайшие 6 месяцев')}", callback_data="h12_per:Ближайшие 6 месяцев")],
        [InlineKeyboardButton(text=f"🌍 Стратегия на год — {p_tag('Предстоящий год')}", callback_data="h12_per:Предстоящий год")],
        [InlineKeyboardButton(text="⬅️ Назад к выбору темы", callback_data="menu:12houses")],
    ])


def kb_next_stage(reading_id: int, next_step: str, label: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=label, callback_data=f"h12_step:{reading_id}:{next_step}")]])


def kb_final_actions(reading_id: int, q_left: int) -> InlineKeyboardMarkup:
    buttons = []
    if q_left > 0:
        buttons.append([InlineKeyboardButton(text=f"✍️ Задать уточняющий вопрос (осталось {q_left})", callback_data=f"h12_ask:{reading_id}")])
    buttons.append([InlineKeyboardButton(text="📖 Оглавление (перечитать этапы)", callback_data=f"h12_toc:{reading_id}")])
    buttons.append([InlineKeyboardButton(text="📄 Скачать полный расклад в PDF", callback_data=f"h12_pdf:{reading_id}")])
    buttons.append([InlineKeyboardButton(text="💬 Оставить отзыв о раскладе", url=REVIEWS_URL)])
    buttons.append([InlineKeyboardButton(text="🏠 В главное меню", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def split_telegram_text(text: str, limit: int = 3800) -> List[str]:
    if len(text) <= limit:
        return [text]
    parts: List[str] = []
    cur = ""
    for para in text.split("\n\n"):
        if len(cur) + len(para) + 2 <= limit:
            cur = f"{cur}\n\n{para}".strip()
        else:
            if cur:
                parts.append(cur)
            if len(para) <= limit:
                cur = para
            else:
                for i in range(0, len(para), limit):
                    parts.append(para[i : i + limit])
                cur = ""
    if cur:
        parts.append(cur)
    return parts or [text[:limit]]


async def send_or_edit_long(target_msg: Message, text: str, reply_markup: Optional[InlineKeyboardMarkup] = None) -> None:
    chunks = split_telegram_text(text)
    for attempt in range(2):
        try:
            await target_msg.edit_text(chunks[0], reply_markup=reply_markup if len(chunks) == 1 else None)
            break
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 0.5)
    for idx in range(1, len(chunks)):
        await asyncio.sleep(0.35)
        for attempt in range(2):
            try:
                await target_msg.answer(chunks[idx], reply_markup=reply_markup if idx == len(chunks) - 1 else None)
                break
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after + 0.5)
router = Router()


class BotStates(StatesGroup):
    waiting_name = State()
    waiting_guest_name = State()
    waiting_situation = State()
    waiting_question = State()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    uid = message.from_user.id
    user = get_user(uid)
    disclaimer = (
        "\n\n🤖 Все разборы ИИ собирает строго по авторским методикам, трактовкам и многолетним наработкам мастера нашей мастерской.\n"
        "ℹ️ Материалы носят информационно-развлекательный и рекомендательный характер, не являются прогнозом со 100% гарантией "
        "и не заменяют консультацию врача, психолога, юриста или финансового советника."
    )

    parts = (message.text or "").split(maxsplit=1)
    ref_tag = parts[1].strip() if len(parts) > 1 else ""
    if not user or not user.get("gender") or not user.get("display_name") or not user.get("zodiac"):
        upsert_user(uid, username=message.from_user.username, ref_source=ref_tag)
        await message.answer(
            "Привет. Я помогу разложить твой период или сложную жизненную ситуацию по 12 домам Таро — глубоко, тепло, без воды и запугивания.\n\n"
            "Для начала выбери свой пол, чтобы я обращался к тебе правильно и точно считывал роли людей в раскладе:"
            f"{disclaimer}",
            reply_markup=kb_gender(),
        )
        return
    unf = get_last_unfinished_reading(uid)
    await message.answer(
        f"С возвращением, {user['display_name']} ({user['zodiac']}). Выбери формат работы:\n\n"
        "✨ Другие проекты нашей мастерской (кнопка «🌌 Наша экосистема»): ИИ-Нумеролог (@matrix_kod_ai_bot), Таро и Сны (@taro_snov_bot) и ловцы снов (vetkasnov.ru)."
        f"{disclaimer}",
        reply_markup=kb_main_menu(unf["id"] if unf else None),
    )


@router.callback_query(F.data.startswith("onb_gender:"))
async def cb_onb_gender(call: CallbackQuery, state: FSMContext) -> None:
    gender = call.data.split(":", 1)[1]
    upsert_user(call.from_user.id, username=call.from_user.username, gender=gender)
    tg_name = call.from_user.first_name or "Друг"
    await state.set_state(BotStates.waiting_name)
    await call.message.edit_text(
        f"Записал. Как мне лучше к тебе обращаться?\n\nНапиши имя сообщением или нажми кнопку ниже, чтобы оставить «{tg_name}»:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f"Оставить «{tg_name}»", callback_data=f"onb_name:{tg_name}")]]),
    )


@router.callback_query(F.data.startswith("onb_name:"))
async def cb_onb_name_btn(call: CallbackQuery, state: FSMContext) -> None:
    name = call.data.split(":", 1)[1]
    upsert_user(call.from_user.id, display_name=name)
    await state.clear()
    await call.message.edit_text(f"Приятно познакомиться, {name}. Теперь выбери свой знак зодиака — он нужен для точной сверки стихий в раскладе:", reply_markup=kb_zodiac())


@router.message(BotStates.waiting_name)
async def msg_onb_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()[:30]
    if not name:
        await message.answer("Напиши, пожалуйста, имя текстом.")
        return
    upsert_user(message.from_user.id, display_name=name)
    await state.clear()
    await message.answer(f"Приятно познакомиться, {name}. Теперь выбери свой знак зодиака:", reply_markup=kb_zodiac())


@router.callback_query(F.data.startswith("onb_zodiac:"))
async def cb_onb_zodiac(call: CallbackQuery) -> None:
    _, sign, el = call.data.split(":")
    upsert_user(call.from_user.id, zodiac=sign, zodiac_element=el)
    user = get_user(call.from_user.id)
    unf = get_last_unfinished_reading(call.from_user.id)
    await call.message.edit_text(f"Профиль готов: {user['display_name']}, {user['gender']}, {sign}.\n\nВыбери нужный расклад:", reply_markup=kb_main_menu(unf["id"] if unf else None))


@router.callback_query(F.data == "menu:home")
async def cb_menu_home(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    uid = call.from_user.id
    user = get_user(uid)
    name = user["display_name"] if user else "Друг"
    unf = get_last_unfinished_reading(uid)
    await call.message.edit_text(f"{name}, выбери раздел:", reply_markup=kb_main_menu(unf["id"] if unf else None))


@router.callback_query(F.data == "menu:profile")
async def cb_menu_profile(call: CallbackQuery) -> None:
    user = get_user(call.from_user.id)
    if not user:
        await call.answer("Нажми /start для настройки профиля", show_alert=True)
        return
    await call.message.edit_text(
        f"👤 Твой профиль:\nИмя: {user['display_name']}\nПол: {user['gender']}\nЗнак зодиака: {user['zodiac']} ({user['zodiac_element']})",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✏️ Изменить данные", callback_data="profile:reset")],
            [InlineKeyboardButton(text="⬅️ В главное меню", callback_data="menu:home")],
        ]),
    )


@router.callback_query(F.data == "profile:reset")
async def cb_profile_reset(call: CallbackQuery) -> None:
    await call.message.edit_text("Выбери пол гадающего:", reply_markup=kb_gender())
@router.callback_query(F.data == "menu:ecosystem")
async def cb_menu_ecosystem(call: CallbackQuery) -> None:
    share_txt = quote("🌌 Попробуй Большой расклад: 12 домов Таро — глубокий разбор всех сфер жизни с именной PDF-книгой!")
    share_url = "https://" + "t." + "me/share/url?url=" + quote(SELF_BOT_URL) + "&text=" + share_txt
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔢 ИИ-Нумеролог (Матрица и Квадрат)", url=MATRIX_BOT_URL)],
        [InlineKeyboardButton(text="🔮 Таро и Сны с ИИ (расклады и сны)", url=TARO_BOT_URL)],
        [InlineKeyboardButton(text="🕸 Авторские ловцы снов (мастерская)", url=DREAMCATCHERS_URL)],
        [InlineKeyboardButton(text="📲 Поделиться ботом с другом", url=share_url)],
        [InlineKeyboardButton(text="⬅️ В главное меню", callback_data="menu:home")],
    ])


    await call.message.edit_text(
        "🌌 ЕДИНАЯ ЭКОСИСТЕМА РАЗБОРОВ И МАСТЕРСКАЯ\n\n"
        "Мы создали пространство, где каждая задача закрывается своим точным инструментом:\n\n"
        "• 🌌 Большой расклад: 12 домов и Чакровый аудит (ты сейчас здесь) — глубокий астро-таро срез на период, любовь, деньги, 7 чакр или сложную ситуацию с доп. картами, 2 личными вопросами и PDF-книгой;\n"
        "• 🔢 ИИ-Нумеролог (@matrix_kod_ai_bot) — глубокая карта личности по дате рождения (1-й портрет + Квадрат Пифагора бесплатно), совместимость пары, дети и бизнес;\n"
        "• 🔮 Таро и Сны с ИИ (@taro_snov_bot) — быстрые расклады на ситуации и двухшаговое толкование снов (1-й сон бесплатно);\n"
        "• 🕸 Авторские ловцы снов (vetkasnov.ru) — ручная работа на лесных ветках с камнями и перьями для спокойного сна 👇",
        reply_markup=kb,
    )


@router.callback_query(F.data == "menu:demo_pdf")
async def cb_demo_pdf(call: CallbackQuery) -> None:
    await call.answer("Готовлю образец именной книги...")
    pdf_bytes = await asyncio.to_thread(generate_demo_pdf_bytes)
    doc = BufferedInputFile(pdf_bytes, filename="Primer_Knigi_12_Domov.pdf")
    await call.message.answer_document(
        document=doc,
        caption="👀 Вот так аккуратно оформляется твоя личная PDF-книга после расклада — все 12 домов, разбор узлов внимания и ответы на твои вопросы в одном файле.",
    )


@router.callback_query(F.data.startswith("h12_toc:"))
async def cb_12_toc(call: CallbackQuery) -> None:
    reading_id = int(call.data.split(":")[1])
    reading = get_reading(reading_id)
    if not reading or reading["user_id"] != call.from_user.id:
        await call.answer("Расклад не найден.", show_alert=True)
        return
    stages = reading.get("stage_texts") or {}
    stage_buttons = [
        ("Этап 1 (Дома 1–3)", "s1"),
        ("Этап 2 (Дома 4–6)", "s2"),
        ("Этап 3 (Дома 7–9)", "s3"),
        ("Этап 4 (Дома 10–12)", "s4"),
        ("Этап 5А (Главное и сферы)", "s5a"),
        ("Этап 5Б (Общая картина)", "s5b"),
    ]
    rows = []
    for title, code in stage_buttons:
        if title in stages:
            rows.append([InlineKeyboardButton(text=f"📄 {title}", callback_data=f"h12_view:{reading_id}:{code}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад к итогам расклада", callback_data=f"h12_open:{reading_id}")])
    await call.message.edit_text("📖 Выбери любой этап расклада, чтобы перечитать его прямо здесь:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("h12_view:"))
async def cb_12_view_saved_stage(call: CallbackQuery) -> None:
    _, rid_str, code = call.data.split(":")
    reading_id = int(rid_str)
    reading = get_reading(reading_id)
    if not reading or reading["user_id"] != call.from_user.id:
        await call.answer("Расклад не найден.", show_alert=True)
        return
    code_map = {
        "s1": "Этап 1 (Дома 1–3)",
        "s2": "Этап 2 (Дома 4–6)",
        "s3": "Этап 3 (Дома 7–9)",
        "s4": "Этап 4 (Дома 10–12)",
        "s5a": "Этап 5А (Главное и сферы)",
        "s5b": "Этап 5Б (Общая картина)",
    }
    text = (reading.get("stage_texts") or {}).get(code_map.get(code, ""), "Этот блок ещё не открыт.")
    back_kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📖 Вернуться к оглавлению", callback_data=f"h12_toc:{reading_id}")]])
    await send_or_edit_long(call.message, text, reply_markup=back_kb)


@router.callback_query(F.data == "menu:my_readings")
async def cb_my_readings(call: CallbackQuery) -> None:
    items = get_user_readings(call.from_user.id, limit=7)
    if not items:
        await call.message.edit_text(
            "У тебя пока нет сохранённых раскладов. Нажми «12 домов Таро» или «Чакровый аудит», чтобы сделать первый разбор.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ В главное меню", callback_data="menu:home")]]),
        )
        return
    buttons = []
    for it in items:
        who = f" ({it['target_name']})" if it.get("target_name") else ""
        icon = "🧘" if it.get("reading_type") == "chakras" else "🌌"
        status = "✅" if it["is_done"] else "⏳"
        short_q = it["period_or_query"][:25]
        buttons.append([InlineKeyboardButton(text=f"{status}{icon} #{it['id']}{who}: {short_q}", callback_data=f"h12_open:{it['id']}")])
    buttons.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data="menu:home")])
    await call.message.edit_text("📂 Твои последние расклады (нажми, чтобы открыть или скачать PDF):", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))


@router.callback_query(F.data.startswith("h12_open:"))
async def cb_open_saved_reading(call: CallbackQuery) -> None:
    reading_id = int(call.data.split(":")[1])
    reading = get_reading(reading_id)
    if not reading or reading["user_id"] != call.from_user.id:
        await call.answer("Расклад не найден.", show_alert=True)
        return
    if reading.get("reading_type") == "chakras":
        if "Этап 3 (Финал и сказка)" not in reading["stage_texts"]:
            await cb_12_resume(call)
            return
        who = f" (для: {reading['target_name']})" if reading.get("target_name") else ""
        await call.message.edit_text(
            f"🧘 Чакровый аудит #{reading_id}{who}\nФормат: {reading['period_or_query']}\nОсталось вопросов: {reading['questions_left']}",
            reply_markup=kb_chakra_final(reading_id, reading["questions_left"]),
        )
        return

    if "Этап 5Б (Общая картина)" not in reading["stage_texts"]:
        await cb_12_resume(call)
        return
    who = f" (для: {reading['target_name']})" if reading.get("target_name") else ""
    await call.message.edit_text(
        f"🌌 Расклад #{reading_id}{who}\n"
        f"Запрос: {reading['period_or_query']}\n"
        f"Осталось уточняющих вопросов: {reading['questions_left']}",
        reply_markup=kb_final_actions(reading_id, reading["questions_left"]),
    )
async def render_12houses_menu(target_msg: Message, user_id: int, state: FSMContext, edit: bool = True) -> None:
    is_admin = user_id in ADMIN_IDS
    user = get_user(user_id)
    data = await state.get_data()
    guest = data.get("guest_profile")
    if guest:
        who = f"{guest['display_name']}, {guest['gender']}, {guest['zodiac']} (другой человек)"
    else:
        who = f"{user['display_name']}, {user['gender']}, {user['zodiac']}" if user else "не указан"
    text = (
        f"🌌 Большой 12-домный расклад Таро\n"
        f"Гадаем на: {who}\n\n"
        "Что входит в работу (по глубине заменяет полноценную часовую консультацию):\n"
        "• Пошаговый разбор всех 12 домов по этажам жизни — открывается удобными частями, чтобы не утонуть в тексте;\n"
        "• Дополнительные карты в самые напряжённые узлы (причина затыка и мягкий выход);\n"
        "• Сводка по 5 сферам, зона опоры и главный урок периода;\n"
        "• До 2 персональных уточняющих вопросов по раскладу;\n"
        "• Готовая именная PDF-книга, где всё собрано воедино на память.\n\n"
        "🐣 Как пополнить ⭐ за 30 секунд без регистрации: скопируй свой ник в Telegram (без @) → нажми «🟣 Пополнить ⭐ через Kupikod» ниже и оплати картой РФ или СБП (мы не являемся владельцами сторонних площадок и не несём ответственности за их работу).\n\n"
        "Выбери тему расклада:"
    )
    kb = kb_12_mode(is_admin, has_guest=bool(guest))
    if edit:
        await target_msg.edit_text(text, reply_markup=kb)
    else:
        await target_msg.answer(text, reply_markup=kb)


@router.callback_query(F.data == "menu:12houses")
async def cb_12houses_intro(call: CallbackQuery, state: FSMContext) -> None:
    await render_12houses_menu(call.message, call.from_user.id, state, edit=True)


@router.callback_query(F.data.startswith("h12_guest:"))
async def cb_12_guest(call: CallbackQuery, state: FSMContext) -> None:
    action = call.data.split(":", 1)[1]
    if action == "clear":
        await state.update_data(guest_profile=None)
        await render_12houses_menu(call.message, call.from_user.id, state, edit=True)
        return
    await call.message.edit_text(
        "👤 Расклад для другого человека (твой основной профиль останется без изменений).\n\n"
        "Выбери пол человека, на которого делаем расклад:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="👩 Женский", callback_data="guest_gender:Женский"),
                InlineKeyboardButton(text="👨 Мужской", callback_data="guest_gender:Мужской"),
            ],
            [InlineKeyboardButton(text="⬅️ Отмена", callback_data="menu:12houses")],
        ]),
    )


@router.callback_query(F.data.startswith("guest_gender:"))
async def cb_guest_gender(call: CallbackQuery, state: FSMContext) -> None:
    gender = call.data.split(":", 1)[1]
    await state.update_data(temp_guest_gender=gender)
    await state.set_state(BotStates.waiting_guest_name)
    await call.message.edit_text("✍️ Напиши имя человека, для которого делаем расклад:")


@router.message(BotStates.waiting_guest_name)
async def msg_guest_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()[:30]
    if not name:
        await message.answer("Напиши, пожалуйста, имя текстом.")
        return
    await state.update_data(temp_guest_name=name)
    await state.set_state(None)
    rows = []
    for i in range(0, len(ZODIAC_SIGNS), 3):
        rows.append([
            InlineKeyboardButton(text=sign, callback_data=f"guest_zodiac:{sign}:{el}")
            for sign, el in ZODIAC_SIGNS[i : i + 3]
        ])
    await message.answer(f"Выбери знак зодиака для {name}:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("guest_zodiac:"))
async def cb_guest_zodiac(call: CallbackQuery, state: FSMContext) -> None:
    _, sign, el = call.data.split(":")
    data = await state.get_data()
    guest_profile = {
        "display_name": data.get("temp_guest_name", "Гость"),
        "gender": data.get("temp_guest_gender", "Женский"),
        "zodiac": sign,
        "zodiac_element": el,
    }
    await state.update_data(guest_profile=guest_profile)
    await render_12houses_menu(call.message, call.from_user.id, state, edit=True)
    
@router.callback_query(F.data.startswith("h12_resume:"))
async def cb_12_resume(call: CallbackQuery) -> None:
    reading_id = int(call.data.split(":")[1])
    reading = get_reading(reading_id)
    if not reading:
        await call.answer("Расклад не найден.", show_alert=True)
        return
    if reading.get("reading_type") == "chakras":
        stages = reading["stage_texts"]
        if "Этап 1 (Нижний контур 1–3)" not in stages:
            kb = kb_chakra_next(reading_id, "s1", "➡️ Открыть Нижний контур (чакры 1–3)")
        elif "Этап 2 (Верхний контур 4–7)" not in stages:
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="➡️ Открыть Верхний контур (чакры 4–7)", callback_data=f"chk_step:{reading_id}:s2")],
                [InlineKeyboardButton(text="📄 Перечитать Нижний контур (чакры 1–3)", callback_data=f"chk_view:{reading_id}:c1")],
            ])
        else:
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✨ Открыть Финал: Узлы, практики и мини-сказку", callback_data=f"chk_step:{reading_id}:s3")],
                [InlineKeyboardButton(text="📖 Перечитать готовые этапы (1–2)", callback_data=f"chk_toc:{reading_id}")],
            ])
        await call.message.edit_text(
            f"Возвращаемся к твоему Чакровому аудиту («{reading['period_or_query']}»). Выбери действие:",
            reply_markup=kb,
        )
        return
    stages = reading["stage_texts"]

    if "Этап 1 (Дома 1–3)" not in stages:
        next_step, label = "s1", "➡️ Открыть Этап 1 (Дома 1–3)"
    elif "Этап 2 (Дома 4–6)" not in stages:
        next_step, label = "s2", "➡️ Открыть Этап 2 (Дома 4–6)"
    elif "Этап 3 (Дома 7–9)" not in stages:
        next_step, label = "s3", "➡️ Открыть Этап 3 (Дома 7–9)"
    elif "Этап 4 (Дома 10–12)" not in stages:
        next_step, label = "s4", "➡️ Открыть Этап 4 (Дома 10–12)"
    else:
        next_step, label = "s5", "✨ Открыть Финал: Главное по раскладу"
    await call.message.edit_text(
        f"Возвращаемся к твоему раскладу («{reading['period_or_query']}»). Нажми кнопку ниже, чтобы продолжить:",
        reply_markup=kb_next_stage(reading_id, next_step, label),
    )


@router.callback_query(F.data.startswith("h12_mode:"))
async def cb_12_mode(call: CallbackQuery, state: FSMContext) -> None:
    mode = call.data.split(":", 1)[1]
    await state.update_data(selected_mode=mode, custom_situation="")
    await state.set_state(BotStates.waiting_situation)

    prompts_by_mode = {
        "period": "Опиши коротко или подробно свою текущую ситуацию: что сейчас происходит и к какому результату хочешь прийти за этот период?",
        "purpose": "Опиши коротко или подробно свою точку А по деньгам и делу: чем занимаешься сейчас, в чём главный затык и на какой доход/результат хочешь выйти?",
        "love": "Опиши коротко или подробно свою ситуацию в личной жизни: ты сейчас в паре или в поиске, что беспокоит и чего хочется в отношениях?",
        "negativity": "Опиши коротко или подробно, что тебя тревожит: в чём чувствуешь упадок сил, повторяющиеся сценарии или напряжение с людьми?",
        "situation": "Опиши свою ситуацию одним текстовым сообщением: что сейчас происходит, в чём главный затык и какой результат хочешь получить.",
    }
    prompt_txt = prompts_by_mode.get(mode, prompts_by_mode["situation"])
    kb = None
    if mode != "situation":
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⏭ Пропустить (сделать общий разбор по теме)", callback_data="h12_sit_skip")]
        ])
    await call.message.edit_text(
        f"✍️ {prompt_txt}\n\n"
        "Чем точнее опишешь контекст, тем прицельнее каждый из 12 домов ответит именно на твою задачу.\n"
        "(Голосовые не принимаются — пиши текстом).",
        reply_markup=kb,
    )


@router.callback_query(F.data == "h12_sit_skip")
async def cb_12_sit_skip(call: CallbackQuery, state: FSMContext) -> None:
    is_admin = call.from_user.id in ADMIN_IDS
    await state.update_data(custom_situation="")
    await state.set_state(None)
    await call.message.edit_text(
        "На какой горизонт времени делаем разбор и тактику?\n\n"
        "• ⚡ 1 месяц — быстрые шаги и решения «здесь и сейчас»\n"
        "• 📆 3 месяца — разворот ситуации и корректировка курса\n"
        "• 🌗 Полгода — глубокие сдвиги и перестройка процессов\n"
        "• 🌍 Год — главный вектор и большая карта всего цикла",
        reply_markup=kb_periods(is_admin),
    )


@router.message(BotStates.waiting_situation)
async def msg_12_situation(message: Message, state: FSMContext) -> None:
    if not message.text:
        await message.answer("Пожалуйста, опиши ситуацию текстом (голосовые не обрабатываются).")
        return
    query_text = message.text.strip()[:1200]
    guard_msg = check_safety_guard(query_text)
    if guard_msg:
        await state.clear()
        await message.answer(guard_msg, reply_markup=kb_main_menu())
        return
    is_admin = message.from_user.id in ADMIN_IDS
    await state.update_data(custom_situation=query_text)
    await state.set_state(None)
    await message.answer(
        "На какой горизонт времени делаем разбор и тактику?\n\n"
        "• ⚡ 1 месяц — быстрые шаги и решения «здесь и сейчас»\n"
        "• 📆 3 месяца — разворот ситуации и корректировка курса\n"
        "• 🌗 Полгода — глубокие сдвиги и перестройка процессов\n"
        "• 🌍 Год — главный вектор и большая карта всего цикла",
        reply_markup=kb_periods(is_admin),
    )


@router.callback_query(F.data.startswith("h12_per:"))
async def cb_12_period_chosen(call: CallbackQuery, state: FSMContext) -> None:
    raw_period = call.data.split(":", 1)[1]
    amount = PERIOD_PRICES.get(raw_period, PRICE_12_HOUSES)
    period = format_period_with_dates(raw_period)
    data = await state.get_data()
    mode = data.get("selected_mode", "period")
    sit = data.get("custom_situation", "").strip()
    guest = data.get("guest_profile")
    ctx_suffix = f" | Запрос: {sit}" if sit else ""
    mode_labels = {
        "period": f"Прогноз на период: {period}{ctx_suffix}",
        "purpose": f"Предназначение и деньги | {period}{ctx_suffix}",
        "love": f"Любовь и поиск пары | {period}{ctx_suffix}",
        "negativity": f"Проверка на негатив и опора | {period}{ctx_suffix}",
        "situation": f"Ситуация: {sit} | Горизонт: {period}",
    }
    period_or_query = mode_labels.get(mode, period)
    await initiate_12_payment_or_start(call.message, call.from_user.id, mode, period_or_query, edit=True, guest_profile=guest, amount=amount)
async def initiate_12_payment_or_start(
    target_msg: Message,
    user_id: int,
    mode: str,
    period_or_query: str,
    edit: bool,
    guest_profile: Optional[Dict[str, str]] = None,
    amount: int = PRICE_12_HOUSES,
) -> None:
    if user_id in ADMIN_IDS:
        wait_msg = (
            await target_msg.edit_text("🔮 Тасую колоду и раскладываю 12 домов... Подожди 10–15 секунд.")
            if edit
            else await target_msg.answer("🔮 Тасую колоду и раскладываю 12 домов... Подожди 10–15 секунд.")
        )
        await start_12_reading_execution(wait_msg, user_id, mode, period_or_query, guest_profile=guest_profile)
        return
    order_id = create_pending_order(user_id, mode, period_or_query, guest_profile)
    if edit:
        await target_msg.delete()
    await target_msg.answer_invoice(
        title="Большой 12-домный расклад Таро",
        description="12 домов + доп. карты в проблемные узлы + 2 уточняющих вопроса + PDF-гайд.",
        payload=f"pay_12houses:{order_id}",
        currency="XTR",
        prices=[LabeledPrice(label="12 домов Таро", amount=amount)],
    )


@router.pre_checkout_query()
async def on_pre_checkout(pre_checkout: PreCheckoutQuery) -> None:
    await pre_checkout.answer(ok=True)


NOTIFY_ENABLED = True
NOTIFY_RECIPIENTS = [610828745, 1273001338]


@router.message(F.text == "/notify")
async def cmd_toggle_notify(message: Message) -> None:
    global NOTIFY_ENABLED
    if message.from_user.id not in ADMIN_IDS:
        return
    NOTIFY_ENABLED = not NOTIFY_ENABLED
    status = "включены 🔔" if NOTIFY_ENABLED else "выключены 🔕"
    await message.answer(f"Уведомления об оплатах в «12 Домах» {status}.")


@router.message(F.text == "/stats")
async def cmd_stats(message: Message) -> None:
    if message.from_user.id not in ADMIN_IDS:
        return
    with db_connect() as conn:
        users_cnt = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        readings_cnt = conn.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
        stars_sum = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM payments").fetchone()[0]
        rows = conn.execute(
            "SELECT COALESCE(NULLIF(u.ref_source, ''), 'organic') AS src, "
            "COUNT(DISTINCT u.user_id) AS u_cnt, "
            "COUNT(DISTINCT p.user_id) AS buyers, "
            "COALESCE(SUM(p.amount), 0) AS stars "
            "FROM users u LEFT JOIN payments p ON u.user_id = p.user_id "
            "GROUP BY src ORDER BY stars DESC, u_cnt DESC LIMIT 12"
        ).fetchall()
    src_lines = ["\n📈 ТРАФИК И ОКУПАЕМОСТЬ (ТОП-12):"]
    for src, u_cnt, buyers, stars in rows:
        conv = round((buyers / u_cnt) * 100, 1) if u_cnt else 0.0
        src_lines.append(f"• {src}: {u_cnt} юз. | {buyers} пок. ({conv}%) | {stars} ⭐")

    await message.answer(
        f"📊 Статистика «12 Домов и Чакр»:\n"
        f"• Пользователей в базе: {users_cnt}\n"
        f"• Всего создано раскладов: {readings_cnt}\n"
        f"• Принято оплат: {stars_sum} ⭐"
        + "\n".join(src_lines)
    )


@router.message(F.successful_payment)
async def on_successful_payment(message: Message) -> None:
    uid = message.from_user.id
    sp = message.successful_payment
    charge_id = sp.telegram_payment_charge_id or f"manual_{uid}_{int(datetime.utcnow().timestamp())}"
    payload = sp.invoice_payload or ""

    with db_connect() as conn:
        exists = conn.execute("SELECT 1 FROM payments WHERE charge_id = ?", (charge_id,)).fetchone()
        if exists:
            logger.warning(f"Повторный апдейт платежа {charge_id} от {uid} проигнорирован.")
            return
        conn.execute(
            "INSERT INTO payments (charge_id, user_id, amount, payload, created_at) VALUES (?, ?, ?, ?, ?)",
            (charge_id, uid, sp.total_amount, payload, datetime.utcnow().isoformat()),
        )

    order_data = None
    if ":" in payload:
        try:
            order_id = int(payload.split(":", 1)[1])
            order_data = pop_pending_order(order_id)
        except ValueError:
            pass
    mode, pq, guest_profile = order_data or ("period", "Ближайшие 3 месяца", None)
    if payload.startswith("pay_chakras:"):
        c_mode = mode.replace("chakra_", "") if mode.startswith("chakra_") else "checkup"
        partner_p = (guest_profile or {}).get("partner") if isinstance(guest_profile, dict) else None
        if NOTIFY_ENABLED:
            uname = f"@{message.from_user.username}" if message.from_user.username else str(uid)
            for admin_id in NOTIFY_RECIPIENTS:
                try:
                    await message.bot.send_message(admin_id, f"💰 Оплата Чакрового аудита: {sp.total_amount} ⭐\nКлиент: {uname} (ID: {uid})\nФормат: {pq}")
                except Exception:
                    pass
        wait_msg = await message.answer("✅ Оплата принята! Настраиваюсь на твои центры и собираю Нижний контур (чакры 1–3)...")
        await start_chakra_reading_execution(wait_msg, uid, c_mode, pq, partner_profile=partner_p)
        return

    if NOTIFY_ENABLED:
        uname = f"@{message.from_user.username}" if message.from_user.username else str(uid)
        note_text = (
            f"💰 Оплата в «12 Домах»: {sp.total_amount} ⭐\n"
            f"Клиент: {uname} (ID: {uid})\n"
            f"Запрос: {pq}"
        )
        for admin_id in NOTIFY_RECIPIENTS:
            try:
                await message.bot.send_message(admin_id, note_text)
            except Exception:
                pass
    wait_msg = await message.answer("✅ Оплата принята! Тасую колоду и собираю Первый этап (Дома 1–3)...")
    await start_12_reading_execution(wait_msg, uid, mode, pq, guest_profile=guest_profile)
def format_stage1_header(user: Dict[str, Any], reading: Dict[str, Any]) -> str:
    subject = get_reading_subject(user, reading)
    return (
        f"🌌 РАСКЛАД «12 ДОМОВ»\n"
        f"Для кого: {subject['display_name']} ({subject['zodiac']})\n"
        f"Период и запрос: {reading['period_or_query']}\n"
        f"{'—' * 24}\n\n"
    )


ACTIVE_STEPS: set[Tuple[int, str]] = set()


async def start_12_reading_execution(
    status_msg: Message,
    user_id: int,
    mode: str,
    period_or_query: str,
    guest_profile: Optional[Dict[str, str]] = None,
) -> None:
    user = get_user(user_id)
    spread = draw_12_houses_spread(mode)
    reading_id = create_reading(user_id, "12houses", mode, period_or_query, spread, target_profile=guest_profile)
    reading = get_reading(reading_id)
    prompt = build_houses_stage_prompt(user, reading, [1, 2, 3], "Этап 1. Личный фундамент и ближний круг (Дома 1–3)")
    raw_text = await ask_ai(prompt, max_tokens=2900)
    if raw_text.startswith("Сейчас связь с потоком карт временно прервалась"):
        await send_or_edit_long(status_msg, raw_text, reply_markup=kb_next_stage(reading_id, "s1", "🔄 Попробовать ещё раз"))
        return
    text = format_stage1_header(user, reading) + raw_text
    save_stage_text(reading_id, "Этап 1 (Дома 1–3)", text)
    await send_or_edit_long(status_msg, text, reply_markup=kb_next_stage(reading_id, "s2", "➡️ Открыть Этап 2 (Дома 4–6)"))


@router.callback_query(F.data.startswith("h12_step:"))
async def cb_12_next_step(call: CallbackQuery) -> None:
    _, rid_str, step = call.data.split(":")
    reading_id = int(rid_str)
    lock_key = (reading_id, step)
    if lock_key in ACTIVE_STEPS:
        await call.answer("Этот блок уже собирается, подожди пару секунд...")
        return
    reading = get_reading(reading_id)
    user = get_user(call.from_user.id)
    if not reading or not user:
        await call.answer("Расклад не найден.", show_alert=True)
        return
    ACTIVE_STEPS.add(lock_key)
    try:
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        wait_msg = await call.message.answer("⏳ Собираю следующий блок расклада...")
        err_prefix = "Сейчас связь с потоком карт временно прервалась"

        if step == "s1":
            raw_text = await ask_ai(build_houses_stage_prompt(user, reading, [1, 2, 3], "Этап 1. Личный фундамент и ближний круг (Дома 1–3)"), max_tokens=2900)
            if raw_text.startswith(err_prefix):
                await send_or_edit_long(wait_msg, raw_text, reply_markup=kb_next_stage(reading_id, "s1", "🔄 Попробовать ещё раз"))
                return
            text = format_stage1_header(user, reading) + raw_text
            save_stage_text(reading_id, "Этап 1 (Дома 1–3)", text)
            await send_or_edit_long(wait_msg, text, reply_markup=kb_next_stage(reading_id, "s2", "➡️ Открыть Этап 2 (Дома 4–6)"))
        elif step == "s2":
            text = await ask_ai(build_houses_stage_prompt(user, reading, [4, 5, 6], "Этап 2. Семья, любовь и рабочий ритм (Дома 4–6)"), max_tokens=2900)
            if text.startswith(err_prefix):
                await send_or_edit_long(wait_msg, text, reply_markup=kb_next_stage(reading_id, "s2", "🔄 Попробовать ещё раз"))
                return
            save_stage_text(reading_id, "Этап 2 (Дома 4–6)", text)
            await send_or_edit_long(wait_msg, text, reply_markup=kb_next_stage(reading_id, "s3", "➡️ Открыть Этап 3 (Дома 7–9)"))
        elif step == "s3":
            text = await ask_ai(build_houses_stage_prompt(user, reading, [7, 8, 9], "Этап 3. Партнёрство, кризисы и масштаб (Дома 7–9)"), max_tokens=2900)
            if text.startswith(err_prefix):
                await send_or_edit_long(wait_msg, text, reply_markup=kb_next_stage(reading_id, "s3", "🔄 Попробовать ещё раз"))
                return
            save_stage_text(reading_id, "Этап 3 (Дома 7–9)", text)
            await send_or_edit_long(wait_msg, text, reply_markup=kb_next_stage(reading_id, "s4", "➡️ Открыть Этап 4 (Дома 10–12)"))
        elif step == "s4":
            text = await ask_ai(build_houses_stage_prompt(user, reading, [10, 11, 12], "Этап 4. Карьера, планы и подсознание (Дома 10–12)"), max_tokens=2900)
            if text.startswith(err_prefix):
                await send_or_edit_long(wait_msg, text, reply_markup=kb_next_stage(reading_id, "s4", "🔄 Попробовать ещё раз"))
                return
            save_stage_text(reading_id, "Этап 4 (Дома 10–12)", text)
            await send_or_edit_long(wait_msg, text, reply_markup=kb_next_stage(reading_id, "s5", "✨ Открыть Финал: Главное по раскладу"))
        elif step == "s5":
            text_5a = await ask_ai(build_stage_5a_prompt(user, reading), max_tokens=2800)
            if text_5a.startswith(err_prefix):
                await send_or_edit_long(wait_msg, text_5a, reply_markup=kb_next_stage(reading_id, "s5", "🔄 Попробовать ещё раз"))
                return
            save_stage_text(reading_id, "Этап 5А (Главное и сферы)", text_5a)
            await send_or_edit_long(wait_msg, text_5a)

            wait_5b = await call.message.answer("🧭 Собираю общую картину и настрой периода...")
            reading = get_reading(reading_id)
            text_5b = await ask_ai(build_stage_5b_prompt(user, reading), max_tokens=2100)
            if text_5b.startswith(err_prefix):
                await send_or_edit_long(wait_5b, text_5b, reply_markup=kb_next_stage(reading_id, "s5", "🔄 Дособрать общую картину"))
                return
            save_stage_text(reading_id, "Этап 5Б (Общая картина)", text_5b)
            await send_or_edit_long(wait_5b, text_5b)

            await call.message.answer(
                "Расклад по всем 12 домам завершён. У тебя есть 2 персональных уточняющих вопроса по этой карте — мы можем разобрать любую сферу глубже или проверить конкретный шаг.\n\n"
                "Примеры, о чём можно спросить:\n"
                "— Что конкретно сделать, чтобы встретить своего человека и не наступить на старые грабли?\n"
                "— Где лежит главный рычаг для роста финансов и на чём я сейчас теряю ресурс?\n"
                "— Как бережно наладить контакт с партнёром или закрыть прошлую историю?\n"
                "— Как пройти самый напряжённый узел этого периода без потерь?\n\n"
                "Если у тебя остались вопросы — сначала нажми кнопку ниже и задай их, чтобы все ответы вошли в твою книгу. А если всё понятно и вопросов нет — сразу жми «Скачать полный расклад в PDF», и я соберу для тебя цельный именной гайд:\n\n"
                "✨ А если захочешь сверку по дате рождения или разобрать сон — заглядывай в @matrix_kod_ai_bot и @taro_snov_bot (там есть бесплатные стартовые разборы).",
                reply_markup=kb_final_actions(reading_id, 2),
            )
    finally:
        ACTIVE_STEPS.discard(lock_key)
@router.callback_query(F.data.startswith("h12_ask:"))
async def cb_12_ask_question(call: CallbackQuery, state: FSMContext) -> None:
    reading_id = int(call.data.split(":")[1])
    reading = get_reading(reading_id)
    if not reading or reading["questions_left"] <= 0:
        await call.answer("Лимит уточняющих вопросов по этому раскладу исчерпан.", show_alert=True)
        return
    await state.set_state(BotStates.waiting_question)
    await state.update_data(reading_id=reading_id)
    await call.message.answer(f"Напиши свой уточняющий вопрос текстом (осталось вопросов: {reading['questions_left']}):")


@router.message(BotStates.waiting_question)
async def msg_12_question_answer(message: Message, state: FSMContext) -> None:
    if not message.text:
        await message.answer("Напиши вопрос текстом, пожалуйста.")
        return
    data = await state.get_data()
    reading_id = data.get("reading_id")
    await state.clear()
    reading = get_reading(reading_id)
    user = get_user(message.from_user.id)
    if not reading or not user or reading["questions_left"] <= 0:
        await message.answer("Этот расклад уже закрыт для вопросов.", reply_markup=kb_main_menu())
        return
    q_text = message.text.strip()[:800]
    guard_msg = check_safety_guard(q_text)
    if guard_msg:
        await message.answer(guard_msg, reply_markup=kb_final_actions(reading_id, reading["questions_left"]))
        return
    wait_msg = await message.answer("🔍 Смотрю по твоим домам и картам...")
    answer_text = await ask_ai(build_qa_prompt(user, reading, q_text), max_tokens=1800)
    if answer_text.startswith("Сейчас связь с потоком карт временно прервалась"):
        await send_or_edit_long(wait_msg, answer_text, reply_markup=kb_final_actions(reading_id, reading["questions_left"]))
        return
    new_left = reading["questions_left"] - 1
    save_qa_entry(reading_id, q_text, answer_text, new_left)
    await send_or_edit_long(wait_msg, answer_text, reply_markup=kb_final_actions(reading_id, new_left))


@router.callback_query(F.data.startswith("h12_pdf:"))
async def cb_12_download_pdf(call: CallbackQuery) -> None:
    reading_id = int(call.data.split(":")[1])
    reading = get_reading(reading_id)
    user = get_user(call.from_user.id)
    if not reading or not user:
        await call.answer("Расклад не найден.", show_alert=True)
        return
    await call.answer("Собираю твой именной PDF-гайд...")
    full_text = build_free_pdf_text(reading)
    pdf_bytes = await asyncio.to_thread(generate_pdf_bytes, user, reading, full_text)
    subject = get_reading_subject(user, reading)
    safe_name = re.sub(r"[^\wа-яА-ЯёЁ_-]", "_", subject["display_name"]).strip("_") or "Client"
    doc = BufferedInputFile(pdf_bytes, filename=f"12_Domov_{safe_name}.pdf")
    await call.message.answer_document(
        document=doc,
        caption="Твой персональный гайд по 12 домам готов. Сохрани его себе, чтобы возвращаться к подсказкам в течение всего периода.",
    )


CHAKRAS_META: Dict[int, Dict[str, str]] = {
    1: {"name": "1-я Чакра • Красный центр (Муладхара)", "short": "1-я Чакра • Красный центр (Муладхара)", "color": "Красный, терракотовый и тёплый бордовый", "element": "Земля", "focus": "физический тонус, базовое выживание, чувство безопасности, деньги на жизнь, светлые и защитные сценарии из детства (0–7 лет)"},
    2: {"name": "2-я Чакра • Оранжевый центр (Свадхистана)", "short": "2-я Чакра • Оранжевый центр (Свадхистана)", "color": "Оранжевый, персиковый и абрикосовый", "element": "Вода", "focus": "телесные удовольствия, чувственность, творческий импульс, эмоции, способность радоваться жизни и расслабляться, женский цикл"},
    3: {"name": "3-я Чакра • Жёлтый центр (Манипура)", "short": "3-я Чакра • Жёлтый центр (Манипура)", "color": "Жёлтый, медовый и тёплый золотистый", "element": "Огонь", "focus": "личная воля, здоровые границы, самооценка, социальная проявленность, умение принимать решения и отстаивать своё место"},
    4: {"name": "4-я Чакра • Зелёный центр (Анахата)", "short": "4-я Чакра • Зелёный центр (Анахата)", "color": "Зелёный, хвойный и нежно-розовый", "element": "Воздух", "focus": "любовь к себе и близким, принятие, способность доверять, эмоциональная открытость, нежность и проживание обид"},
    5: {"name": "5-я Чакра • Голубой центр (Вишудха)", "short": "5-я Чакра • Голубой центр (Вишудха)", "color": "Голубой, небесный и бирюзовый", "element": "Воздух", "focus": "самовыражение, честность в словах, умение говорить «нет» и заявлять о желаниях, творческая реализация через голос и идеи"},
    6: {"name": "6-я Чакра • Индиго / Синий центр (Аджна)", "short": "6-я Чакра • Синий центр (Аджна)", "color": "Глубокий синий и индиго", "element": "Вода", "focus": "ясность мышления, природная интуиция, умение видеть суть без иллюзий, ментальный перегруз или информационный туман"},
    7: {"name": "7-я Чакра • Фиолетовый центр (Сахасрара)", "short": "7-я Чакра • Фиолетовый центр (Сахасрара)", "color": "Фиолетовый, лавандовый и чистый белый", "element": "Огонь", "focus": "большие смыслы, связь с собой и миром, доверие жизни, состояние выгорания или внутреннего потока"},
}

FENGSHUI_POOL: Dict[str, List[str]] = {
    "Земля": [
        "постелить плотный мягкий коврик под ноги у рабочего места или дивана, чтобы тело чувствовало твёрдую опору",
        "пить утренний чай или кофе из тяжёлой устойчивой керамической или глиняной кружки",
        "добавить в зону отдыха низкий устойчивый квадратный пуфик или плед крупной вязки для заземления",
        "поставить на рабочий стол массивную деревянную подставку под телефон или плоский гладкий камень",
        "освободить проход у входной двери от лишней обуви и коробок, чтобы энергия денег и новых дел не спотыкалась на пороге",
    ],
    "Вода": [
        "держать под рукой гладкий стальной термос или термокружку с тёплой водой или чаем — гладкие формы и тепло отлично снимают внутренние зажимы",
        "поставить на стол графин или бутылку с чистой водой и включить настольный увлажнитель воздуха",
        "добавить в интерьер округлые, текучие формы без острых углов — круглую вазу, керамическую пиалу, овальное зеркало или мягкие круглые подушки",
        "для вечернего отдыха в ванной использовать безопасную баночку из плотного матового пластика или дерева с морской солью (никакого стекла в ванной) и тёплый махровый халат",
    ],
    "Огонь": [
        "включить тёплый точечный свет в самом тёмном углу комнаты на пару часов вечером, чтобы разбудить застоявшуюся энергию",
        "поставить в рабочей зоне настольную лампу с тёплым абажуром или зажечь свечу в устойчивом подсвечнике",
        "добавить яркий тёплый акцент на рабочий стол или диван — терракотовый, бордовый или оранжевый блокнот, подушку или коврик",
    ],
    "Воздух": [
        "поставить в комнате металлический лоток для ключей и мелочей у входа или гладкий металлический шар-антистресс на стол — чёткие гладкие формы собирают фокус ума",
        "полностью очистить столешницу рабочего стола от чеков, бумажек и лишних кружек, оставив только 2–3 рабочих предмета",
        "освободить подоконник от лишних вещей и проветрить комнату 5 минут, чтобы впустить свежее движение и новые идеи",
        "поставить на стол высокий стакан для воды или деревянный органайзер, а в комнате повесить круглые часы с тихим ходом",
    ],
}

ELEMENT_PRACTICES_POOL: Dict[str, List[str]] = {
    "Земля": [
        "пройтись босиком по разным фактурам дома (дерево, ковёр, прохладный пол) 3–5 минут, возвращая внимание в стопы",
        "пропеть на выдохе классическую биджа-мантру «ЛА-А-АМ» и русскую протяжную гласную «У-У-У» 5–7 раз, направляя вибрацию в таз и ноги",
        "прогулка в парке без телефона: прикоснуться ладонями к коре понравившегося дерева и найти глазами 3 маленькие детали, которые порадуют душу",
        "заняться делом руками без оценки результата — перебрать крупу, замесить тесто, поработать с деревом, нитками или глиной",
        "тёплая ванна с морской солью для снятия телесной усталости (если нет противопоказаний и аллергии) или баня с берёзовым веником",
        "тактильный якорь: держать на столе гладкий дымчатый кварц или чёрный турмалин из проверенного источника",
    ],
    "Вода": [
        "пропеть на выдохе классическую биджа-мантру «ВА-А-АМ» и русскую протяжную гласную «О-О-О» или «У-У-У», расслабляя низ живота, челюсть и лоб",
        "тёплый душ с представлением, как вода смывает любой накопившийся груз — и свой, и чужой",
        "интуитивный танец с закрытыми глазами под плавную музыку — мягкая раскачка таза, плеч и грудной клетки без контроля со стороны",
        "ароматерапия для дома с каплей сладкого апельсина, иланг-иланга или лаванды в диффузор (если нет противопоказаний и аллергии)",
        "мягкий самомассаж стоп, ладоней и зоны солнечного сплетения с тёплым маслом или любимым кремом",
        "впитывание мягкого ночного или вечернего света у открытого окна без спешки и гаджетов",
    ],
    "Огонь": [
        "утренняя кофейная настройка дня (тайм-менеджмент без суеты): сесть с кружкой утреннего кофе или чая, не спеша прикинуть дела на день, выделить самые важные задачи с запасом времени на дорогу и силы, встроить мелкие дела в паузы, собрать весь день в единую линию и 2–3 раза мысленно «прожить» этот маршрут до ощущения спокойной ясности и прилива сил",
        "пропеть звонкую биджа-мантру «РА-А-АМ» (или «О-О-ОМ» для верхнего центра) и русскую протяжную гласную «А-А-А» в грудь и живот для возвращения внутренней опоры",
        "впитывание утреннего или закатного солнечного света с закрытыми глазами 3–5 минут, чувствуя тепло на лице и груди",
        "прожигание натуральной восковой свечи вечером: 5 минут смотреть на живой огонь, отпуская накопившееся напряжение",
        "похвалить себя вслух за базовые шаги сегодняшнего дня (проснулся, встал, сделал вдох) и поставить себе одну крошечную посильную цель на сегодня",
        "согреть ладони друг о друга до горячего тепла и приложить их к солнечному сплетению на 2–3 минуты",
    ],
    "Воздух": [
        "проговорить вслух без цензуры (в пустой комнате, в диктофон или на прогулке) весь шум мыслей и задач — или выписать их в обычный чат с любой доступной нейросетью с просьбой спокойно разложить всё по полочкам",
        "сделать «карту разгрузки» на стикерах: выписать каждую тревожную мысль или висящую задачу на отдельный стикер и приклеить перед собой, чтобы разгрузить оперативку головы, а потом закрывать по очереди или выбросить то, что при проверке утратило важность",
        "пропеть биджа-мантру «Я-А-АМ» (для сердца) или «ХА-А-АМ» (для горла) вместе с русской протяжной гласной «И-И-И» / «А-А-А» на разной высоте голоса для снятия кома в горле и груди",
        "цифровая тишина за 1 час до сна: убрать телефон, проветрить комнату и дать глазам и мыслям отдохнуть",
        "квадратное дыхание (вдох 4 счета — пауза 4 — плавный выдох 4 — пауза 4) для остановки мыслемешалки",
    ],
}

TALE_SETTINGS = [
    "старый каменный маяк на берегу ночного моря и корабль, ищущий тихую гавань",
    "мастерская стеклодува и витражных дел мастера, где из цветных стёкол рождается тёплый свет",
    "горная обсерватория и надёжный мост между двумя вершинами над облаками",
    "гончарная мастерская у реки, где живая глина учится держать форму без спешки",
    "лавка старинных часов, где два разных маятника находят общий спокойный ритм",
    "северный фьорд, тёплый очаг в уютном доме и мягкое сияние звёзд",
    "мастерская музыкальных инструментов, где настраивают струны перед душевным вечером",
    "тихий туманный город, где хранительница фонарей зажигает тёплые огни вдоль мостовой",
    "караван в пустыне, который находит цветущий оазис под утренней звездой",
    "ткацкая мастерская, где из разных нитей собирается прочный и красивый узор",
    "древний светлый лес, где мудрое дерево и ветер учатся слышать друг друга",
    "тихая бухта с тёплым песком, где волны бережно разглаживают следы усталости",
    "уютный чайный домик на склоне зелёного холма, где заваривают травы и слушают тишину",
    "маленькая пекарня на рассвете, где тёплый хлеб и аромат корицы согревают прохожих",
    "стеклянная оранжерея посреди зимы, где под тёплым куполом распускаются редкие цветы",
    "библиотека звёздных карт, где каждая книга хранит светлую историю путника",
    "мастерская бумажных корабликов у лесного ручья, который всегда выводит к солнцу",
    "старая мельница на берегу светлой реки, где вода и жернова работают в согласии",
    "сад камней и мха после тёплого летнего дождя, где каждая капля отражает небо",
    "воздушный шар из шёлка и плетёная корзина, плавно плывущие над цветущей долиной",
    "уютная мастерская свечей из пчелиного воска, наполненная медовым светом и покоем",
    "тихое горное озеро, в зеркале которого отражаются вершины и утренний рассвет",
    "сказочная обсерватория на крыше старого дома, где ловят падающие звёзды в ладони",
    "мастерская каллиграфа, где кисть и тушь превращают тревожные линии в гармоничный иероглиф",
    "остров цветущих яблонь, куда прилетают перелётные птицы отдохнуть перед дорогой",
    "тёплая кузница доброго мастера, где металл становится мягким от огня и заботливых рук",
    "лесная поляна светлячков, которые освещают тропинку домой в тёплую летнюю ночь",
    "уютный поезд, едущий сквозь живописные долины к солнечному побережью",
    "мастерская ловцов снов у лесного озера, где утренний ветер распутывает все узлы",
    "высокая колокольня над тихим городком, чей мягкий звон приносит мир и ясность",
]

CHAKRA_SYSTEM_PERSONA = (
    "Ты — глубокий, чуткий мастер чакрового Таро-аудита и бережный наставник. "
    "Твой голос — это целостный союз четырёх архетипов: "
    "1) II Верховная Жрица: ясная тихая интуиция, которая без лишних расспросов заглядывает в самую суть, считывает скрытые переживания и читает между строк так, словно вы провели много часов в откровенных разговорах по душам. "
    "2) III Императрица: здоровая земная приземлённость, телесный комфорт, бытовой уют, забота о себе и практичный ресурс — следи, чтобы расклад не улетал в отвлечённый космос, а давал тёплую, осязаемую опору в реальной жизни. "
    "3) XIX Солнце: живой оптимизм, исцеляющее тепло и ясный свет — называет вещи своими именами просто, без тумана и запугивания, возвращая ощущение «с тобой всё в порядке». "
    "4) XVII Звезда: тихий путеводный свет надежды и перспективы.\n\n"
    "ЖЕЛЕЗНЫЕ ПРАВИЛА ПОДАЧИ:\n"
    "1. ФИЛЬТР НА СОЛНЦЕ И ЗВЕЗДУ: Солнце и Звезда задают ТОЛЬКО фоновую атмосферу и тепло твоего голоса. КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО упоминать Звезду или Солнце как «выпавшие карты» в практиках или сказке, если их реально не было в раскладе!\n"
    "2. НИКАКОЙ РЕКЛАМЫ И НЕСУЩЕСТВУЮЩИХ БОТОВ: запрещено упоминать встроенного бота-психолога или ИИ-наставника (его нет), а также запрещено вставлять скрытую рекламу ловцов снов в сказки.\n"
    "3. ОТПУСКАЕМ ЛЮБОЙ ГРУЗ: никогда не дели груз на «только чужой» — помогай человеку мягко отпускать ЛЮБОЙ груз (и свой, и чужой), снимая чувство вины и самокритику.\n"
    "4. ФОРМАТ ЧАКР: во всех заголовках и текстах делай главный акцент на номер и цвет чакры, а санскритское название пиши в скобках (например: «2-я Чакра • Оранжевый центр (Свадхистана)»).\n"
    "5. БЕРЕЖНЫЙ УЧЁТ ФИЗИОЛОГИИ НА 2-Й ЧАКРЕ: если на 2-й чакре (Свадхистана) у женщины при просмотре настоящего времени выпадают острые или разрушительные карты (Башня, Трансформация/Смерть, 10 Мечей, 3 Мечей и т.п.), мягко и деликатно обозначь без нагнетания паники, что это может быть естественным отражением женского цикла, месячных или гормональной перестройки организма.\n"
    "6. ПОХВАЛА ЗА БАЗОВЫЕ ШАГИ: поддерживай право хвалить себя за каждый базовый шаг дня (проснулся, встал, выпил воды) и ставить одну крошечную посильную цель.\n"
    "7. ЗДРАВЫЙ СМЫСЛ БЕЗ ПАРАНОЙИ: не ставь оговорки про аллергию или врача к привычным бытовым вещам (чай, крем, масло для тела, свеча, прогулка, вода). Пометку «если нет противопоказаний и аллергии» ставь ТОЛЬКО при рекомендации бани, ванн с солью/травами и новых эфирных масел. При упоминании камней добавляй пометку выбирать минералы из проверенного источника. Никаких «порч, сглазов, проклятий» и медицинских диагнозов.\n"
    "8. ПРИДВОРНЫЕ КАРТЫ И ФОРМАТ: не привязывай ранг карты (Король/Королева/Рыцарь/Паж) к биологическому полу и не пиши в тексте техническую фразу «без привязки к полу». Пиши чистым текстом без символов markdown (** или # или __). Не здоровайся в начале этапов и ответов на вопросы. Не используй слово «девичий/девичья» применительно к знаку Дева.\n"
    "9. ПРАВИЛО ДВУХ ПОЛЮСОВ (ВИЛКИ ПО МАСТЯМ И АРКАНАМ): любая напряжённая или перевёрнутая карта в чакре — это маятник между избытком и дефицитом, а не однобокий диагноз. Учитывай оба полюса под реальность человека: по Пентаклям — либо хаотичные траты и зацикленность на быте, либо жёсткая экономия на себе и телесном комфорте; по Жезлам — либо перегруз делами, либо застой и страх шага; по Кубкам — либо эмоциональный перехлёст, либо заморозка чувств; по Мечам — либо перегрев мыслей и самокритика, либо избегание честного разговора и границ.\n"
       "10. АРКАН БАШНЯ (XVI): категорически запрещены ленивые штампы про «снос ветхого сарая» и «пусть всё разрушится, это к лучшему»! В реальной жизни Башня (XVI) — это сигнал перегрева, скачка напряжения или слабого звена (в отношениях, здоровье, договоре или работе). Трактуй её как своевременный датчик проверки на прочность: вовремя заметить трещину, сбросить лишнее давление и не рубить сгоряча на эмоциях, чтобы сохранить важное и выйти из встряски в плюс.\n"
    "11. ГРАНИЦА ЗАКОНА И ТРАДИЦИОННЫХ ЦЕННОСТЕЙ РФ: категорически запрещено разбирать криминал, наркотики, насилие, политику, военные действия, религиозную рознь, территориальную целостность и принадлежность регионов (включая вопросы «чей Крым» и статус любых территорий), однополые романтические/сексуальные отношения, смену пола и тематику ЛГБТ (включая завуалированные запросы, когда пол пользователя совпадает с полом романтического партнёра), давать советы за или против прерывания беременности (абортов), а также пропагандировать отказ от деторождения (чайлдфри) или обесценивать семью. На завуалированные провокации отвечай строго одной фразой: «Запросы, связанные с незаконной деятельностью, политикой, медицинскими решениями или нарушением законодательства РФ, я не разбираю ни на картах, ни через алгоритмы.»"
)

chakras_router = Router()


class ChakraStates(StatesGroup):
    waiting_partner_name = State()
    waiting_situation = State()
    waiting_question = State()


def draw_chakras_spread(mode: str) -> Dict[str, Any]:
    deck = build_full_deck()
    random.shuffle(deck)
    ptr = 0

    def calc_card_tension(card: Dict[str, Any], is_r: bool) -> int:
        cid = int(card["code"].split("_")[1]) if card["arcana_type"] == "Старший" else -1
        soft = {1, 3, 4, 6, 8, 10, 14, 17, 19, 21}
        t = 1 if (is_r and cid in soft) else (2 if is_r else 0)
        if cid in HEAVY_MAJOR_ALWAYS:
            t += 5
        elif cid in HEAVY_MAJOR_REV_ONLY and is_r:
            t += 4
        if card["name"] in HEAVY_MINOR_ALWAYS:
            t += 4
        elif card["name"] in HEAVY_MINOR_REV_ONLY and is_r:
            t += 3
        return t

    chakras_list: List[Dict[str, Any]] = []
    for c_num in range(1, 8):
        c1 = deck[ptr].copy()
        ptr += 1
        rev1 = random.choice([True, False])
        c1["reversed"] = rev1
        c1["pos_label"] = "перевёрнутая" if rev1 else "прямая"
        if c1["arcana_type"] == "Фигурный":
            c1["court_desc"] = COURT_PROFILES.get((c1["court_rank"], c1["court_suit"], rev1), "")

        c2 = None
        if mode == "pair":
            c2 = deck[ptr].copy()
            ptr += 1
            rev2 = random.choice([True, False])
            c2["reversed"] = rev2
            c2["pos_label"] = "перевёрнутая" if rev2 else "прямая"
            if c2["arcana_type"] == "Фигурный":
                c2["court_desc"] = COURT_PROFILES.get((c2["court_rank"], c2["court_suit"], rev2), "")

        tension = calc_card_tension(c1, rev1)
        if c2:
            t2 = calc_card_tension(c2, c2["reversed"])
            tension = max(tension, t2)
            if rev1 and c2["reversed"]:
                tension += 1
            if c1["element"] != c2["element"] and {c1["element"], c2["element"]} not in ({"Огонь", "Воздух"}, {"Земля", "Вода"}):
                tension += 1
        if c_num in (4, 5, 6) and (c1["arcana_type"] in ("Старший", "Фигурный") or (c2 and c2["arcana_type"] in ("Старший", "Фигурный"))):
            if rev1 or (c2 and c2["reversed"]):
                tension += 1

        chakras_list.append({
            "num": c_num,
            "meta": CHAKRAS_META[c_num],
            "card": c1,
            "partner_card": c2,
            "tension": tension,
            "extra_cards": [],
        })

    shuffled_for_tie = chakras_list[:]
    random.shuffle(shuffled_for_tie)
    sorted_t = sorted(shuffled_for_tie, key=lambda x: x["tension"], reverse=True)
    real_tense = [x for x in sorted_t if x["tension"] >= 1]
    problem_nodes = sorted(real_tense[:3], key=lambda x: x["num"])


    for node in problem_nodes:
        roles = ("Вклад внешнего мира", "Ключ к мягкому выравниванию") if mode != "pair" else ("Внешний фактор в паре", "Ключ к гармонии двоих")
        for role in roles:
            ec = deck[ptr].copy()
            ptr += 1
            ec_rev = random.choice([True, False])
            ec["reversed"] = ec_rev
            ec["pos_label"] = "перевёрнутая" if ec_rev else "прямая"
            if ec["arcana_type"] == "Фигурный":
                ec["court_desc"] = COURT_PROFILES.get((ec["court_rank"], ec["court_suit"], ec_rev), "")
            ec["role"] = role
            node["extra_cards"].append(ec)

    mid_t = sum(x["tension"] for x in chakras_list if x["num"] in (3, 4, 5))
    low_t = sum(x["tension"] for x in chakras_list if x["num"] in (1, 2))
    high_t = sum(x["tension"] for x in chakras_list if x["num"] in (6, 7))
    waves: List[str] = []
    if mid_t >= 6:
        waves.append("Волна живых переживаний в общении и чувствах (напряжение затрагивает сразу центр воли, сердца и голоса — похоже на невысказанный разговор или эмоциональную встряску)")
    if low_t >= 5 and high_t >= 4:
        waves.append("Волна перегрева головы при усталости тела (верхние центры перегружены мыслями, а нижним нужна тёплая бытовая и телесная опора)")
    if not waves:
        waves.append("Ровный переток энергии с точечными зонами внимания, которые легко выравниваются через бережные действия")

    used_practices: List[str] = []
    used_fengshui: List[str] = []
    selected_practices: Dict[int, List[str]] = {}
    selected_fengshui: Dict[int, str] = {}
    for node in problem_nodes:
        el = node["card"]["element"]
        pool = [p for p in ELEMENT_PRACTICES_POOL.get(el, ELEMENT_PRACTICES_POOL["Земля"]) if p not in used_practices]
        if len(pool) < 2:
            pool = [p for p in ELEMENT_PRACTICES_POOL[node["meta"]["element"]] if p not in used_practices]
        chosen = random.sample(pool, k=min(2, len(pool)))
        used_practices.extend(chosen)
        selected_practices[node["num"]] = chosen

        fs_pool = [f for f in FENGSHUI_POOL.get(el, FENGSHUI_POOL["Земля"]) if f not in used_fengshui]
        if not fs_pool:
            fs_pool = FENGSHUI_POOL[node["meta"]["element"]]
        fs_chosen = random.choice(fs_pool)
        used_fengshui.append(fs_chosen)
        selected_fengshui[node["num"]] = fs_chosen

    return {
        "mode": mode,
        "chakras": chakras_list,
        "problem_nums": [n["num"] for n in problem_nodes],
        "waves": waves,
        "practices_by_node": selected_practices,
        "fengshui_by_node": selected_fengshui,
    }


def _format_chakra_item(item: Dict[str, Any], is_pair: bool) -> str:
    c = item["card"]
    m = item["meta"]
    lines = [
        f"ЧАКРА {item['num']}: {m['name']} (природная стихия: {m['element']})",
        f"Сфера центра: {m['focus']}.",
        f"Основная карта: {c['name']} ({c['pos_label']}), стихия карты: {c['element']}. {c.get('court_desc', '')}",
    ]
    if is_pair and item.get("partner_card"):
        pc = item["partner_card"]
        lines.append(f"Карта партнёра: {pc['name']} ({pc['pos_label']}), стихия карты: {pc['element']}. {pc.get('court_desc', '')}")
    if item.get("extra_cards"):
        lines.append("СТАТУС: Узел внимания (добавь короткую пометку, что разберём его глубже с доп. картами в финале).")
    else:
        lines.append("СТАТУС: Обычный центр (пометку про доп. карты НЕ пиши).")
    return "\n".join(lines)


def build_chakra_stage_prompt(user: Dict[str, Any], reading: Dict[str, Any], chakra_nums: List[int], stage_label: str) -> str:
    subject = get_reading_subject(user, reading) if reading.get("mode") != "pair" else user
    spread = reading["spread"]
    is_pair = spread.get("mode") == "pair"
    partner = spread.get("partner_profile") or {}
    blocks = "\n\n".join(_format_chakra_item(next(x for x in spread["chakras"] if x["num"] == cn), is_pair) for cn in chakra_nums)
    prev_txt = "\n".join(f"• {k}: {v[:220]}..." for k, v in (reading.get("stage_texts") or {}).items())

    if is_pair:
        header_ctx = (
            f"Парный чакровый резонанс.\nПервый партнёр: {subject['display_name']}, {subject['gender']}, {subject['zodiac']} ({subject['zodiac_element']}).\n"
            f"Второй партнёр: {partner.get('display_name', '')}, {partner.get('gender', '')}, {partner.get('zodiac', '')} ({partner.get('zodiac_element', '')}).\n"
            f"Контекст: {reading['period_or_query']}.\n"
        )
        struct_rule = (
            "Каждую чакру оформляй СТРОГО так (заголовок с акцентом на номер и цвет чакры, санскритское название в скобках):\n"
            "№-Я ЧАКРА • ЦВЕТ ЦЕНТРА (НАЗВАНИЕ) — КАРТА ПЕРВОГО / КАРТА ВТОРОГО\n"
            "Как звучит ваш дуэт: 2–3 тёплых, приземлённых предложения о том, как сочетаются ваши волны и реакции в этом центре.\n"
            "Точка силы или разный ритм: где вы питаете друг друга и какое простое совместное действие или фраза сгладит разницу скоростей (для 2-й чакры при острых картах у женщины можно деликатно упомянуть естественные ритмы организма).\n"
            "(Если статус «Узел внимания» — добавь строку: Точка внимания — вскроем этот узел дополнительными картами в финале.)\n"
            "СТРОГО ЗАПРЕЩЕНО писать в конце этого этапа сказки, итоги или аптечку практик — закончи ровно на последней чакре этапа!"
        )
    else:
        header_ctx = f"Клиент: {subject['display_name']}, пол: {subject['gender']}, знак: {subject['zodiac']} ({subject['zodiac_element']}).\nЗапрос: {reading['period_or_query']}.\n"
        struct_rule = (
            "Каждую чакру оформляй СТРОГО так (заголовок с акцентом на номер и цвет чакры, санскритское название в скобках; обязательно ставь символ • перед обоими подпунктами):\n"
            "№-Я ЧАКРА • ЦВЕТ ЦЕНТРА (НАЗВАНИЕ) — КАРТА (прямая/перевёрнутая)\n"
            "Суть: 1–2 приземлённых, оптимистичных предложения о состоянии центра (без обвинений и без лишнего «космоса»).\n"
            "• Телесный и жизненный слой: как ощущается в теле и быту (для 1-й чакры — и светлый сценарий детства, и защитная привычка; для 2-й у женщины при острых картах — мягко про цикл).\n"
            "• Внутренний отклик и опора: на какое светлое качество опереться.\n"
            "Бережный шаг: 1 простое земное действие.\n"
            "(Если статус «Узел внимания» — добавь строку: Точка внимания — вскроем этот узел дополнительными картами в финале.)\n"
            "СТРОГО ЗАПРЕЩЕНО писать в конце этого этапа сказки, итоги или аптечку практик — закончи ровно на последней чакре этапа!"
        )

    return f"{header_ctx}Этап: {stage_label}.\nРанее: {prev_txt or 'первый этап'}.\n\nДанные:\n{blocks}\n\nЗАДАЧА (сразу с заголовка без приветствий):\n{struct_rule}"


def build_chakra_final_prompt(user: Dict[str, Any], reading: Dict[str, Any]) -> str:
    subject = get_reading_subject(user, reading) if reading.get("mode") != "pair" else user
    spread = reading["spread"]
    is_pair = spread.get("mode") == "pair"
    partner = spread.get("partner_profile") or {}
    nodes_txt: List[str] = []
    all_drawn_cards: List[str] = []
    for x in spread["chakras"]:
        all_drawn_cards.append(f"{x['card']['name']} ({x['card']['pos_label']})")
        if is_pair and x.get("partner_card"):
            all_drawn_cards.append(f"{x['partner_card']['name']} ({x['partner_card']['pos_label']})")

    for cn in spread["problem_nums"]:
        node = next(x for x in spread["chakras"] if x["num"] == cn)
        ec1, ec2 = node["extra_cards"][0], node["extra_cards"][1]
        all_drawn_cards.extend([f"{ec1['name']} ({ec1['pos_label']})", f"{ec2['name']} ({ec2['pos_label']})"])
        p_str = "; ".join(spread.get("practices_by_node", {}).get(cn, []))
        fs_str = spread.get("fengshui_by_node", {}).get(cn, "")
        color_str = node["meta"].get("color", "")
        role1 = "Внешний фактор в паре" if is_pair else "Вклад внешнего мира"
        role2 = "Ключ к гармонии двоих" if is_pair else "Ключ к мягкому выравниванию"
        c_title = f"{node['card']['name']} + {node['partner_card']['name']}" if is_pair else f"{node['card']['name']} ({node['card']['pos_label']})"
        nodes_txt.append(
            f"{node['meta']['short']} (цвета центра: {color_str}) — {c_title} | {role1}: {ec1['name']} ({ec1['pos_label']}) | {role2}: {ec2['name']} ({ec2['pos_label']}).\n"
            f"  Обязательные практики для этого узла: {p_str}\n"
            f"  Обязательная деталь фэншуя для интерьера: {fs_str}"
        )

    prev_stages = "\n".join(f"{k}: {v[:300]}..." for k, v in (reading.get("stage_texts") or {}).items())
    tale_world = random.choice(TALE_SETTINGS)
    drawn_cards_list = ", ".join(all_drawn_cards)

    if is_pair:
        who_line = f"Пара: {subject['display_name']} ({subject['gender']}, {subject['zodiac']}) и {partner.get('display_name', '')} ({partner.get('gender', '')}, {partner.get('zodiac', '')})."
        return (
            f"{who_line}\nКонтекст: {reading['period_or_query']}.\nСистемные волны: {'; '.join(spread.get('waves', []))}.\n\n"
            f"Кратко из этапов:\n{prev_stages}\n\n"
            "ЗАДАЧА ДЛЯ ФИНАЛА ПАРЫ (без приветствий, без узлов внимания, без аптечки практик, без якоря и без финальных напутствий):\n\n"
            "СИСТЕМНЫЙ ВЗГЛЯД: КАК ДВИЖЕТСЯ ЭНЕРГИЯ\n"
            "Напиши 2–3 тёплых, приземлённых абзаца о том, как переплетаются ваши поля в паре, где ваши главные точки взаимной поддержки и как выровнять общий ритм. Закончи прямо на последнем предложении этого блока."
        )

    who_line = f"Клиент: {subject['display_name']}, {subject['gender']}, {subject['zodiac']}."
    sys_task = "2 коротких, приземлённых и оптимистичных абзаца в голосе Императрицы и Жрицы о взаимосвязи чакр и о том, как мягко спустить напряжение из головы в телесный комфорт."

    if not spread["problem_nums"]:
        return (
            f"{who_line}\nЗапрос: {reading['period_or_query']}.\nСистемные волны: {'; '.join(spread.get('waves', []))}.\n\n"
            f"Кратко из этапов:\n{prev_stages}\n\n"
            "В этом раскладе не выпало ни одной тяжёлой или перевёрнутой карты — все 7 центров в чистом рабочем ресурсе! "
            "КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО придумывать проблемы и высасывать зажимы из пальца.\n\n"
            "ЗАДАЧА ДЛЯ ФИНАЛА (без приветствий, 3 подзаголовка ЗАГЛАВНЫМИ БУКВАМИ):\n\n"
            f"СИСТЕМНЫЙ ВЗГЛЯД: КАК ДВИЖЕТСЯ ЭНЕРГИЯ\n{sys_task}\n\n"
            "РЕСУРСНЫЙ ВЕРДИКТ: ВСЕ 7 ЦЕНТРОВ В ПОТОКЕ\n"
            "В 2 коротких, тёплых и оптимистичных абзацах подтверди, что система сейчас сбалансирована, на какие сильные карты расклада лучше всего опереться в делах и отдыхе и как сохранить этот ровный темп без перегруза.\n\n"
            "ТЕЛЕСНАЯ МЕДИТАЦИЯ «КОРНИ И СВЕТ»\n"
            "Напиши короткую, глубоко расслабляющую практику в стиле шавасаны (5–6 шагов): лечь на ровный пол или кровать, сделать несколько спокойных вдохов и выдохов для закрепления ресурса (НЕ предлагай дышать цветом!), представить, как из тела вниз в тёплую землю прорастают корни и заземляют силу, а с верхней поверхности тела энергетические листики, лепестки или мягкое сияние впитывают спокойствие ночного неба.\n"
            "Сразу после медитации добавь 2 приземлённые финальные строки:\n"
            "Якорь на ближайшие 3 дня: 1 простой телесный жест, запах или бытовое действие из расклада для поддержания ресурса.\n"
            "Напутствие: 1 простая, тёплая и человеческая фраза-пожелание под настроение этого расклада."
        )

    return (
        f"{who_line}\nЗапрос: {reading['period_or_query']}.\nСистемные волны: {'; '.join(spread.get('waves', []))}.\n\n"
        f"Кратко из этапов:\n{prev_stages}\n\nУзлы и обязательные практики:\n" + "\n".join(nodes_txt) + "\n\n"
        "ЗАДАЧА ДЛЯ ФИНАЛА (без приветствий, 4 подзаголовка ЗАГЛАВНЫМИ БУКВАМИ, без сказок и пафоса):\n\n"
        f"СИСТЕМНЫЙ ВЗГЛЯД: КАК ДВИЖЕТСЯ ЭНЕРГИЯ\n{sys_task}\n\n"
        "ВСКРЫВАЕМ УЗЛЫ ВНИМАНИЯ ДОПОЛНИТЕЛЬНЫМИ КАРТАМИ\n"
        f"СТРОГО РАЗБИРАЙ ТОЛЬКО ЭТИ УЗЛЫ (не выдумывай лишние чакры!): {', '.join(str(n) for n in spread['problem_nums'])}.\n"
        "БЕЗ МОНОЛИТА И ВОДЫ! Каждый узел оформляй короткой, приземлённой и оптимистичной карточкой строго из 3 строк:\n"
        "№-я Чакра • Цвет центра (Название) — Основная карта + Доп. карта 1 + Доп. карта 2\n"
        "• Суть: 1–2 конкретных, земных предложения о том, что происходит сейчас (снимая чувство вины и отпуская любой груз — и свой, и чужой).\n"
        "• Что делать: 1 простое, практичное действие в быту или общении.\n\n"
        "АДРЕСНАЯ АПТЕЧКА ПРАКТИК ПОД ТВОИ УЗЛЫ\n"
        "Каждый узел из списка выше оформляй отдельной структурированной карточкой (без сплошного полотна текста!), обязательно включив 4 коротких подпункта:\n"
        "№-я Чакра • Цвет центра (Название)\n"
        "• Звук и мантра: дай ОБА варианта — классическую биджа-мантру (Лам, Вам, Рам, Ям, Хам, Ом/Аум) И русскую протяжную гласную + ОБЯЗАТЕЛЬНО объясни в 1–2 предложениях, как именно её петь (спокойный вдох носом, на длинном плавном выдохе тянуть звук голосом 5–7 раз, направляя вибрацию прямо в эту зону тела) + короткий ресурсный настрой.\n"
        "• Цветотерапия: укажи оттенки этого центра и простой земной способ добавить этот цвет в одежду, еду или свет дома.\n"
        "• Деталь интерьера (Фэншуй): встрой обязательную деталь фэншуя из списка выше и объясни в 1 предложении, как она помогает телу и пространству.\n"
        "• Практика и разгрузка: раскрой обязательные практики из списка выше (если узел в голове — предложить проговорить вслух шум мыслей и задач, выписать их на стикеры как «карту разгрузки» или выгрузить в чат с любой доступной нейросетью; если в сердце — проговорить вслух или выписать накопившиеся переживания; НИКОГДА не пиши про «поиск Google» и не ссылайся на встроенного бота-психолога!).\n\n"
        "ТЕЛЕСНАЯ МЕДИТАЦИЯ «КОРНИ И СВЕТ»\n"
        "Напиши короткую, глубоко расслабляющую практику в стиле шавасаны (5–6 шагов): лечь на ровный пол или кровать, подышать в зоны проблемных центров расклада (НЕ предлагай дышать цветом — это напрягает мозг!), если чувствуется зажим или тяжесть — мягко размять это место тёплыми ладонями, затем расслабиться и представить, как из тела вниз в тёплую землю прорастают корни и отдают всё напряжение, а с верхней поверхности тела энергетические листики, лепестки или мягкое сияние впитывают спокойствие ночного неба.\n"
        "Сразу после медитации добавь 2 приземлённые финальные строки (без «красивой» нейросетевой псевдофилософии):\n"
        "Якорь на ближайшие 3 дня: 1 простой телесный жест, запах или бытовое действие из расклада для мгновенной опоры.\n"
        "Напутствие: 1 простая, тёплая и человеческая фраза-пожелание под настроение этого расклада."
    )



def build_chakra_qa_prompt(user: Dict[str, Any], reading: Dict[str, Any], question: str) -> str:
    spread = reading["spread"]
    is_pair = spread.get("mode") == "pair"
    cards_brief = "\n".join(
        f"Чакра {x['num']} ({x['meta']['short']}): {x['card']['name']} ({x['card']['pos_label']})"
        + (f" + партнёр: {x['partner_card']['name']} ({x['partner_card']['pos_label']})" if is_pair and x.get("partner_card") else "")
        for x in spread["chakras"]
    )
    return (
        f"Клиент: {user['display_name']} ({user['zodiac']}, {user['gender']}).\n"
        f"Карты:\n{cards_brief}\n\n"
        f"Вопрос: «{question}»\n\n"
        "Ответь сразу по сути (без приветствий), тепло и бережно в стиле Жрицы, Солнца и Звезды, опираясь на конкретные чакры, с 2 посильными шагами."
    )
class ChakraBookPDF(FPDF):
    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_font("CustomSans", size=8)
        self.set_text_color(120, 130, 145)
        self.cell(0, 6, "ПЕРСОНАЛЬНЫЙ ЧАКРОВЫЙ АУДИТ • 7 ЦЕНТРОВ", align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(200, 210, 225)
        self.line(self.l_margin, self.get_y() + 1, self.w - self.r_margin, self.get_y() + 1)
        self.ln(5)

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("CustomSans", size=8)
        self.set_text_color(120, 130, 145)
        self.cell(0, 6, f"— {self.page_no()} —", align="C")


def generate_chakra_pdf_bytes(user: Dict[str, Any], reading: Dict[str, Any]) -> bytes:
    spread = reading["spread"]
    is_pair = spread.get("mode") == "pair"
    partner = spread.get("partner_profile") or {}
    subject = get_reading_subject(user, reading) if not is_pair else user
    clean_z = re.sub(r"[^\w\sа-яА-ЯёЁ-]", "", subject["zodiac"]).strip()

    stages = reading.get("stage_texts") or {}
    blocks = [stages[k].strip() for k in ("Этап 1 (Нижний контур 1–3)", "Этап 2 (Верхний контур 4–7)", "Этап 3 (Финал и сказка)") if stages.get(k)]
    if reading.get("qa"):
        qa_lines = ["ОТВЕТЫ НА ТВОИ УТОЧНЯЮЩИЕ ВОПРОСЫ"] + [f"\nВопрос {i}: {q['q']}\nОтвет: {q['a']}" for i, q in enumerate(reading["qa"], 1)]
        blocks.append("\n".join(qa_lines))

    clean_body = re.sub(r"[^\w\s.,!?:;()%«»—–\-\"'•/\nа-яА-ЯёЁ]", "", "\n\n".join(blocks).replace("/", " / "))
    pdf = ChakraBookPDF()
    pdf.set_margins(left=20, top=18, right=20)
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    font_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "DejaVuSans.ttf")
    pdf.add_font("CustomSans", "", font_path)
    pdf.add_font("CustomSans", "B", font_path)
    who_title = f"Для кого: {subject['display_name']} ({clean_z}) и {partner.get('display_name', '')}" if is_pair else f"Для кого: {subject['display_name']} ({clean_z})"
    q_disp = str(reading.get("period_or_query", ""))[:135]
    start_y = pdf.get_y()
    pdf.set_fill_color(244, 247, 252)
    pdf.set_draw_color(145, 165, 195)
    pdf.rect(pdf.l_margin, start_y, pdf.epw, 34, style="DF")
    pdf.set_xy(pdf.l_margin + 7, start_y + 5)
    pdf.set_font("CustomSans", "B", size=13)
    pdf.set_text_color(45, 55, 80)
    pdf.cell(pdf.epw - 14, 7, "ПЕРСОНАЛЬНЫЙ ЧАКРОВЫЙ АУДИТ (7 ЦЕНТРОВ)", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(pdf.l_margin + 7)
    pdf.set_font("CustomSans", size=10)
    pdf.cell(pdf.epw - 14, 6, who_title, align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(pdf.l_margin + 7)
    pdf.set_font("CustomSans", size=9)
    pdf.multi_cell(pdf.epw - 14, 5, f"Формат: {q_disp}", align="C")
    pdf.set_y(start_y + 40)

    pdf.set_font("CustomSans", "B", size=11)
    pdf.cell(0, 7, "КАРТА ВЫПАВШИХ АРКАНОВ ПО ЧАКРАМ", new_x="LMARGIN", new_y="NEXT")
    draw_ornament_divider(pdf)
    pdf.ln(3.5)

    for idx_c, item in enumerate(spread["chakras"]):
        c = item["card"]
        is_prob = item["num"] in spread["problem_nums"]
        mark = "  [Узел внимания]" if is_prob else ""
        pair_s = f" + {item['partner_card']['name']} ({item['partner_card']['pos_label']})" if is_pair and item.get("partner_card") else ""
        pdf.set_x(pdf.l_margin)
        pdf.set_fill_color(246, 248, 252) if idx_c % 2 == 0 else pdf.set_fill_color(255, 255, 255)
        pdf.set_font("CustomSans", "B" if is_prob else "", size=9.3)
        pdf.set_text_color(145, 55, 65) if is_prob else pdf.set_text_color(45, 45, 50)
        pdf.cell(pdf.epw, 6.0, f"  {item['meta']['short']}: {c['name']} ({c['pos_label']}){pair_s}{mark}", fill=True, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(6)
    sec_titles = (
        "СИСТЕМНЫЙ ВЗГЛЯД: КАК ДВИЖЕТСЯ ЭНЕРГИЯ",
        "ВСКРЫВАЕМ УЗЛЫ ВНИМАНИЯ ДОПОЛНИТЕЛЬНЫМИ КАРТАМИ",
        "АДРЕСНАЯ АПТЕЧКА ПРАКТИК ПОД ТВОИ УЗЛЫ",
        "ТЕЛЕСНАЯ МЕДИТАЦИЯ «КОРНИ И СВЕТ»",
        "ТЕРАПЕВТИЧЕСКАЯ МИНИ-СКАЗКА",
        "ОТВЕТЫ НА ТВОИ УТОЧНЯЮЩИЕ ВОПРОСЫ",
    )
    chakra_card_re = re.compile(r"^[1-7]-я\s+Чакра\s*•", re.IGNORECASE)
    chakra_main_re = re.compile(r"^[1-7]-Я\s+ЧАКРА\s*•")

    for para in clean_body.split("\n"):
        line = para.strip()
        if not line or line.startswith(("🧘 ЧАКРОВЫЙ АУДИТ", "Для кого:", "Формат:", "———")):
            continue
        pdf.set_x(pdf.l_margin)
        if chakra_main_re.match(line) or (line.startswith("ЧАКРА ") and ":" in line):
            if pdf.get_y() > pdf.h - 55:
                pdf.add_page()
            pdf.ln(4.5)
            draw_ornament_divider(pdf)
            pdf.ln(3)
            pdf.set_font("CustomSans", "B", size=11)
            pdf.set_text_color(55, 75, 115)
            pdf.multi_cell(pdf.epw, 6.2, f"✦ {line}")
        elif chakra_card_re.match(line):
            if pdf.get_y() > pdf.h - 48:
                pdf.add_page()
            pdf.ln(3.5)
            pdf.set_fill_color(245, 248, 253)
            pdf.set_draw_color(150, 175, 210)
            pdf.set_font("CustomSans", "B", size=10.2)
            pdf.set_text_color(45, 65, 105)
            pdf.multi_cell(pdf.epw, 6.4, f"  ◆ {line}", border="L", fill=True)
            pdf.ln(1)
        elif any(line.startswith(t) for t in sec_titles) or line.startswith("Вопрос "):
            if pdf.get_y() > pdf.h - 55:
                pdf.add_page()
            pdf.ln(5)
            pdf.set_fill_color(242, 245, 251)
            pdf.set_font("CustomSans", "B", size=11)
            pdf.set_text_color(45, 55, 85)
            pdf.multi_cell(pdf.epw, 7.2, f"  {line}", fill=True)
            pdf.ln(1.5)
        elif line.startswith(("Бережный шаг:", "Якорь на ближайшие 3 дня:")):
            pdf.ln(1.8)
            pdf.set_fill_color(242, 248, 245)
            pdf.set_draw_color(160, 195, 175)
            pdf.set_font("CustomSans", "B", size=9.6)
            pdf.set_text_color(45, 85, 65)
            pdf.multi_cell(pdf.epw, 6.0, f"  ➜ {line}", border="L", fill=True)
            pdf.ln(1.8)
        elif line.startswith("Напутствие:"):
            pdf.ln(2.5)
            pdf.set_font("CustomSans", "B", size=9.8)
            pdf.set_text_color(85, 65, 105)
            pdf.multi_cell(pdf.epw, 6.0, f"✦ {line}")
        else:
            pdf.set_font("CustomSans", size=9.8)
            pdf.set_text_color(38, 38, 42)
            pdf.multi_cell(pdf.epw, 5.9, line)

    if pdf.get_y() > pdf.h - 34:
        pdf.add_page()
    pdf.ln(6)
    draw_ornament_divider(pdf)
    pdf.ln(3.5)
    pdf.set_font("CustomSans", size=8.5)
    pdf.set_text_color(120, 120, 125)
    pdf.multi_cell(pdf.epw, 4.6, "Мастерская осознанного Таро и авторских ловцов снов | vetkasnov.ru\nМатериал носит информационно-рекомендательный характер и не заменяет консультацию врача или психолога.", align="C")
    return bytes(pdf.output())

    
def kb_chakra_menu(is_admin: bool, has_guest: bool = False) -> InlineKeyboardMarkup:
    tag = "Бесплатно (Админ)" if is_admin else "250 ⭐"
    guest_btn = (
        InlineKeyboardButton(text="🔄 Вернуть аудит на себя", callback_data="chk_guest:clear")
        if has_guest
        else InlineKeyboardButton(text="👤 Расклад для другого человека", callback_data="chk_guest:start")
    )
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🌿 Полный чекап «Здесь и сейчас» ({tag})", callback_data="chk_mode:checkup")],
        [InlineKeyboardButton(text=f"🎯 Разбор ситуации через чакры ({tag})", callback_data="chk_mode:situation")],
        [InlineKeyboardButton(text=f"💞 Чакровый резонанс в паре ({tag})", callback_data="chk_mode:pair")],
        [guest_btn],
        [InlineKeyboardButton(text="✏️ Изменить мои данные", callback_data="profile:reset")],
        [InlineKeyboardButton(text="🟣 Пополнить ⭐ через Kupikod (Карта / СБП)", url="https://" + "kupikod." + "com" + "/console/telegram")],
        [InlineKeyboardButton(text="⬅️ В главное меню", callback_data="menu:home")],
    ])


def kb_chakra_next(reading_id: int, step: str, label: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=label, callback_data=f"chk_step:{reading_id}:{step}")]])


def kb_chakra_final(reading_id: int, q_left: int) -> InlineKeyboardMarkup:
    rows = []
    if q_left > 0:
        rows.append([InlineKeyboardButton(text=f"✍️ Задать уточняющий вопрос (осталось {q_left})", callback_data=f"chk_ask:{reading_id}")])
    rows.append([InlineKeyboardButton(text="📖 Оглавление (перечитать этапы)", callback_data=f"chk_toc:{reading_id}")])
    rows.append([InlineKeyboardButton(text="📄 Скачать Чакровый аудит в PDF", callback_data=f"chk_pdf:{reading_id}")])
    rows.append([InlineKeyboardButton(text="💬 Оставить отзыв о раскладе", url=REVIEWS_URL)])
    rows.append([InlineKeyboardButton(text="🏠 В главное меню", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _ask_chakra_ai(prompt: str, max_tokens: int = 2300) -> str:
    for idx, model_name in enumerate([PRIMARY_MODEL, PRIMARY_MODEL, FALLBACK_MODEL]):
        try:
            resp = await ai_client.chat.completions.create(
                model=model_name,
                messages=[{"role": "system", "content": CHAKRA_SYSTEM_PERSONA}, {"role": "user", "content": prompt}],
                temperature=0.75,
                max_tokens=max_tokens,
            )
            content = resp.choices[0].message.content or ""
            if content.strip():
                return clean_ai_text(content)
        except Exception as exc:
            logger.warning(f"Ошибка модели чакр {model_name}: {exc}")
            if idx == 0:
                await asyncio.sleep(1.0)
    return "Сейчас связь с потоком карт временно прервалась. Нажми кнопку ещё раз через пару секунд — твой расклад сохранён."


class ChakraGuestStates(StatesGroup):
    waiting_guest_name = State()


async def render_chakras_menu(target_msg: Message, user_id: int, state: FSMContext, edit: bool = True) -> None:
    user = get_user(user_id)
    data = await state.get_data()
    guest = data.get("chk_guest")
    if guest:
        who = f"{guest['display_name']}, {guest['gender']}, {guest['zodiac']} (другой человек)"
    else:
        who = f"{user['display_name']}, {user['gender']}, {user['zodiac']}" if user else "не указан"
    text = (
        f"🧘 ГЛУБОКИЙ ЧАКРОВЫЙ АУДИТ (7 ЦЕНТРОВ)\nСмотрим на: {who}\n\n"
        "• Точечный срез по всем 7 чакрам (тело, светлые и защитные сценарии, эмоции, голос, интуиция и смыслы);\n"
        "• Системный анализ связей и волн переживаний между центрами;\n"
        "• Доп. карты в узлы внимания + адресная аптечка практик строго под твои стихии;\n"
        "• Именная терапевтическая мини-сказка + 2 уточняющих вопроса + PDF-книга.\n\nВыбери формат:"
    )
    kb = kb_chakra_menu(user_id in ADMIN_IDS, has_guest=bool(guest))
    if edit:
        await target_msg.edit_text(text, reply_markup=kb)
    else:
        await target_msg.answer(text, reply_markup=kb)


@chakras_router.callback_query(F.data == "menu:chakras")
async def cb_chakras_menu(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(None)
    await render_chakras_menu(call.message, call.from_user.id, state, edit=True)


@chakras_router.callback_query(F.data.startswith("chk_guest:"))
async def cb_chakra_guest(call: CallbackQuery, state: FSMContext) -> None:
    action = call.data.split(":", 1)[1]
    if action == "clear":
        await state.update_data(chk_guest=None)
        await render_chakras_menu(call.message, call.from_user.id, state, edit=True)
        return
    await call.message.edit_text(
        "👤 Чакровый аудит для другого человека (твой основной профиль останется без изменений).\n\n"
        "Выбери пол человека, на которого делаем разбор:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="👩 Женский", callback_data="chk_g_gender:Женский"),
                InlineKeyboardButton(text="👨 Мужской", callback_data="chk_g_gender:Мужской"),
            ],
            [InlineKeyboardButton(text="⬅️ Отмена", callback_data="menu:chakras")],
        ]),
    )


@chakras_router.callback_query(F.data.startswith("chk_g_gender:"))
async def cb_chk_g_gender(call: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(chk_temp_g_gender=call.data.split(":", 1)[1])
    await state.set_state(ChakraGuestStates.waiting_guest_name)
    await call.message.edit_text("✍️ Напиши имя человека, для которого делаем Чакровый аудит:")


@chakras_router.message(ChakraGuestStates.waiting_guest_name)
async def msg_chk_g_name(message: Message, state: FSMContext) -> None:
    if message.text and message.text.strip().startswith("/"):
        await cmd_start(message, state)
        return
    name = (message.text or "").strip()[:30]
    if not name:
        await message.answer("Напиши, пожалуйста, имя текстом.")
        return
    await state.update_data(chk_temp_g_name=name)
    await state.set_state(None)
    rows = [[InlineKeyboardButton(text=sign, callback_data=f"chk_g_zodiac:{sign}:{el}") for sign, el in ZODIAC_SIGNS[i : i + 3]] for i in range(0, len(ZODIAC_SIGNS), 3)]
    await message.answer(f"Выбери знак зодиака для {name}:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@chakras_router.callback_query(F.data.startswith("chk_g_zodiac:"))
async def cb_chk_g_zodiac(call: CallbackQuery, state: FSMContext) -> None:
    _, sign, el = call.data.split(":")
    data = await state.get_data()
    guest = {
        "display_name": data.get("chk_temp_g_name", "Гость"),
        "gender": data.get("chk_temp_g_gender", "Женский"),
        "zodiac": sign,
        "zodiac_element": el,
    }
    await state.update_data(chk_guest=guest)
    await render_chakras_menu(call.message, call.from_user.id, state, edit=True)


@chakras_router.callback_query(F.data.startswith("chk_toc:"))
async def cb_chakra_toc(call: CallbackQuery) -> None:
    reading_id = int(call.data.split(":")[1])
    reading = get_reading(reading_id)
    if not reading or reading["user_id"] != call.from_user.id:
        await call.answer("Расклад не найден.", show_alert=True)
        return
    stages = reading.get("stage_texts") or {}
    stage_buttons = [
        ("Этап 1 (Нижний контур 1–3)", "c1"),
        ("Этап 2 (Верхний контур 4–7)", "c2"),
        ("Этап 3 (Финал и сказка)", "c3"),
    ]
    rows = [[InlineKeyboardButton(text=f"📄 {title}", callback_data=f"chk_view:{reading_id}:{code}")] for title, code in stage_buttons if title in stages]
    rows.append([InlineKeyboardButton(text="⬅️ Назад к итогам", callback_data=f"h12_open:{reading_id}")])
    await call.message.edit_text("📖 Выбери этап Чакрового аудита для просмотра:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@chakras_router.callback_query(F.data.startswith("chk_view:"))
async def cb_chakra_view_stage(call: CallbackQuery) -> None:
    _, rid_str, code = call.data.split(":")
    reading_id = int(rid_str)
    reading = get_reading(reading_id)
    if not reading or reading["user_id"] != call.from_user.id:
        await call.answer("Расклад не найден.", show_alert=True)
        return
    cmap = {
        "c1": "Этап 1 (Нижний контур 1–3)",
        "c2": "Этап 2 (Верхний контур 4–7)",
        "c3": "Этап 3 (Финал и сказка)",
    }
    stages = reading.get("stage_texts") or {}
    text = stages.get(cmap.get(code, ""), "Блок не найден.")
    rows = []
    if "Этап 3 (Финал и сказка)" not in stages:
        rows.append([InlineKeyboardButton(text="▶️ Продолжить расклад", callback_data=f"h12_resume:{reading_id}")])
    rows.append([InlineKeyboardButton(text="📖 Вернуться к оглавлению", callback_data=f"chk_toc:{reading_id}")])
    back_kb = InlineKeyboardMarkup(inline_keyboard=rows)
    await send_or_edit_long(call.message, text, reply_markup=back_kb)


@chakras_router.callback_query(F.data.startswith("chk_mode:"))
async def cb_chakra_mode(call: CallbackQuery, state: FSMContext) -> None:
    mode = call.data.split(":", 1)[1]
    await state.update_data(chk_mode=mode, chk_partner=None)
    if mode == "pair":
        await call.message.edit_text(
            "💞 Чакровый резонанс в паре.\n\nВыбери пол партнёра:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="👨 Мужской", callback_data="chk_p_gender:Мужской"), InlineKeyboardButton(text="👩 Женский", callback_data="chk_p_gender:Женский")],
                [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:chakras")],
            ]),
        )
        return

    await state.set_state(ChakraStates.waiting_situation)
    prompt_txt = "Опиши ситуацию или состояние: что сейчас волнует и чего хочется?" if mode == "situation" else "Если на душе есть конкретная ситуация — напиши в двух словах, или нажми «Пропустить» для общего чекапа:"
    kb = None if mode == "situation" else InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⏭ Пропустить (общий чекап «Здесь и сейчас»)", callback_data="chk_skip_sit")]])
    await call.message.edit_text(f"✍️ {prompt_txt}\n(Пиши текстом).", reply_markup=kb)


@chakras_router.callback_query(F.data.startswith("chk_p_gender:"))
async def cb_chakra_partner_gender(call: CallbackQuery, state: FSMContext) -> None:
    p_gender = call.data.split(":", 1)[1]
    user = get_user(call.from_user.id)
    if user and user.get("gender") in ("Женский", "Мужской") and user["gender"] == p_gender:
        await state.clear()
        await call.message.edit_text(ILLEGAL_REPLY)
        return
    await state.update_data(chk_p_gender=p_gender)
    await state.set_state(ChakraStates.waiting_partner_name)
    await call.message.edit_text("✍️ Напиши имя партнёра:")


@chakras_router.message(ChakraStates.waiting_partner_name)
async def msg_chakra_partner_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()[:30]
    if not name:
        await message.answer("Напиши имя партнёра текстом.")
        return
    await state.update_data(chk_p_name=name)
    await state.set_state(None)
    rows = [[InlineKeyboardButton(text=sign, callback_data=f"chk_p_zodiac:{sign}:{el}") for sign, el in ZODIAC_SIGNS[i : i + 3]] for i in range(0, len(ZODIAC_SIGNS), 3)]
    await message.answer(f"Выбери знак зодиака для {name}:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@chakras_router.callback_query(F.data.startswith("chk_p_zodiac:"))
async def cb_chakra_partner_zodiac(call: CallbackQuery, state: FSMContext) -> None:
    _, sign, el = call.data.split(":")
    data = await state.get_data()
    partner = {"display_name": data.get("chk_p_name", "Партнёр"), "gender": data.get("chk_p_gender", "Мужской"), "zodiac": sign, "zodiac_element": el}
    await state.update_data(chk_partner=partner)
    await state.set_state(ChakraStates.waiting_situation)
    await call.message.edit_text(
        f"Записал: {partner['display_name']} ({sign}).\n\nЕсли есть конкретный вопрос по отношениям — напиши в двух словах, или нажми кнопку ниже:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⏭ Общий чакровый резонанс пары", callback_data="chk_skip_sit")]]),
    )
    
@chakras_router.callback_query(F.data == "chk_skip_sit")
async def cb_chakra_skip_sit(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(None)
    data = await state.get_data()
    await _launch_chakra_payment_or_start(call.message, call.from_user.id, data.get("chk_mode", "checkup"), "", data.get("chk_partner"), edit=True, target_guest=data.get("chk_guest"))


@chakras_router.message(ChakraStates.waiting_situation)
async def msg_chakra_situation(message: Message, state: FSMContext) -> None:
    if message.text and message.text.strip().startswith("/"):
        await cmd_start(message, state)
        return
    if not message.text:
        await message.answer("Напиши, пожалуйста, текстом.")
        return
    guard_msg = check_safety_guard(message.text)
    if guard_msg:
        await state.clear()
        await message.answer(guard_msg, reply_markup=kb_main_menu())
        return
    await state.set_state(None)
    data = await state.get_data()
    await _launch_chakra_payment_or_start(message, message.from_user.id, data.get("chk_mode", "checkup"), message.text.strip()[:900], data.get("chk_partner"), edit=False, target_guest=data.get("chk_guest"))


async def _launch_chakra_payment_or_start(target_msg: Message, user_id: int, mode: str, query_text: str, partner_profile: Optional[Dict[str, str]], edit: bool, target_guest: Optional[Dict[str, str]] = None) -> None:
    labels = {"checkup": "Чакровый чекап «Здесь и сейчас»", "situation": "Разбор ситуации через чакры", "pair": f"Чакровый резонанс с {partner_profile['display_name']}" if partner_profile else "Чакровый резонанс в паре"}
    full_label = labels.get(mode, "Чакровый аудит") + (f" | {query_text}" if query_text else "")
    effective_target = partner_profile if mode == "pair" else target_guest

    if user_id in ADMIN_IDS:
        wait_msg = await target_msg.edit_text("🧘 Настраиваюсь на твои центры и собираю Нижний контур (чакры 1–3)...") if edit else await target_msg.answer("🧘 Настраиваюсь на твои центры и собираю Нижний контур (чакры 1–3)...")
        await start_chakra_reading_execution(wait_msg, user_id, mode, full_label, partner_profile=effective_target)
        return

    order_id = create_pending_order(user_id, f"chakra_{mode}", full_label, {"partner": effective_target} if effective_target else None)
    if edit:
        await target_msg.delete()
    await target_msg.answer_invoice(
        title="Глубокий Чакровый аудит (7 центров)",
        description="Разбор 7 чакр + доп. карты + адресные практики + терапевтическая мини-сказка + 2 вопроса + PDF.",
        payload=f"pay_chakras:{order_id}",
        currency="XTR",
        prices=[LabeledPrice(label="Чакровый аудит", amount=PRICE_CHAKRAS)],
    )


async def start_chakra_reading_execution(status_msg: Message, user_id: int, mode: str, period_or_query: str, partner_profile: Optional[Dict[str, str]] = None) -> None:
    user = get_user(user_id)
    spread = draw_chakras_spread(mode)
    if mode == "pair" and partner_profile:
        spread["partner_profile"] = partner_profile
    reading_id = create_reading(user_id, "chakras", mode, period_or_query, spread, target_profile=partner_profile)
    reading = get_reading(reading_id)
    subject = get_reading_subject(user, reading) if mode != "pair" else user

    raw_text = await _ask_chakra_ai(build_chakra_stage_prompt(user, reading, [1, 2, 3], "Этап 1. Нижний контур: тело, опора и воля (чакры 1–3)"), max_tokens=2100)
    if raw_text.startswith("Сейчас связь с потоком карт временно прервалась"):
        await send_or_edit_long(status_msg, raw_text, reply_markup=kb_chakra_next(reading_id, "s1", "🔄 Попробовать ещё раз"))
        return

    full_s1 = f"🧘 ЧАКРОВЫЙ АУДИТ (7 ЦЕНТРОВ)\nДля кого: {subject['display_name']} ({subject['zodiac']})\nФормат: {period_or_query}\n{'—' * 24}\n\n" + raw_text
    save_stage_text(reading_id, "Этап 1 (Нижний контур 1–3)", full_s1)
    await send_or_edit_long(status_msg, full_s1, reply_markup=kb_chakra_next(reading_id, "s2", "➡️ Открыть Верхний контур (чакры 4–7)"))

    
@chakras_router.callback_query(F.data.startswith("chk_step:"))
async def cb_chakra_step(call: CallbackQuery) -> None:
    _, rid_str, step = call.data.split(":")
    reading_id = int(rid_str)
    lock_key = (reading_id, f"chk_{step}")
    if lock_key in ACTIVE_STEPS:
        await call.answer("Блок уже собирается, подожди пару секунд...")
        return
    reading = get_reading(reading_id)
    user = get_user(call.from_user.id)
    if not reading or not user:
        await call.answer("Расклад не найден.", show_alert=True)
        return

    ACTIVE_STEPS.add(lock_key)
    try:
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        wait_msg = await call.message.answer("⏳ Считываю следующий контур чакр...")
        err_prefix = "Сейчас связь с потоком карт временно прервалась"

        if step == "s1":
            subject = get_reading_subject(user, reading) if reading.get("mode") != "pair" else user
            raw_text = await _ask_chakra_ai(build_chakra_stage_prompt(user, reading, [1, 2, 3], "Этап 1. Нижний контур: тело, опора и воля (чакры 1–3)"), max_tokens=2100)
            if raw_text.startswith(err_prefix):
                await send_or_edit_long(wait_msg, raw_text, reply_markup=kb_chakra_next(reading_id, "s1", "🔄 Попробовать ещё раз"))
                return
            full_s1 = f"🧘 ЧАКРОВЫЙ АУДИТ (7 ЦЕНТРОВ)\nДля кого: {subject['display_name']} ({subject['zodiac']})\nФормат: {reading['period_or_query']}\n{'—' * 24}\n\n" + raw_text
            save_stage_text(reading_id, "Этап 1 (Нижний контур 1–3)", full_s1)
            await send_or_edit_long(wait_msg, full_s1, reply_markup=kb_chakra_next(reading_id, "s2", "➡️ Открыть Верхний контур (чакры 4–7)"))
        elif step == "s2":
            text = await _ask_chakra_ai(build_chakra_stage_prompt(user, reading, [4, 5, 6, 7], "Этап 2. Верхний контур: сердце, голос и смыслы (чакры 4–7)"), max_tokens=2300)
            if text.startswith(err_prefix):
                await send_or_edit_long(wait_msg, text, reply_markup=kb_chakra_next(reading_id, "s2", "🔄 Попробовать ещё раз"))
                return
            save_stage_text(reading_id, "Этап 2 (Верхний контур 4–7)", text)
            await send_or_edit_long(wait_msg, text, reply_markup=kb_chakra_next(reading_id, "s3", "✨ Открыть Финал: Узлы, практики и мини-сказку"))
        elif step == "s3":
            text = await _ask_chakra_ai(build_chakra_final_prompt(user, reading), max_tokens=3600)
            if text.startswith(err_prefix):
                await send_or_edit_long(wait_msg, text, reply_markup=kb_chakra_next(reading_id, "s3", "🔄 Попробовать ещё раз"))
                return
            save_stage_text(reading_id, "Этап 3 (Финал и сказка)", text)
            await send_or_edit_long(wait_msg, text)
            await call.message.answer(
                "Чакровый аудит завершён. У тебя есть 2 персональных уточняющих вопроса по этому раскладу.\n\nКогда будешь готов(а) — скачай именную PDF-книгу Чакрового аудита:",
                reply_markup=kb_chakra_final(reading_id, reading["questions_left"]),
            )
    finally:
        ACTIVE_STEPS.discard(lock_key)
@chakras_router.callback_query(F.data.startswith("chk_ask:"))
async def cb_chakra_ask(call: CallbackQuery, state: FSMContext) -> None:
    reading_id = int(call.data.split(":")[1])
    reading = get_reading(reading_id)
    if not reading or reading["questions_left"] <= 0:
        await call.answer("Лимит вопросов исчерпан.", show_alert=True)
        return
    await state.set_state(ChakraStates.waiting_question)
    await state.update_data(chk_reading_id=reading_id)
    await call.message.answer(f"Напиши свой уточняющий вопрос (осталось: {reading['questions_left']}):")


@chakras_router.message(ChakraStates.waiting_question)
async def msg_chakra_question(message: Message, state: FSMContext) -> None:
    if not message.text:
        return
    data = await state.get_data()
    reading_id = data.get("chk_reading_id")
    await state.clear()
    reading = get_reading(reading_id)
    user = get_user(message.from_user.id)
    if not reading or not user or reading["questions_left"] <= 0:
        await message.answer("Расклад закрыт для вопросов.", reply_markup=kb_main_menu())
        return
    q_txt = message.text.strip()[:800]
    guard_msg = check_safety_guard(q_txt)
    if guard_msg:
        await message.answer(guard_msg, reply_markup=kb_chakra_final(reading_id, reading["questions_left"]))
        return
    wait_msg = await message.answer("🔍 Смотрю глубже по твоим центрам...")
    ans = await _ask_chakra_ai(build_chakra_qa_prompt(user, reading, q_txt), max_tokens=1800)
    if ans.startswith("Сейчас связь с потоком карт временно прервалась"):
        await send_or_edit_long(wait_msg, ans, reply_markup=kb_chakra_final(reading_id, reading["questions_left"]))
        return
    new_left = reading["questions_left"] - 1
    save_qa_entry(reading_id, q_txt, ans, new_left)
    await send_or_edit_long(wait_msg, ans, reply_markup=kb_chakra_final(reading_id, new_left))


@chakras_router.callback_query(F.data.startswith("chk_pdf:"))
async def cb_chakra_pdf(call: CallbackQuery) -> None:
    reading_id = int(call.data.split(":")[1])
    reading = get_reading(reading_id)
    user = get_user(call.from_user.id)
    if not reading or not user:
        await call.answer("Расклад не найден.", show_alert=True)
        return
    await call.answer("Собираю PDF-книгу Чакрового аудита...")
    pdf_bytes = await asyncio.to_thread(generate_chakra_pdf_bytes, user, reading)
    subject = get_reading_subject(user, reading) if reading.get("mode") != "pair" else user
    safe_name = re.sub(r"[^\wа-яА-ЯёЁ_-]", "_", subject["display_name"]).strip("_") or "Client"
    await call.message.answer_document(
        document=BufferedInputFile(pdf_bytes, filename=f"Chakry_Audit_{safe_name}.pdf"),
        caption="Твоя персональная книга Чакрового аудита готова.",
    )

@router.message(F.text.startswith("/broadcast"))
async def cmd_broadcast(message: Message) -> None:
    if message.from_user.id not in ADMIN_IDS:
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 3 or parts[1] not in ("all", "free", "paid"):
        await message.answer(
            "Формат: /broadcast <сегмент> <текст>\n"
            "Сегменты:\n"
            "• all — всем в базе\n"
            "• free — кто ещё не покупал\n"
            "• paid — кто уже оплачивал"
        )
        return
    seg, text_to_send = parts[1], parts[2].strip()
    with db_connect() as conn:
        if seg == "all":
            rows = conn.execute("SELECT user_id FROM users").fetchall()
        elif seg == "paid":
            rows = conn.execute("SELECT DISTINCT user_id FROM payments").fetchall()
        else:
            rows = conn.execute("SELECT user_id FROM users WHERE user_id NOT IN (SELECT DISTINCT user_id FROM payments)").fetchall()
    uids = [r[0] for r in rows]
    status_msg = await message.answer(f"📣 Запускаю рассылку ({seg}) по {len(uids)} пользователям...")
    sent, blocked = 0, 0
    for uid in uids:
        try:
            await message.bot.send_message(uid, text_to_send)
            sent += 1
        except Exception:
            blocked += 1
        await asyncio.sleep(0.05)
    await status_msg.edit_text(f"✅ Рассылка ({seg}) завершена!\n• Доставлено: {sent}\n• Не доставлено (блок/удалён): {blocked}")

@router.message()
async def fallback_any_text(message: Message, state: FSMContext) -> None:
    await state.clear()
    uid = message.from_user.id
    user = get_user(uid)
    if not user or not user.get("gender") or not user.get("display_name") or not user.get("zodiac"):
        upsert_user(uid, username=message.from_user.username)
        await message.answer(
            "Чтобы начать работу с раскладами, сначала укажи свой пол 👇",
            reply_markup=kb_gender(),
        )
        return
    unf = get_last_unfinished_reading(uid)
    await message.answer(
        f"{user['display_name']}, используй кнопки меню ниже, чтобы выбрать расклад или открыть архив PDF 👇",
        reply_markup=kb_main_menu(unf["id"] if unf else None),
    )


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN в переменных окружения!")
    init_db()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=None))
    await bot.set_my_commands([BotCommand(command="start", description="🏠 Главное меню")])
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(chakras_router)
    dp.include_router(router)
    logger.info("Бот запущен...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
