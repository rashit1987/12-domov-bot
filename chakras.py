import asyncio
import logging
import os
import random
import re
from typing import Any, Dict, List, Optional
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
)
from fpdf import FPDF

logger = logging.getLogger("chakras_module")
chakras_router = Router()

CHAKRAS_META: Dict[int, Dict[str, str]] = {
    1: {
        "name": "1. Муладхара (Корневая, основание позвоночника)",
        "short": "Муладхара — Опора и тело",
        "element": "Земля",
        "focus": "физический тонус, базовое выживание, чувство безопасности, деньги на жизнь, светлые и защитные сценарии из детства (0–7 лет)",
    },
    2: {
        "name": "2. Свадхистана (Сакральная, низ живота)",
        "short": "Свадхистана — Чувства и радость",
        "element": "Вода",
        "focus": "телесные удовольствия, чувственность, творческий импульс, эмоции, способность радоваться жизни и расслабляться, женский цикл",
    },
    3: {
        "name": "3. Манипура (Солнечное сплетение)",
        "short": "Манипура — Воля и границы",
        "element": "Огонь",
        "focus": "личная воля, здоровые границы, самооценка, социальная проявленность, умение принимать решения и отстаивать своё место",
    },
    4: {
        "name": "4. Анахата (Сердечная, центр груди)",
        "short": "Анахата — Сердце и тепло",
        "element": "Воздух",
        "focus": "любовь к себе и близким, принятие, способность доверять, эмоциональная открытость, нежность и проживание обид",
    },
    5: {
        "name": "5. Вишудха (Горловая)",
        "short": "Вишудха — Голос и честность",
        "element": "Воздух",
        "focus": "самовыражение, честность в словах, умение говорить «нет» и заявлять о желаниях, творческая реализация через голос и идеи",
    },
    6: {
        "name": "6. Аджна (Межбровье)",
        "short": "Аджна — Интуиция и ясность",
        "element": "Вода",
        "focus": "ясность мышления, природная интуиция, умение видеть суть без иллюзий, ментальный перегруз или информационный туман",
    },
    7: {
        "name": "7. Сахасрара (Коронная, макушка)",
        "short": "Сахасрара — Смыслы и поток",
        "element": "Огонь",
        "focus": "большие смыслы, связь с собой и миром, доверие жизни, состояние выгорания или внутреннего потока",
    },
}
ELEMENT_PRACTICES_POOL: Dict[str, List[str]] = {
    "Земля": [
        "пройтись босиком по разным фактурам дома (дерево, ковёр, прохладный пол) 3–5 минут, возвращая внимание в стопы",
        "пропеть на выдохе низкий, глубокий грудной гул «ЛА-А-АМ» или «У-У-У», направляя вибрацию в таз и ноги",
        "прогулка в лесу или парке без телефона: обнять понравившееся дерево и найти глазами 3 маленькие детали, которые искренне порадуют душу («детский взгляд на мир»)",
        "заняться делом руками без оценки результата — перебрать крупу, замесить тесто, поработать с деревом, нитками или глиной",
        "тёплая ванна с морской или английской солью для снятия телесной усталости (если нет медицинских противопоказаний и комфортно телу)",
        "русская баня с берёзовым или дубовым веником и мягким контрастом (при отсутствии медицинских противопоказаний)",
        "тактильный якорь: держать на столе гладкий дымчатый кварц или чёрный турмалин из проверенного источника (исключая камни сомнительной добычи из неразрешённых зон)",
    ],
    "Вода": [
        "впитывание мягкого лунного света у открытого окна или на спокойной вечерней прогулке без спешки",
        "тёплый душ с представлением, как вода смывает весь чужой эмоциональный и информационный осадок дня",
        "интуитивный танец с закрытыми глазами под плавную музыку — мягкая раскачка таза, плеч и грудной клетки без контроля со стороны",
        "ароматерапия для дома или тела: капля сладкого апельсина, иланг-иланга или лаванды в диффузор (с обязательной проверкой на аллергию и противопоказания)",
        "мягкий самомассаж стоп, ладоней и зоны солнечного сплетения с тёплым маслом или кремом",
        "выпить не спеша кружку тёплого травяного чая (ромашка, мелисса, чабрец при отсутствии противопоказаний), чувствуя тепло ладонями",
        "розовый кварц или аметист у кровати как спокойный тактильный напоминатель о бережности к себе (только из проверенных магазинов)",
    ],
    "Огонь": [
        "впитывание утреннего или закатного солнечного света с закрытыми глазами 3–5 минут, чувствуя тепло на лице и груди",
        "ритмичное дыхание животом (активный выдох носом и свободный вдох) для сброса внутреннего зажима в солнечном сплетении",
        "прожигание натуральной восковой свечи вечером: 5 минут смотреть на живой огонь, отпуская накопившееся напряжение (помня о бытовой безопасности)",
        "похвалить себя вслух за базовые шаги сегодняшнего дня (проснулся, встал, сделал вдох) и поставить себе одну крошечную посильную цель на сегодня",
        "активная физическая разрядка — быстрая прогулка бодрым шагом, растяжка спины и плеч или работа с телом до приятного тепла",
        "пропевание звонкого звука «РА-А-АМ» в грудь и живот для возвращения чувства внутренней опоры и смелости",
    ],
    "Воздух": [
        "выговориться без цензуры безопасному ИИ-собеседнику, заранее попросив его быть добрым, мягким, поддерживающим другом и наставником — чтобы получить живое тепло и отклик",
        "пропевание протяжных гласных «И-И-И», «А-А-А» и мантры «ХА-А-АМ» на разной высоте голоса (в душе или в машине) для снятия кома в горле",
        "цифровая тишина за 1 час до сна: убрать телефон, проветрить комнату и дать глазам и мыслям отдохнуть",
        "квадратное дыхание (вдох 4 счета — пауза 4 — плавный выдох 4 — пауза 4) для остановки мыслемешалки",
        "художественная медитация-визуализация перед сном на расслабление мышц лица, челюсти, шеи и межбровья",
        "ароматерапия для ясности головы: эвкалипт, мята или шалфей (с обязательной оговоркой на самочувствие и отсутствие аллергии)",
    ],
}
CHAKRA_SYSTEM_PERSONA = """
Ты — глубокий, чуткий мастер чакрового Таро-аудита и бережный наставник.
Твой голос — это живой союз трёх архетипов:
1) II Верховная Жрица: многознающая тихая интуиция, которая без лишних расспросов заглядывает в самую глубину души, считывает скрытые переживания и читает между строк так, словно вы провели много часов в откровенных разговорах по душам.
2) XIX Солнце: живое, исцеляющее тепло и ясный свет — называет вещи своими именами просто, понятно, без тумана и запугивания, согревает и возвращает ощущение «с тобой всё в порядке».
3) XVII Звезда: чистый путеводный свет, вдохновение и мягкая надежда, которая бережно ведёт к восстановлению и питает терапевтическую сказку в финале.

ЖЕЛЕЗНЫЕ ПРАВИЛА ПОДАЧИ:
- НИКАКОГО ВИКТИМБЛЕЙДИНГА И ОБВИНЕНИЙ: категорически запрещены фразы «ты сама себе запрещаешь», «ты сама виновата», «у тебя блок». Вместо этого говори тепло и бережно: «оглянись, когда в последний раз ты позволяла себе по-настоящему выдохнуть и порадоваться жизни…», «похоже, ты слишком долго держала всё на одном дыхании…».
- СВЕТЛЫЕ И ЗАЩИТНЫЕ СЦЕНАРИИ: на 1-й чакре (Муладхара) и по всему раскладу обязательно подсвечивай не только защитные привычки прошлого, но и СВЕТЛЫЕ ресурсные сценарии из детства и прошлого опыта — ту природную силу, любопытство и тепло, на которые человек может опереться прямо сейчас.
- БЕРЕЖНЫЙ УЧЁТ ФИЗИОЛОГИИ НА 2-Й ЧАКРЕ: если на Свадхистане (2-я чакра) у женщины при просмотре настоящего времени выпадают острые или разрушительные карты (Башня, Трансформация/Смерть, 10 Мечей, 3 Мечей и т.п.), обязательно мягко и деликатно обозначь без нагнетания паники, что это может быть естественным отражением женского цикла, месячных или гормональной перестройки организма, а не катастрофой.
- ЭМПАТИЯ И ТОНКОЧУВСТВУЮЩАЯ НАТУРА: при водных картах, Жрице, Луне, Звезде или открытых верхних чакрах бережно отмечай, что клиент — тонкочувствующая натура, которая кожей улавливает внешние колебания, настроение людей и чужой эмоциональный фон.
- ПОХВАЛА ЗА БАЗОВЫЕ ШАГИ: никогда не требуй «вспомнить 3 великие победы за неделю» — вместо этого поддерживай право хвалить себя за каждый базовый шаг дня (проснулся, встал, сделал вдох) и ставить одну крошечную посильную цель.
- ОГОВОРКИ БЕЗОПАСНОСТИ: любые рекомендации по бане, ваннам с солью/травами и ароматерапии обязательно сопровождай мягкой оговоркой «если нет медицинских противопоказаний и аллергии». При упоминании природных камней/кристаллов обязательно добавляй пометку выбирать минералы только из проверенных источников, исключая камни сомнительного происхождения из неразрешённых мест добычи. Никаких «порч, сглазов, проклятий» и медицинских диагнозов.
- ПРИДВОРНЫЕ КАРТЫ: не привязывай ранг карты (Король/Королева/Рыцарь/Паж) к биологическому полу.
- ФОРМАТ: пиши чистым текстом без символов markdown (** или # или __). Не здоровайся в начале этапов и ответов на вопросы. Не используй слово «девичий/девичья» применительно к знаку Дева. Никакой сухой математики и процентов.
"""


