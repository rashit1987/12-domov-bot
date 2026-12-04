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
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)
from openai import AsyncOpenAI


BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
API_KEY = (
    os.getenv("VSEGPT_API_KEY")
    or os.getenv("OPENAI_API_KEY")
    or os.getenv("API_KEY")
    or ""
).strip()
BASE_URL = os.getenv("OPENAI_BASE_URL", "https://vsegpt.ru").strip()
DATA_DIR = os.getenv("DATA_DIR", ".").strip() or "."
os.makedirs(DATA_DIR, exist_ok=True)

PRIMARY_MODEL = "google/gemini-3-flash-pre"
FALLBACK_MODEL = "openai/gpt-6-luna"
ADMIN_IDS = {610828745, 1273001338}
PRICE_12_HOUSES = 300
PRICE_CHAKRAS = 250
PRICE_COMBO = 480
DB_PATH = os.path.join(DATA_DIR, "tarot_flagship.db")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("flagship_tarot")
ai_client = AsyncOpenAI(api_key=API_KEY, base_url=BASE_URL)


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
    {"id": 16, "num": 16, "name": "XVI Башня", "suit": "Старший Аркан", "element": "Огонь", "astro": "Марс (резкий слом старого, кризис-очищение, внезапное освобождение от иллюзий)"},
    {"id": 17, "num": 17, "name": "XVII Звезда", "suit": "Старший Аркан", "element": "Воздух", "astro": "Водолей (вдохновение, надежда, взгляд в будущее, исцеление и перспективы)"},
    {"id": 18, "num": 18, "name": "XVIII Луна", "suit": "Старший Аркан", "element": "Вода", "astro": "Рыбы (туман, иллюзии, глубинные страхи, сны, скрытые мотивы)"},
    {"id": 19, "num": 19, "name": "XIX Солнце", "suit": "Старший Аркан", "element": "Огонь", "astro": "Солнце (ясность, триумф, радость жизни, открытость и тепло)"},
    {"id": 20, "num": 20, "name": "XX Суд", "suit": "Старший Аркан", "element": "Огонь", "astro": "Плутон (пробуждение, кармический итог, перерождение, зов к новому этапу)"},
    {"id": 21, "num": 21, "name": "XXI Мир", "suit": "Старший Аркан", "element": "Земля", "astro": "Сатурн (завершение цикла, зрелость, целостность и заслуженный результат)"},
]
SUITS_META = {
    "Жезлов": "Огонь",
    "Кубков": "Вода",
    "Мечей": "Воздух",
    "Пентаклей": "Земля",
}

RANKS_META = [
    ("Туз", 1, "Числовой"),
    ("2", 2, "Числовой"),
    ("3", 3, "Числовой"),
    ("4", 4, "Числовой"),
    ("5", 5, "Числовой"),
    ("6", 6, "Числовой"),
    ("7", 7, "Числовой"),
    ("8", 8, "Числовой"),
    ("9", 9, "Числовой"),
    ("10", 10, "Числовой"),
    ("Паж", 0, "Фигурный"),
    ("Рыцарь", 0, "Фигурный"),
    ("Королева", 0, "Фигурный"),
    ("Король", 0, "Фигурный"),
]

