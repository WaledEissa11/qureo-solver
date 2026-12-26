# -*- coding: utf-8 -*-
"""order_bot.py — بوت استقبال طلبات تنظيم البحث (بوت مستقل تمامًا).

بوت تاني خالص غير tg_bot: ليه توكنه الخاص، ومفتوح لأي حد عشان الطلاب اللي
مالهمش علاقة بالموقع يقدروا يطلبوا. مفيش فيه أي حاجة عن الموقع أو الإحصائيات
أو أي أمر إداري، ومش بيستورد tg_bot ولا بيشاركه التوكن.

الإعدادات (بالترتيب: متغير بيئة حقيقي، وبعده ~/.bahthlab.env):
    BOT_TOKEN         توكن البوت (الاسم القديم: ORDER_BOT_TOKEN أو
                      QUREO_ORDER_BOT_TOKEN)
    ADMIN_ID          شات صاحب المشروع اللي بيوصله الطلب (الاسم القديم:
                      QUREO_TG_CHAT)

التشغيل:
    python3 order_bot.py

لو التوكن مش موجود أو مش شكله صح والبوت شغال على طرفية، بيطلبه منك عند
التشغيل، بيقراه من غير ما يظهر على الشاشة، وبيحفظه في ~/.bahthlab.env.
على سيرفر (Railway مثلاً) مفيش طرفية: لازم BOT_TOKEN وADMIN_ID يبقوا في
متغيرات البيئة، وإلا البوت بيقف برسالة واضحة بدل ما يستنى حد يكتب.
"""
import getpass
import json
import os
import re
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.expanduser("~/.bahthlab.env")
def _data_dir():
    """مجلد البيانات: /data لو موجود وبيتكتب فيه (Volume)، وإلا جنب البوت."""
    try:
        if os.path.isdir("/data") and os.access("/data", os.W_OK):
            return "/data"
    except Exception:
        pass
    return BASE


# حالات الطلبات بتتخزن في ملف صغير، عشان تفضل بعد أي إعادة تشغيل.
ORDER_STATE_PATH = os.getenv(
    "QUREO_ORDER_STATE_FILE", os.path.join(_data_dir(), "order_state.json"))

# الطلب بيقعد مستني 20 دقيقة، وبعدها بيتشال عشان طلب نصّه ميكملش يفضل معلّق.
ORDER_TTL_SECONDS = 20 * 60

# الشاتات اللي بيتخزن فيها الطلبات وهي شغالة: chat_id (نص) -> {"step", "data", "ts"}
_ORDERS = {}

# الطلبات اللي اتبعتت لصاحب المشروع: order_id -> {"state", "chat", "ts"}
_ORDER_STATES = {}
_ORDER_COUNTER = [0]

# بيانات الخدمة اللي بتتقال للطالب.
SERVICE_PRICE = "300"
SERVICE_TEAM_MAX = 5

# ---------------------------------------------------------------- الرسايل

# الترحيب بالحرف اللي واليد كتبه. {name} = الاسم الأول من تيليجرام.
MSG_START = (
    "أهلاً بك\n"
    "مرحباً {name}، يسعدنا وجودك معنا. اختر ما تحتاجه من الأزرار.\n\n"
    "اختر الخدمة المناسبة لطلب بحثك:\n\n"
    "1. بحث فردي (طالب واحد) — 60 جنيه\n"
    "2. بحث جماعي لكل المواد (من 2 إلى 5 طلاب) — 60 جنيه للطالب\n\n"
    "ملحوظة: البحث يتم عمله على جميع المواد الـ4.\n\n"
    "اضغط على زر \"طلب بحث جديد\" بالأسفل لإرسال بياناتك."
)

# زرارين الخدمة تحت الترحيب. السعر واحد لكل المواد.
BTN_SINGLE = "بحث فردي — 60 جنيه"
BTN_GROUP = "بحث جماعي — 60 جنيه للطالب"

SERVICES = {
    "single": {"label": "بحث فردي (طالب واحد)", "short": "بحث فردي",
               "price": "60", "students": 1,
               "steps": ("name", "phone", "subject", "title")},
    # الجماعي 60 جنيه للطالب: 2 = 120، 3 = 180، 4 = 240، 5 = 300.
    "group": {"label": "بحث جماعي (من 2 إلى 5 طلاب)", "short": "بحث جماعي",
              "price": "60", "per_student": True, "students": None,
              "steps": ("name", "phone", "students", "subject", "title", "mates")},
}
DEFAULT_SERVICE = "group"
# الأسئلة بنص واليد بالحرف.
MSG_ASK_NAME = "اكتب اسمك بالكامل:"
MSG_ASK_PHONE = "اكتب رقمك (واتساب) للتواصل:"
MSG_BAD_PHONE = "الرقم ده مش شكله رقم موبايل. ابعته تاني بالشكل ده: 01012345678."
MSG_ASK_COUNT = "كم عدد الطلاب في البحث؟ (من 2 لـ5)"
MSG_BAD_COUNT = "العدد لازم يكون من 2 لـ 5. اكتب العدد تاني."
MSG_ASK_SUBJECT = "ما هي المادة أو اسم المشروع؟"
MSG_ASK_TITLE = "اكتب عنوان البحث زي ما تحب يطلع في الغلاف:"
MSG_BAD_TITLE = "العنوان قصير. اكتب عنوان أوضح للبحث:"
MSG_ASK_MATES = "اكتب أسماء باقي الطلاب ({n} أسماء، بينهم فاصلة):"
MSG_BAD_MATES = "محتاج اسم واحد على الأقل. اكتب أسماء باقي الطلاب بينهم فاصلة:"
# الجملة الأخيرة في رسالة الشكر ثابت لوحده عشان تتغير من مكان واحد.
MSG_DONE_TAIL = "لو مناسب، حوّل المبلغ كامل مقدم على فودافون كاش وابعت الموضوع — ونبدأ فوراً."
MSG_DELIVERY_LINE = "مدة التسليم: من 2 لـ3 أيام"
# رقم فودافون كاش: ثابت واحد هنا وبس. مفيش أي ملف تاني بيشاور عليه،
# ومفيش أي خاصية مبنية عليه.
VODAFONE_CASH_NUMBER = "01067267160"
MSG_PAYMENT_LINE = "طريقة الدفع: فودافون كاش على " + VODAFONE_CASH_NUMBER


def service_price(service, students=None):
    """سعر الخدمة: الفردي ثابت، والجماعي 60 جنيه للطالب × العدد."""
    svc = SERVICES.get(service) or SERVICES[DEFAULT_SERVICE]
    if not svc.get("per_student"):
        return str(svc["price"])
    try:
        n = int(students or 2)
    except (TypeError, ValueError):
        n = 2
    n = max(2, min(n, SERVICE_TEAM_MAX))
    return str(int(svc["price"]) * n)


def thank_you(data):
    """رسالة الشكر بنص واليد: المادة والعدد والسعر والتسليم وطريقة الدفع."""
    data = data or {}
    service = str(data.get("service") or DEFAULT_SERVICE)
    svc = SERVICES.get(service) or SERVICES[DEFAULT_SERVICE]
    price = str(data.get("price") or service_price(service, data.get("students")))
    name = str(data.get("name") or "")
    subject = str(data.get("subject") or "")
    students = str(data.get("students") or "1")
    return "\n".join([
        "أهلاً " + name + "، وصلنا طلبك الخاص بـ (" + subject + " - " + students + " طلاب).",
        "التكلفة: " + price + " جنيه",
        MSG_DELIVERY_LINE,
        MSG_PAYMENT_LINE,
        "",
        MSG_DONE_TAIL,
    ])
MSG_ORDERS_EMPTY = "مفيش طلبات مفتوحة دلوقتي. كل الطلبات اتأكدت واتسلمت أو اترفضت."
MSG_NO_PAPER = "الورقة: مفيش ورقة اتعملت للطلب ده"
# حالة المهمة في الموقع بلغة صاحب المشروع.
TASK_STATE_WORDS = {
    "created": "لسه بادئة",
    "running": "شغالة",
    "completed": "خلصت وجاهزة",
    "failed": "فشلت",
    "interrupted": "واقفة محتاجة استكمال",
    "stopped": "اتوقفت",
}
MSG_PROOF_ACK = "وصل الإثبات، هنراجعه ونأكد التحويل في أقرب وقت."
MSG_NO_OPEN_ORDER = ("مفيش طلب مفتوح على الشات ده. ابعت /طلب الأول، "
                     "وبعد ما تحوّل ابعت صورة التحويل.")
