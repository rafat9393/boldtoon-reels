---
name: effectcraft-scenes
description: Build and animate one BoldToon reel scene in EffectCraft over MCP at 1080×1920 and 30 fps, from its PhotoCraft layers, the library characters' rigs and the text cards, then render a PNG sequence for FilmCraft and check it. Stages 06 and 07.
---

# تحريك مشهد في EffectCraft

المشهد كله يُبنى هنا: طبقاته من PhotoCraft، والشخصيات من هياكلها في المكتبة، وبطاقات النص فوقها. المهارة تقول **كيف** يُنفَّذ التصميم؛ و**ماذا**
يُصمَّم تقرره أنت من معنى المشهد (`rules/DESIGN.md`).

## 1. الخادم

```bash
effectcraft-cli mcp --headless --autosave --automation-read-root <video> --automation-read-root ~/boldtoon/library --automation-write-root <video>/scenes/S03
```

- `--headless` إلزامي. الجذور مسارات مطلقة موجودة، وكل مسار في أي أمر مطلق داخلها.
- الربط (`WORKFLOW.md` §3.2): `python3 tools/mcp_call.py start --name fx --dir <video>/tmp/mcp --log <video>/scenes/S03/effectcraft-calls.jsonl --images <video>/scenes/S03/renders --server "<الأمر أعلاه>"`.
- الأدوات: `execute_command {command, params}`، و`batch {steps: [{command, params}]}` (`"$1.layer"` نتيجة الخطوة الأولى)، و`add_keyframe`، و`set_property`،
  و`get_comp`، و`get_property`، و`render_frame`، و`save_project {path}`، و`undo {}`.
- **الطبقة** بـ`"@<id>"` أو باسمها الفريد، لا برقم مجرد. و**الزمن** بثواني المشهد: `"timeBase": "comp"` في كل مفتاح.
- **اللقطة**: لحظات معًا في صورة واحدة `render_frame {"times": [0.8, 1.2, 1.6], "max_side": 960}`، ولحظة بالمقاس الكامل `render_frame {"time": 1.2, "max_side": 1920}`.

## 2. البناء

1. **الطبقات**: `file.import {"paths": ["<layers>/S03.pcraft"], "importAs": "composition"}`: تركيب بطبقات المشهد بأسمائها وترتيبها. رسالة في الرد عن طبقة متخطاة أو
   تأثير غير مدعوم تُصلح في PhotoCraft، لا هنا. ولا يُرسم هنا عنصر بأدوات الأشكال: كل عنصر طبقته من PhotoCraft.
2. **الإعداد كله دفعة واحدة**، من ملف المشهد (ناتج `python3 tools/brief.py scene <video> S03`)، ثم لقطة عند 0 بجانب `gen/chosen.png`: المركّب نفسه، ولم يتحرك شيء:
   - `comp.settings {"comp": "S03", "name": "S03", "width": 1080, "height": 1920, "frameRate": 30, "duration": <مدة المشهد>}`، ثم `layer.timing {"layers": [<كل الطبقات>], "out": <المدة>}`:
     الاستيراد يأتي بمدة وإطارات أخرى.
   - لكل طبقة لها `pivot`: `prop.set {"layer": "E02-cup-lid", "path": "transform/anchorPoint", "value": [512, 880]}`، ثم `transform/position` بالقيمة نفسها.
   - أجزاء العنصر إلى أصلها: `layer.setParent {"layers": ["E02-cup-lid"], "parent": "E02-cup"}`.
   - إن تحركت الكاميرا: `layer.newNull {"name": "cam-far"}` و`cam-mid` و`cam-near`، كل منها أب لطبقات عمقه، والقريبة تتحرك
     أكثر من البعيدة. النص لا يُربط بها أبدًا.
3. **الشخصيات** من المكتبة، في موضعها ووضعيتها وتعبيرها كما في المرجع (`skills/character-library/SKILL.md` §4).
4. **تباين النص قبل البطاقات**: لكل سطر تختلف خلفيته `render_frame {"time": <زمن السطر>, "max_side": 1920, "path": "<video>/scenes/S03/renders/contrast-L01-02.png", "inline": false}`، ثم
   `python3 tools/text_contrast.py <الإطار> --ink <لون النص> --accent <لون التمييز> --card <video>/text/v1/g1/L01-02.png@<x>,<y>` (`x,y` مركز البطاقة). الفشل يغيّر موضع النص، أو لونه:
   فتُصنع بطاقاته من جديد بـ`text_cards.py --surface <اللون الذي أعادته الأداة>`.
5. **بطاقات النص** فوق الكل (§4)، ثم `save_project {"path": "<video>/scenes/S03/scene.ecproj"}`.

## 3. الحركة

- **الترتيب**: التحول أولًا، لأنه الحدث الرئيسي، ثم الدخول والخروج من «تسلسل الظهور»، ثم حركة الشخصية، ثم الثانوي. كل حركة دفعة، ثم لقطة بلحظاتها:
  قبلها ووسطها وبعدها.
- **الأزمنة من ملف المشهد**: السطر يبدأ مع نطقه، والعنصر يدخل حين يقول الصوت معناه، والتعبير يتغير حين يقول شعوره.
- **الظهور**: كل عنصر يبدأ غير مرئي (شفافية 0، أو خارج الإطار، أو مقياس صغير)، ويدخل ويخرج أو يتحول في زمنه. وحالة نهاية مرسومة تتبدل بالشفافية أو بقناع
  يكشفها.
