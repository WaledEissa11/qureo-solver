# -*- coding: utf-8 -*-
"""subject_guidance.py — توجيه بحثي متخصص لكل مادة من مواد البكالوريا (26 مادة).
بيتحقن في prompt الهيكل العام وفي prompt البحث الفردي، عشان كل مادة تطلع
بمنهجها ومصادرها وشكل تطبيقها، مش بتعليمات عامة تصلح لأي مادة.
"""

GUIDANCE = {
    "اللغة العربية": {
        "ar": "- المنهج: تحليل نصي ولغوي لنص محدد بالاسم (قصيدة/قصة/مقال)، على مستويات: الصوت، الصرف، النحو، الدلالة، ثم البلاغة.\n- المصادر: الديوان أو المجموعة القصصية نفسها، معجم (المعجم الوسيط أو لسان العرب)، وكتاب نقد أدبي واحد على الأقل.\n- المخرجات: قراءة نقدية للنص + جدول بمظاهر لغوية مستخرجة منه بالشاهد ورقم السطر/الصفحة.\n- محظور: أي استبيان أو تجربة، وأي بيت شعري منسوب لشاعر بدون التحقق من الديوان.",
        "en": "- Method: close textual and linguistic analysis of one named text (poem, short story, or essay) at the phonological, morphological, syntactic, semantic, then rhetorical levels.\n- Sources: the primary text itself, an Arabic lexicon (al-Wasit or Lisan al-Arab), and at least one work of literary criticism.\n- Output: a critical reading plus a table of linguistic features quoted from the text with line or page references.\n- Forbidden: questionnaires or experiments, and any verse attributed to a poet without checking the diwan."
    },
    "اللغة الإنجليزية": {
        "ar": "- المنهج: تحليل نصي (textual/linguistic analysis) لنصوص قصيرة حقيقية: خبر، قصة قصيرة، إعلان — على مستوى المفردات والتركيب والخطاب.\n- المصادر: القواميس الإنجليزية أحادية اللغة (Oxford/Cambridge)، مرجع نحوي (Swan)، والنصوص الأصلية نفسها.\n- المخرجات: تحليل لغوي بأمثلة مقتبسة + مقارنة بين نصين في السجل والاختيار اللغوي.\n- محظور: أي بيانات ميدانية أو أرقام مخترعة، وأي ترجمة آلية بدون مراجعة ومقارنة.",
        "en": "- Method: textual and linguistic analysis of real short texts (a news item, a short story, an advertisement) at the lexical, syntactic, and discourse levels.\n- Sources: monolingual dictionaries (Oxford, Cambridge), a grammar reference (Swan), and the original texts themselves.\n- Output: a linguistic analysis with quoted examples plus a comparison of register and lexical choice between two texts.\n- Forbidden: field data, invented figures, and machine translation presented without review."
    },
    "التاريخ": {
        "ar": "- المنهج: منهج تاريخي — نقد المصدر، مقارنة روايتين أو أكثر للحادثة نفسها، وتحليل الأسباب والنتائج.\n- المصادر: وثائق ومذكرات وكتب تاريخ أكاديمية، وكل رواية تُنسب لصاحبها.\n- المخرجات: خط زمني للحادثة + مقارنة روايات + تقييم لأي رواية أقرب للدليل ولماذا.\n- محظور: الاستبيانات والتجارب، وأي رقم أو تاريخ بدون مصدر مسمّى.",
        "en": "- Method: the historical method, meaning source criticism, comparison of two or more accounts of the same event, and analysis of causes and consequences.\n- Sources: documents, memoirs, and academic histories, with every account attributed to its author.\n- Output: a timeline, a comparison of accounts, and a judgement of which account the evidence supports and why.\n- Forbidden: questionnaires or experiments, and any date or figure without a named source."
    },
    "الجغرافيا": {
        "ar": "- المنهج: تحليل مكاني — خرائط وبيانات جغرافية ومقارنة بين إقليمين أو ظاهرتين.\n- المصادر: أطلس، بيانات الجهاز المركزي للتعبئة العامة والإحصاء، صور فضائية، وتقارير هيئة الأرصاد.\n- المخرجات: خريطة أو وصف مكاني دقيق + جدول بيانات بسنة كل رقم + تفسير التوزيع المكاني.\n- محظور: أي رقم سكاني أو مناخي بدون السنة والمصدر، وأي خريطة مرسومة بالكلام بدون وصف دقيق.",
        "en": "- Method: spatial analysis using maps, geographic data, and comparison of two regions or two phenomena.\n- Sources: an atlas, CAPMAS data, satellite imagery, and meteorological reports.\n- Output: a precise map or spatial description, a data table with the year of every figure, and an explanation of the spatial pattern.\n- Forbidden: population or climate figures without a year and source, and maps described in prose without precise detail."
    },
    "اللغة الفرنسية": {
        "ar": "- المنهج: تحليل نصي بالفرنسية (analyse de texte) لنص حقيقي قصير: مقال، إعلان، مقتطف قصصي.\n- المصادر: النص الأصلي، قاموس أحادي اللغة (Larousse / Le Robert)، ومرجع نحوي، وكل اقتباس بالفرنسية كما هو.\n- المخرجات: تحليل بالفرنسية المبسطة + معجم مصغّر للمفردات المفتاحية + ملاحظات على الزمن والصيغة.\n- محظور: الترجمة الحرفية بدون مقارنة، وأي نص فرنسي مؤلّف ومنسوب لكاتب حقيقي.",
        "en": "- Method: analyse de texte of a real short French text (an article, an advertisement, a narrative excerpt).\n- Sources: the original text, a monolingual dictionary (Larousse or Le Robert), and a grammar reference, with quotations kept in French.\n- Output: an analysis in clear French, a short glossary of key vocabulary, and notes on tense and register.\n- Forbidden: literal translation without comparison, and invented French texts attributed to real authors."
    },
    "اللغة الألمانية": {
        "ar": "- المنهج: تحليل نصي بالألمانية (Textanalyse) لنص حقيقي قصير، مع التركيز على بناء الجملة والمفردات والصيغة.\n- المصادر: النص الأصلي، قاموس Duden، ومرجع نحوي، والاقتباسات بالألمانية كما هي.\n- المخرجات: تحليل بالألمانية المبسطة + قائمة مفردات بمجالها الدلالي + ملاحظات على الحالة الإعرابية (Kasus).\n- محظور: ترجمة آلية بدون مراجعة، وأي نص ألماني مؤلّف ومنسوب لكاتب حقيقي.",
        "en": "- Method: Textanalyse of a real short German text, focusing on sentence structure, vocabulary, and register.\n- Sources: the original text, the Duden dictionary, and a grammar reference, with quotations kept in German.\n- Output: an analysis in clear German, a vocabulary list grouped by semantic field, and notes on case usage.\n- Forbidden: machine translation without review, and invented German texts attributed to real authors."
    },
    "البرمجة / علوم الحاسب": {
        "ar": "- المنهج: بناء أداة أو خوارزمية صغيرة فعلية، مع تحليل التعقيد واختبارات حالات حدّية.\n- المصادر: التوثيق الرسمي (docs.python.org, MDN)، وأوراق أو مقالات تقنية، والكود نفسه في الملحق.\n- المخرجات: وصف الخوارزمية، الكود كامل، جدول حالات اختبار، وتحليل التعقيد الزمني والمكاني.\n- محظور: أي رقم أداء (زمن تنفيذ/تسريع) غير مقيس فعليًا — القياس مهمة الطالب ويُكتب كخطوة، مش كنتيجة.",
        "en": "- Method: build a small working tool or algorithm, with complexity analysis and edge-case tests.\n- Sources: official documentation (docs.python.org, MDN), technical papers or articles, and the code itself in an appendix.\n- Output: algorithm description, complete code, a test-case table, and time and space complexity analysis.\n- Forbidden: any performance figure (runtime, speed-up) that was not actually measured; measurement is a step for the student, not a result to claim."
    },
    "الرياضيات": {
        "ar": "- المنهج: برهان رياضي أو نمذجة مسألة واقعية، بخطوات متصلة لا تُختصر نتيجتها.\n- المصادر: كتب مرجعية في التفاضل والجبر والإحصاء، ومسائل محلولة موثوقة.\n- المخرجات: المسألة، الفرض، الخطوات بالبرهان، ثم التحقق من النتيجة بحالة خاصة.\n- محظور: أي بيانات تجريبية مخترعة، وأي نتيجة بدون إثبات أو بدون ذكر الحالة التي تنطبق عليها.",
        "en": "- Method: a mathematical proof or the modelling of a real problem, in continuous steps whose result is not asserted without justification.\n- Sources: reference texts in calculus, algebra, and statistics, and reliable worked problems.\n- Output: the problem, the claim, the proof steps, then verification against a special case.\n- Forbidden: invented experimental data, and any result stated without proof or without the conditions under which it holds."
    },
    "الفيزياء": {
        "ar": "- المنهج: تجربة بسيطة بأدوات متاحة، بمتغير مستقل وتابع وثوابت محددة، وقياس متكرر لتقليل الخطأ.\n- المصادر: كتاب الوزارة، ومراجع مثل Halliday & Resnick أو Serway، والمعادلات بنصها.\n- المخرجات: خطوات التجربة مرقمة، جدول نتائج يملأه الطالب بعد التنفيذ، وتحليل مصادر الخطأ.\n- محظور: أي قراءة أو نسبة مخترعة؛ الجدول يُسلَّم فارغًا إلا لو الطالب كتب أرقامه فعلاً.",
        "en": "- Method: a simple experiment with available equipment, a defined independent variable, dependent variable, and constants, plus repeated measurement to reduce error.\n- Sources: the ministry textbook and references such as Halliday & Resnick or Serway, with equations stated in full.\n- Output: numbered procedure, a results table the student fills after running it, and an error analysis.\n- Forbidden: invented readings or percentages; the table stays empty unless the student has actually supplied his own numbers."
    },
    "الكيمياء": {
        "ar": "- المنهج: تجربة آمنة بمتفاعلات متاحة (قياس pH، تفاعل ترسيب، توصيل كهربي)، مع خطة سلامة صريحة.\n- المصادر: كتاب الوزارة، مرجع كيمياء عامة، ونشرة سلامة المواد المستخدمة.\n- المخرجات: خطوات التجربة، جدول مشاهدات يملأه الطالب، وتفسير بالمعادلة الكيميائية الموزونة.\n- محظور: أي مادة خطرة أو غير متاحة، وأي نتيجة مخترعة، وأي معادلة غير موزونة.",
        "en": "- Method: a safe experiment with accessible reactions (pH measurement, precipitation, conductivity), with an explicit safety plan.\n- Sources: the ministry textbook, a general chemistry reference, and a safety sheet for the substances used.\n- Output: the procedure, an observation table the student fills, and an explanation with the balanced chemical equation.\n- Forbidden: hazardous or unavailable substances, invented results, and any unbalanced equation."
    },
    "الأحياء": {
        "ar": "- المنهج: ملاحظة أو تصنيف أو زراعة نبات بسيطة، بوصف دقيق للمشاهدة لا استنتاج متعجل.\n- المصادر: كتاب الوزارة، مرجع أحياء عامة، وأي تصنيف بنظامه (مملكة/شعبة/صف).\n- المخرجات: وصف المشاهدة، صور أو رسومات توضيحية، وجدول تصنيف أو نمو.\n- محظور: أي تجربة على الإنسان أو الحيوان، وأي تشخيص طبي، وأي رقم مخترع.",
        "en": "- Method: observation, classification, or a simple plant-growing activity, with careful description rather than hasty inference.\n- Sources: the ministry textbook, a general biology reference, and classification stated with its rank (kingdom, phylum, class).\n- Output: a description of what was observed, labelled diagrams or photos, and a classification or growth table.\n- Forbidden: experiments on humans or animals, medical diagnosis, and invented figures."
    },
    "العلوم المتكاملة": {
        "ar": "- المنهج: ظاهرة واحدة تُقرأ بأكثر من عدسة (فيزياء + كيمياء + أحياء) مع ربط صريح بين المستويات.\n- المصادر: مراجع كل فرع على حدة، ومصدر يجمع بينها (تقرير علمي أو كتاب علوم بيئية).\n- المخرجات: وصف الظاهرة، ثم تفسير كل تخصص، ثم تركيب يوضح كيف تشرح المستويات بعضها.\n- محظور: أي تجربة تجمع مواد خطرة، وأي رقم أو نتيجة غير منسوبة.",
        "en": "- Method: one phenomenon read through more than one lens (physics, chemistry, biology), with explicit links between the levels.\n- Sources: a reference for each branch, plus one source that integrates them (a scientific report or an environmental science text).\n- Output: a description of the phenomenon, an explanation from each discipline, then a synthesis showing how the levels inform each other.\n- Forbidden: experiments combining hazardous materials, and any unattributed figure or result."
    },
    "الاقتصاد": {
        "ar": "- المنهج: تحليل بيانات اقتصادية حقيقية (أسعار، تضخم، بطالة) بأدوات العرض والطلب والمؤشرات.\n- المصادر: البنك المركزي المصري، الجهاز المركزي للتعبئة العامة والإحصاء، وتقارير البنك الدولي — بذكر السنة.\n- المخرجات: جدول بيانات بمصادرها + رسم بياني + تفسير اقتصادي للاتجاه.\n- محظور: أي رقم اقتصادي بدون سنة ومصدر، وأي تنبؤ يُكتب كأنه نتيجة مؤكدة.",
        "en": "- Method: analysis of real economic data (prices, inflation, unemployment) using supply and demand and standard indicators.\n- Sources: the Central Bank of Egypt, CAPMAS, and World Bank reports, with the year cited.\n- Output: a sourced data table, a chart, and an economic explanation of the trend.\n- Forbidden: any economic figure without a year and source, and forecasts presented as settled results."
    },
    "المحاسبة": {
        "ar": "- المنهج: تحليل قوائم مالية حقيقية أو حالة تدريبية كاملة، من القيد إلى ميزان المراجعة.\n- المصادر: معايير المحاسبة المصرية، وكتاب محاسبة مالية، والقوائم المنشورة للشركة إن وُجدت.\n- المخرجات: القيود، دفتر الأستاذ، ميزان المراجعة، وقائمة الدخل، ثم تعليق على الأرقام.\n- محظور: أي أرقام مالية لشركة حقيقية مختلقة، وأي قوائم بدون مصدر أو بدون توضيح أنها حالة تدريبية.",
        "en": "- Method: analysis of real financial statements or a complete practice case, from journal entry to trial balance.\n- Sources: Egyptian accounting standards, a financial accounting text, and a company's published statements where available.\n- Output: entries, ledger, trial balance, income statement, then commentary on the figures.\n- Forbidden: invented financials for a real company, and statements with no source or no note that the case is a practice one."
    },
    "إدارة الأعمال": {
        "ar": "- المنهج: دراسة حالة لمشروع حقيقي (محلي أو معروف) بتحليل SWOT وخطة تنفيذ قابلة للقياس.\n- المصادر: الموقع الرسمي للمشروع، تقارير صحفية موثوقة، وكتاب إدارة أعمال في التحليل الاستراتيجي.\n- المخرجات: وصف المشروع، تحليل SWOT، خطة بمراحل ومؤشرات نجاح.\n- محظور: أي بيانات داخلية أو أرقام مبيعات مخترعة، وأي ادعاء بمقابلة مسؤول لم تحدث.",
        "en": "- Method: a case study of a real business (local or well known) with a SWOT analysis and a measurable implementation plan.\n- Sources: the business's official site, reliable press coverage, and a management text on strategic analysis.\n- Output: a description of the business, a SWOT analysis, and a phased plan with success indicators.\n- Forbidden: invented internal data or sales figures, and any claim of an interview that did not happen."
    },
    "الثقافة المالية": {
        "ar": "- المنهج: تطبيق مالي شخصي أو أسري: ميزانية، ادخار، فائدة مركبة، وتكلفة قرار مالي.\n- المصادر: نشرات البنك المركزي عن التضخم والفائدة، وكتاب أو دليل مبسط في التثقيف المالي.\n- المخرجات: ميزانية ببنودها، جدول مقارنة بين خيارين ماليين، وحساب الأثر على مدى زمني.\n- محظور: أي نصيحة استثمارية ملزمة، وأي أرقام أسعار فائدة بدون تاريخ ومصدر.",
        "en": "- Method: a personal or household finance application: budget, saving, compound interest, and the cost of a financial decision.\n- Sources: Central Bank publications on inflation and interest, and a plain-language personal finance guide.\n- Output: an itemised budget, a comparison of two financial options, and a calculation of the effect over time.\n- Forbidden: binding investment advice, and interest rates or prices quoted without a date and source."
    },
    "علم النفس": {
        "ar": "- المنهج: تحليل ظاهرة سلوكية بنظرية نفسية محددة، مع ملاحظة منظمة لا تشخيص.\n- المصادر: مرجع علم نفس أكاديمي، وأبحاث منشورة، والنظرية تُنسب لصاحبها.\n- المخرجات: الظاهرة، التفسير النظري، ملاحظة أو أمثلة موثقة، وحدود التفسير.\n- محظور: تشخيص أي شخص أو وصفه باضطراب، وأي استبيان على أفراد بدون إذن وبدون إشراف.",
        "en": "- Method: analysis of a behavioural phenomenon through one named psychological theory, using structured observation rather than diagnosis.\n- Sources: an academic psychology text, published research, and the theory attributed to its author.\n- Output: the phenomenon, the theoretical explanation, documented observations or examples, and the limits of the explanation.\n- Forbidden: diagnosing anyone or labelling them with a disorder, and any survey of individuals without consent and supervision."
    },
    "علم الاجتماع": {
        "ar": "- المنهج: تحليل ظاهرة اجتماعية في سياق محلي بمنهج وصفي، مع أدوات ملاحظة أو مقابلة بإذن.\n- المصادر: مرجع علم اجتماع، وإحصاءات رسمية (CAPMAS)، ودراسات منشورة عن المجتمع المصري.\n- المخرجات: وصف الظاهرة، أداة جمع البيانات، نتائج موثقة، وتفسير اجتماعي.\n- محظور: أي أرقام أو نسب مخترعة، وأي مقابلة أو استبيان لم يُنفَّذ فعليًا — يُكتب كخطوة للطالب.",
        "en": "- Method: analysis of a social phenomenon in its local context using a descriptive approach, with observation or consented interviews as instruments.\n- Sources: a sociology text, official statistics (CAPMAS), and published studies of Egyptian society.\n- Output: a description of the phenomenon, the data-collection instrument, documented findings, and a sociological interpretation.\n- Forbidden: invented figures or percentages, and any interview or survey presented as done when it was not; it belongs as a step for the student."
    },
    "الفلسفة": {
        "ar": "- المنهج: تحليل حجة فلسفية: مقدّمات، استنتاج، افتراضات خفية، ثم نقد وموقف بديل.\n- المصادر: نصوص فلاسفة أساسية بترجمة موثوقة، ومرجع في تاريخ الفلسفة.\n- المخرجات: عرض الحجة، اختبار صحتها، اعتراض محتمل، وموقفك مع تبريره.\n- محظور: أي اقتباس فلسفي بدون ذكر المصدر والترجمة، وأي تبسيط يحوّل الحجة لرأي شخصي.",
        "en": "- Method: analysis of a philosophical argument, its premises, inference, hidden assumptions, then criticism and an alternative position.\n- Sources: primary philosophical texts in reliable translation, plus a history of philosophy reference.\n- Output: the argument restated, a test of its validity, a plausible objection, and your own position with justification.\n- Forbidden: philosophical quotations without source and translator, and simplifications that reduce an argument to personal opinion."
    },
    "التربية الدينية": {
        "ar": "- المنهج: تحليل نص ديني أو مقصد شرعي في قضية معاصرة، بمنهج فهم النص ثم تنزيله على الواقع.\n- المصادر: المصادر المعتمدة (القرآن الكريم، الصحيحان، ووثائق الأزهر ودار الإفتاء)، والفتوى تُنسب لجهتها.\n- المخرجات: النص، شرحه، المقصد، وتطبيقه على الحالة المعاصرة، مع بيان الخلاف إن وجد.\n- محظور: أي فتوى مؤلّفة أو منسوبة لجهة دون مصدرها، وأي اجتهاد شخصي يُكتب كأنه حكم شرعي.",
        "en": "- Method: analysis of a religious text or a legal purpose (maqasid) applied to a contemporary question, moving from understanding the text to applying it.\n- Sources: authoritative sources (the Quran, the two Sahih collections, and Al-Azhar and Dar al-Ifta publications), with every ruling attributed to its body.\n- Output: the text, its explanation, the underlying purpose, and its application to the contemporary case, noting disagreement where it exists.\n- Forbidden: invented rulings, attributions without a source, and personal reasoning presented as a religious verdict."
    },
    "التربية الوطنية": {
        "ar": "- المنهج: تحليل مؤسسة أو حق أو واجب في الدستور والقانون، مع حالة تطبيقية من الواقع.\n- المصادر: نص الدستور المصري، القوانين المنشورة في الجريدة الرسمية، وتقارير رسمية للمؤسسات.\n- المخرجات: المادة القانونية بنصها، شرحها، حالة تطبيقية، وتقييم فجوة التنفيذ إن وُجدت.\n- محظور: أي نص قانوني محفوظ من الذاكرة بدون مطابقته على النص الرسمي.",
        "en": "- Method: analysis of an institution, right, or duty in the constitution and law, with an applied case from real life.\n- Sources: the Egyptian constitutional text, laws published in the Official Gazette, and official institutional reports.\n- Output: the legal article quoted in full, its explanation, an applied case, and an assessment of any implementation gap.\n- Forbidden: legal text quoted from memory without checking it against the official wording."
    },
    "خدمة المجتمع": {
        "ar": "- المنهج: مشروع خدمي فعلي بمشكلة محددة في المجتمع المحلي، بخطة تنفيذ وأثر يمكن قياسه.\n- المصادر: بيانات رسمية عن المنطقة، وجهة خدمية شريكة إن وُجدت، وأدبيات العمل المجتمعي.\n- المخرجات: وصف المشكلة، خطة بمراحل وأدوار ومواعيد، ومؤشرات أثر يملأها الطالب بعد التنفيذ.\n- محظور: أي أرقام عن عدد المستفيدين أو النتائج قبل التنفيذ الفعلي.",
        "en": "- Method: an actual community service project around a defined local problem, with an implementation plan and a measurable impact.\n- Sources: official data on the area, a partner service organisation where one exists, and community work literature.\n- Output: the problem, a phased plan with roles and dates, and impact indicators the student completes after delivery.\n- Forbidden: any beneficiary counts or outcomes claimed before the work has actually been done."
    },
    "المطالعة والمكتبات": {
        "ar": "- المنهج: قراءة نقدية لكتاب أو مجموعة كتب، بتصنيف مكتبي ومراجعة ببليوغرافية دقيقة.\n- المصادر: الكتاب نفسه بطبعة محددة، وتصنيف ديوي العشري، وفهارس المكتبة أو المكتبة الرقمية.\n- المخرجات: ملخص نقدي، بطاقة كتاب كاملة (مؤلف/ناشر/سنة/طبعة)، وقائمة مراجع بأسلوب APA.\n- محظور: أي اقتباس بدون رقم الصفحة، وأي كتاب لم يُقرأ فعليًا ومنسوب لصاحبه.",
        "en": "- Method: critical reading of one book or a set of books, with library classification and accurate bibliographic review.\n- Sources: the book itself in a named edition, the Dewey Decimal Classification, and library or digital catalogues.\n- Output: a critical summary, a complete catalogue card (author, publisher, year, edition), and an APA reference list.\n- Forbidden: quotations without a page number, and books attributed to an author without having been read."
    },
    "الصحافة والإذاعة": {
        "ar": "- المنهج: تحليل خطاب إعلامي حقيقي (خبر، تحقيق، برنامج) أو إنتاج مادة صحفية واحدة مكتملة.\n- المصادر: المادة الإعلامية نفسها بجهتها وتاريخها، وميثاق الشرف الصحفي، ومرجع في تحليل الخطاب.\n- المخرجات: تحليل بنية المادة، أو مادة محررة (خبر/تحقيق قصير) بمصادرها، مع مراجعة أخلاقيات النشر.\n- محظور: أي تصريح منسوب لشخص بدون مصدر، وأي خبر مؤلّف يُقدم كأنه نُشر.",
        "en": "- Method: analysis of a real media text (news item, investigation, programme) or the production of one complete journalistic piece.\n- Sources: the media item itself with its outlet and date, the press code of conduct, and a reference on discourse analysis.\n- Output: an analysis of the item's structure, or an edited piece with its sources, plus a review of publication ethics.\n- Forbidden: statements attributed to a person without a source, and invented news presented as published."
    },
    "التربية الفنية": {
        "ar": "- المنهج: تحليل عمل فني حقيقي بعناصره (خط، لون، تكوين، ملمس) ثم مشروع فني شخصي مبني على التحليل.\n- المصادر: العمل الفني وصورته ومصدره، ومرجع في عناصر الفن وأسس التكوين، وسيرة الفنان.\n- المخرجات: تحليل العمل، اسكتشات أو صور للمشروع، ومذكرة فنية تشرح القرارات.\n- محظور: أي عمل فني منسوب لفنان دون التأكد من مصدره، وأي وصف لخطوات تنفيذ لم تُنجز.",
        "en": "- Method: analysis of a real artwork through its elements (line, colour, composition, texture), followed by a personal studio project built on that analysis.\n- Sources: the artwork, its image and source, a reference on the elements and principles of art, and the artist's biography.\n- Output: the analysis, sketches or photographs of the project, and an artist's statement explaining the decisions.\n- Forbidden: artworks attributed to an artist without confirming the source, and descriptions of making steps that were not carried out."
    },
    "التربية الرياضية": {
        "ar": "- المنهج: قياس لياقة أو برنامج تدريبي بمتغيرات محددة، مع قواعد سلامة صريحة.\n- المصادر: مرجع فسيولوجيا الرياضة، وإرشادات النشاط البدني لمنظمة الصحة العالمية، ودليل سلامة التمرين.\n- المخرجات: البرنامج بأسابيع، جدول قياسات يملأه الطالب، وقواعد الإحماء والتبريد والسلامة.\n- محظور: أي قياس أو نتيجة لياقة مخترعة، وأي برنامج غذائي أو دوائي.",
        "en": "- Method: a fitness measurement or training programme with defined variables and explicit safety rules.\n- Sources: a sport physiology reference, WHO physical activity guidance, and a training safety guide.\n- Output: the programme by week, a measurement table the student fills, and warm-up, cool-down, and safety rules.\n- Forbidden: invented measurements or fitness results, and any dietary or pharmacological programme."
    },
}