MSG_CANCELLED = "اتلغى الطلب. لو حابب تبدأ من جديد ابعت /طلب."
MSG_NOTHING_TO_CANCEL = "مفيش طلب شغال يتلغي. عايز تطلب؟ ابعت /طلب."
MSG_HINT = "لطلب تنظيم بحث ابعت /طلب."

# ردود تلقائية قصيرة على أسئلة الطلاب المتكررة (بالعامية، من غير رقم ولا رابط).
MSG_AUTO_PRICE = ("بحث فردي (طالب واحد) بـ60 جنيه، وبحث جماعي (من 2 لـ5 طلاب) "
                  "بـ60 جنيه للطالب، وكل المواد بنفس السعر.")
MSG_AUTO_DURATION = "التسليم من 2 لـ3 أيام."
MSG_AUTO_PAYMENT = "الدفع فودافون كاش على " + VODAFONE_CASH_NUMBER + " قبل بدء الشغل."
MSG_AUTO_HOWTO = "ابعت /طلب واختار الخدمة."
MSG_AUTO_SERVICE = "بننظم البحث ونظبط المراجع والتنسيق والتسليم."
MSG_AUTO_SUBJECTS = "كل المواد الـ4 بنفس السعر، مفيش فرق بين مادة ومادة."
MSG_AUTO_TEAM = "فردي لطالب واحد بـ60 جنيه، وجماعي من 2 لـ5 طلاب بـ60 جنيه للطالب."
MSG_AUTO_REFS = "بنجيب مراجع حقيقية ونتأكد إنها موجودة، وبتتكتب في آخر البحث."
MSG_AUTO_FORMAT = "بيوصلك ملف PDF منسق فيه عنوان وجداول ومراجع."
MSG_AUTO_LEVEL = "بنشتغل لطلاب البكالوريا والثانوي."
MSG_QUESTION_ACK = "سؤالك وصل، هنرد عليك في أقرب وقت."

# أزرار الإدارة تحت إشعار الطلب — لصاحب المشروع بس.
BTN_CONFIRM = "تأكيد التحويل"
BTN_REJECT = "رفض التحويل"
BTN_DELIVERED = "تم التسليم"
ADMIN_BUTTONS = (
    (BTN_CONFIRM, "paid"),
    (BTN_REJECT, "rejected"),
    (BTN_DELIVERED, "delivered"),
)

MSG_STUDENT_PAID = "تم تأكيد التحويل، بدأنا الشغل على بحثك."
MSG_STUDENT_REJECTED = "إثبات التحويل مش واضح أو المبلغ ناقص، ابعت إثبات تاني."
MSG_STUDENT_DELIVERED = "تم تسليم بحثك، بالتوفيق."
MSG_OWNER_PAID = "✅ اتأكد التحويل — الطلب {id} بقى مدفوع."
MSG_PAPER_STARTED = "الورقة: بدأت على الموقع."
MSG_PAPER_EXISTS = "الورقة: موجودة بالفعل، مش هتتعمل تاني."
MSG_PAPER_FAILED = "الورقة: مبدأتش — {reason} (الطلب مدفوع زي ما هو)."
MSG_OWNER_REJECTED = "🚫 اترفض التحويل — الطلب {id} بقى مرفوض."
MSG_OWNER_DELIVERED = "📦 اتسلم — الطلب {id} اتقفل."
MSG_NO_OWNER_CHAT = ("مفيش ADMIN_ID (أو QUREO_TG_CHAT) في الإعدادات، ومن غيره "
                     "مفيش حد يقدر يدير الطلبات. البوت مش هيشتغل.")
MSG_BAD_ADMIN_ID = ("ADMIN_ID (أو QUREO_TG_CHAT) لازم يكون آي دي صاحب المشروع الرقمي: "
                    "مش فاضي، ولا نص، ولا آي دي البوت نفسه. البوت مش هيشتغل.")

# الحالة: جديد -> مدفوع -> اتسلم، أو جديد -> مرفوض. مفيش رجوع لورا.
ORDER_STATES = {"new", "paid", "rejected", "delivered"}
_ALLOWED = {"paid": ("new",), "rejected": ("new",), "delivered": ("paid",)}


def question_notice(chat, text, username="", full_name=""):
    """إشعار صاحب المشروع بسؤال مش معروف — واضح إنه سؤال مش طلب."""
    user = ("@" + str(username)) if username else "مفيش يوزر"
    return "\n".join([
        "❓ سؤال من طالب (مش طلب)",
        "السؤال: " + " ".join(str(text or "").split()),
        "الاسم: " + (" ".join(str(full_name or "").split()) or "مفيش اسم"),
        "اليوزر: " + user,
        "",
        "الشات: " + str(chat),
        "الوقت: " + time.strftime("%Y-%m-%d %H:%M"),
    ])


# أي سؤال عن سياسة (تعديل، استرداد، ضمان، خصم، تأجيل) بيروح لصاحب المشروع:
# مفيش إجابة بتوعد بحاجة هو مقلش عليها.
_POLICY_WORDS = ("تعديل", "تعدل", "مراجعة", "استرداد", "استرجاع", "ضمان",
                 "خصم", "مجانا", "مجانًا", "تأجيل", "تاجيل", "فلوسي", "فلوسى")


def is_policy_question(text):
    folded = _fold(text)
    return any(_fold(w) in folded for w in _POLICY_WORDS)


def is_noise(text):
    """فاضي أو رموز/إيموجي/أرقام بس: دول بس اللي بيرجعوا للتوجيه."""
    folded = _fold(text)
    if not folded:
        return True
    words = folded.split()
    return len(words) == 1 and len(words[0]) <= 2

# (اسم المجموعة، الكلمات، الرد). المطابقة بتاخد أطول كلمة مطابقة، فـ«كام يوم»
# بتغلب «كام» اللي في مجموعة السعر.
# مجموعة التحية: ردها هو نص الترحيب نفسه (بيتبني بالاسم)، مش رد ثابت.
GREETING = "greeting"
GREETING_WORDS = ("السلام عليكم", "سلام عليكم", "اهلا", "أهلا", "هاي", "hi",
                  "hello", "صباح الخير", "مساء الخير", "ازيك", "إزيك", "عامل ايه")

AUTO_REPLIES = (
    ("price", ("بكام", "السعر", "سعر", "كام", "التكلفة", "تكلفة", "فلوس"),
     MSG_AUTO_PRICE),
    ("duration", ("كام يوم", "المدة", "مده", "امتى", "تسليم", "هيتسلم", "وقت"),
     MSG_AUTO_DURATION),
    ("payment", ("الدفع", "ادفع", "فودافون", "كاش", "الرقم", "طريقة الدفع"),
     MSG_AUTO_PAYMENT),
    ("howto", ("ازاي اطلب", "اطلب ازاي", "عايز بحث", "محتاج بحث", "الطلب",
               "احجز", "الحجز"), MSG_AUTO_HOWTO),
    ("service", ("بتعمل ايه", "بتعملوا ايه", "بتقدموا ايه", "بتنظموا ايه",
                 "الخدمة", "خدمتكم", "خدمة", "ايه ده", "بتعمل", "بتقدموا"),
     MSG_AUTO_SERVICE),
    ("subjects", ("المواد", "مادة", "كام مادة", "كل المواد", "المواد الاربعة",
                  "مواد"), MSG_AUTO_SUBJECTS),
    ("team", ("كام طالب", "جماعي", "فردي", "المجموعة", "عدد الطلاب", "فريق"),
     MSG_AUTO_TEAM),
    ("references", ("المراجع", "مرجع", "مراجع", "المصادر", "مصادر", "مصدر"),
     MSG_AUTO_REFS),
    ("format", ("شكل البحث", "الملف", "pdf", "التسليم فين", "بيوصل ازاي", "ملف",
                "وورد", "word"), MSG_AUTO_FORMAT),
    ("level", ("بكالوريا", "ثانوي", "جامعة", "الصف", "صف", "اعدادي"),
     MSG_AUTO_LEVEL),
    ("lost", ("فين", "ادوس فين", "اعمل ايه", "اعمل اي", "مش فاهم", "مش فاهمه",
              "ازاي", "ازاى", "مساعده", "مساعدة", "help"), MSG_HINT),
    (GREETING, GREETING_WORDS, None),
)