- **المفاتيح**: `add_keyframe {"layer": "E02-cup-lid", "path": "transform/rotation", "keys": [{"time": 1.2, "value": 0}, {"time": 1.6, "value": -35}], "interpolation": "easyEase", "timeBase": "comp"}`.
  - سرعة المفتاح: `keys.velocity {"keys": [{"layer": "E02-cup-lid", "path": "transform/rotation", "time": 1.6}], "inInfluence": 70, "timeBase": "comp"}`.
  - تبديل فوري (تعبير، أو حالة): `keys.interpolation {"keys": [...], "interpolation": "hold", "timeBase": "comp"}`.
- **المقطوع**: الجزء يدور حول ارتكازه وأبناؤه يتبعونه، والأصل قبل الطرف بقليل. تمهيد عكسي صغير قبل الحركة الكبيرة، وتجاوز قليل يرتد، وثبات على الوضعية
  المهمة ثلث ثانية على الأقل، ورمش كل بضع ثوانٍ بإيقاع غير منتظم.
- **الانثناء الناعم** في قطعة واحدة: `puppet.addPin {"layer": "E05-tail", "kind": "position", "position": [x, y]}` بإحداثيات الإطار، ثم مفاتيح مواضعها، أو
  `puppet.follow {"leader": <دبوس>, "pins": [...], "delay": 0.1}` لتأخر الأطراف.
- **الحد لا يتغير سُمكه أكثر من ربعه** بتكبير أو كاميرا أو انثناء: مقياس من 80% إلى 125%، وانظر إلى أقصى انثناء.
- **تعبير مكتوب** (`set_property {"layer": …, "path": …, "expression": "…"}`) للثانوي المتكرر وحده: تنفس، طفو، رمش.
- **ضوء أو لون يتغير**: تبديل طبقتين مرسومتين، أو تأثير يبقي الألوان مسطحة، بلا تدرج ولا توهج.
- **أول المشهد** حالة آخر المشهد الذي قبله، وما يعبر إلى التالي يبقى في موضعه حتى آخر إطار. وأول إطار في الريل فيه صورة ونص. ولا انتقال بين المشاهد هنا.

## 4. النص بخطوات البطاقة

كل أسطر المشهد معًا، بالأرقام التي يعطيها ملف المشهد لكل سطر (إطارات الثانية للتسلسل، وبداية الكتابة ونهايتها):

1. `file.import {"paths": ["<card>.type/01.png"], "sequence": true, "frameRate": <من ملف المشهد>}` لكل سطر، و`file.import {"paths": [<كل البطاقات .png>]}` مرة.
2. دفعة: لكل سطر `layer.addItem {"item": <الخطوات>, "time": <بداية الكتابة>, "position": [x, y], "index": 1}`، ثم `layer.addItem {"item": <البطاقة>, "time": <نهاية الكتابة>, "position": [x, y],
   "index": 1, "out": <زمن خروجه>}` في الموضع نفسه. وآخر سطر في الريل يبقى حتى آخر إطار.
3. لقطة لكل سطر: قبل الكتابة، ومنتصفها، وآخرها، وبعدها بثانية: لا يتحرك ما كُتب، ولا قفزة بين آخر خطوة والبطاقة.

البطاقة ساكنة بحجمها: لا تُكبَّر، ولا تتحرك مع الكاميرا، ولا ترتد، وتبقى حتى ينتهي نطقها على الأقل.

## 5. المراجعة في كل جولة

اللقطات بجانب بطاقة المشهد ومرجع الحركة و`gen/chosen.png`:

- هل يُفهم المشهد من لقطاته وحدها والصوت مغلق؟ وهل يتحول العالم تحولًا له معنى، وينتهي كما تقول بطاقته؟
- هل يدخل كل عنصر مع معناه في الصوت، ويخرج حين ينتهي دوره؟ وهل يشد العين في أول نصف ثانية؟
- هل تتحرك الشخصية من مفاصلها بلا فجوة، بتمهيد وثبات، وتعبيرها على لحظة شعوره؟
- هل يبقى الحد بسُمكه في كل لحظة؟ وهل النص حاد ومقروء وفي زمنه؟
- هل يبدأ من حالة المشهد الذي قبله؟
- هل هذا أقوى ما يمكن لهذا المعنى، أم يمر بالفحوص فقط؟

بعد إصلاح: لقطة واحدة للحظته ولما قبلها وبعدها. والنظرة الكاملة الأخيرة من ملفات `frames/` المصدَّرة نفسها، فهي بالمقاس الكامل: كل لحظة مهمة وكل بطاقة مكتملة،
واحدة واحدة.

## 6. عند الخطأ

- طبقة ناقصة أو بلا حد: تُصلح في PhotoCraft وتُستورد من جديد.
- نداء فشل: اقرأ رسالته، وأصلح الخطوة التي يسمّيها، وأرسل الدفعة كاملة. وإن انقطع الاتصال فافحص `get_comp` قبل الإعادة، لأن الأمر ربما نُفذ.

## 7. التصدير والفحص

1. `renderQueue.add {"comp": "S03", "format": "png", "channels": "rgb", "timeSpan": "comp", "output": "<video>/scenes/S03/frames/S03_[#####].png"}`، ثم `renderQueue.render {"wait": true}`. عنصر حالته
   `Failed` يُصلح، ولا يُستعمل `allowMissing`.
2. `python3 tools/media_check.py scene <video> S03`: الإطارات والمقاس وحدود الفشل (`rules/DESIGN.md` §7)، ولحظات الدخول (+) والخروج (−) لتقارنها بتسلسل الظهور، والمعاينة
   بصوت رافت `qa/preview.mp4`، ولوحة اللقطات `qa/contact.png`. فشل يعيد المشهد إلى الجولات.
3. `save_project`، وسطر المشهد في «تقدم المشاهد» في الحالة.