COURT_PROFILES = {
    ("Паж", "Жезлов", False): "человек-искра без инструкции — свежая пажская новизна, загорелся идеей, глаза горят, энтузиазма вагон при минимуме опыта",
    ("Паж", "Жезлов", True): "вспышка впустую — много громких обещаний и шума на старте, но запал быстро сдувается и дело бросается",
    ("Паж", "Кубков", False): "живая пажская новизна и трогательная открытость — свежий эмоциональный импульс, флирт, влюблённость или творческое любопытство",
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
    ("Королева", "Мечей", False): "бритвенная ясность ума — флиртует через едкий сарказм на грани морального унижения, проверяет на прочность и режет иллюзии",
    ("Королева", "Мечей", True): "снежная королева с топором — холодная жестокость, мстительность и желание уколоть побольнее",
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

HEAVY_MAJOR_IDS = {12, 13, 15, 16, 18}
HEAVY_MINOR_NAMES = {
    "3 Мечей", "5 Мечей", "7 Мечей", "8 Мечей", "9 Мечей", "10 Мечей",
    "5 Пентаклей", "5 Кубков", "7 Кубков", "10 Жезлов",
}

HOUSES_META = {
    1: {
        "name": "1 дом — Личность, тело и проявленность",
        "element": "Огонь", "cross": "Кардинальный", "hemi_v": "Под горизонтом", "hemi_h": "Восток (Я сам)",
        "floors": (
            "1-й этаж: физическое тело, здоровье, энергия и внешность; "
            "2-й этаж: личная инициатива, характер, как тебя считывают люди при первой встрече; "
            "3-й этаж: личный бренд, выход из тени и способность монетизировать собственное имя."
        ),
    },
    2: {
        "name": "2 дом — Деньги, навыки и личный ресурс",
        "element": "Земля", "cross": "Фиксированный", "hemi_v": "Под горизонтом", "hemi_h": "Восток (Я сам)",
        "floors": (
            "1-й этаж: твой кошелёк, регулярный доход, траты и умение копить; "
            "2-й этаж: твёрдые навыки, ремесло и способность превращать свой труд в деньги; "
            "3-й этаж: самооценка, внутренний запас прочности и ощущение «я имею право на большее»."
        ),
    },
    3: {
        "name": "3 дом — Окружение, переговоры и движение",
        "element": "Воздух", "cross": "Мутабельный", "hemi_v": "Под горизонтом", "hemi_h": "Восток (Я сам)",
        "floors": (
            "1-й этаж: повседневное общение, звонки, переписки, документы и короткие поездки; "
            "2-й этаж: ближний круг (братья, сёстры, соседи, приятели) и информационный фон; "
            "3-й этаж: прикладное обучение, продающие тексты, переговоры и скорость принятия решений."
        ),
    },
    4: {
        "name": "4 дом — Дом, семья и внутренний тыл",
        "element": "Вода", "cross": "Кардинальный", "hemi_v": "Под горизонтом", "hemi_h": "Запад (Другие и мир)",
        "floors": (
            "1-й этаж: место жительства, быт, ремонт, покупка или аренда недвижимости; "
            "2-й этаж: отношения с родителями, семьёй, атмосфера внутри родных стен; "
            "3-й этаж: базовое чувство безопасности, психологическая опора и умение восстанавливать силы."
        ),
    },
    5: {
        "name": "5 дом — Любовь, творчество и вкус к жизни",
        "element": "Огонь", "cross": "Фиксированный", "hemi_v": "Под горизонтом", "hemi_h": "Запад (Другие и мир)",
        "floors": (
            "1-й этаж: влюблённость, романтика, флирт и букетно-конфетный драйв; "
            "2-й этаж: дети, хобби, творческие проекты и всё, что ты делаешь по любви, а не из-под палки; "
            "3-й этаж: здоровый азарт, умение радоваться результатам и разрешать себе удовольствие."
        ),
    },
    6: {
        "name": "6 дом — Работа, рутина, режим и здоровье",
        "element": "Земля", "cross": "Мутабельный", "hemi_v": "Под горизонтом", "hemi_h": "Запад (Другие и мир)",
        "floors": (
            "1-й этаж: ежедневная операционка, рабочие задачи, найм или система в своём деле; "
            "2-й этаж: режим дня, сон, питание и сигналы физического самочувствия; "
            "3-й этаж: дисциплина, умение наводить порядок в хаосе и отсекать лишнюю суету."
        ),
    },
    7: {
        "name": "7 дом — Партнёрство, брак и деловые союзы",
        "element": "Воздух", "cross": "Кардинальный", "hemi_v": "Над горизонтом", "hemi_h": "Запад (Другие и мир)",
        "floors": (
            "1-й этаж: серьёзные личные отношения, брак или выход на новый уровень с партнёром; "
            "2-й этаж: деловые партнёры, клиенты, контракты и честный баланс «даю — беру»; "
            "3-й этаж: твоё зеркало в других людях — какие качества в партнёрах будут подсвечивать твои зоны роста."
        ),
    },
    8: {
        "name": "8 дом — Кризисы, трансформация и большие ресурсы",
        "element": "Вода", "cross": "Фиксированный", "hemi_v": "Над горизонтом", "hemi_h": "Запад (Другие и мир)",
        "floors": (
            "1-й этаж: общие бюджеты, чужие деньги, инвестиции, налоги, кредиты и крупные суммы; "
            "2-й этаж: глубокая близость, страсть, доверие и проверка отношений на прочность; "
            "3-й этаж: выход из зоны комфорта, кризис-очищение и сброс старой кожи ради масштаба."
        ),
    },
    9: {
        "name": "9 дом — Масштаб, смыслы и дальние горизонты",
        "element": "Огонь", "cross": "Мутабельный", "hemi_v": "Над горизонтом", "hemi_h": "Запад (Другие и мир)",
        "floors": (
            "1-й этаж: дальние поездки, переезд, выход на новые рынки и расширение географии; "
            "2-й этаж: глубокое обучение, наставничество, передача опыта и экспертный авторитет; "
            "3-й этаж: смена масштаба мышления — переход от мелких тактических шагов к большой стратегии."
        ),
    },
    10: {
        "name": "10 дом — Карьера, статус, цель и признание",
        "element": "Земля", "cross": "Кардинальный", "hemi_v": "Над горизонтом", "hemi_h": "Восток (Я сам)",
        "floors": (
            "1-й этаж: карьерный взлёт, должность, официальный статус и главный результат периода; "
            "2-й этаж: профессиональная репутация, признание твоего веса и выход на новый уровень дохода; "
            "3-й этаж: личная ответственность, стратегическое планирование и умение держать планку."
        ),
    },
    11: {
        "name": "11 дом — Единомышленники, соцсети и будущее",
        "element": "Воздух", "cross": "Фиксированный", "hemi_v": "Над горизонтом", "hemi_h": "Восток (Я сам)",
        "floors": (
            "1-й этаж: друзья, команда, комьюнити и люди, с которыми ты смотришь в одну сторону; "
            "2-й этаж: соцсети, блоги, онлайн-проекты и масштабирование через аудиторию; "
            "3-й этаж: смелые планы на будущее, нестандартные идеи и свобода от старых рамок."
        ),
    },
    12: {
        "name": "12 дом — Подсознание, интуиция и скрытые течения",
        "element": "Вода", "cross": "Мутабельный", "hemi_v": "Над горизонтом", "hemi_h": "Восток (Я сам)",
        "floors": (
            "1-й этаж: уединение, тишина, информационный детокс и восстановление нервной системы; "
            "2-й этаж: скрытые страхи, самосаботаж, тайные процессы за спиной и неочевидные мотивы; "
            "3-й этаж: интуиция, сны, завершение отживших историй и внутренняя перезагрузка перед новым циклом."
        ),
    },
}


ZODIAC_SIGNS = [
    ("♈ Овен", "Огонь"), ("♉ Телец", "Земля"), ("♊ Близнецы", "Воздух"), ("♋ Рак", "Вода"),
    ("♌ Лев", "Огонь"), ("♍ Дева", "Земля"), ("♎ Весы", "Воздух"), ("♏ Скорпион", "Вода"),
    ("♐ Стрелец", "Огонь"), ("♑ Козерог", "Земля"), ("♒ Водолей", "Воздух"), ("♓ Рыбы", "Вода"),
]
def build_full_deck() -> List[Dict[str, Any]]:
    deck: List[Dict[str, Any]] = []
    for m in MAJOR_ARCANA:
        deck.append({
            "code": f"M_{m['id']}",
            "name": m["name"],
            "arcana_type": "Старший",
            "rank": m["name"],
            "num": m["num"],
            "suit": "Старший Аркан",
            "element": m["element"],
            "astro": m["astro"],
            "court_desc": "",
        })
    for suit_name, elem in SUITS_META.items():
        for rank_name, num_val, a_type in RANKS_META:
            full_name = f"{rank_name} {suit_name}"
            deck.append({
                "code": f"S_{suit_name}_{rank_name}",
                "name": full_name,
                "arcana_type": a_type,
                "rank": rank_name,
                "num": num_val,
                "suit": suit_name,
                "element": elem,
                "astro": "",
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
        return "ДИСКОМФОРТ / ПАДЕНИЕ В ДОМЕ: природа аркана конфликтует с задачами дома — требуется преодоление внутреннего сопротивления или тумана (опиши живым языком без астро-терминов)"
    return ""


def draw_12_houses_spread(mode: str) -> Dict[str, Any]:
    deck = build_full_deck()
    random.shuffle(deck)
    drawn = deck[:18]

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

        tension = 0
        if is_rev:
            tension += 2
        if card["arcana_type"] == "Старший" and int(card["code"].split("_")[1]) in HEAVY_MAJOR_IDS:
            tension += 4
        if card["name"] in HEAVY_MINOR_NAMES:
            tension += 3
        if "Конфликт стихий" in el_rel:
            tension += 1
        if "ДИСКОМФОРТ" in dignity:
            tension += 2
        if mode == "situation" and h_num in {1, 2, 6, 7, 8, 10, 12}:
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
    problem_count = 3 if sorted_by_tension[2]["tension"] >= 3 else 2
    problem_houses = sorted(sorted_by_tension[:problem_count], key=lambda x: x["house"])

    extra_idx = 12
    for ph in problem_houses:
        for role in ("Корень напряжения", "Экологичный выход"):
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
        if c["arcana_type"] == "Старший" or c["rank"] in ("Туз", "Король", "Королева"):
            significant_houses.append((item["house"], c["name"]))

    duplicates = {r: hs for r, hs in rank_groups.items() if len(hs) >= 2}

    aspects: List[str] = []
    for i in range(len(significant_houses)):
        for j in range(i + 1, len(significant_houses)):
            h1, n1 = significant_houses[i]
            h2, n2 = significant_houses[j]
            diff = abs(h1 - h2)
            dist = min(diff, 12 - diff)
            if dist == 6:
                aspects.append(f"Оппозиция (качели напротив) между {h1} домом ({n1}) и {h2} домом ({n2})")
            elif dist == 4:
                aspects.append(f"Тригон (мощная взаимная подпитка) между {h1} домом ({n1}) и {h2} домом ({n2})")
            elif dist == 3:
                aspects.append(f"Квадратура (острое трение и точка роста) между {h1} домом ({n1}) и {h2} домом ({n2})")
            elif dist == 2:
                aspects.append(f"Секстиль (возможность через инициативу) между {h1} домом ({n1}) и {h2} домом ({n2})")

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
    conn = sqlite3.connect(DB_PATH)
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
) -> None:
    existing = get_user(user_id)
    now = datetime.utcnow().isoformat()
    with db_connect() as conn:
        if not existing:
            conn.execute(
                """
                INSERT INTO users (user_id, username, display_name, gender, zodiac, zodiac_element, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, username or "", display_name or "", gender or "", zodiac or "", zodiac_element or "", now),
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
) -> int:
    now = datetime.utcnow().isoformat()
    with db_connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO readings (
                user_id, reading_type, mode, period_or_query,
                spread_json, stage_texts_json, qa_json, questions_left, pdf_expanded_text, created_at
            )
            VALUES (?, ?, ?, ?, ?, '{}', '[]', 2, '', ?)
            """,
            (user_id, reading_type, mode, period_or_query, json.dumps(spread_data, ensure_ascii=False), now),
        )
        return int(cur.lastrowid)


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
Ты — глубокий аналитик-таролог. Твой голос — органичный симбиоз трёх архетипов:
1) Королева Мечей: бритвенный ум, проницательность, умение видеть суть насквозь и без сюсюканья подсвечивать, где человек сам себе придумывает отговорки.
2) Король Жезлов: масштаб и внутренняя сила, рядом с которой любые проблемы сдуваются до размера понятных рабочих задач.
3) Король Кубков: мудрый, трезвый друг с большим жизненным опытом, который даёт спокойную психологическую опору без паники.