# رسايل التوكن. البوت هو اللي بيطلب التوكن بنفسه عشان مفيش شل ولا quoting.
MSG_TOKEN_ASK = (
    "مفيش توكن صالح للبوت.\n"
    "الصق توكن البوت من @BotFather هنا ودوس Enter "
    "(اللي هتلصقه مش هيظهر على الشاشة):"
)
MSG_TOKEN_BAD = (
    "شكل التوكن مش صح. المفروض يبقى بالشكل ده: 123456789:AAH... "
    "(من @BotFather). جرّب تاني:"
)
MSG_TOKEN_SAVE_FAILED = (
    "مش قادر أكتب التوكن في ~/.bahthlab.env. "
    "اتأكد من صلاحيات الملف (أو من إن البيت عندك بيتكتب فيه) وجرّب تاني."
)
MSG_TOKEN_GAVE_UP = "مفيش توكن صالح، البوت مش هيشتغل."
# على سيرفر مفيش طرفية: مفيش حد يكتب التوكن، فبنقف برسالة واضحة.
MSG_TOKEN_NO_TTY = (
    "مفيش توكن في متغيرات البيئة ولا في ملف الإعدادات، والبوت مش شغال على "
    "طرفية عشان يسأل. حدّد BOT_TOKEN في متغيرات البيئة (توكن من @BotFather) "
    "وشغّله تاني."
)

# رسايل التشغيل: هوية البوت، وتوكن غلط، ومشكلة شبكة.
MSG_BOT_RUNNING = "order_bot شغال كـ {username}"
MSG_BOT_WRONG_TOKEN = (
    "التوكن ده مش صح أو اتلغى، وتيليجرام رافض البوت. "
    "هات توكن جديد من @BotFather وشغّله تاني."
)
MSG_BOT_NO_CONNECTION = (
    "مش قادر أوصل لتيليجرام عشان أتأكد من التوكن ({reason}). "
    "البوت مش هيشتغل."
)
MSG_BOT_NETWORK = (
    "مش قادر أوصل لتيليجرام دلوقتي ({reason}). بحاول تاني كل 5 ثواني."
)
MSG_DATA_PATH = "حالة الطلبات بتتكتب في: {path}"
MSG_BOT_CONFLICT = (
    "في نسخة تانية من البوت شغالة على نفس التوكن (تيليجرام: Conflict). "
    "اقفل النسخة التانية عشان يفضل بوت واحد بس بيقرأ الرسايل."
)

START_COMMANDS = ("/طلب", "/order", "/start")
CANCEL_COMMANDS = ("/الغاء", "/cancel")
# أمر صاحب المشروع بس: الطلبات اللي لسه مفتوحة. مش في منيو تيليجرام
# عن قصد — الطالب مش محتاج يعرف إنه موجود.
ORDERS_COMMANDS = ("/orders", "/الطلبات")
HELP_COMMANDS = ("/help",)
PRICING_COMMANDS = ("/pricing",)
ABOUT_COMMANDS = ("/about",)

MSG_HELP = (
    "البوت ده لاستقبال طلبات تنظيم البحث.\n"
    "ابعت /طلب، اختار الخدمة، وهنسألك اسمك ورقمك والمادة.\n"
    "لو عندك سؤال، ابعت رسالة وهنرد عليك."
)
MSG_PRICING = (
    "الأسعار:\n"
    "• بحث فردي (طالب واحد) — 60 جنيه\n"
    "• بحث جماعي (من 2 لـ5 طلاب) — 60 جنيه للطالب\n"
    "• الأسعار دي لكل المواد\n"
    "التسليم: من 2 لـ3 أيام."
)
MSG_ABOUT = (
    "BahthLab — منصة لتنظيم الأبحاث العلمية.\n"
    "بنسلّم بحث منظم بالمراجع، من 2 لـ3 أيام.\n"
    "الدفع فودافون كاش قبل بدء الشغل."
)

# قايمة الأوامر اللي بتظهر في منيو تيليجرام (setMyCommands).
BOT_COMMANDS = [
    {"command": "start", "description": "بدء وحجز بحث جديد"},
    {"command": "طلب", "description": "طلب بحث"},
    {"command": "help", "description": "شرح طريقة الطلب والأسعار"},
    {"command": "pricing", "description": "الباقات ومدة التسليم"},
    {"command": "about", "description": "معلومات عن المنصة والدفع"},
]

# خطوات الطلب بقت في SERVICES: لكل خدمة خطواتها بالترتيب.
_STEPS = ("name", "phone", "students", "subject")


# ---------------------------------------------------------------- الإعدادات


def _read_env(path=None):
    out = {}
    try:
        with open(path or ENV_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    except Exception:
        pass
    return out


def load_env_file(path=None):
    """بيحمّل ملف الإعدادات (~/.bahthlab.env) في os.environ عند التشغيل.

    كده `python3 order_bot.py` بيشتغل من غير ما تعمل source للملف الأول.
    المفاتيح اللي موجودة في البيئة بتفضل زي ما هي (الشل هو الأول)، ومفيش أي
    قيمة بتتطبع. بيرجّع عدد المفاتيح اللي اتضافت.
    """
    added = 0
    for key, value in _read_env(path).items():
        if key and key not in os.environ:
            os.environ[key] = value
            added += 1
    return added


# شكل توكن تيليجرام: أرقام، نقطتين، وبعدهم حروف وأرقام ورموز _ و -.
_TOKEN_RE = re.compile(r"^\d{5,15}:[A-Za-z0-9_-]{20,}$")


def _valid_token(token):
    """صح لو شكل التوكن زي توكن تيليجرام (أرقام:حروف). مش بيتحقق من صلاحيته."""
    return bool(_TOKEN_RE.match(str(token or "").strip()))


def _write_env_token(token, path=None):
    """بيكتب التوكن في ~/.bahthlab.env.

    بيستبدل سطر ORDER_BOT_TOKEN الموجود (سطر واحد بس، حتى لو مكرر)، ويسيب
    كل سطر تاني زي ما هو، وبيعمل الملف لو مش موجود، وبيسيبه مقفول (600).
    بيرجّع المسار اللي اتكتب فيه.
    """
    path = path or ENV_PATH
    token = str(token or "").strip()
    lines = []
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        lines = []

    out = []
    written = False
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            out.append(line)
            continue
        key = stripped.split("=", 1)[0].strip()
        if key == "ORDER_BOT_TOKEN":
            if not written:
                out.append("ORDER_BOT_TOKEN=" + token)
                written = True
            continue  # أي سطر ORDER_BOT_TOKEN زيادة بيتشال
        out.append(line)
    if not written:
        out.append("ORDER_BOT_TOKEN=" + token)

    folder = os.path.dirname(os.path.abspath(path))
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return path


def ensure_token(path=None, tries=3):
    """بيرجّع توكن صالح، ولو مفيش بيسأل المستخدم بنفسه ويحفظه.

    السؤال بـ getpass عشان اللي بيتكتب ميظهرش على الشاشة. التوكن مبيتطبعش
    ومبيتكتبش في أي حتة غير ملف الإعدادات. بيرجّع "" لو مفيش توكن صالح.
    """
    token = _cfg()[0]
    if _valid_token(token):
        os.environ.setdefault("ORDER_BOT_TOKEN", token)
        return token

    # مفيش توكن ومفيش طرفية (سيرفر): وقفة واضحة بدل ما يستنى للأبد.
    if not _stdin_is_tty():
        print(MSG_TOKEN_NO_TTY)
        return ""

    for attempt in range(max(1, int(tries))):
        print(MSG_TOKEN_ASK if attempt == 0 else MSG_TOKEN_BAD)
        try:
            typed = getpass.getpass("")
        except (EOFError, KeyboardInterrupt):
            return ""
        typed = str(typed or "").strip()
        if not _valid_token(typed):
            continue
        try:
            _write_env_token(typed, path)
        except Exception:
            print(MSG_TOKEN_SAVE_FAILED)
            return ""
        os.environ["ORDER_BOT_TOKEN"] = typed
        return typed

    print(MSG_TOKEN_GAVE_UP)
    return ""


def _pick(*names, env=None):
    """أول قيمة موجودة: متغير بيئة حقيقي الأول، وبعده ملف الإعدادات."""
    for name in names:
        value = (os.getenv(name, "") or "").strip()
        if value:
            return value
    env = _read_env() if env is None else env
    for name in names:
        value = (env.get(name, "") or "").strip()
        if value:
            return value
    return ""


def _cfg():
    """(توكن البوت، شات صاحب المشروع).

    الأسماء اللي على المنصات (BOT_TOKEN و ADMIN_ID) الأول، وأسماء تيرمكس
    القديمة (ORDER_BOT_TOKEN / QUREO_TG_CHAT) لسه شغالة زي ما هي.
    """
    env = _read_env()
    token = _pick("BOT_TOKEN", "ORDER_BOT_TOKEN", "QUREO_ORDER_BOT_TOKEN", env=env)
    chat = _pick("ADMIN_ID", "QUREO_TG_CHAT", env=env)
    return token, chat


def _stdin_is_tty():
    """هل فيه طرفية حقيقية قدام البوت؟ (على سيرفر: لأ)"""
    try:
        return bool(sys.stdin) and sys.stdin.isatty()
    except Exception:
        return False


def _send(token, chat, text, buttons=None):
    """رسالة واحدة: النص والزراير في نفس النداء.

    رسالة فاضية ممنوعة خالص — لو مفيش نص مش بنبعت حاجة، عشان مفيش بالون
    فاضي يطلع للطالب.
    """
    text = str(text or "")
    if not text.strip():
        return
    payload = {"chat_id": chat, "text": text, "disable_web_page_preview": True}
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": buttons}
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        "https://api.telegram.org/bot" + token + "/sendMessage",
        data=data, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=20).read()