_ALIASES = {
    "البرمجة": "البرمجة / علوم الحاسب",
    "علوم الحاسب": "البرمجة / علوم الحاسب",
    "الحاسب": "البرمجة / علوم الحاسب",
    "العربي": "اللغة العربية",
    "الانجليزي": "اللغة الإنجليزية",
    "الإنجليزية": "اللغة الإنجليزية",
    "الفرنسي": "اللغة الفرنسية",
    "الألماني": "اللغة الألمانية",
    "رياضيات": "الرياضيات",
    "فيزياء": "الفيزياء",
    "كيمياء": "الكيمياء",
    "أحياء": "الأحياء",
    "احياء": "الأحياء",
    "اقتصاد": "الاقتصاد",
    "محاسبة": "المحاسبة",
    "نفس": "علم النفس",
    "اجتماع": "علم الاجتماع",
    "فلسفة": "الفلسفة",
    "ديني": "التربية الدينية",
    "وطنية": "التربية الوطنية",
    "مكتبات": "المطالعة والمكتبات",
    "صحافة": "الصحافة والإذاعة",
    "فنية": "التربية الفنية",
    "رياضية": "التربية الرياضية",
}

_EN_ALIASES = {
    "arabic": "اللغة العربية",
    "english language": "اللغة الإنجليزية",
    "history": "التاريخ",
    "geography": "الجغرافيا",
    "french": "اللغة الفرنسية",
    "german": "اللغة الألمانية",
    "computer": "البرمجة / علوم الحاسب",
    "programming": "البرمجة / علوم الحاسب",
    "mathematic": "الرياضيات",
    "math": "الرياضيات",
    "physic": "الفيزياء",
    "chemist": "الكيمياء",
    "biolog": "الأحياء",
    "integrated science": "العلوم المتكاملة",
    "econom": "الاقتصاد",
    "account": "المحاسبة",
    "business": "إدارة الأعمال",
    "financial": "الثقافة المالية",
    "psycholog": "علم النفس",
    "sociolog": "علم الاجتماع",
    "philosoph": "الفلسفة",
    "religious": "التربية الدينية",
    "civic": "التربية الوطنية",
    "community service": "خدمة المجتمع",
    "librar": "المطالعة والمكتبات",
    "journalism": "الصحافة والإذاعة",
    "art education": "التربية الفنية",
    "physical education": "التربية الرياضية",
}