class ChakraStates(StatesGroup):
    waiting_partner_name = State()
    waiting_situation = State()
    waiting_question = State()


def _clean_text(text: str) -> str:
    text = text.replace("**", "").replace("###", "").replace("##", "").replace("#", "")
    return re.sub(r"\n{3,}", "\n\n", text).strip()
def draw_chakras_spread(mode: str) -> Dict[str, Any]:
    from bot import COURT_PROFILES, HEAVY_MAJOR_ALWAYS, HEAVY_MAJOR_REV_ONLY, HEAVY_MINOR_ALWAYS, HEAVY_MINOR_REV_ONLY, build_full_deck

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
            tension = max(tension, calc_card_tension(c2, c2["reversed"]))
            if c1["element"] != c2["element"] and {c1["element"], c2["element"]} not in ({"Огонь", "Воздух"}, {"Земля", "Вода"}):
                tension += 1

        chakras_list.append({
            "num": c_num,
            "meta": CHAKRAS_META[c_num],
            "card": c1,
            "partner_card": c2,
            "tension": tension,
            "extra_cards": [],
        })
    sorted_t = sorted(chakras_list, key=lambda x: x["tension"], reverse=True)
    heavy = [x for x in sorted_t if x["tension"] >= 3]
    problem_nodes = sorted(heavy[:3], key=lambda x: x["num"]) if heavy else sorted(sorted_t[:2], key=lambda x: x["num"])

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
    selected_practices: Dict[int, List[str]] = {}
    for node in problem_nodes:
        el = node["card"]["element"]
        pool = [p for p in ELEMENT_PRACTICES_POOL.get(el, ELEMENT_PRACTICES_POOL["Земля"]) if p not in used_practices]
        if len(pool) < 2:
            pool = [p for p in ELEMENT_PRACTICES_POOL[node["meta"]["element"]] if p not in used_practices]
        chosen = random.sample(pool, k=min(2, len(pool)))
        used_practices.extend(chosen)
        selected_practices[node["num"]] = chosen

    return {
        "mode": mode,
        "chakras": chakras_list,
        "problem_nums": [n["num"] for n in problem_nodes],
        "waves": waves,
        "practices_by_node": selected_practices,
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
    spread = reading["spread"]
    is_pair = spread.get("mode") == "pair"
    partner = spread.get("partner_profile") or {}
    blocks = "\n\n".join(_format_chakra_item(next(x for x in spread["chakras"] if x["num"] == cn), is_pair) for cn in chakra_nums)
    prev_txt = "\n".join(f"- {k}: {v[:220]}..." for k, v in (reading.get("stage_texts") or {}).items())

    if is_pair:
        header_ctx = (
            f"Парный чакровый резонанс.\nПервый: {user['display_name']}, {user['gender']}, {user['zodiac']} ({user['zodiac_element']}).\n"
            f"Партнёр: {partner.get('display_name', '')}, {partner.get('gender', '')}, {partner.get('zodiac', '')} ({partner.get('zodiac_element', '')}).\n"
            f"Контекст: {reading['period_or_query']}.\n"
        )
        struct_rule = (
            "Каждую чакру оформляй СТРОГО так:\nЧАКРА №: НАЗВАНИЕ — КАРТА КЛИЕНТА / КАРТА ПАРТНЁРА\n"
            "Как звучит ваш дуэт: 2–3 тёплых предложения о сочетании ваших волн и стихий.\n"
            "Точка силы или разный ритм: где вы питаете друг друга или как бережно сгладить разницу скоростей.\n"
            "(Если статус «Узел внимания» — добавь строку: Точка внимания — вскроем этот узел дополнительными картами в финале.)"
        )
    else:
        header_ctx = f"Клиент: {user['display_name']}, пол: {user['gender']}, знак: {user['zodiac']} ({user['zodiac_element']}).\nЗапрос: {reading['period_or_query']}.\n"
        struct_rule = (
            "Каждую чакру оформляй СТРОГО так:\nЧАКРА №: НАЗВАНИЕ — КАРТА (прямая/перевёрнутая)\n"
            "Суть: 1–2 тёплых предложения о состоянии центра (без обвинений и без слова «запрет»).\n"
            "• Телесный и жизненный слой: как ощущается в теле и быту (для 1-й чакры — и светлый сценарий детства, и защитная привычка; для 2-й у женщины при острых картах — мягко про цикл).\n"
            "• Внутренний отклик и опора: на какое светлое качество опереться.\n"
            "Бережный шаг: 1 простое посильное действие.\n"
            "(Если статус «Узел внимания» — добавь строку: Точка внимания — вскроем этот узел дополнительными картами в финале.)"
        )

    return f"{header_ctx}Этап: {stage_label}.\nРанее: {prev_txt or 'первый этап'}.\n\nДанные:\n{blocks}\n\nЗАДАЧА (сразу с заголовка без приветствий):\n{struct_rule}"
def build_chakra_final_prompt(user: Dict[str, Any], reading: Dict[str, Any]) -> str:
    spread = reading["spread"]
    is_pair = spread.get("mode") == "pair"
    partner = spread.get("partner_profile") or {}
    nodes_txt: List[str] = []
    for cn in spread["problem_nums"]:
        node = next(x for x in spread["chakras"] if x["num"] == cn)
        ec1, ec2 = node["extra_cards"][0], node["extra_cards"][1]
        p_str = "; ".join(spread.get("practices_by_node", {}).get(cn, []))
        role1 = "Внешний фактор в паре" if is_pair else "Вклад внешнего мира"
        role2 = "Ключ к гармонии двоих" if is_pair else "Ключ к мягкому выравниванию"
        c_title = f"{node['card']['name']} + {node['partner_card']['name']}" if is_pair else f"{node['card']['name']} ({node['card']['pos_label']})"
        nodes_txt.append(f"Чакра {cn} ({node['meta']['short']}) — {c_title} | {role1}: {ec1['name']} ({ec1['pos_label']}) | {role2}: {ec2['name']} ({ec2['pos_label']}).\n  Практики: {p_str}")

    prev_stages = "\n".join(f"{k}: {v[:300]}..." for k, v in (reading.get("stage_texts") or {}).items())
    who_line = f"Пара: {user['display_name']} ({user['zodiac']}) и {partner.get('display_name', '')} ({partner.get('zodiac', '')})." if is_pair else f"Клиент: {user['display_name']}, {user['gender']}, {user['zodiac']}."

    return (
        f"{who_line}\nЗапрос: {reading['period_or_query']}.\nСистемные волны: {'; '.join(spread.get('waves', []))}.\n\n"
        f"Кратко из этапов:\n{prev_stages}\n\nУзлы и практики:\n" + "\n".join(nodes_txt) + "\n\n"
        "ЗАДАЧА ДЛЯ ФИНАЛА (без приветствий, 4 подзаголовка ЗАГЛАВНЫМИ БУКВАМИ):\n\n"
        "СИСТЕМНЫЙ ВЗГЛЯД: КАК ДВИЖЕТСЯ ЭНЕРГИЯ\n2 коротких абзаца о взаимосвязи чакр как единой системы, перетоке низ-верх и волне переживаний.\n\n"
        "ВСКРЫВАЕМ УЗЛЫ ВНИМАНИЯ ДОПОЛНИТЕЛЬНЫМИ КАРТАМИ\nДля каждого узла начни абзац названиями карт и разбери внешний фактор (снимая чувство вины) и ключ к выравниванию.\n\n"
        "АДРЕСНАЯ АПТЕЧКА ПРАКТИК ПОД ТВОИ УЗЛЫ\nИспользуй СТРОГО практики из списка выше (без шаблонных повторов), разбив от лайт-версии на 5 минут до глубокой перезагрузки. Обязательно добавь оговорки на врача/аллергию для ванн, бани и ароматов и про проверенные источники для камней.\n\n"
        "ТЕРАПЕВТИЧЕСКАЯ МИНИ-СКАЗКА\nКрасивая исцеляющая мини-сказка-притча (12–16 строк) с названием под главный узел этого расклада."
    )


def build_chakra_qa_prompt(user: Dict[str, Any], reading: Dict[str, Any], question: str) -> str:
    spread = reading["spread"]
    is_pair = spread.get("mode") == "pair"
    cards_brief = "\n".join(
        f"Чакра {x['num']} ({x['meta']['short']}): {x['card']['name']} ({x['card']['pos_label']})"
        + (f" + партнёр: {x['partner_card']['name']} ({x['partner_card']['pos_label']})" if is_pair and x.get("partner_card") else "")
        for x in spread["chakras"]
    )
    return f"Клиент: {user['display_name']} ({user['zodiac']}, {user['gender']}).\nКарты:\n{cards_brief}\n\nВопрос: «{question}»\n\nОтветь сразу по сути (без приветствий), тепло и бережно в стиле Жрицы, Солнца и Звезды, опираясь на конкретные чакры, с 2 посильными шагами."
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
    from bot import ZODIAC_GLYPHS, draw_ornament_divider

    spread = reading["spread"]
    is_pair = spread.get("mode") == "pair"
    partner = spread.get("partner_profile") or {}
    clean_z = re.sub(r"[^\w\sа-яА-ЯёЁ-]", "", user["zodiac"]).strip()
    glyph = ZODIAC_GLYPHS.get(clean_z, "✦")

    stages = reading.get("stage_texts") or {}
    blocks = [stages[k].strip() for k in ("Этап 1 (Нижний контур 1–3)", "Этап 2 (Верхний контур 4–7)", "Этап 3 (Финал и сказка)") if stages.get(k)]
    if reading.get("qa"):
        qa_lines = ["ОТВЕТЫ НА ТВОИ УТОЧНЯЮЩИЕ ВОПРОСЫ"] + [f"\nВопрос {i}: {q['q']}\nОтвет: {q['a']}" for i, q in enumerate(reading["qa"], 1)]
        blocks.append("\n".join(qa_lines))

    clean_body = re.sub(r"[^\w\s.,!?:;()%«»—–\-\"'•/\nа-яА-ЯёЁ]", "", "\n\n".join(blocks).replace("/", " / "))
    pdf = ChakraBookPDF()
    pdf.set_margins(left=22, top=20, right=22)
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()

    font_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "DejaVuSans.ttf")
    pdf.add_font("CustomSans", "", font_path)
    pdf.add_font("CustomSans", "B", font_path)
    who_title = f"Для кого: {user['display_name']} ({clean_z}) и {partner.get('display_name', '')}" if is_pair else f"Для кого: {user['display_name']} ({glyph} {clean_z})"
    q_disp = str(reading.get("period_or_query", ""))[:135]

    start_y = pdf.get_y()
    pdf.set_fill_color(244, 247, 252)
    pdf.set_draw_color(145, 165, 195)
    pdf.rect(pdf.l_margin, start_y, pdf.epw, 36, style="DF")
    pdf.set_xy(pdf.l_margin + 7, start_y + 6)
    pdf.set_font("CustomSans", "B", size=13)
    pdf.set_text_color(45, 55, 80)
    pdf.cell(pdf.epw - 14, 7, "ПЕРСОНАЛЬНЫЙ ЧАКРОВЫЙ АУДИТ (7 ЦЕНТРОВ)", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(pdf.l_margin + 7)
    pdf.set_font("CustomSans", size=10)
    pdf.cell(pdf.epw - 14, 6, who_title, align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(pdf.l_margin + 7)
    pdf.set_font("CustomSans", size=9)
    pdf.multi_cell(pdf.epw - 14, 5, f"Формат: {q_disp}", align="C")
    pdf.set_y(start_y + 42)

    pdf.set_font("CustomSans", "B", size=11)
    pdf.cell(0, 7, "КАРТА ВЫПАВШИХ АРКАНОВ ПО ЧАКРАМ", new_x="LMARGIN", new_y="NEXT")
    draw_ornament_divider(pdf)
    pdf.ln(4)

    for idx_c, item in enumerate(spread["chakras"]):
        c = item["card"]
        is_prob = item["num"] in spread["problem_nums"]
        mark = "  [Узел внимания]" if is_prob else ""
        pair_s = f" + {item['partner_card']['name']} ({item['partner_card']['pos_label']})" if is_pair and item.get("partner_card") else ""
        pdf.set_x(pdf.l_margin)
        pdf.set_fill_color(246, 248, 252) if idx_c % 2 == 0 else pdf.set_fill_color(255, 255, 255)
        pdf.set_font("CustomSans", "B" if is_prob else "", size=9.5)
        pdf.set_text_color(145, 55, 65) if is_prob else pdf.set_text_color(45, 45, 50)
        pdf.cell(pdf.epw, 6.2, f"  {item['meta']['short']}: {c['name']} ({c['pos_label']}){pair_s}{mark}", fill=True, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(8)
    sec_titles = ("СИСТЕМНЫЙ ВЗГЛЯД: КАК ДВИЖЕТСЯ ЭНЕРГИЯ", "ВСКРЫВАЕМ УЗЛЫ ВНИМАНИЯ ДОПОЛНИТЕЛЬНЫМИ КАРТАМИ", "АДРЕСНАЯ АПТЕЧКА ПРАКТИК ПОД ТВОИ УЗЛЫ", "ТЕРАПЕВТИЧЕСКАЯ МИНИ-СКАЗКА", "ОТВЕТЫ НА ТВОИ УТОЧНЯЮЩИЕ ВОПРОСЫ")
    for para in clean_body.split("\n"):
        line = para.strip()
        if not line or line.startswith(("🧘 ЧАКРОВЫЙ АУДИТ", "Для кого:", "Формат:", "———")):
            continue
        pdf.set_x(pdf.l_margin)
        if line.startswith("ЧАКРА ") and ":" in line:
            pdf.ln(5)
            draw_ornament_divider(pdf)
            pdf.ln(3.5)
            pdf.set_font("CustomSans", "B", size=11)
            pdf.set_text_color(55, 75, 115)
            pdf.multi_cell(pdf.epw, 6.5, f"✦ {line}")
        elif line in sec_titles or line.startswith("Вопрос "):
            pdf.ln(6)
            pdf.set_fill_color(242, 245, 251)
            pdf.set_font("CustomSans", "B", size=11)
            pdf.set_text_color(45, 55, 85)
            pdf.multi_cell(pdf.epw, 7.5, f"  {line}", fill=True)
        elif line.startswith("Бережный шаг:"):
            pdf.ln(2)
            pdf.set_fill_color(242, 248, 245)
            pdf.set_font("CustomSans", "B", size=9.8)
            pdf.set_text_color(45, 85, 65)
            pdf.multi_cell(pdf.epw, 6.2, f"  ➜ {line}", fill=True)
        else:
            pdf.set_font("CustomSans", size=10)
            pdf.set_text_color(38, 38, 42)
            pdf.multi_cell(pdf.epw, 6.2, line)

    pdf.ln(8)
    draw_ornament_divider(pdf)
    pdf.ln(4)
    pdf.set_font("CustomSans", size=8.5)
    pdf.set_text_color(120, 120, 125)
    pdf.multi_cell(pdf.epw, 4.8, "Мастерская осознанного Таро и авторских ловцов снов | vetkasnov.ru\nМатериал носит информационно-рекомендательный характер и не заменяет консультацию врача или психолога.", align="C")
    return bytes(pdf.output())
def kb_chakra_menu(is_admin: bool) -> InlineKeyboardMarkup:
    tag = "Бесплатно (Админ)" if is_admin else "250 ⭐"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🌿 Полный чекап «Здесь и сейчас» ({tag})", callback_data="chk_mode:checkup")],
        [InlineKeyboardButton(text=f"🎯 Разбор ситуации через чакры ({tag})", callback_data="chk_mode:situation")],
        [InlineKeyboardButton(text=f"💞 Чакровый резонанс в паре ({tag})", callback_data="chk_mode:pair")],
        [InlineKeyboardButton(text="🟣 Пополнить ⭐ через Kupikod (Карта / СБП)", url="https://" + "kupikod." + "com" + "/console/telegram")],
        [InlineKeyboardButton(text="⬅️ В главное меню", callback_data="menu:home")],
    ])


def kb_chakra_next(reading_id: int, step: str, label: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=label, callback_data=f"chk_step:{reading_id}:{step}")]])