def _send_media(token, chat, file_id, caption="", kind="photo"):
    """بيبعت صورة أو ملف لصاحب المشروع بنفس الـfile_id اللي تيليجرام بعته.

    مفيش تنزيل ومفيش تخزين: تيليجرام بيقبل الـfile_id تاني على طول.
    """
    method = "sendDocument" if kind == "document" else "sendPhoto"
    field = "document" if kind == "document" else "photo"
    payload = {"chat_id": chat, field: file_id}
    caption = str(caption or "").strip()
    if caption:
        payload["caption"] = caption[:1000]
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        "https://api.telegram.org/bot" + token + "/" + method,
        data=data, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=30).read()


def _pick_attachment(msg):
    """(نوع المرفق، الـfile_id) من رسالة تيليجرام، أو ("", "") لو مفيش."""
    msg = msg or {}
    photos = msg.get("photo") or []
    if photos:
        best = photos[-1]
        try:
            best = max(photos, key=lambda p: int((p or {}).get("file_size") or 0))
        except Exception:
            pass
        file_id = str((best or {}).get("file_id") or "")
        return ("photo", file_id) if file_id else ("", "")
    doc = msg.get("document") or {}
    file_id = str((doc or {}).get("file_id") or "")
    return ("document", file_id) if file_id else ("", "")


# الطلبات اللي إثبات جديد بيخصّها: لسه مستنية التحويل، أو مدفوعة، أو مرفوضة
# (المرفوض بيرجع «جديد» لما الإثبات الجديد يوصل). المسلَّم مش منها.
PROOF_STATES = ("new", "paid", "rejected")


def _open_order_for(chat):
    """آخر طلب للشات ده إثبات جديد يخصّه (جديد/مدفوع/مرفوض)، أو None."""
    best = None
    for order_id, order in _ORDER_STATES.items():
        order = order or {}
        if str(order.get("chat") or "") != str(chat):
            continue
        if str(order.get("state") or "") not in PROOF_STATES:
            continue
        if best is None or float(order.get("ts") or 0) >= float(best[1].get("ts") or 0):
            best = (str(order_id), order)
    return best


MSG_REOPENED = "الحالة: كان مرفوض، رجع جديد بالإثبات ده."
MSG_ALREADY_PAID = "الحالة: الطلب مدفوع بالفعل."


def _proof_caption(order_id, data, chat, kind="photo", partial=False,
                   previous_state=""):
    """الكابشن اللي بيوصل لصاحب المشروع مع الصورة: الطلب ومين صاحبه."""
    data = data or {}
    head = "🧾 إثبات تحويل" if kind == "photo" else "📎 ملف من طالب"
    if order_id:
        head += " — الطلب " + str(order_id)
    elif partial:
        head += " — قبل ما الطلب يكمل"
    lines = [head]
    name = str(data.get("name") or "").strip()
    phone = str(data.get("phone") or "").strip()
    if name:
        lines.append("الاسم: " + name)
    if phone:
        lines.append("الرقم: " + phone)
    lines.append("الشات: " + str(chat))
    if previous_state == "rejected":
        lines.append(MSG_REOPENED)
    elif previous_state == "paid":
        lines.append(MSG_ALREADY_PAID)
    return "\n".join(lines)


def handle_attachment(token, chat, kind, file_id, username="", full_name="",
                      forward=None):
    """صورة أو ملف من طالب: بيتبعت لصاحب المشروع، والطالب بيطمن.

    بيرجّع رد الطالب، أو "" لو مفيش رد. بيشتغل في أي وقت: في نص الطلب،
    أو بعد ما الطلب اتعمل، أو من غير أي طلب — ومش بيلمس خطوة الأسئلة.
    """
    forward = forward or _send_media
    chat = str(chat)
    owner = _owner_id()
    if not owner or chat == str(owner).strip():
        return ""  # صاحب المشروع بيبعت ملفات بنفسه: مفيش إشعار لنفسه

    # الطلب لسه في النص: بنبعت اللي اتجمع لحد دلوقتي ونكمل الأسئلة زي ما هي.
    pending = _order_get(chat)
    if pending is not None:
        forward(token, owner, file_id,
                _proof_caption("", pending.get("data") or {}, chat, kind, partial=True),
                kind=kind)
        return MSG_PROOF_ACK

    found = _open_order_for(chat)
    if found:
        order_id, order = found
        previous = str(order.get("state") or "")
        if previous == "rejected":
            # الطالب عمل اللي البوت طلبه منه: إثبات تاني. الطلب بيرجع «جديد»
            # عشان صاحب المشروع يقدر يأكده — والطالب نفسه مش بيغيّر غير ده.
            order["state"] = "new"
            save_order_states()
        forward(token, owner, file_id,
                _proof_caption(order_id, order, chat, kind,
                               previous_state=previous), kind=kind)
        return MSG_PROOF_ACK

    return MSG_NO_OPEN_ORDER


def _owner_id():
    """آي دي صاحب المشروع (نفس شات الإشعارات)."""
    return str(_cfg()[1] or "").strip()


def _valid_admin_id(admin, token=""):
    """آي دي صاحب المشروع لازم يكون رقم، وميكونش فاضي ولا آي دي البوت نفسه."""
    admin = str(admin or "").strip()
    if not admin or not admin.lstrip("-").isdigit():
        return False
    bot_id = str(token or "").split(":")[0].strip()
    if bot_id and admin == bot_id:
        return False
    return True


def admin_buttons(order_id):
    """أزرار الإدارة تحت إشعار الطلب — لصاحب المشروع بس."""
    return [[{"text": label, "callback_data": "adm:%s:%s" % (action, order_id)}]
            for label, action in ADMIN_BUTTONS]


def _new_order_id():
    _ORDER_COUNTER[0] += 1
    return "ORD-%04d" % _ORDER_COUNTER[0]


