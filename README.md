# BahthLab — استوديو مشروع البكالوريا

سيرفر محلي (Flask) بيولّد مشاريع بحث البكالوريا المصرية بالضوابط الوزارية (15–16 صفحة، 3000–5000 كلمة، أبحاث فردية، تطبيق عملي، إقرار الذكاء الاصطناعي)، ويصدّرها Word وPDF وPowerPoint.

## المكوّنات

| الملف | وظيفته |
| --- | --- |
| `app.py` | الـAPI والراوتس وحماية Host/Origin والباسورد |
| `task_manager.py` | تشغيل المهام في ثريدات، التقدّم الحيّ، الإيقاف، استرجاع المهام المنقطعة |
| `research_engine.py` | توليد مشروع البحث خطوة بخطوة |
| `ai_engine.py` | حل تمارين الكود |
| `ai_providers.py` | سلسلة المزوّدين: Gemini → Groq → OpenRouter |
| `validators.py` | فحص الضوابط الوزارية (كلمات، صفحات، مراجع، شرائح) |
| `database.py` | SQLite: المهام والسجلات والإعدادات |
| `docx_builder.py` / `pdf_builder.py` | تصدير Word وPDF (بخط عربي واتجاه RTL) |
| `templates/index.html` | الواجهة |
| `static/css/style.css` / `static/js/app.js` | التنسيق والسلوك |

## التثبيت على Termux

```bash
pkg update && pkg install python
cd ~/qureo_solver_v6
pip install -r requirements.txt
cp .env.example .env
nano .env          # حط مفتاح واحد على الأقل + الباسورد
```

## الإعدادات (`.env`)

| المتغير | إلزامي | معناه |
| --- | --- | --- |
| `GEMINI_API_KEY` أو `GROQ_API_KEY` أو `OPENROUTER_API_KEY` | واحد على الأقل | مفاتيح المزوّدين. لو مفيش ولا واحد، أي مهمة هتفشل برسالة واضحة |
| `QUREO_BASIC_AUTH` | إلزامي مع التونل | اسم المستخدم وكلمة المرور بالشكل `username:password` |
| `QUREO_ALLOW_TUNNEL_NO_AUTH` | لا | لو `1` يسمح بفتح السيرفر على تونل بدون باسورد. **غير مستحسن** |
| `QUREO_HOST` / `QUREO_PORT` | لا | الافتراضي `127.0.0.1:5000` |
| `QUREO_MAX_CONTENT_LENGTH` | لا | أقصى حجم للطلب، الافتراضي 2 ميجا |
| `QUREO_ALLOW_LAN` | لا | `1` يسمح بالوصول من أجهزة الشبكة المحلية |
| `QUREO_EXTRA_HOSTS` | لا | هوستات إضافية مسموحة، مفصولة بفاصلة |

## الباسورد والتونل (مهم)

السيرفر بيقفل نفسه على أي هوست تونل (زي `*.pinggy.link`) لو `QUREO_BASIC_AUTH` فاضي — يعني بيرجع 403 بدل ما يبقى مفتوح للعالم. عشان تفتحه على تونل:

```bash
# في .env
QUREO_BASIC_AUTH=waled:كلمة-مرور-قوية
```

وبعدها أي حد يفتح اللينك هيتطلب منه اسم المستخدم وكلمة المرور.

## التشغيل

```bash
cd ~/qureo_solver_v6
termux-wake-lock                     # يمنع أندرويد من قتل السيرفر لما الشاشة تقفل
nohup python app.py > logs/server.log 2>&1 &
```

بعدها افتح `http://127.0.0.1:5000`.

## الاختبارات

```bash
cd ~/qureo_solver_v6
python -m unittest discover -s tests -t .
```

## ملاحظات

- التصدير لـPDF محتاج خط عربي. السكربت بيدوّر على `fonts/Cairo-Regular.ttf` جوه المشروع، وبعدها على خطوط النظام (`/system/fonts` على أندرويد، `/usr/share/fonts` على لينكس). لو حابب نتيجة ثابتة، حط `Cairo-Regular.ttf` في فولدر `fonts/`.
- `data/` و`logs/` مش متتبّعين في git — قاعدة البيانات واللوجات بتاعتك بتفضل على جهازك.
