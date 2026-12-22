---
name: photocraft-redraw
description: Redraw a generated BoldToon image in PhotoCraft over MCP as separate transparent layers (stage 05, and a library character's parts in stage 03): flat fills with the reel's thick outline in each layer's own pixels, hidden parts completed, a full background plate, then the .pcraft, the layer PNGs and layers.json.
---

# إعادة الرسم طبقات في PhotoCraft

الصورة المعتمدة طبقة مرجع مقفلة، ويُرسم فوقها كل عنصر من جديد في طبقته: **شكل مسطح بحد سميك**، لا قطعة مقصوصة منها.

## 1. الخادم

```bash
photocraft-cli mcp --headless --automation-read-root <video> --automation-read-root ~/boldtoon/library --automation-write-root <video>/scenes/S03/layers
```

- `--headless` إلزامي. الجذور مسارات مطلقة موجودة، وجذر الكتابة واحد فقط.
- الربط (`WORKFLOW.md` §3.2): `python3 tools/mcp_call.py start --name pc --dir <video>/tmp/mcp --log <layers>/photocraft-calls.jsonl --images <layers>/renders --server "<الأمر أعلاه>"`.
- الأدوات: `doc_open`، و`doc_new`، و`doc_place {path, scale?: %, center?: [x, y]}`، و`doc_inspect` (شجرة الطبقات)، و`doc_save`، و`doc_export_layers`، و`command_run {id, params}`،
  و`command_batch {steps: [{id, params}]}`، و`render_preview {"max_side": 1920}`.
- **دفعة فشلت فيها خطوة**: ما قبلها بقي مطبقًا. أكمل من الخطوة الفاشلة بعد إصلاحها، ولا تُعد إرسال الدفعة كاملة.

## 2. المستند وطبقة المرجع

1. `doc_open {"path": "<video>/scenes/S03/gen/chosen.png"}`، ثم `doc_save {"path": "S03.pcraft"}`: الأصل الطبقي.
2. دفعة: `layer.new.layerFromBackground {"name": "REF", "ifPresent": true}`، ثم `layer.renameLayer {"name": "REF"}`، ثم `layer.lockLayers {"all": true}`. لا تُرسم
   فيها، وتُخفى قبل التصدير.

## 3. الطبقات وترتيبها وأسماؤها

- **من الأسفل**: `bg` (ومعها `bg-far` و`bg-mid` إن كانت الكاميرا ستحركها بسرعات مختلفة)، ثم العناصر من الأبعد إلى الأقرب، ثم آثار المقدمة `fx-…`.
- **عنصر واحد في طبقة واحدة**، وما يتحرك من أجزائه وحده طبقة لكل جزء، بلا مجموعات: المجموعة تصير في EffectCraft تركيبًا متداخلًا لا تُربط أجزاؤه
  بآبائها في المشهد.
- **الأسماء** قصيرة لاتينية فريدة تبدأ برقم العنصر: `E02-cup`، `E02-cup-lid`. تبقى كما هي حتى EffectCraft.
- **حالة النهاية** (`gen/end.png`): العنصر الذي يتغير شكله طبقتان على الموضع نفسه (`E04-glass-full` و`E04-glass-empty`)، تُرسم الثانية فوق `end.png` مرجعًا
  ثانيًا (`doc_place`، ويُحذف قبل التصدير).

## 4. رسم طبقة

كل شكل دفعة واحدة، ثم لقطة بالمقاس الكامل و`REF` ظاهرة تحته: هل يطابق المرجع؟ هل ابتلع ما ليس له؟ هل حافته ناعمة؟ إن لا، `edit.undo` وأعد.

**أ. من دليل التحديد** (الطريقة الأولى، للأشكال التي يفصلها اللون في المرجع):

```json
{"steps": [
 {"id": "layer.select", "params": {"layer": "REF"}},
 {"id": "select.magicWand", "params": {"x": 540, "y": 900, "tolerance": 24}},
 {"id": "select.modify.smooth", "params": {"radius": 2}},
 {"id": "select.modify.expand", "params": {"radius": 5}},
 {"id": "layer.select", "params": {"layer": "<الطبقة التي يقع الشكل فوقها>"}},
 {"id": "select.convertToShape", "params": {"tolerance": 1.5, "fill": "<hex>", "name": "E02-cup",
   "stroke": {"width": 10, "color": "<hex>", "align": "center", "join": "round", "cap": "round"}}}]}
```

- مناطق أخرى للعنصر نفسه: `select.magicWand` ثانية بـ`"mode": "add"`. ولون متفرق: `select.colorRange {"points": [[x, y]], "fuzziness": 30, "sampleAllLayers": false}`.
  وشكل لا يفصله اللون: `select.lasso {"points": [[x, y], …]}` أو (ب).
- `expand` نصف سُمك الحد، ليقع الحد الجديد على حد المرجع.
- **اللون من ورقة الأسلوب**، لا ما يقيسه التحديد.

**ب. بيدك** (للأجزاء المخفية، والمفاصل، وما لا يعطيه التحديد نظيفًا)، بأقل عدد نقاط يرسم الشكل:
`shape.create {"kind": "path", "path": {"subpaths": [{"closed": true, "knots": [{"anchor": [x, y], "in": [x, y], "out": [x, y], "smooth": true}, …]}]}, "fill": "<hex>", "stroke": {…}, "name": "…"}`.
والأشكال الهندسية: `"kind": "rect|roundedRect|ellipse"` مع `"rect": [x, y, w, h]`.

**ج. تعديل شكل**: `shape.edit {"layer": <id أو الاسم>, …}` بما يتغير وحده: `path`، أو `fill`، أو `stroke`، أو `"move": [dx, dy]`.

**د. تفاصيل داخلية** بسُمك الخط الداخلي: `shape.create {"kind": "line", "from": [x, y], "to": [x, y], "weight": <سُمك>, "fill": "<hex>"}`، أو مسار مفتوح (`"closed": false`) بحد.
**وظل مسطح**: شكل بلون الظل من ورقة الأسلوب داخل حدود العنصر، في اتجاه الضوء الواحد. ثم يُدمجان في طبقة العنصر `layer.mergeDown` **بعد أن يستقر
الشكل**، لأن المدموج يصير بكسلات.

**هـ. ما يُخفى ويُكشف** [ملزم]: يُرسم كاملًا في طبقته: بقية الشيء خلف ما أمامه، وطرف مدور للجزء الذي يدور تحت أصله (يتسع لدوران ±40° بلا فجوة).
**ولوحة الخلفية كاملة معتمة**: `select.all` ثم `edit.fill {"contents": "color", "color": "<hex>"}` على طبقة جديدة (`layer.new.layer`)، ثم أشكالها، وتمتد خلف كل عنصر
وشخصية.

## 5. ما يصل إلى EffectCraft [ملزم]

EffectCraft يقرأ أسماء الطبقات وبكسلاتها وشفافيتها، **ولا يقرأ تأثيرات الطبقة ولا الأقنعة المتجهة**. لذلك:

- **الحد حد الشكل نفسه** (`stroke` أعلاه)، لا تأثير طبقة.
- **لا أقنعة متجهة ولا أقنعة قص** على طبقة تدخل الحركة. ووضع المزج «عادي» والشفافية 100% إلا لسبب مكتوب.

## 6. الحفظ والتصدير والبيان

1. أخفِ `REF` (`layer.setProps {"layer": "REF", "visible": false}`)، ثم `doc_save {"path": "S03.pcraft"}`.
2. `doc_export_layers {"dir": "png"}`: كل طبقة ظاهرة PNG بمقاس الإطار، وأسماء الملفات في الرد. لا يكتب فوق ملف موجود: عند الإعادة مجلد جديد (`png-v2`).
3. **`layers.json`** بجانب `S03.pcraft` بيدك، والطبقات من الأسفل إلى الأعلى:

   ```json
   {"scene": "S03", "reference": "../gen/chosen.png", "outline": {"color": "<hex>", "width": 10},
    "characters": [{"id": "<id>", "version": 1, "view": "front", "expression": "happy", "pose": "points-up",
                    "box": [380, 760, 820, 1460], "above": "E02-table", "below": "fx-steam"}],
    "layers": [{"file": "png/S03_0_bg.png", "name": "bg", "role": "background"},
               {"file": "png/S03_1_E02-cup-lid.png", "name": "E02-cup-lid", "role": "element", "id": "E02",
                "moves": true, "meaning": true, "pivot": [512, 880]}]}
   ```

   `role`: `background` أو `element` أو `fx` أو `shadow`. و`moves`: يتحرك وحده، فله `pivot` مفصله أو مركز دورانه كما تراه في اللقطة. و`meaning`: يحمل معنى، فيبقى في
   المنطقة الآمنة. و`characters`: لكل شخصية من المكتبة صندوقها في المرجع، وبين أي طبقتين تقف: فوق `above` وتحت `below`.
4. `python3 tools/toon_check.py layers --manifest <layers>/layers.json`. أرقامه (بُعد المفصل عن الشكل، والمخفي، والفرق عن المرجع) تُقرأ بجانب `qa/contact.png`: رقم لا
   يطابق ما تراه يُصلح، وما تقصده يُكتب سببه في `notes.md`.

## 7. المراجعة في كل جولة

الأولى: المركّب بلا `REF` بالمقاس الكامل بجانب المرجع، ثم كل طبقة تتحرك وحدها. ملفات `png/` بالمقاس الكامل، فافتحها مباشرة.

- هل يطابق المركّب المرجع في التكوين والأشكال والألوان؟
- هل كل طبقة مسطحة مرسومة، بلا تدرج ولا ملمس ولا بكسلات منسوخة؟
- هل الحد بسُمك ولون واحد، ناعم بلا ارتجاف ولا تقطع ولا زوايا مسننة؟
- هل كل طبقة كاملة بما تحت غيرها، والخلفية كاملة خلف الشخصيات؟
- هل تُقرأ الأشكال بنصف حجمها؟
- هل هذا الشكل أنظف وأقوى من مرجعه؟ لا «هل يشبهه؟»