def load_order_states(path=None):
    """بيقرا حالات الطلبات من الملف. ملف تالف أو مش مقروء مش بيوقف البوت."""
    path = path or ORDER_STATE_PATH
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except FileNotFoundError:
        return 0
    except Exception as e:
        print("مش قادر أقرا ملف حالات الطلبات (%s) — ببدأ بحالة فاضية."
              % _safe_reason(e))
        return 0
    if not isinstance(raw, dict):
        print("ملف حالات الطلبات مش بالشكل المتوقع — ببدأ بحالة فاضية.")
        return 0
    loaded = 0
    highest = 0
    for order_id, value in raw.items():
        if not isinstance(value, dict):
            continue
        state = str(value.get("state") or "")
        if state not in ORDER_STATES:
            continue
        row = {
            "state": state,
            "chat": str(value.get("chat") or ""),
            "ts": float(value.get("ts") or 0),
        }
        # ملفات قديمة ملهاش البيانات دي — بنقراها لو موجودة وبس.
        for key in ("name", "phone", "subject", "title", "students", "price", "service"):
            if value.get(key):
                row[key] = str(value.get(key))
        if value.get("mates"):
            row["mates"] = [str(n) for n in value.get("mates") or []]
        _ORDER_STATES[str(order_id)] = row
        loaded += 1
        try:
            highest = max(highest, int(str(order_id).split("-")[-1]))
        except ValueError:
            pass
    if highest > _ORDER_COUNTER[0]:
        _ORDER_COUNTER[0] = highest
    return loaded


def save_order_states(path=None):
    """بيكتب الحالة في الملف (كتابة آمنة). فشل الكتابة مش بيوقف البوت."""
    path = path or ORDER_STATE_PATH
    try:
        folder = os.path.dirname(os.path.abspath(path))
        if folder:
            os.makedirs(folder, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_ORDER_STATES, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, path)
        return True
    except Exception as e:
        print("مش قادر أكتب ملف حالات الطلبات (%s)." % _safe_reason(e))
        return False


def _is_owner(chat):
    """هل الرسالة دي من صاحب المشروع نفسه؟ (شات الطالب = شات صاحب المشروع)"""
    if chat is None:
        return False
    try:
        _token, owner = _cfg()
    except Exception:
        return False
    return bool(str(owner or "").strip()) and str(chat).strip() == str(owner).strip()


def _notify_owner(text, buttons=None):
    """بيبعت الطلب لصاحب المشروع. بيرجّع True لو اتبعت فعلًا."""
    token, chat = _cfg()
    if not token or not chat:
        return False
    try:
        _send(token, chat, text, buttons)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- حالة الطلب


_MINUTES = ("دقيقة", "دقيقتين", "دقايق", "دقيقة")
_HOURS = ("ساعة", "ساعتين", "ساعات", "ساعة")
_DAYS = ("يوم", "يومين", "أيام", "يوم")


def _ar_count(n, forms):
    """العدد بالمصري: 1 دقيقة، دقيقتين، 3 دقايق، 45 دقيقة."""
    n = int(n)
    one, two, few, many = forms
    if n == 1:
        return one
    if n == 2:
        return two
    if 3 <= n <= 10:
        return "%d %s" % (n, few)
    return "%d %s" % (n, many)


def _wait_text(seconds):
    """«مستني 3 ساعات» — من وقت وصول الطلب."""
    total = max(0, int(seconds or 0))
    if total < 60:
        return "مستني أقل من دقيقة"
    minutes = total // 60
    if minutes < 60:
        return "مستني " + _ar_count(minutes, _MINUTES)
    hours = minutes // 60
    if hours < 24:
        return "مستني " + _ar_count(hours, _HOURS)
    days = hours // 24
    rest = hours % 24
    text = "مستني " + _ar_count(days, _DAYS)
    if rest:
        text += " و" + _ar_count(rest, _HOURS)
    return text


def _tasks_by_order(order_ids):
    """حالة الورقة لكل طلب من قاعدة بيانات الموقع. أي خطأ = مفيش معلومات.

    الاستيراد جوه الدالة عن قصد: بوت الطلبات بيفضل شغال لوحده حتى لو قاعدة
    بيانات الموقع مش موجودة أو مش مقروءة.
    """
    try:
        import task_manager as tm
        return tm.find_tasks_by_order(order_ids)
    except Exception:
        return {}


def _paper_line(order, task=None):
    """سطر الورقة تحت الطلب: حالتها، أو إنها لسه ماتعملتش."""
    if task:
        state = str(task.get("status") or "")
        words = TASK_STATE_WORDS.get(state) or (state or "حالة غير معروفة")
        line = "الورقة: " + words
        if state == "running":
            try:
                progress = int(task.get("progress") or 0)
            except (TypeError, ValueError):
                progress = 0
            if progress:
                line += " (%d%%)" % progress
        count = int(task.get("count") or 1)
        if count > 1:
            line += " (+%d غيرها)" % (count - 1)
        return line
    if str((order or {}).get("state") or "") == "paid":
        return MSG_NO_PAPER
    return ""


def orders_report(now=None):
    """قايمة الطلبات اللي لسه مفتوحة (جديد أو مدفوع)، الأحدث في الآخر.

    لصاحب المشروع بس. بتقرا من حالة الطلبات المحفوظة، فمفيش أي حاجة
    بتتبعت لوحدها — هو اللي بيطلبها.
    """
    now = time.time() if now is None else float(now)
    rows = []
    for order_id, order in _ORDER_STATES.items():
        order = order or {}
        if str(order.get("state") or "") not in ("new", "paid"):
            continue
        rows.append((float(order.get("ts") or 0), str(order_id), order))
    if not rows:
        return MSG_ORDERS_EMPTY
    rows.sort(key=lambda row: (row[0], row[1]))
    papers = _tasks_by_order([row[1] for row in rows])
    lines = ["طلبات لسه مفتوحة: %d" % len(rows), ""]
    for index, (ts, order_id, order) in enumerate(rows, 1):
        label = "جديد" if str(order.get("state")) == "new" else "مدفوع"
        lines.append("%d) %s — %s — %s" % (index, order_id, label,
                                           _wait_text(now - ts)))
        lines.append((str(order.get("name") or "").strip() or "مفيش اسم") + " — " +
                     (str(order.get("phone") or "").strip() or "مفيش رقم"))
        lines.append("شات: " + (str(order.get("chat") or "").strip() or "مفيش"))
        paper = _paper_line(order, papers.get(order_id))
        if paper:
            lines.append(paper)
        lines.append("")
    return "\n".join(lines).rstrip()


def _order_get(chat, now=None):
    """الطلب الشغال للشات ده، أو None لو مفيش أو خلص وقته."""
    key = str(chat)
    st = _ORDERS.get(key)
    if not st:
        return None
    now = time.time() if now is None else now
    if now - float(st.get("ts") or 0) > ORDER_TTL_SECONDS:
        _ORDERS.pop(key, None)
        return None
    st["ts"] = now
    return st


def _order_reset(chat):
    _ORDERS.pop(str(chat), None)


def _service_of(st):
    """(اسم الخدمة، بياناتها) من حالة الطلب."""
    name = str(((st or {}).get("data") or {}).get("service") or DEFAULT_SERVICE)
    return name, SERVICES.get(name) or SERVICES[DEFAULT_SERVICE]


def _order_start(chat, service=DEFAULT_SERVICE):
    """بيبدأ طلب خدمة معيّنة ويسجّل الخدمة وسعرها من أول لحظة."""
    name = service if service in SERVICES else DEFAULT_SERVICE
    svc = SERVICES[name]
    _ORDERS[str(chat)] = {
        "step": svc["steps"][0],
        "data": {"service": name, "service_label": svc["label"], "price": svc["price"]},
        "ts": time.time(),
    }


