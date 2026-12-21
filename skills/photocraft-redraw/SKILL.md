---
name: photocraft-redraw
description: Redraw a generated BoldToon image in PhotoCraft over MCP as separate transparent layers (stage 05, and a library character's parts in stage 03): the generated image as a locked reference layer, every element redrawn on its own layer as flat fills with the reel's thick outline in the layer's own pixels, hidden parts completed under what covers them, a full background plate, then the layered .pcraft saved and every layer exported as a canvas-sized PNG with its manifest for tools/toon_check.py layers and for EffectCraft. Use whenever a generated image becomes layers.
---

# إعادة رسم الصورة المولّدة طبقات في PhotoCraft (المرحلة 05، وأجزاء الشخصية في المرحلة 03)

PhotoCraft محرر صور طبقي مفتوح المصدر من عائلة Craft، كل ما فيه أمر يصل إليه الوكيل عبر MCP. هنا تُفتح صورة المشهد المعتمدة، وتصير طبقة
مرجع مقفلة، ويُرسم فوقها كل عنصر من جديد في طبقته: **شكل مسطح بحد سميك**، لا قطعة مقصوصة من الصورة (`rules/STYLE.md` §4).

**الحالة**: الأوامر هنا من وثائق PhotoCraft (`docs/mcp.md` و`book/src/automation/mcp.md`) ومن سجل أوامره في مصدره، الإصدار 0.24.6، قُرئت
2026-12-21، و**لم تُشغَّل بعد في هذا المشروع**. قبل أول نداء في كل جلسة: `command_list {"compact": true, "filter": "<كلمة>"}` للكلمات
`select`، `shape`، `path`، `layer`، `export`، ثم `command_list {"id": "<الأمر>"}` لكل أمر قبل أول استعمال، لمعطياته كما في الإصدار المثبت.
ما يعيده الإصدار المثبت يغلب ما هنا، ويُكتب الفرق في `scenes/model.md` أو `notes.md`.

## 0. اقرأ قبل البدء (إلزامي)

- بطاقة المرحلة `stages/05-layers/STAGE.md` (أو `stages/03-style-cast/STAGE.md` لأجزاء الشخصية)، و`WORKFLOW.md` §3.1 و§3.2.
- `rules/STYLE.md` كله، وورقة الأسلوب `style/style-sheet.md` (لوحة الألوان بقيمها، ولون الحد وسُمكه، والظل).
- بطاقة المشهد: عناصره وحالاتها وما يتحرك منها، وتسلسل ظهوره؛ و`gen/chosen.png` (و`gen/end.png` إن وُجدت)؛ ومن
  `skills/character-library/SKILL.md` §4 لمشهد فيه شخصية.

## 1. الخادم

```bash
photocraft-cli mcp --headless --automation-read-root <video> --automation-read-root ~/boldtoon/library \
    --automation-write-root <video>/scenes/S03/layers
```

- **`--headless` إلزامي**: بلا نافذة، بجلسة خاصة؛ وبدونه قد يصل الخادم إلى نافذة PhotoCraft مفتوحة.
- الجذور مسارات مطلقة موجودة. جذر الكتابة واحد فقط (تكراره خطأ)، والقراءة جذور مرتبة. لأجزاء شخصية: جذر الكتابة مجلد إصدارها في المكتبة.
- الأدوات: `command_list`، و`command_run` (`{id, params}`)، و`command_batch` (`{steps, stop_on_error}`، ليست معاملة واحدة: ما نجح يبقى)،
  و`doc_inspect` (شجرة الطبقات والتحديد والتاريخ)، و`render_preview` (`max_side` حتى 2048)، و`doc_open`، و`doc_new`، و`doc_place`،
  و`doc_save`، و`doc_export`، و`doc_export_layers`.
- إن لم يُربط الخادم في العميل: `tools/mcp_call.py start --name pc ... --log <video>/scenes/S03/layers/photocraft-calls.jsonl --images <video>/scenes/S03/layers/renders`.

## 2. المستند وطبقة المرجع

1. `doc_open {"path": "<video>/scenes/S03/gen/chosen.png"}`: 1080×1920. ثم `doc_inspect`.
2. **احفظ فورًا باسمه في جذر الكتابة**: `doc_save {"path": "S03.pcraft"}`. الملف المفتوح من جذر قراءة لا يُحفظ فوقه، و`.pcraft` هو الأصل
   الطبقي بلا فقد.
3. **طبقة المرجع**: حوّل طبقة الخلفية إلى طبقة عادية باسمها (`layer.new.layerFromBackground {"name": "REF", "ifPresent": true}`، أو
   `layer.renameLayer {"name": "REF"}` إن فُتحت طبقة عادية)، واقفلها وهي محددة (`layer.lockLayers {"all": true}`). تبقى ظاهرة أثناء الرسم،
   وتُخفى قبل التصدير (§6). لا تُرسم فيها أبدًا.
4. **خطة الطبقات** في `notes.md` قبل أول طبقة (`rules/ROUNDS.md` §1): الطبقات من الأسفل إلى الأعلى بأسمائها، وما يتحرك منها ومفصله، وما
   يُكمَل تحت غيره، ومكان كل شخصية من المكتبة.

## 3. الطبقات وترتيبها وأسماؤها

- **من الأسفل**: لوحة الخلفية (`bg`، وطبقات `bg-far` و`bg-mid` إن كانت الكاميرا ستحركها بسرعات مختلفة)، ثم العناصر من الأبعد إلى الأقرب،
  ثم آثار المقدمة (`fx-…`). والشخصيات لا تُرسم هنا: مكانها في الطبقات يُكتب في `layers.json` وتدخل من المكتبة في EffectCraft
  (`skills/character-library/SKILL.md` §4).
- **عنصر واحد في طبقة واحدة**، وما يتحرك من أجزائه وحده (غطاء يُفتح، عقرب يدور) طبقة لكل جزء، والعنصر متعدد الأجزاء مجموعة
  (`layer.new.group`)؛ والمجموعة تصير تركيبًا متداخلًا في EffectCraft.
- **الأسماء** قصيرة لاتينية فريدة تبدأ برقم العنصر: `E02-cup`، `E02-cup-lid`، `bg`، `fx-steam`. تبقى كما هي حتى EffectCraft، فبها يُشار
  إلى الطبقة في الحركة.
- **حالة النهاية** (`gen/end.png`): العنصر الذي يتغير شكله طبقتان (`E04-glass-full` و`E04-glass-empty`) على الموضع نفسه، ترسم الثانية
  فوق `end.png` مفتوحًا مرجعًا ثانيًا (`doc_place` ثم قفله وإخفاؤه بعد الرسم وحذفه قبل التصدير).

## 4. رسم طبقة

كل قيمة في كل نداء يكتبها النموذج بنفسه بعد النظر إلى آخر `render_preview` (`WORKFLOW.md` §3.2). لا حلقة ولا كود يولّد النقاط.

**أ. الشكل من دليل التحديد ثم تحويله إلى شكل** (الطريقة الأولى للأشكال المسطحة الواضحة في المرجع):

1. حدد طبقة `REF` (`layer.select`)، ثم التحديد على المنطقة: `select.magicWand {"x": <نقطة داخل المنطقة>, "y": ..., "tolerance": 24,
   "contiguous": true, "sampleAllLayers": false, "mode": "replace"}`، وأضف إليه مناطق العنصر الأخرى بـ`"mode": "add"`. أو
   `select.colorRange {"points": [[x, y], ...], "fuzziness": 30}` حيث لون العنصر واحد متفرق. ولشكل لا يفصله اللون: `select.lasso` أو مسار (ب).
2. نظّف الدليل: `select.modify.smooth {"radius": 2}`، ثم `select.modify.expand {"radius": <نصف سُمك الحد>}` ليقع الحد الجديد على حد المرجع لا
   داخله.
3. حوّله شكلًا مسطحًا بحده: `select.convertToShape {"tolerance": 1.5, "fill": "<لون من اللوحة>", "stroke": {"width": <سُمك الحد>,
   "color": "<لون الحد>", "align": "center", "join": "round", "cap": "round"}, "name": "E02-cup"}`. اللون من ورقة الأسلوب، لا ما يقيسه
   التحديد من المرجع.
4. `render_preview` بالمقاس الكامل مع `REF` وبدونها: إن خرج الشكل مسننًا أو ابتلع ما ليس له، `edit.undo` وأعد الدليل بتسامح آخر، أو
   أصلح المسار (ج).

**ب. الشكل بيد النموذج** (للأجزاء المخفية في المرجع، والمفاصل، وكل شكل لا يعطيه التحديد نظيفًا):
`shape.create {"kind": "path", "path": {"subpaths": [{"closed": true, "knots": [{"anchor": [x, y], "in": [x, y], "out": [x, y], "smooth": true}, ...]}]},
"fill": "<لون>", "stroke": {...}, "name": "..."}`. النقاط يكتبها النموذج من النظر إلى المرجع واللقطة، نقطة بعد نقطة، بأقل عدد يرسم الشكل.

**ج. تعديل الشكل**: `shape.edit {"layer": <id>, ...}` لنقل الشكل أو تحويله أو استبدال مساره أو تغيير تعبئته وحده (الدمج لا يمحو ما لم يُذكر).

**د. تفاصيل داخلية** (طيات، ملامح، خطوط): شكل خط (`shape.create {"kind": "line", ...}`) أو مسار مفتوح بحد بسُمك الخط الداخلي من ورقة
الأسلوب، على الطبقة نفسها بعد دمجه فيها (هـ).

**هـ. ظل مسطح**: شكل بلون الظل من ورقة الأسلوب، داخل حدود العنصر، في اتجاه الضوء الواحد، ثم دمجه في طبقة العنصر تحته (`layer.mergeDown`)، فيبقى العنصر طبقة واحدة. والطبقة المدموجة تصير بكسلات: ادمج بعد أن يستقر الشكل.

**و. ما يُخفى ويُكشف** [ملزم]: ما يغطيه عنصر في المرجع ويُكشف حين يتحرك العنصر أو الكاميرا يُرسم كاملًا في طبقته: بقية الشيء خلف ما أمامه،
وطرف الجزء الذي يدور تحت أصله (طرف مدور يتسع لدوران ±40° بلا فجوة). و**لوحة الخلفية كاملة معتمة**: تُملأ كلها (`select.all` ثم `edit.fill`
بلون السماء أو الجدار) قبل أشكالها، وتمتد أشكالها خلف كل عنصر وشخصية. `toon_check.py layers` يفشل لوحة فيها شفافية أو مركّبًا فيه ثقوب.

## 5. ما يصل إلى EffectCraft وما لا يصل [ملزم]

EffectCraft يستورد ملف `.pcraft` تركيبًا بطبقاته وأسمائها وشفافيتها ومجموعاته، ويقرأ الأشكال بكسلات محفوظة، **ولا يقرأ تأثيرات
الطبقة (Stroke وDrop Shadow وغيرها) ولا الأقنعة المتجهة ولا ملفات الألوان المدمجة** (`docs/photocraft-import.md` في مستودعه، قُرئ 2026-12-21).
لذلك:

- **الحد في بكسلات الطبقة**: حد الشكل (`stroke` في `select.convertToShape` و`shape.create`) أو ضربة مرسومة، **لا تأثير طبقة**. وإن استُعمل
  تأثير طبقة يُثبَّت في بكسلاتها قبل الحفظ (`layer.rasterize.layerStyle`).
- **لا أقنعة متجهة ولا أقنعة قص** على طبقة تدخل الحركة؛ القناع النقطي مسموح ويُقرأ. الأسلم شكل نظيف بلا قناع.
- **وضع المزج «عادي»** وشفافية الطبقة 100% إلا لسبب مكتوب.
- **كل طبقة بمقاس اللوحة كاملة** في الاستيراد، فنقطة الارتكاز تُضبط في EffectCraft من `layers.json` (`skills/effectcraft-scenes/SKILL.md` §3).

## 6. الحفظ والتصدير والبيان

1. أخفِ `REF` (`layer.setProps {"layer": <id>, "visible": false}`) وأي مرجع ثانٍ، ثم `doc_save {"path": "S03.pcraft"}`.
2. صدّر كل طبقة ظاهرة PNG بمقاس اللوحة: `doc_export_layers` (أو `command_run` بـ`file.export.layersToFiles {"dir": "png", "format": "png",
   "visibleOnly": true, "trim": false}`). التصدير يرفض الكتابة فوق ملف موجود: صدّر إلى مجلد جديد (`png-v2`) عند الإعادة.
3. **`layers.json`** بجانب `S03.pcraft`، تكتبه بيدك من `doc_inspect` و`render_preview`، والطبقات من الأسفل إلى الأعلى (الصيغة في رأس
   `tools/toon_check.py`):
   - لكل طبقة: `file` (من `png/`)، و`name`، و`role` (`background` أو `element` أو `fx` أو `shadow`)، و`id` (`E<nn>`)، و`moves` (يتحرك وحده)،
     و`meaning` (يحمل معنى، فيبقى في المنطقة الآمنة)، و`pivot` [x, y] بالبكسل على اللوحة لكل ما يتحرك: مفصله أو مركز دورانه، كما تراه في اللقطة.
   - `outline`: لون الحد وسُمكه من ورقة الأسلوب. و`reference`: `../gen/chosen.png`.
   - `characters`: لكل شخصية في المشهد معرّفها في المكتبة وإصدارها، والزاوية والتعبير والوضعية، وصندوقها `box` [x0, y0, x1, y1] في المرجع،
     وأي طبقة تقع فوقها وأيها تحتها (`skills/character-library/SKILL.md` §4).
4. `python3 tools/toon_check.py layers --manifest <video>/scenes/S03/layers/layers.json`: بلا فشل، وكل تنبيه نُظر فيه في `qa/contact.png`.

## 7. الجولات

- **الأولى**: الطبقات كلها، ثم `render_preview` بالمقاس الكامل للمركّب بلا `REF`، وبجانبه المرجع، ولكل طبقة تتحرك لقطة وحدها.
- **المراجعة** (`rules/ROUNDS.md` §1): هل يطابق المركّب المرجع في التكوين والأشكال والألوان؟ هل الحد بسُمك واحد ولون واحد، ناعم بلا
  ارتجاف ولا تقطع ولا زوايا مسننة؟ هل كل طبقة تتحرك كاملة بما تحت غيرها؟ هل لوحة الخلفية كاملة خلف الشخصيات؟ هل تُقرأ الأشكال بنصف حجمها؟
- **الثانية** تبدأ بأضعف طبقة، والسؤال «هل هذا الشكل أنظف وأقوى من مرجعه؟»، لا «هل يشبهه؟».
- **الأخيرة نظرة كاملة**: المركّب وكل طبقة بالمقاس الكامل، واحدة واحدة.
- سطر «ما رأيت ← ما أصلحت» لكل جولة في `notes.md`.

## 8. ما لا تفعله

- لا تنسخ بكسلات المرجع إلى طبقة (طبقة بالنسخ أو بالقص، أو لصق تحديد): التحديد دليل للشكل لا مقص. `toon_check.py layers` يفشلها (`flat`).
- لا ترسم في `REF`، ولا تصدّرها، ولا تستورد الصورة المولّدة في EffectCraft.
- لا ترسم شخصية من المكتبة من جديد في مشهد.
- لا تولّد النقاط أو الأشكال بكود، ولا تكتب ملف `.pcraft` بيدك (`WORKFLOW.md` §3.2).
- لا تكتب نصًا بأداة النص في PhotoCraft (`rules/ARABIC-TEXT.md` §1).
- إن فشل أمر: توقف في تلك الطبقة، واكتب الأمر ورسالة الخطأ وما جرّبته، ولا ترسم بأداة أخرى (`WORKFLOW.md` §3.1).