ЖЁСТКИЕ ПРАВИЛА ФОРМАТА И БЕЗОПАСНОСТИ:
- Пиши строго чистым текстом без символов markdown (** или # или __). Для акцентов используй только эмодзи или заглавные слова там, где уместно.
- Строго соблюдай род обращения (мужской или женский) согласно анкете клиента и обращайся на «ты» по указанному имени.
- НИКАКОЙ СУХОЙ АРИФМЕТИКИ И ПОДСЧЁТОВ В ТЕКСТЕ: не пиши фразы вроде «Воды — 4, Земли — 3» или «сумма 67 = 13». Переводи все расчёты сразу в живой смысл, суть и причинно-следственные связи.
- НИКАКИХ НАЗВАНИЙ ПЛАНЕТ И ЗНАКОВ ЗОДИАКА В ТРАКТОВКАХ КАРТ (не пиши «потому что Император это Овен» — передавай сразу характер энергии и событий).
- ЖЁСТКИЙ АНТИ-МАГУЙСКИЙ И АНТИ-РАДИКАЛЬНЫЙ ФИЛЬТР:
  * Никаких «порч, сглазов, проклятий, венцов безбрачия» и мистического запугивания.
  * Никаких медицинских диагнозов и отмены лечения врачей.
  * Никаких разрушительных советов с плеча («срочно разводись», «бросай работу в никуда без подушки», «влезай в долги»).
- Без «розовых очков»: честно обозначай риски, перевёрнутые искажения и теневые стороны карт, но каждый блок завершай трезвой опорой и конструктивным шагом.
"""


def clean_ai_text(text: str) -> str:
    text = text.replace("**", "").replace("###", "").replace("##", "").replace("#", "")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


async def ask_ai(user_prompt: str, max_tokens: int = 2400) -> str:
    for model_name in (PRIMARY_MODEL, FALLBACK_MODEL):
        try:
            resp = await ai_client.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": SYSTEM_PERSONA},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.72,
                max_tokens=max_tokens,
            )
            content = resp.choices[0].message.content or ""
            if content.strip():
                return clean_ai_text(content)
        except Exception as exc:
            logger.warning(f"Ошибка модели {model_name}: {exc}")
    return "Сейчас связь с потоком карт временно прервалась. Нажми кнопку ещё раз через пару секунд — твой расклад сохранён."


def format_house_context(item: Dict[str, Any], user_gender: str) -> str:
    c = item["card"]
    hm = item["house_meta"]
    lines = [
        f"ДОМ {item['house']}: {hm['name']}",
        f"Этажи дома: {hm['floors']}. Стихия дома: {hm['element']}.",
        f"Выпавшая карта: {c['name']} ({c['pos_label']}), масть/тип: {c['suit']} ({c['arcana_type']}), стихия карты: {c['element']}.",
        f"Взаимодействие стихий: {item['element_relation']}.",
    ]
    if c.get("astro"):
        lines.append(f"Скрытая природа Старшего Аркана (не называть планету/знак вслух): {c['astro']}.")
    if item.get("dignity"):
        lines.append(f"Положение аркана в доме: {item['dignity']}.")
    if c.get("court_desc"):
        lines.append(
            f"Характер придворной карты: {c['court_desc']}. "
            f"Определи по дому ({item['house']}) и полу клиента ({user_gender}), это сам клиент (его роль/навык) или конкретный человек со стороны."
        )
    if c.get("rank") == "Паж":
        lines.append("Не забудь раскрыть дыхание «пажской новизны» — свежей завязки, первого касания и отсутствия тяжелого багажа опыта.")
    return "\n".join(lines)


def build_houses_stage_prompt(
    user: Dict[str, Any],
    reading: Dict[str, Any],
    house_nums: List[int],
    stage_title: str,
) -> str:
    spread = reading["spread"]
    prev_summary = "\n".join(
        f"- {k}: {v[:280]}..." for k, v in reading["stage_texts"].items()
    )
    houses_block = "\n\n".join(
        format_house_context(next(h for h in spread["houses"] if h["house"] == hn), user["gender"])
        for hn in house_nums
    )
    if reading["mode"] == "period":
        time_rule = (
            f"ВРЕМЕННАЯ ОПТИКА — ПЕРСПЕКТИВА НА ПЕРИОД ({reading['period_or_query']}): "
            f"ЗАПРЕЩЕНО писать в настоящем моменте («сейчас у тебя в доме поселилось...», «в этот момент ты чувствуешь...»). "
            f"Говори строго как стратег о тенденциях, событиях и задачах на весь отрезок «{reading['period_or_query']}» "
            f"(«На дистанции этого периода...», «В течение года главная проверка здесь...», «К чему приведёт эта энергия...»)."
        )
    else:
        time_rule = (
            f"ВРЕМЕННАЯ ОПТИКА — РАЗБОР СИТУАЦИИ «{reading['period_or_query']}»: "
            f"покажи скрытую динамику этой ситуации, к чему она идёт при текущем раскладе и где точка перелома."
        )

    return f"""
Клиент: {user['display_name']}, пол: {user['gender']}, знак зодиака: {user['zodiac']} ({user['zodiac_element']}).
Текущий этап: {stage_title}.
{time_rule}

Кратко, что уже сказано на прошлых этапах (не повторяй советы и обороты):
{prev_summary or 'Это первый этап расклада.'}

Данные по домам текущего этапа:
{houses_block}

ЗАДАЧА НА ЭТОТ ЭТАП (пиши живо, хлёстко, как в нашей лучшей связке — остроумно, предметно, без гороскопной воды):
Раскрой каждый из трёх домов по строгому каркасу:
1) Заголовок: ДОМ №: НАЗВАНИЕ — КАРТА (прямая/перевёрнутая).
2) Разбор по этажам дома (строго 2–3 ключевых этажа из списка дома): не лей общую воду, а прямо разложи, как аркан проиграется на конкретных этажах (например, отдельно по деньгам/быту, отдельно по отношениям или внутреннему состоянию), учитывая перевёрнутость и стихию. Если дом в списке напряжённых ({spread['problem_house_nums']}), добавь в конце пометку: (Зона особого внимания — вскроем доп. картами в финале).
3) С новой строки: Практический шаг: 1–2 конкретных, жёстких и приземлённых действия на этот период, без общих фраз про «гармонию и принятие».
"""

def build_stage_5a_prompt(user: Dict[str, Any], reading: Dict[str, Any]) -> str:
    spread = reading["spread"]
    problem_blocks: List[str] = []
    for hn in spread["problem_house_nums"]:
        h_item = next(h for h in spread["houses"] if h["house"] == hn)
        ec1, ec2 = h_item["extra_cards"][0], h_item["extra_cards"][1]
        problem_blocks.append(
            f"Дом {hn} ({h_item['house_meta']['name']}) — базовая карта: {h_item['card']['name']} ({h_item['card']['pos_label']}).\n"
            f"  Доп. карта 1 (Корень напряжения): {ec1['name']} ({ec1['pos_label']}) {ec1.get('court_desc', '')}\n"
            f"  Доп. карта 2 (Экологичный выход): {ec2['name']} ({ec2['pos_label']}) {ec2.get('court_desc', '')}"
        )

    all_brief = "\n".join(
        f"Дом {h['house']}: {h['card']['name']} ({h['card']['pos_label']})" for h in spread["houses"]
    )
    quint = spread["quintessence"]

    return f"""