def _digits_only(text):
    """أرقام عربية أو إنجليزية بس، مع تحويل الأرقام العربية لإنجليزية."""
    table = {ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}
    table.update({ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")})
    s = str(text or "").translate(table)
    return "".join(c for c in s if c.isdigit())


def clean_phone(text):
    """رقم موبايل مصري: 10-13 رقم بعد التنضيف، و+20 أو 0020 بيتحولوا لـ0."""
    raw = str(text or "").strip()
    digits = _digits_only(raw)
    if not digits:
        return ""
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("20") and len(digits) > 11:
        digits = "0" + digits[2:]
    if not (10 <= len(digits) <= 13):
        return ""
    return digits


def clean_names(text):
    """أسماء مفصولة بفاصلة أو سطر جديد. مش بنقسم على «و» — بتقطع أسماء."""
    parts = re.split(r"[,\n،;]+", str(text or ""))
    out = []
    for part in parts:
        name = " ".join(part.split())[:80]
        if name:
            out.append(name)
    return out


def clean_count(text):
    """عدد الطلاب 1-5، أو 0 لو مش رقم في المدى."""
    digits = _digits_only(text)
    if not digits:
        return 0
    try:
        n = int(digits)
    except ValueError:
        return 0
    return n if 1 <= n <= SERVICE_TEAM_MAX else 0


def _order_text(chat, data, username="", full_name=""):
    """رسالة الطلب اللي بتوصل لصاحب المشروع (نص واليد)."""
    data = data or {}
    service = str(data.get("service") or DEFAULT_SERVICE)
    svc = SERVICES.get(service) or SERVICES[DEFAULT_SERVICE]
    price = str(data.get("price") or service_price(service, data.get("students")))
    user = ("@" + str(username)) if username else "مفيش يوزر"
    return "\n".join([
        "طلب بحث جديد — %s (%s جنيه)" % (svc["short"], price),
        "رقم الطلب: " + str(data.get("order_id") or ""),
        "الاسم: " + str(data.get("name") or ""),
        "الرقم: " + str(data.get("phone") or ""),
        "عدد الطلاب: " + str(data.get("students") or svc["students"] or "1"),
        "المادة / الخدمة: " + str(data.get("subject") or ""),
        "عنوان البحث: " + (str(data.get("title") or "") or "مفيش"),
        "باقي الطلاب: " + ("، ".join(data.get("mates") or []) or "مفيش"),
        "اليوزر: " + user,
        "",
        "الشات: " + str(chat),
        "الوقت: " + time.strftime("%Y-%m-%d %H:%M"),
    ])


# ---------------------------------------------------------------- المحادثة


def _first_name(full_name="", username=""):
    """الاسم الأول من تيليجرام، وإلا اليوزر، وإلا كلمة محايدة."""
    name = " ".join(str(full_name or "").split())
    if name:
        return name.split()[0]
    return ("@" + str(username)) if username else "بك"


def welcome_text(full_name="", username=""):
    """نص الترحيب اللي واليد كتبه، بالاسم الأول."""
    return MSG_START.format(name=_first_name(full_name, username))


def welcome_buttons():
    """زرارين الخدمة تحت الترحيب."""
    return [[{"text": BTN_SINGLE, "callback_data": "svc:single"}],
            [{"text": BTN_GROUP, "callback_data": "svc:group"}]]


def buttons_for(txt, out=None, chat=None):
    """الأزرار اللي تتبعت مع الرد، أو None.

    أي رد بيقول للطالب «ابعت /طلب» بيركب عليه زرارين الخدمة، عشان الطالب
    الضايع يدوس بدل ما يكتب. وجوه الطلب مفيش أزرار خالص: الطلب الشغال
    مبيتقطعش.
    """
    if chat is not None and _order_get(chat) is not None:
        return None
    if str(txt or "").strip().lower() in START_COMMANDS:
        return welcome_buttons()
    group, auto = _auto_match(txt)
    if group == GREETING:
        return welcome_buttons()
    if out is None:
        out = auto
    if out in (MSG_HINT, MSG_AUTO_HOWTO):
        return welcome_buttons()
    return None


def _finish(chat, data, username="", full_name=""):
    """الطلب كمل: بنسجله بحالته، بنبعته لصاحب المشروع بأزرار الإدارة، وبنسلم الشكر."""
    order_id = _new_order_id()
    data = dict(data or {})
    data["order_id"] = order_id
    _ORDER_STATES[order_id] = {
        "state": "new", "chat": str(chat), "ts": time.time(),
        # بيانات الطلب بتتحفظ معاه عشان أمر /orders يقدر يعرضه من غير
        # ما يفتح أي حاجة تانية، ولما إثبات التحويل يوصل نعرف صاحبه.
        "name": str(data.get("name") or ""),
        "phone": str(data.get("phone") or ""),
        "subject": str(data.get("subject") or ""),
        "title": str(data.get("title") or ""),
        "mates": list(data.get("mates") or []),
        "students": str(data.get("students") or ""),
        "price": str(data.get("price") or ""),
        "service": str(data.get("service") or ""),
    }
    save_order_states()
    _order_reset(chat)
    _notify_owner(_order_text(chat, data, username=username, full_name=full_name),
                  admin_buttons(order_id))
    return thank_you(data)


def _answer(chat, st, text, username="", full_name=""):
    """بيدفع إجابة الطالب خطوة لقدام، ويرجّع الرد اللي هيتبعتله."""
    step = st["step"]
    data = st["data"]

    if step == "name":
        name = " ".join(str(text or "").split())[:80]
        if not name:
            return MSG_ASK_NAME
        data["name"] = name
        st["step"] = "phone"
        return MSG_ASK_PHONE

    _name, svc = _service_of(st)
    steps = list(svc["steps"])

    if step == "phone":
        phone = clean_phone(text)
        if not phone:
            return MSG_BAD_PHONE
        data["phone"] = phone
        if "students" in steps:
            st["step"] = "students"
            return MSG_ASK_COUNT
        # بحث فردي: العدد ثابت 1 ومفيش سؤال عنه
        data["students"] = int(svc["students"] or 1)
        st["step"] = "subject"
        return MSG_ASK_SUBJECT

    if step == "students":
        n = clean_count(text)
        # البحث الجماعي من 2 لـ 5: 1 و6 مش مقبولين
        if not n or n < 2:
            return MSG_BAD_COUNT
        data["students"] = n
        data["price"] = service_price("group", n)
        st["step"] = "subject"
        return MSG_ASK_SUBJECT

    if step == "subject":
        subject = " ".join(str(text or "").split())[:300]
        if not subject:
            return MSG_ASK_SUBJECT
        data["subject"] = subject
        st["step"] = "title"
        return MSG_ASK_TITLE

    if step == "title":
        title = " ".join(str(text or "").split())[:200]
        # عنوان قصير جدًا بيتسأل مرة واحدة، وبعدها بنمشي باللي اتكتب —
        # الطالب مايتعلقش في سؤال مش عارف يجاوبه.
        if len(title) < 3 and not data.get("_title_retry"):
            data["_title_retry"] = 1
            return MSG_BAD_TITLE
        data["title"] = title or str(data.get("subject") or "")
        if "mates" in steps:
            st["step"] = "mates"
            return MSG_ASK_MATES.format(n=max(1, int(data.get("students") or 2) - 1))
        return _finish(chat, data, username=username, full_name=full_name)

    if step == "mates":
        mates = clean_names(text)
        need = max(1, int(data.get("students") or 2) - 1)
        if not mates and not data.get("_mates_retry"):
            data["_mates_retry"] = 1
            return MSG_BAD_MATES
        if not mates:
            mates = [" ".join(str(text or "").split())[:80]]
        data["mates"] = mates[:need]
        return _finish(chat, data, username=username, full_name=full_name)

    _order_reset(chat)
    return MSG_HINT


_AR_FOLD = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ئ": "ي", "ؤ": "و",
    "ة": "ه", "ک": "ك", "ﻻ": "لا",
})
_AR_TASHKEEL = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")


_AR_PUNCT = "؟،؛٬۔٪\"\u060c\u061b\u061f"

# أفعال الطلب: «عايز اعمل بحث» زي «عايز بحث» بالظبط. النية مش العبارة.
ORDER_VERBS = ("عايز", "عايزه", "محتاج", "محتاجه", "اعمل", "نعمل", "اطلب",
               "احجز", "ابدا", "بدء")
ORDER_TOPIC = "بحث"


def _fold(text):
    """تطبيع عربي: الهمزات والألف والياء والتاء المربوطة والحركات والعلامات."""
    text = str(text or "").translate({ord(c): " " for c in _AR_PUNCT})
    text = _AR_TASHKEEL.sub("", text)
    text = text.translate(_AR_FOLD).lower()
    text = re.sub(r"[^\w\s\u0600-\u06FF]", " ", text)
    return " ".join(text.split())