def kb_chakra_final(reading_id: int, q_left: int) -> InlineKeyboardMarkup:
    rows = []
    if q_left > 0:
        rows.append([InlineKeyboardButton(text=f"✍️ Задать уточняющий вопрос (осталось {q_left})", callback_data=f"chk_ask:{reading_id}")])
    rows.append([InlineKeyboardButton(text="📄 Скачать Чакровый аудит в PDF", callback_data=f"chk_pdf:{reading_id}")])
    rows.append([InlineKeyboardButton(text="🏠 В главное меню", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _ask_chakra_ai(prompt: str, max_tokens: int = 2300) -> str:
    from bot import FALLBACK_MODEL, PRIMARY_MODEL, ai_client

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
                return _clean_text(content)
        except Exception as exc:
            logger.warning(f"Ошибка модели чакр {model_name}: {exc}")
            if idx == 0:
                await asyncio.sleep(1.0)
    return "Сейчас связь с потоком карт временно прервалась. Нажми кнопку ещё раз через пару секунд — твой расклад сохранён."


@chakras_router.callback_query(F.data == "menu:chakras")
async def cb_chakras_menu(call: CallbackQuery, state: FSMContext) -> None:
    from bot import ADMIN_IDS, get_user

    await state.clear()
    user = get_user(call.from_user.id)
    who = f"{user['display_name']}, {user['gender']}, {user['zodiac']}" if user else "не указан"
    await call.message.edit_text(
        f"🧘 ГЛУБОКИЙ ЧАКРОВЫЙ АУДИТ (7 ЦЕНТРОВ)\nПрофиль: {who}\n\n"
        "• Точечный срез по всем 7 чакрам (тело, светлые и защитные сценарии, эмоции, голос, интуиция и смыслы);\n"
        "• Системный анализ связей и волн переживаний между центрами;\n"
        "• Доп. карты в узлы внимания + адресная аптечка практик строго под твои стихии;\n"
        "• Именная терапевтическая мини-сказка + 2 уточняющих вопроса + PDF-книга.\n\nВыбери формат:",
        reply_markup=kb_chakra_menu(call.from_user.id in ADMIN_IDS),
    )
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
    await state.update_data(chk_p_gender=call.data.split(":", 1)[1])
    await state.set_state(ChakraStates.waiting_partner_name)
    await call.message.edit_text("✍️ Напиши имя партнёра:")


@chakras_router.message(ChakraStates.waiting_partner_name)
async def msg_chakra_partner_name(message: Message, state: FSMContext) -> None:
    from bot import ZODIAC_SIGNS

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
    await _launch_chakra_payment_or_start(call.message, call.from_user.id, data.get("chk_mode", "checkup"), "", data.get("chk_partner"), edit=True)


@chakras_router.message(ChakraStates.waiting_situation)
async def msg_chakra_situation(message: Message, state: FSMContext) -> None:
    if not message.text:
        await message.answer("Напиши, пожалуйста, текстом.")
        return
    await state.set_state(None)
    data = await state.get_data()
    await _launch_chakra_payment_or_start(message, message.from_user.id, data.get("chk_mode", "checkup"), message.text.strip()[:900], data.get("chk_partner"), edit=False)


async def _launch_chakra_payment_or_start(target_msg: Message, user_id: int, mode: str, query_text: str, partner_profile: Optional[Dict[str, str]], edit: bool) -> None:
    from bot import ADMIN_IDS, PRICE_CHAKRAS, create_pending_order

    labels = {"checkup": "Чакровый чекап «Здесь и сейчас»", "situation": "Разбор ситуации через чакры", "pair": f"Чакровый резонанс с {partner_profile['display_name']}" if partner_profile else "Чакровый резонанс в паре"}
    full_label = labels.get(mode, "Чакровый аудит") + (f" | {query_text}" if query_text else "")

    if user_id in ADMIN_IDS:
        wait_msg = await target_msg.edit_text("🧘 Настраиваюсь на твои центры и собираю Нижний контур (чакры 1–3)...") if edit else await target_msg.answer("🧘 Настраиваюсь на твои центры и собираю Нижний контур (чакры 1–3)...")
        await start_chakra_reading_execution(wait_msg, user_id, mode, full_label, partner_profile=partner_profile)
        return

    order_id = create_pending_order(user_id, f"chakra_{mode}", full_label, {"partner": partner_profile} if partner_profile else None)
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
    from bot import create_reading, get_reading, get_user, save_stage_text, send_or_edit_long

    user = get_user(user_id)
    spread = draw_chakras_spread(mode)
    if partner_profile:
        spread["partner_profile"] = partner_profile
    reading_id = create_reading(user_id, "chakras", mode, period_or_query, spread, target_profile=partner_profile)
    reading = get_reading(reading_id)

    raw_text = await _ask_chakra_ai(build_chakra_stage_prompt(user, reading, [1, 2, 3], "Этап 1. Нижний контур: тело, опора и воля (чакры 1–3)"), max_tokens=2100)
    if raw_text.startswith("Сейчас связь с потоком карт временно прервалась"):
        await send_or_edit_long(status_msg, raw_text, reply_markup=kb_chakra_next(reading_id, "s1", "🔄 Попробовать ещё раз"))
        return

    full_s1 = f"🧘 ЧАКРОВЫЙ АУДИТ (7 ЦЕНТРОВ)\nДля кого: {user['display_name']} ({user['zodiac']})\nФормат: {period_or_query}\n{'—' * 24}\n\n" + raw_text
    save_stage_text(reading_id, "Этап 1 (Нижний контур 1–3)", full_s1)
    await send_or_edit_long(status_msg, full_s1, reply_markup=kb_chakra_next(reading_id, "s2", "➡️ Открыть Верхний контур (чакры 4–7)"))
@chakras_router.callback_query(F.data.startswith("chk_step:"))
async def cb_chakra_step(call: CallbackQuery) -> None:
    from bot import ACTIVE_STEPS, get_reading, get_user, save_stage_text, send_or_edit_long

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
            raw_text = await _ask_chakra_ai(build_chakra_stage_prompt(user, reading, [1, 2, 3], "Этап 1. Нижний контур: тело, опора и воля (чакры 1–3)"), max_tokens=2100)
            if raw_text.startswith(err_prefix):
                await send_or_edit_long(wait_msg, raw_text, reply_markup=kb_chakra_next(reading_id, "s1", "🔄 Попробовать ещё раз"))
                return
            full_s1 = f"🧘 ЧАКРОВЫЙ АУДИТ (7 ЦЕНТРОВ)\nДля кого: {user['display_name']} ({user['zodiac']})\nФормат: {reading['period_or_query']}\n{'—' * 24}\n\n" + raw_text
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
            text = await _ask_chakra_ai(build_chakra_final_prompt(user, reading), max_tokens=2600)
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
    from bot import get_reading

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
    from bot import get_reading, get_user, kb_main_menu, save_qa_entry, send_or_edit_long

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
    from bot import get_reading, get_user

    reading_id = int(call.data.split(":")[1])
    reading = get_reading(reading_id)
    user = get_user(call.from_user.id)
    if not reading or not user:
        await call.answer("Расклад не найден.", show_alert=True)
        return
    await call.answer("Собираю PDF-книгу Чакрового аудита...")
    pdf_bytes = generate_chakra_pdf_bytes(user, reading)
    safe_name = re.sub(r"[^\wа-яА-ЯёЁ_-]", "_", user["display_name"]).strip("_") or "Client"
    await call.message.answer_document(
        document=BufferedInputFile(pdf_bytes, filename=f"Chakry_Audit_{safe_name}.pdf"),
        caption="Твоя персональная книга Чакрового аудита готова.",
    )