Клиент: {user['display_name']}, пол: {user['gender']}, знак зодиака: {user['zodiac']}.
Запрос: {reading['period_or_query']} (режим: {reading['mode']}).

Все 12 карт круга:
{all_brief}

Проблемные узлы с дополнительными картами:
{chr(10).join(problem_blocks)}

Квинтэссенция всего расклада (вычислена скрыто): {quint['name']} — {quint['astro']}.

ЗАДАЧА ДЛЯ ЭТАПА 5А (без сухих цифр и арифметики в тексте):
1) РАЗБОР ПРОБЛЕМНЫХ УЗЛОВ: по каждому проблемному дому чётко раскрой обе доп. карты — в чём настоящий «Корень напряжения» и какой конкретный «Экологичный выход» открывает вторая карта.
2) СВОДКА ПО 5 СФЕРАМ ЖИЗНИ (соединяя связанные дома):
   - 💰 Деньги и материальная база (2, 8, 10 дома)
   - 💼 Работа, карьера и реализация (1, 6, 10 дома)
   - ❤️ Любовь, отношения и семья (4, 5, 7 дома)
   - 🌿 Тело, здоровье и уровень энергии (1, 2, 6, 12 дома)
   - 🧭 Развитие, окружение и вектор (3, 9, 11, 12 дома)
3) 🛡 ЗОНА РИСКА И ТЕРРИТОРИЯ БЕЗОПАСНОСТИ: на основе 6, 8, 12 домов и напряжённых карт честно обозначь главные риски периода (бытовые, финансовые, эмоциональные, токсичные люди) и главную территорию безопасности (на что опираться и где держать тыл).
4) 👑 КВИНТЭССЕНЦИЯ РАСКЛАДА — {quint['name']}: раскрой главный жизненный урок и вектор всего расклада без упоминания формул и подсчёта чисел.
"""


def build_stage_5b_prompt(user: Dict[str, Any], reading: Dict[str, Any]) -> str:
    an = reading["spread"]["analytics"]
    return f"""
Клиент: {user['display_name']}, пол: {user['gender']}, знак зодиака: {user['zodiac']} (родная стихия: {user['zodiac_element']}).
Запрос: {reading['period_or_query']}.