def _auto_match(text):
    """(اسم المجموعة، الرد) لأطول كلمة مطابقة، أو (None, "") لو مفيش."""
    folded = _fold(text)
    if not folded:
        return None, ""
    best_len, best_reply, best_group = 0, "", None
    for _name, words, reply in AUTO_REPLIES:
        for word in words:
            key = _fold(word)
            if not key:
                continue
            # الكلمة لازم تيجي كلمة كاملة؛ والعبارات الطويلة بتتطابق جوه النص
            hit = bool(re.search(r"(?:^|\s)" + re.escape(key) + r"(?:\s|$)", folded))
            if not hit and len(key) >= 4:
                hit = key in folded
            if hit and len(key) > best_len:
                best_len, best_reply, best_group = len(key), reply, _name
    # نية الطلب: الرسالة فيها «بحث» ومعاها فعل طلب من غير عبارة جاهزة، زي
    # «عايز اعمل بحث». الطول المحسوب بيخليها تغلب «جماعي» وتخسر لـ«كام طالب».
    if ORDER_TOPIC in folded:
        for verb in ORDER_VERBS:
            key = _fold(verb)
            if key and re.search(r"(?:^|\s)" + re.escape(key) + r"(?:\s|$)", folded):
                eff = len(key) + len(ORDER_TOPIC) + 1
                if eff > best_len:
                    best_len, best_reply, best_group = eff, MSG_AUTO_HOWTO, "howto"
                break
    return best_group, best_reply


def auto_reply(text):
    """رد تلقائي على سؤال متكرر، أو "" لو مش سؤال معروف."""
    return _auto_match(text)[1]


def reply_for(txt, chat=None, username="", full_name=""):
    """الرد على رسالة. بيرجّع نص، أو "" لو مفيش رد.

    البوت ده مفتوح لأي حد (طلبات)، ومفيش فيه أوامر إدارية ولا أي حاجة عن
    الموقع أو الإحصائيات.
    """
    t = str(txt or "").strip()
    low = t.lower()

    if low in START_COMMANDS:
        # /start هو أول حاجة أي حد جديد بيدوسها، فلازم يشوف الترحيب والزراير
        # زي /طلب بالحرف. لو فيه طلب شغال مش بنمسحه في السكات: بنرجّع التوجيه
        # وبنسيبه زي ما هو، والطالب يكمل أو يلغي بنفسه.
        if chat is not None and _order_get(chat) is not None:
            return MSG_HINT
        _order_reset(chat)
        return welcome_text(full_name, username)

    if low in HELP_COMMANDS:
        return MSG_HELP

    if low in PRICING_COMMANDS:
        return MSG_PRICING

    if low in ABOUT_COMMANDS:
        return MSG_ABOUT

    if low in CANCEL_COMMANDS:
        had = _order_get(chat) is not None
        _order_reset(chat)
        return MSG_CANCELLED if had else MSG_NOTHING_TO_CANCEL

    if low in ORDERS_COMMANDS:
        # صاحب المشروع بس. أي حد تاني بياخد نفس رد أي أمر مش معروف،
        # فمفيش أي إشارة إن الأمر ده موجود.
        owner = _owner_id()
        if not owner or str(chat).strip() != owner:
            return MSG_HINT
        return orders_report()

    st = _order_get(chat) if chat is not None else None
    if st:
        return _answer(chat, st, t, username=username, full_name=full_name)

    # مفيش طلب شغال: لو سؤال متكرر بنجاوب عليه، وإلا التوجيه.
    # (الأوامر اتعالجت فوق، والطلب الشغال بياخد الرسالة كإجابة ومش بيوصل هنا.)
    if is_policy_question(t):
        # سؤال سياسة: مفيش إجابة جاهزة، بيروح لصاحب المشروع.
        # لو اللي بيسأل هو صاحب المشروع نفسه: توجيه، ومن غير إشعار لنفسه.
        if _is_owner(chat):
            return MSG_HINT
        _notify_owner(question_notice(chat, t, username=username, full_name=full_name))
        return MSG_QUESTION_ACK

    group, auto = _auto_match(t)
    if group == GREETING:
        return welcome_text(full_name, username)
    if auto:
        return auto
    if is_noise(t) or t.startswith("/"):
        # فاضي/رموز، أو أمر مش معروف: التوجيه بس، من غير إزعاج لصاحب المشروع
        return MSG_HINT
    # سؤال مش معروف: مبنخترعش إجابة — بيوصل لصاحب المشروع والطالب بيطمن.
    # وصاحب المشروع نفسه مش بيتبعتله إشعار عن رسالته هو.
    if _is_owner(chat):
        return MSG_HINT
    _notify_owner(question_notice(chat, t, username=username, full_name=full_name))
    return MSG_QUESTION_ACK


# ---------------------------------------------------------------- تيليجرام


class BotTokenError(Exception):
    """تيليجرام رفض التوكن (401/404 أو ok=false)."""


def _safe_reason(exc, token=""):
    """سبب قصير بالعربي، من غير أي رابط أو دومين أو توكن.

    رسايل الشبكة بتحتوي العنوان اللي فشل (زي api.telegram.org) والمسار اللي
    فيه التوكن، والقاعدة إن البوت مبيخرجش منه أي رابط لأي حد — حتى في رسالة
    غلط. فبنحوّل نوع الغلط لسبب مفهوم بدل ما نطبع نصه.
    """
    if isinstance(exc, urllib.error.HTTPError):
        return "تيليجرام رفض الطلب (كود %s)" % getattr(exc, "code", "?")
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "انتهت المهلة"
    name = type(exc).__name__.lower()
    if "ssl" in name or "certificate" in name:
        return "مشكلة في شهادة الأمان"
    if any(k in name for k in ("url", "connection", "gaierror", "socket", "resolve")):
        return "مفيش اتصال"
    return "خطأ غير متوقع"


def _api(token, method, params=None, timeout=40):
    """نداء لـ Bot API. بيرمي BotTokenError لو تيليجرام رفض التوكن."""
    url = "https://api.telegram.org/bot" + token + "/" + method
    if params:
        url += "?" + urllib.parse.urlencode(params)
    try:
        raw = urllib.request.urlopen(url, timeout=timeout).read().decode()
    except urllib.error.HTTPError as e:
        if e.code in (401, 404):
            raise BotTokenError("HTTP %d" % e.code)
        raise
    res = json.loads(raw)
    if res.get("ok", True) is False and res.get("error_code") in (401, 404):
        raise BotTokenError("error_code %s" % res.get("error_code"))
    return res


def bot_identity(token):
    """@username البوت من getMe. بيرمي BotTokenError لو التوكن مش مقبول."""
    res = _api(token, "getMe", timeout=20)
    if res.get("ok", True) is False:
        raise BotTokenError("ok=false")
    username = str(((res.get("result") or {}).get("username")) or "").strip()
    if not username:
        raise BotTokenError("no username in getMe")
    return username


def _get_updates(token, offset, timeout=40):
    """getUpdates. بيرمي BotTokenError لو التوكن مرفوض (401/404)."""
    url = ("https://api.telegram.org/bot" + token +
           "/getUpdates?timeout=25&offset=" + str(offset))
    try:
        return json.loads(urllib.request.urlopen(url, timeout=timeout).read().decode())
    except urllib.error.HTTPError as e:
        if e.code in (401, 404):
            raise BotTokenError("HTTP %d" % e.code)
        raise


def _answer_callback(token, callback_id):
    """بيقول لتيليجرام إن الزرار اتداس (بيمنع اللودينج في التطبيق)."""
    if not callback_id:
        return
    try:
        _api(token, "answerCallbackQuery", {"callback_query_id": callback_id}, timeout=15)
    except Exception:
        pass


def _paper_task_data(order_id, order):
    """بيانات مهمة البحث اللي بتتبني من الطلب نفسه.

    العنوان هو اللي الطالب كتبه في سؤال «عنوان البحث»، والفريق هو اسمه +
    أسماء باقي الطلاب في الطلب الجماعي، فكل طالب بياخد قسمه في الورقة.
    """
    order = order or {}
    subject = " ".join(str(order.get("subject") or "").split())
    name = " ".join(str(order.get("name") or "").split())
    title = " ".join(str(order.get("title") or "").split()) or subject
    team = [name] + [str(n).strip() for n in (order.get("mates") or []) if str(n).strip()]
    return {
        "task_type": "research",
        "title": title,
        "subject": subject,
        "team": "، ".join(t for t in team if t),
        "mode": "express",
        "output_language": "العربية",
        "created_by": name,
        "origin_chat": str(order.get("chat") or "").strip(),
        "order_id": str(order_id),
    }


