---
name: filmcraft-assembly
description: Assemble the BoldToon reel in FilmCraft over MCP: a 1080×1920 30 fps sequence, every scene's PNG sequence back to back, Rafat's voice, music and sound effects, then the export and its check. Stage 08.
---

# التجميع والصوت والتصدير في FilmCraft

## 1. الخادم

`filmcraft-cli mcp`، بلا `--headless` (يرفضها). لا يحده مجلد، فكل مسار تعطيه له داخل مجلد الفيديو.

- الربط (`WORKFLOW.md` §3.2): `python3 tools/mcp_call.py start --name film --dir <video>/tmp/mcp --log <video>/edit/filmcraft-calls.jsonl --images <video>/edit/renders --server "filmcraft-cli mcp"`.
- الأدوات: `command_run {id, params}`، و`command_batch {steps: [{id, params}]}` (تقف عند أول خطأ **ويبقى ما قبله**)، و`media_import`، و`sequence_inspect`، و`render_frame {"seconds": 4.0, "max_side": 1920}`.

## 2. المشاهد

1. `file.newSequence {"name": "<video-id>", "width": 1080, "height": 1920, "fps": 30, "audio": 4}`.
2. **كل المشاهد في نداء واحد**، بأول إطار من كل منها وبترتيبها:
   `media_import {"paths": ["<video>/scenes/S01/frames/S01_00000.png", "<video>/scenes/S02/frames/S02_00000.png", …], "image_sequence": true}`. الرد يعطي معرّف كل مشهد وعدد إطاراته، ويسمّي الناقص.
3. `timeline.place {"items": [<المعرّفات بترتيب المشاهد>], "track": "V1", "seconds": 0}`: متلاصقة بلا فراغ.
4. `sequence_inspect` مرة: عدد المقاطع وترتيبها كالمشاهد، وبداية كل منها كما في `voice/timings.json`، والمدة الكلية مجموع المدد. لا تُغيَّر مدة مشهد هنا بتسريع أو
   إبطاء: ذلك يعود إلى مرحلته.
5. `file.saveAs {"path": "<video>/edit/reel.fcproj"}`.

## 3. الانتقالات

القطع هو الافتراضي، فلا يُضاف شيء. وذوبان حيث تقول بطاقة المشهد بسببه (`rules/REELS-FORMAT.md` §4):
`sequence.applyVideoTransition {"clip": <المشهد التالي>, "effect": "cross_dissolve", "edge": "in", "align": "center", "frames": 8}`.

- المشاهد مصدّرة بطولها بالضبط، فالذوبان يأخذ من آخر إطارات السابق وأول إطارات التالي: يقع حيث يهدأ الطرفان، بعد خروج آخر بطاقة وقبل دخول الأولى. انظر إليه
  بـ`render_frame` عند منتصفه.

## 4. الصوت [ملزم]

المصدر يقرره المنفذ لكل صوت (قرار رافت)، ويجرب أكثر من واحد قبل أن يقرر.

- **الموسيقى** بلا كلمات، تناسب جو الريل، في `edit/music/`.
- **المؤثرات** لكل لحظة لها صوت في «تسلسل الظهور»، في `edit/sfx/` باسم المشهد واللحظة (`S02-1.6-in.wav`). القائمة بأزمنتها في الريل: `python3 tools/brief.py sounds <video>`.
- **`edit/sound.md`**: لكل ملف: من أين جاء، والمشهد واللحظة وزمنها في الريل، ومستواه. ولحظة لم تجد لها صوتًا تُذكر في التسليم باسمها.

الوضع:

1. `media_import {"paths": [<الصوت، والموسيقى، وكل المؤثرات>]}` مرة.
2. **دفعة واحدة** للمواضع: صوت رافت `timeline.place {"item": <id>, "track": "A1", "seconds": 0}` كما سلّمه، بلا قص ولا تسريع ولا مؤثر؛ والموسيقى على `A2` من 0 ومدتها مدة
   الريل (`"duration": {"seconds": <المدة>}`)، فتستمر تحت الصورة الأخيرة إن بقيت بعد الصوت؛ وكل مؤثر على `A3`، و`A4` لما يتداخل، عند زمنه.
3. **دفعة واحدة** للمستويات (`rules/REELS-FORMAT.md` §1.1)، وصوت رافت لا يُمس مستواه:
   - لكل موسيقى أو مؤثر: `clip.audioGain {"clips": [<id>], "mode": "set", "db": <المستوى>}`.
   - خفض الموسيقى تحت الكلام: `essentialSound.setType {"clips": [<الصوت>], "type": "dialogue"}`، ثم `{"clips": [<الموسيقى>], "type": "music"}`، ثم
     `essentialSound.set {"clips": [<الموسيقى>], "values": {"ducking.enabled": true, "ducking.reduceDb": <سالب>, "ducking.fadeS": <ثوانٍ>}}`، ثم `essentialSound.generateDucking {"clips": [<الموسيقى>]}`: يكتب مفاتيح الخفض من
     الصوت نفسه، ويرفعها بين الجمل.
   - آخر الموسيقى يخفت في ثانية إلى ثانيتين: `sequence.applyAudioTransition {"clip": <الموسيقى>, "effect": "constant_power", "edge": "out", "frames": 45}`.
4. صوت الكتابة يبدأ مع أول خطوة ويتبعها.
5. العلوّ النهائي يضبطه التصدير، فلا تُرفع المستويات لأجله.

## 5. التصدير

1. `file.exportMedia {"path": "<video>/renders/reel-v1.mp4", "preset": "YouTube Shorts 1080×1920", "range": "entire", "wait": true}`. إن ظهر `warnings` أو `offlineMedia` في الرد فمادة غائبة رُسم مكانها بديل: يُصلح
   ولا يُسلَّم.
2. `media_check.py video` كما في بطاقة المرحلة.

## 6. المراجعة في كل جولة

شاهد الريل كاملًا مرتين، مرة والصوت مغلق (وإن لم تستطع السماع فاقرأ `sound.md` بجانب تسلسل الظهور)، ثم لوحة لقطاته بجانب مرجع الحركة، ولقطة عند كل قطع:

- هل يُفهم؟ وهل تشد أول ثانيتين أو ثلاث؟
- هل يتصل كل قطع بحالة آخر المشهد الذي قبله؟ وهل يقع قطع وسط سطر؟
- هل يتطور العالم من أوله إلى آخره، وتأخذ أقوى لحظة حقها من الوقت والصوت؟
- هل تتكرر مواضع أو حركة في مشهدين متتاليين؟
- هل يقع كل مؤثر على لحظته، ولا يغطي كلمة؟ وهل تتبع الموسيقى الصورة؟

الثانية تبدأ بأضعف موضع. وما يحتاج تغيير حركة يعود إلى المرحلة 07 لمشهده، ثم يُصدَّر من جديد. والسجل في `edit/notes.md`.