def _is_en(lang):
    s = str(lang or "").strip().lower()
    return ("en" in s) or ("إنجليز" in s) or ("انجليز" in s) or ("english" in s)


def resolve(subject):
    """يرجّع مفتاح المادة من القاموس، أو None."""
    s = str(subject or "").strip()
    if not s:
        return None
    if s in GUIDANCE:
        return s
    for k in GUIDANCE:
        if k in s or s in k:
            return k
    for alias, k in _ALIASES.items():
        if alias in s:
            return k
    low = s.lower()
    if low in _EN_ALIASES:
        return _EN_ALIASES[low]
    for alias, k in _EN_ALIASES.items():
        if alias in low:
            return k
    return None


def guidance_for(subject, lang="ar"):
    """بلوك توجيه جاهز للتحقن في الـprompt، أو سلسلة فاضية لو المادة مش معروفة."""
    key = resolve(subject)
    if not key:
        return ""
    entry = GUIDANCE[key]
    if _is_en(lang):
        head = "\n\nSUBJECT-SPECIFIC GUIDANCE — %s (mandatory):" % (subject or key)
        return head + "\n" + entry["en"] + "\n"
    return "\n\nتوجيه متخصص — مادة %s (إلزامي، التزم بيه حرفيًا):\n%s\n" % (subject or key, entry["ar"])


if __name__ == "__main__":
    import sys
    s = sys.argv[1] if len(sys.argv) > 1 else "الفيزياء"
    print(guidance_for(s, "ar"))
    print(guidance_for(s, "en"))