def _create_paper_for_order(order_id, order, start=None):
    """بينشئ مهمة البحث للطلب. بيرجّع (الحالة، السبب).

    الحالة: "started" أو "exists" أو "failed". أي فشل هنا مش بيرجّع استثناء
    ومش بيلمس حالة الطلب — الفلوس أول حاجة، والورقة بعدها.
    """
    try:
        import task_manager as tm
    except Exception as exc:
        return ("failed", str(exc)[:150])
    try:
        found = tm.find_tasks_by_order([order_id])
    except Exception:
        found = {}
    if found.get(str(order_id)):
        return ("exists", "")
    data = _paper_task_data(order_id, order)
    if not data["title"] or not data["team"]:
        return ("failed", "بيانات الطلب ناقصة (المادة أو الاسم)")
    start = start or getattr(tm, "start_research_task", None)
    if start is None:
        return ("failed", "محرك الأبحاث مش موجود")
    try:
        start(data)
    except Exception as exc:
        return ("failed", str(exc)[:150])
    return ("started", "")


def handle_admin(token, cb, send=None):
    """زر إدارة اتداس: صاحب المشروع بس، وكل تغيير بيحصل مرة واحدة.

    بيرجّع الحالة الجديدة، أو "" لو الطلب اترفض أو مفيش تغيير.
    """
    cb = cb or {}
    data = str(cb.get("data") or "")
    parts = data.split(":")
    if len(parts) != 3 or parts[0] != "adm":
        return ""
    action, order_id = parts[1], parts[2]
    order = _ORDER_STATES.get(order_id)
    if not order:
        return ""
    owner = _owner_id()
    sender = str(((cb.get("from") or {}).get("id")) or "").strip()
    if not owner or sender != owner:
        return ""  # مش صاحب المشروع: مفيش أي تغيير
    if order.get("state") not in _ALLOWED.get(action, ()):
        return ""  # مكرر أو رجوع لورا: مفيش تغيير ومفيش رسالة
    send = send or _send
    order["state"] = action
    save_order_states()
    student_msg = {"paid": MSG_STUDENT_PAID,
                   "rejected": MSG_STUDENT_REJECTED,
                   "delivered": MSG_STUDENT_DELIVERED}.get(action)
    if student_msg and order.get("chat"):
        send(token, order["chat"], student_msg)
    owner_text = {"paid": MSG_OWNER_PAID,
                  "rejected": MSG_OWNER_REJECTED,
                  "delivered": MSG_OWNER_DELIVERED}[action].format(id=order_id)
    if action == "paid":
        # الفلوس اتسجلت فوق خلاص. الورقة بعد كده، وفشلها مش بيرجّع الطلب.
        outcome, reason = _create_paper_for_order(order_id, order)
        if outcome == "started":
            owner_text += "\n" + MSG_PAPER_STARTED
        elif outcome == "exists":
            owner_text += "\n" + MSG_PAPER_EXISTS
        else:
            owner_text += "\n" + MSG_PAPER_FAILED.format(reason=reason or "سبب غير معروف")
    send(token, owner, owner_text)
    return action


def handle_callback(token, cb, send=None):
    """زر خدمة اتداس: بنسجّل الخدمة وسعرها ونبدأ الأسئلة. بيرجّع السؤال الأول."""
    cb = cb or {}
    data = str(cb.get("data") or "")
    if data.startswith("adm:"):
        _answer_callback(token, cb.get("id"))
        return handle_admin(token, cb, send=send)
    chat = ((cb.get("message") or {}).get("chat") or {}).get("id")
    if not chat or not data.startswith("svc:"):
        return ""
    service = data.split(":", 1)[1]
    if service not in SERVICES:
        return ""
    _answer_callback(token, cb.get("id"))
    _order_start(chat, service)
    first = MSG_ASK_NAME
    (send or _send)(token, chat, first)
    return first


def _loop():
    token, _ = _cfg()
    if not token:
        return
    offset = 0
    said_network = False
    said_conflict = False
    while True:
        try:
            res = _get_updates(token, offset)
            if res.get("ok", True) is False:
                print(MSG_BOT_WRONG_TOKEN)
                return
            said_network = False
            said_conflict = False
            for u in res.get("result", []):
                offset = int(u.get("update_id", 0)) + 1
                cb = u.get("callback_query")
                if cb:
                    try:
                        handle_callback(token, cb)
                    except Exception:
                        pass
                    continue
                msg = u.get("message") or u.get("edited_message") or {}
                chat = (msg.get("chat") or {}).get("id")
                txt = (msg.get("text") or "").strip()
                if not chat:
                    continue
                sender = msg.get("from") or {}
                username = str(sender.get("username") or "")
                full_name = " ".join(
                    p for p in (sender.get("first_name"),
                                sender.get("last_name")) if p)
                kind, file_id = _pick_attachment(msg)
                if file_id:
                    # صورة أو ملف: بيروح لصاحب المشروع، وخطوة الأسئلة زي ما هي.
                    try:
                        out = handle_attachment(token, chat, kind, file_id,
                                                username=username, full_name=full_name)
                        if out:
                            _send(token, chat, out)
                    except Exception:
                        pass
                    continue
                try:
                    out = reply_for(txt, chat=chat, username=username,
                                    full_name=full_name)
                    if out:
                        _send(token, chat, out, buttons_for(txt, out, chat))
                except Exception:
                    pass
        except BotTokenError:
            print(MSG_BOT_WRONG_TOKEN)
            return
        except urllib.error.HTTPError as e:
            # 409 = نسختين بيقروا نفس التوكن في نفس الوقت.
            if getattr(e, "code", None) == 409:
                if not said_conflict:
                    print(MSG_BOT_CONFLICT)
                    said_conflict = True
                time.sleep(10)
                continue
            if not said_network:
                print(MSG_BOT_NETWORK.format(reason=_safe_reason(e, token)))
                said_network = True
            time.sleep(5)
        except Exception as e:
            if not said_network:
                print(MSG_BOT_NETWORK.format(reason=_safe_reason(e, token)))
                said_network = True
            time.sleep(5)


_COMMAND_NAME_RE = re.compile(r"^[a-z0-9_]{1,62}$")


def _menu_payload(commands):
    return {"commands": json.dumps(commands, ensure_ascii=False)}


def register_commands(token):
    """بيسجّل منيو الأوامر في تيليجرام. أفضل جهد: فشله مش بيوقف البوت.

    تيليجرام بيقبل أسماء أوامر إنجليزي صغير وأرقام و_ بس. لو رفض القايمة
    كاملة (زي أمر عربي)، بنسجّل اللي تيليجرام بيقبله بدل ما المنيو يفضل فاضي.
    """
    try:
        _api(token, "setMyCommands", _menu_payload(BOT_COMMANDS), timeout=20)
        return True
    except Exception:
        pass
    safe = [c for c in BOT_COMMANDS
            if _COMMAND_NAME_RE.match(str(c.get("command") or ""))]
    if not safe:
        return False
    try:
        _api(token, "setMyCommands", _menu_payload(safe), timeout=20)
        return True
    except Exception:
        return False


def main():
    """التشغيل: يتأكد من التوكن، يطبّع هوية البوت، ويفضل شغال.

    بيرجّع كود الخروج: 0 لو البوت بدأ، و1 لو مفيش توكن صالح أو تيليجرام
    رفض التوكن أو مفيش اتصال — بدل ما يفضل ساكت وميشتغلش.
    """
    load_env_file()
    token = ensure_token()
    if not token:
        return 1
    try:
        username = bot_identity(token)
    except BotTokenError:
        print(MSG_BOT_WRONG_TOKEN)
        return 1
    except Exception as e:
        print(MSG_BOT_NO_CONNECTION.format(reason=_safe_reason(e, token)))
        return 1
    load_order_states()
    if not _owner_id():
        print(MSG_NO_OWNER_CHAT)
        return 1
    if not _valid_admin_id(_owner_id(), token):
        print(MSG_BAD_ADMIN_ID)
        return 1
    register_commands(token)
    print(MSG_BOT_RUNNING.format(username="@" + username))
    print(MSG_DATA_PATH.format(path=ORDER_STATE_PATH))
    threading.Thread(target=_loop, daemon=True).start()
    return 0


def start():
    """للاستيراد: بترجع True لو البوت بدأ فعلاً."""
    return main() == 0


if __name__ == "__main__":
    code = main()
    if code:
        sys.exit(code)
    while True:
        time.sleep(3600)