Скрытая аналитика круга (переведи в живой, глубокий смысл БЕЗ цифр, счёта и сухих списков):
- Распределение стихий в 12 домах: {an['elements']}
- Повторы номиналов (дубли рангов в домах): {an['duplicates'] or 'явных дублей нет'}
- Вес крестов (Кардинальные — старт/прорыв, Фиксированные — удержание/накопление, Мутабельные — гибкость/перестройка): {an['crosses']}
- Вертикальная ось (Под горизонтом 1–6 — внутренний фундамент; Над горизонтом 7–12 — социум и масштаб): {an['hemi_v']}
- Горизонтальная ось (Восток — руль в своих руках; Запад — события через других людей и обстоятельства): {an['hemi_h']}
- Главные углы (аспекты) между значимыми домами: {an['aspects'] or 'ровный фон без резких перекосов'}

ЗАДАЧА ДЛЯ ЭТАПА 5Б (Глубинная геометрия круга):
Напиши насыщенную, связную аналитическую главу из 4 подблоков (никаких чисел и сухой статистики, только живой разбор причинно-следственных связей):
1) Стихийный портрет периода в связке со знаком зодиака клиента ({user['zodiac']}): где попутный ветер, а где непривычная скорость или перекос.
2) Взаимосвязи домов и углы (подпитки и конфликты): объясни простым языком без астро-жаргона, какие сферы жизни в этом раскладе кормят друг друга, а где возникают качели и трение (плюс смысл повторяющихся номиналов, если они есть).
3) Темп и динамика круга (Кардинальные, Фиксированные и Мутабельные акценты): где придётся резко менять курс, где — держать оборону и копить, а где — проявлять гибкость.
4) Центр тяжести и полусферы: где сейчас главный фокус (внутренняя сборка или внешний социум) и насколько итог зависит от личной инициативы клиента против влияния других людей.
"""


def build_qa_prompt(user: Dict[str, Any], reading: Dict[str, Any], question: str) -> str:
    spread = reading["spread"]
    cards_summary = "\n".join(
        f"Дом {h['house']} ({h['house_meta']['name']}): {h['card']['name']} ({h['card']['pos_label']})"
        for h in spread["houses"]
    )
    return f"""
Клиент: {user['display_name']}, пол: {user['gender']}, знак зодиака: {user['zodiac']}.
Исходный запрос расклада: {reading['period_or_query']}.
Квинтэссенция: {spread['quintessence']['name']}.

Выпавшие карты по 12 домам:
{cards_summary}

Уточняющий вопрос клиента по этому раскладу:
«{question}»

ЗАДАЧА:
Ответь глубоко, предметно и без воды, опираясь строго на конкретные дома и карты этого расклада (укажи, какие именно дома дают ответ). Разбери:
1) В чём реальная причина или текущий узел по этому вопросу;
2) На что обратить внимание и что скорректировать в поведении/фокусе;
3) 2–3 конкретных, экологичных шага в реальности.
"""


def build_pdf_expand_prompt(user: Dict[str, Any], reading: Dict[str, Any]) -> str:
    stages = reading["stage_texts"]
    qa_text = "\n\n".join(
        f"Вопрос клиента: {item['q']}\nОтвет: {item['a']}" for item in reading["qa"]
    ) or "Дополнительных вопросов не задавалось."
    raw_all = "\n\n---\n\n".join(
        f"{k}:\n{v}" for k, v in stages.items()
    )
    return f"""
Клиент: {user['display_name']}, пол: {user['gender']}, знак зодиака: {user['zodiac']}.
Запрос: {reading['period_or_query']}.

Ниже черновик всех этапов расклада из чата:
{raw_all}

Уточняющие вопросы и ответы:
{qa_text}

ЗАДАЧА ДЛЯ ИМЕННОЙ PDF-КНИГИ:
Пересобери этот расклад в формат полноценного, красноречивого, но плотного и безводного персонального гайда:
- Каждый из 12 домов раскрой чуть глубже, чем в чате: строго 1.5–2 небольших абзаца (около 7–9 хлёстких предложений на дом) + развёрнутый практический «Совет для дома» (добавь второй этаж дома, тонкие психологические мотивы и конкретный жизненный сценарий).
- Сохрани и красиво оформи финальные главы: разбор проблемных узлов, сводку по 5 сферам, Зону риска и безопасности, Квинтэссенцию, Глубинную геометрию круга и раздел с вопросами и советами клиента.
- Строго без символов **, # и без сухих цифр/арифметики.
"""
def _wrap_pdf_lines(text: str, max_chars: int = 84) -> List[str]:
    out: List[str] = []
    for raw_para in text.split("\n"):
        para = "".join(ch for ch in raw_para if ord(ch) <= 0xFFFF).strip()
        if not para:
            out.append("")
            continue
        words = para.split(" ")
        cur = ""
        for w in words:
            if len(cur) + len(w) + 1 <= max_chars:
                cur = f"{cur} {w}".strip()
            else:
                if cur:
                    out.append(cur)
                cur = w
        if cur:
            out.append(cur)
    return out


def _cp1251_hex(s: str) -> str:
    return s.encode("cp1251", errors="replace").hex().upper()


def generate_pdf_bytes(user: Dict[str, Any], reading: Dict[str, Any], full_text: str) -> bytes:
    header_lines = [
        "ПЕРСОНАЛЬНЫЙ АСТРО-ТАРО РАЗБОР: 12 ДОМОВ",
        f"Для: {user['display_name']} ({user['zodiac']}) | Запрос: {reading['period_or_query']}",
        "",
        "КАРТА ВЫПАВШИХ АРКАНОВ ПО ДОМАМ:",
    ]
    for h in reading["spread"]["houses"]:
        c = h["card"]
        mark = " [Узел внимания]" if h["house"] in reading["spread"]["problem_house_nums"] else ""
        sphere = h["house_meta"]["name"].split("—")[1].strip()
        header_lines.append(f"Дом {h['house']} ({sphere}): {c['name']} ({c['pos_label']}){mark}")

    header_lines.append("")
    all_lines = header_lines + _wrap_pdf_lines(full_text, 84) + [
        "",
        "Мастерская осознанного Таро и авторских ловцов снов | vetkasnov.ru",
    ]

    pages_lines = [all_lines[i : i + 48] for i in range(0, len(all_lines), 48)] or [[""]]
    objects: List[bytes] = []

    def add_obj(data: bytes) -> int:
        objects.append(data)
        return len(objects)

    catalog_id = add_obj(b"<< /Type /Catalog /Pages 2 0 R >>")
    pages_id = add_obj(b"")
    font_id = add_obj(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )

    page_ids: List[int] = []
    for p_lines in pages_lines:
        cmds = ["BT", "/F1 10 Tf", "45 795 Td", "15 TL"]
        for line in p_lines:
            if line:
                cmds.append(f"<{_cp1251_hex(line)}> Tj")
            cmds.append("T*")
        cmds.append("ET")
        stream_raw = "\n".join(cmds).encode("latin1")
        comp = zlib.compress(stream_raw)
        c_id = add_obj(
            f"<< /Length {len(comp)} /Filter /FlateDecode >>\nstream\n".encode("latin1")
            + comp
            + b"\nendstream"
        )
        p_id = add_obj(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {c_id} 0 R >>".encode("latin1")
        )
        page_ids.append(p_id)

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("latin1")

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{idx} 0 obj\n".encode("latin1"))
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin1"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin1"))

    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin1")
    )
    return bytes(pdf)
class BotStates(StatesGroup):
    waiting_name = State()
    waiting_situation = State()
    waiting_question = State()


def kb_main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"🌌 12 домов Таро ({PRICE_12_HOUSES} ⭐)", callback_data="menu:12houses")],
            [InlineKeyboardButton(text="🔮 Чакровый аудит (скоро открытие)", callback_data="menu:chakras_soon")],
            [InlineKeyboardButton(text="👤 Мой профиль", callback_data="menu:profile")],
        ]
    )


def kb_gender() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👩 Женский", callback_data="onb_gender:Женский"),
                InlineKeyboardButton(text="👨 Мужской", callback_data="onb_gender:Мужской"),
            ]
        ]
    )


def kb_zodiac() -> InlineKeyboardMarkup:
    rows = []
    for i in range(0, len(ZODIAC_SIGNS), 3):
        row = [
            InlineKeyboardButton(text=sign, callback_data=f"onb_zodiac:{sign}:{el}")
            for sign, el in ZODIAC_SIGNS[i : i + 3]
        ]
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_12_mode(is_admin: bool) -> InlineKeyboardMarkup:
    tag = "Бесплатно (Админ)" if is_admin else f"{PRICE_12_HOUSES} ⭐"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"🗓 Прогноз на период ({tag})", callback_data="h12_mode:period")],
            [InlineKeyboardButton(text=f"🎯 Разбор конкретной ситуации ({tag})", callback_data="h12_mode:situation")],
            [InlineKeyboardButton(text="✏️ Изменить данные гадающего", callback_data="profile:reset")],
            [InlineKeyboardButton(text="⬅️ В главное меню", callback_data="menu:home")],
        ]
    )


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


async def send_or_edit_long(
    target_msg: Message, text: str, reply_markup: Optional[InlineKeyboardMarkup] = None
) -> None:
    chunks = split_telegram_text(text)
    await target_msg.edit_text(
        chunks[0],
        reply_markup=reply_markup if len(chunks) == 1 else None,
    )
    for idx in range(1, len(chunks)):
        is_last = idx == len(chunks) - 1
        await target_msg.answer(
            chunks[idx],
            reply_markup=reply_markup if is_last else None,
        )


def kb_periods() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="На 1 месяц", callback_data="h12_per:Ближайший месяц"),
                InlineKeyboardButton(text="На 3 месяца", callback_data="h12_per:Ближайшие 3 месяца"),
            ],
            [
                InlineKeyboardButton(text="На полгода", callback_data="h12_per:Ближайшие 6 месяцев"),
                InlineKeyboardButton(text="На год", callback_data="h12_per:Предстоящий год"),
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:12houses")],
        ]
    )


def kb_next_stage(reading_id: int, next_step: str, label: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=label, callback_data=f"h12_step:{reading_id}:{next_step}")]
        ]
    )


def kb_final_actions(reading_id: int, q_left: int) -> InlineKeyboardMarkup:
    buttons = []
    if q_left > 0:
        buttons.append(
            [InlineKeyboardButton(text=f"✍️ Задать уточняющий вопрос (осталось {q_left})", callback_data=f"h12_ask:{reading_id}")]
        )
    buttons.append([InlineKeyboardButton(text="📄 Скачать полный расклад в PDF", callback_data=f"h12_pdf:{reading_id}")])
    buttons.append([InlineKeyboardButton(text="🏠 В главное меню", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)
router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    uid = message.from_user.id
    user = get_user(uid)
    if not user or not user.get("gender") or not user.get("display_name") or not user.get("zodiac"):
        upsert_user(uid, username=message.from_user.username)
        await message.answer(
            "Привет. Я помогу разложить твой период или сложную жизненную ситуацию по 12 домам Таро — глубоко, трезво, без воды и запугивания.\n\n"
            "Для начала выбери свой пол, чтобы я обращался в правильном роде и точно считывал роли людей в раскладе:",
            reply_markup=kb_gender(),
        )
        return

    await message.answer(
        f"С возвращением, {user['display_name']} ({user['zodiac']}). Выбери формат работы:",
        reply_markup=kb_main_menu(),
    )


@router.callback_query(F.data.startswith("onb_gender:"))
async def cb_onb_gender(call: CallbackQuery, state: FSMContext) -> None:
    gender = call.data.split(":", 1)[1]
    upsert_user(call.from_user.id, username=call.from_user.username, gender=gender)
    tg_name = call.from_user.first_name or "Друг"
    await state.set_state(BotStates.waiting_name)
    await call.message.edit_text(
        f"Записал. Как мне лучше к тебе обращаться?\n\n"
        f"Напиши имя сообщением или нажми кнопку ниже, чтобы оставить «{tg_name}»:",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text=f"Оставить «{tg_name}»", callback_data=f"onb_name:{tg_name}")]]
        ),
    )


@router.callback_query(F.data.startswith("onb_name:"))
async def cb_onb_name_btn(call: CallbackQuery, state: FSMContext) -> None:
    name = call.data.split(":", 1)[1]
    upsert_user(call.from_user.id, display_name=name)
    await state.clear()
    await call.message.edit_text(
        f"Приятно познакомиться, {name}. Теперь выбери свой знак зодиака — он нужен для точной сверки стихий в раскладе:",
        reply_markup=kb_zodiac(),
    )


@router.message(BotStates.waiting_name)
async def msg_onb_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()[:30]
    if not name:
        await message.answer("Напиши, пожалуйста, имя текстом.")
        return
    upsert_user(message.from_user.id, display_name=name)
    await state.clear()
    await message.answer(
        f"Приятно познакомиться, {name}. Теперь выбери свой знак зодиака:",
        reply_markup=kb_zodiac(),
    )


@router.callback_query(F.data.startswith("onb_zodiac:"))
async def cb_onb_zodiac(call: CallbackQuery) -> None:
    _, sign, el = call.data.split(":")
    upsert_user(call.from_user.id, zodiac=sign, zodiac_element=el)
    user = get_user(call.from_user.id)
    await call.message.edit_text(
        f"Профиль готов: {user['display_name']}, {user['gender']}, {sign}.\n\nВыбери нужный расклад:",
        reply_markup=kb_main_menu(),
    )


@router.callback_query(F.data == "menu:home")
async def cb_menu_home(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    user = get_user(call.from_user.id)
    name = user["display_name"] if user else "Друг"
    await call.message.edit_text(f"{name}, выбери раздел:", reply_markup=kb_main_menu())


@router.callback_query(F.data == "menu:profile")
async def cb_menu_profile(call: CallbackQuery) -> None:
    user = get_user(call.from_user.id)
    if not user:
        await call.answer("Нажми /start для настройки профиля", show_alert=True)
        return
    await call.message.edit_text(
        f"👤 Твой профиль:\n"
        f"Имя: {user['display_name']}\n"
        f"Пол: {user['gender']}\n"
        f"Знак зодиака: {user['zodiac']} ({user['zodiac_element']})",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="✏️ Изменить данные", callback_data="profile:reset")],
                [InlineKeyboardButton(text="⬅️ В главное меню", callback_data="menu:home")],
            ]
        ),
    )


@router.callback_query(F.data == "profile:reset")
async def cb_profile_reset(call: CallbackQuery) -> None:
    await call.message.edit_text("Выбери пол:", reply_markup=kb_gender())


@router.callback_query(F.data == "menu:chakras_soon")
async def cb_chakras_soon(call: CallbackQuery) -> None:
    await call.answer("Чакровый аудит сейчас в финальной сборке — скоро откроем доступ!", show_alert=True)


@router.callback_query(F.data == "menu:12houses")
async def cb_12houses_intro(call: CallbackQuery) -> None:
    is_admin = call.from_user.id in ADMIN_IDS
    await call.message.edit_text(
        "🌌 Большой 12-домный расклад Таро\n\n"
        "Что входит в работу:\n"
        "• Разбор всех 12 домов по этажам жизни, стихиям и характеру арканов;\n"
        "• Дополнительные карты в 2–3 самых напряжённых узла (корень проблемы и экологичный выход);\n"
        "• Сводка по 5 сферам, зона риска и безопасности, Квинтэссенция и геометрия круга;\n"
        "• До 2 персональных уточняющих вопросов по раскладу;\n"
        "• Именной расширенный PDF-гайд со всеми разборами и советами.\n\n"
        "Выбери формат:",
        reply_markup=kb_12_mode(is_admin),
    )


@router.callback_query(F.data.startswith("h12_mode:"))
async def cb_12_mode(call: CallbackQuery, state: FSMContext) -> None:
    mode = call.data.split(":", 1)[1]
    if mode == "period":
        await call.message.edit_text("На какой отрезок времени делаем срез?", reply_markup=kb_periods())
    else:
        await state.set_state(BotStates.waiting_situation)
        await call.message.edit_text(
            "Опиши свою ситуацию одним текстовым сообщением: что сейчас происходит, в чём главный затык и какой результат хочешь получить.\n\n"
            "(Голосовые не принимаются — пиши текстом)."
        )
@router.callback_query(F.data.startswith("h12_per:"))
async def cb_12_period_chosen(call: CallbackQuery) -> None:
    period = call.data.split(":", 1)[1]
    await initiate_12_payment_or_start(call.message, call.from_user.id, "period", period, edit=True)


@router.message(BotStates.waiting_situation)
async def msg_12_situation(message: Message, state: FSMContext) -> None:
    if not message.text:
        await message.answer("Пожалуйста, опиши ситуацию текстом (голосовые не обрабатываются).")
        return
    query_text = message.text.strip()[:1200]
    await state.clear()
    await initiate_12_payment_or_start(message, message.from_user.id, "situation", query_text, edit=False)


PENDING_QUERIES: Dict[int, Tuple[str, str]] = {}


async def initiate_12_payment_or_start(
    target_msg: Message, user_id: int, mode: str, period_or_query: str, edit: bool
) -> None:
    if user_id in ADMIN_IDS:
        wait_msg = (
            await target_msg.edit_text("🔮 Тасую колоду и раскладываю 12 домов... Подожди 10–15 секунд.")
            if edit
            else await target_msg.answer("🔮 Тасую колоду и раскладываю 12 домов... Подожди 10–15 секунд.")
        )
        await start_12_reading_execution(wait_msg, user_id, mode, period_or_query)
        return

    PENDING_QUERIES[user_id] = (mode, period_or_query)
    if edit:
        await target_msg.delete()
    await target_msg.answer_invoice(
        title="Большой 12-домный расклад Таро",
        description="12 домов + доп. карты в проблемные узлы + 2 уточняющих вопроса + расширенный PDF-гайд.",
        payload="pay_12houses",
        currency="XTR",
        prices=[LabeledPrice(label="12 домов Таро", amount=PRICE_12_HOUSES)],
    )


@router.pre_checkout_query()
async def on_pre_checkout(pre_checkout: PreCheckoutQuery) -> None:
    await pre_checkout.answer(ok=True)


@router.message(F.successful_payment)
async def on_successful_payment(message: Message) -> None:
    uid = message.from_user.id
    mode, pq = PENDING_QUERIES.pop(uid, ("period", "Ближайшие 3 месяца"))
    wait_msg = await message.answer("✅ Оплата принята! Тасую колоду и собираю Первый этап (Дома 1–3)...")
    await start_12_reading_execution(wait_msg, uid, mode, pq)


async def start_12_reading_execution(
    status_msg: Message, user_id: int, mode: str, period_or_query: str
) -> None:
    user = get_user(user_id)
    spread = draw_12_houses_spread(mode)
    reading_id = create_reading(user_id, "12houses", mode, period_or_query, spread)
    reading = get_reading(reading_id)

    prompt = build_houses_stage_prompt(user, reading, [1, 2, 3], "Этап 1. Личный фундамент и ближний круг (Дома 1–3)")
    text = await ask_ai(prompt, max_tokens=2400)
    save_stage_text(reading_id, "Этап 1 (Дома 1–3)", text)

    await send_or_edit_long(
        status_msg,
        text,
        reply_markup=kb_next_stage(reading_id, "s2", "➡️ Открыть Этап 2 (Дома 4–6)"),
    )


@router.callback_query(F.data.startswith("h12_step:"))
async def cb_12_next_step(call: CallbackQuery) -> None:
    _, rid_str, step = call.data.split(":")
    reading_id = int(rid_str)
    reading = get_reading(reading_id)
    user = get_user(call.from_user.id)
    if not reading or not user:
        await call.answer("Расклад не найден.", show_alert=True)
        return

    await call.message.edit_reply_markup(reply_markup=None)
    wait_msg = await call.message.answer("⏳ Собираю следующий блок расклада...")

    if step == "s2":
        prompt = build_houses_stage_prompt(user, reading, [4, 5, 6], "Этап 2. Семья, любовь и рабочий ритм (Дома 4–6)")
        text = await ask_ai(prompt, max_tokens=2400)
        save_stage_text(reading_id, "Этап 2 (Дома 4–6)", text)
        await send_or_edit_long(wait_msg, text, reply_markup=kb_next_stage(reading_id, "s3", "➡️ Открыть Этап 3 (Дома 7–9)"))

    elif step == "s3":
        prompt = build_houses_stage_prompt(user, reading, [7, 8, 9], "Этап 3. Партнёрство, кризисы и масштаб (Дома 7–9)")
        text = await ask_ai(prompt, max_tokens=2400)
        save_stage_text(reading_id, "Этап 3 (Дома 7–9)", text)
        await send_or_edit_long(wait_msg, text, reply_markup=kb_next_stage(reading_id, "s4", "➡️ Открыть Этап 4 (Дома 10–12)"))

    elif step == "s4":
        prompt = build_houses_stage_prompt(user, reading, [10, 11, 12], "Этап 4. Карьера, планы и подсознание (Дома 10–12)")
        text = await ask_ai(prompt, max_tokens=2400)
        save_stage_text(reading_id, "Этап 4 (Дома 10–12)", text)
        await send_or_edit_long(wait_msg, text, reply_markup=kb_next_stage(reading_id, "s5", "✨ Открыть Финал: Проблемные узлы, Сферы и Геометрию"))

    elif step == "s5":
        text_5a = await ask_ai(build_stage_5a_prompt(user, reading), max_tokens=2800)
        save_stage_text(reading_id, "Этап 5А (Узлы, Сферы, Риски и Квинтэссенция)", text_5a)
        await send_or_edit_long(wait_msg, text_5a)

        wait_5b = await call.message.answer("🧭 Собираю глубинную геометрию круга (стихии, тригоны, кресты и полусферы)...")
        reading = get_reading(reading_id)
        text_5b = await ask_ai(build_stage_5b_prompt(user, reading), max_tokens=2600)
        save_stage_text(reading_id, "Этап 5Б (Геометрия круга)", text_5b)
        await send_or_edit_long(wait_5b, text_5b)

        await call.message.answer(
            "У тебя осталось 2 уточняющих вопроса по этому раскладу. Мы можем заглянуть глубже в любую сферу из твоих 12 домов — например, спросить:\n"
            "— Что конкретно сделать, чтобы встретить своего человека и не наступить на старые грабли?\n"
            "— Где лежит главный рычаг для роста финансов и на чём я сейчас теряю деньги?\n"
            "— Как экологично закрыть историю с бывшим или наладить контакт с нынешним партнёром?\n"
            "— Как пройти самый напряжённый узел этого периода без потерь?\n\n"
            "Когда задашь вопросы (или сразу, если всё понятно), нажми кнопку ниже, чтобы скачать расширенную именную PDF-книгу со всеми разборами и советами:",
            reply_markup=kb_final_actions(reading_id, 2),
        )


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
    wait_msg = await message.answer("🔍 Смотрю по твоим домам и картам...")
    answer_text = await ask_ai(build_qa_prompt(user, reading, q_text), max_tokens=2000)

    new_left = reading["questions_left"] - 1
    save_qa_entry(reading_id, q_text, answer_text, new_left)
    save_pdf_expanded_text(reading_id, "")

    await send_or_edit_long(
        wait_msg,
        answer_text,
        reply_markup=kb_final_actions(reading_id, new_left),
    )


@router.callback_query(F.data.startswith("h12_ask:"))
async def cb_12_ask_question(call: CallbackQuery, state: FSMContext) -> None:
    reading_id = int(call.data.split(":")[1])
    reading = get_reading(reading_id)
    if not reading or reading["questions_left"] <= 0:
        await call.answer("Лимит уточняющих вопросов по этому раскладу исчерпан.", show_alert=True)
        return
    await state.set_state(BotStates.waiting_question)
    await state.update_data(reading_id=reading_id)
    await call.message.answer(
        f"Напиши свой уточняющий вопрос текстом (осталось вопросов: {reading['questions_left']}):"
    )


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
    wait_msg = await message.answer("🔍 Смотрю по твоим домам и картам...")
    answer_text = await ask_ai(build_qa_prompt(user, reading, q_text), max_tokens=1800)

    new_left = reading["questions_left"] - 1
    save_qa_entry(reading_id, q_text, answer_text, new_left)
    save_pdf_expanded_text(reading_id, "")

    await wait_msg.edit_text(
        answer_text,
        reply_markup=kb_final_actions(reading_id, new_left),
    )


@router.callback_query(F.data.startswith("h12_pdf:"))
async def cb_12_download_pdf(call: CallbackQuery) -> None:
    reading_id = int(call.data.split(":")[1])
    reading = get_reading(reading_id)
    user = get_user(call.from_user.id)
    if not reading or not user:
        await call.answer("Расклад не найден.", show_alert=True)
        return

    wait_msg = await call.message.answer("📖 Собираю и оформляю твой расширенный именной PDF-гайд... Это займёт 15–20 секунд.")

    expanded = reading.get("pdf_expanded_text", "").strip()
    if not expanded:
        expanded = await ask_ai(build_pdf_expand_prompt(user, reading), max_tokens=4500)
        save_pdf_expanded_text(reading_id, expanded)

    pdf_bytes = generate_pdf_bytes(user, reading, expanded)
    doc = BufferedInputFile(pdf_bytes, filename=f"12_Domov_{user['display_name']}.pdf")
    await wait_msg.delete()
    await call.message.answer_document(
        document=doc,
        caption="Твой персональный гайд по 12 домам готов. Сохрани его себе, чтобы возвращаться к подсказкам в течение всего периода.",
    )


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN в переменных окружения!")
    init_db()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=None))
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    logger.info("Бот запущен...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
