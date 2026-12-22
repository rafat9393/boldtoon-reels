---
name: character-library
description: Draw a BoldToon character once in PhotoCraft as layered parts, expressions and poses, rig it once in EffectCraft, and reuse it in every scene and reel. Stage 03, and every scene with a character in stages 04-07.
---

# مكتبة الشخصيات: تُرسم مرة، وتُستعمل في كل مشهد وكل ريل

مجلد لكل شخصية في `~/boldtoon/library/characters/<id>/` (نسخة العمل) و`BOLDTOON-library/characters/<id>/` (Drive):

```
manifest.json    البيان (§3)
ref/             اللوحات المولّدة وطلباتها
v<k>/            <view>.pcraft، و<view>/*.png (الأجزاء والتعبيرات)، وrig.ecproj
notes.md  check.txt  sheet.png
```

## 1. البحث أولًا، والإصدارات لا يُكتب فوقها [ملزم]

- `python3 tools/character_lib.py lookup <كلمات>` قبل أي شخصية جديدة.
- **الإصدار المعتمد لا يُكتب فوقه أبدًا**، لأن ريلات أخرى تستعمله: كل إضافة إصدار جديد.
- **الهوية ثابتة**: ألوان الشخصية وهيئتها وحدّها من إصدارها الأول، ولا تتغير لأجل ريل إلا بقرار مكتوب يصير إصدارًا جديدًا.

## 2. شخصية جديدة: اللوحات المولّدة

1. `ref/turnaround.png` و`ref/faces.png` و`ref/poses.png`، وطلب كل منها بجانبها (`skills/toon-image-generation/SKILL.md` §3.1).
2. جولتان عليها قبل الرسم: هل هي الشخصية نفسها في كل زاوية وتعبير؟ هل تنفصل أطرافها؟ هل الحد كورقة الأسلوب؟
3. **`notes.md`**: الخطة: الأجزاء التي ستُقسم إليها ولماذا، ومفاصلها، والتعبيرات والوضعيات، وبماذا يُحكم على نجاحها.

## 3. الأجزاء في PhotoCraft

خادم PhotoCraft بجذر كتابة على `<id>` والسجل `<id>/photocraft-calls.jsonl`. مستند لكل زاوية (`front`، `three-quarter`، `side`، و`front-close` إن احتاج الريل
الوجه كبيرًا):

1. **المرجع** (بعد `mkdir -p <id>/v1`): `doc_new {"width": 1080, "height": 1920}`، ثم `doc_place` للوحة الدوران، وكبّرها وضعها حتى تقف الزاوية في وسط الإطار **بالحجم الذي ستظهر به
   في أكثر المشاهد**، وسمّها `REF` واقفلها، ثم `doc_save {"path": "v1/front.pcraft"}`.
2. **الأجزاء**: طبقة لكل جزء يتحرك وحده، بطرق `skills/photocraft-redraw/SKILL.md` §4. التقسيم قرارك من حركة الشخصية في الريل، وأقله أربعة: رأس وجذع
   وطرفان. وما ينثني ناعمًا (ذيل، شعر طويل) قد يبقى قطعة واحدة لدبابيس الدمية.
3. **المفاصل** [ملزم]: طرف كل جزء مدور وممتد تحت أصله، فلا تظهر فجوة حين يدور ±40°. والجزء المغطى في اللوحة يُرسم كاملًا.
4. **الوجه**: الرأس بلا ملامح متغيرة، ثم لكل تعبير طبقات ملامحه (`face-happy-eyes`، `face-happy-brows`، `face-happy-mouth`)، و`face-blink-eyes` للرمش، كلها
   على الرأس نفسه. ولقطات الفم للكلام إن كانت تتكلم.
5. **الوضعيات**: ما تبلغه الأجزاء بالدوران يُكتب زوايا في البيان؛ وما لا تبلغه يُرسم أجزاءً بديلة باسم الوضعية (`torso-sit`).
6. **أخفِ `REF`** واحفظ، وصدّر كل طبقة PNG بمقاس الإطار إلى `v1/front/` (`skills/photocraft-redraw/SKILL.md` §6).
7. **`manifest.json`** بيدك، الأجزاء من الأسفل إلى الأعلى، والمسارات من مجلد الشخصية، و`pivot` المفصل كما تراه في اللقطة:

   ```json
   {"id": "<id>", "name": "<الاسم>", "version": 1, "description": "<سطر: شكلها الثابت، كما في كل طلب>",
    "style": {"outline": {"color": "<hex>", "width": 10}, "colors": {"skin": "<hex>"}},
    "canvas": [1080, 1920], "refs": ["ref/turnaround.png", "ref/faces.png", "ref/poses.png"],
    "views": {"front": {"master": "v1/front.pcraft",
      "parts": [{"name": "torso", "file": "v1/front/torso.png", "parent": null, "pivot": [540, 1180]},
                {"name": "head", "file": "v1/front/head.png", "parent": "torso", "pivot": [540, 900]}],
      "expressions": {"neutral": ["v1/front/face-neutral-eyes.png"], "blink": ["v1/front/face-blink-eyes.png"]},
      "poses": [{"name": "points-up", "rotations": {"arm-r-upper": -70, "arm-r-lower": -20}}]}},
    "rig": "v1/rig.ecproj", "used_in": ["<video-id>"]}
   ```
8. `python3 tools/character_lib.py check <library>/characters/<id> --parts-only` بلا فشل (قبل الهيكل)، ثم `character_lib.py sheet <المجلد نفسه>` وانظر إلى اللوحة.

## 4. الشخصية في مشهد

- **في PhotoCraft** (05): **لا تُرسم ولا تُوضع**. الخلفية تُكمل خلفها، ومكانها يُكتب في `layers.json` تحت `characters`.
- **في EffectCraft** (06 و07): `file.import {"paths": ["~/boldtoon/library/characters/<id>/v<k>/rig.ecproj"]}` بمساره المطلق، ثم `layer.addItem` لتركيب الزاوية بين
  الطبقتين اللتين يقول `layers.json`، ثم `layer.unprecompose` فتصير أجزاؤه طبقات بآبائها ومفاصلها، ثم `<id>-root` إلى موضعها في المرجع، والأجزاء إلى
  وضعيتها، والتعبير بإظهار طبقاته.
- **الحجم** [ملزم]: الجذر بين 80% و125% (`rules/STYLE.md` §2). مشهد يحتاج أكثر يستعمل زاوية مرسومة بذلك الحجم (`front-close`).
- **وضعية أو تعبير أو زاوية ليست في المكتبة** تُضاف إصدارًا جديدًا (§7)، وتُعرض في بوابة المرحلة الجارية. لا تُرسم في المشهد.

## 5. الهيكل في EffectCraft (مرة لكل زاوية)

خادم EffectCraft بجذر قراءة وكتابة على مجلد الإصدار (`skills/effectcraft-scenes/SKILL.md` §1):

1. `file.import {"paths": ["<...>/v1/front.pcraft"], "importAs": "composition"}`، ثم `comp.settings {"name": "<id>-front", "frameRate": 30, "duration": 90}` و`layer.timing {"layers": [<كلها>], "out": 90}`
   (أطول من أي مشهد)، ثم `get_comp`: كل جزء وكل طبقة وجه وصلت.
2. **في دفعة واحدة** لكل الأجزاء: الارتكاز `prop.set` لـ`transform/anchorPoint` ثم `transform/position` على `pivot`؛ و`layer.newNull {"name": "<id>-root"}`
   عند القدمين؛ و`layer.setParent` لكل جزء كما في البيان، والجذع إلى الجذر، وطبقات الوجه إلى الرأس؛ وشفافية 0 لطبقات كل تعبير غير المحايد.
   ثم لقطة: لا شيء تحرك.
3. **الرمش** تعبير (expression) اختياري على شفافية العينين المغمضتين، تكتبه بنفسك.
4. **الاختبار**: مفاتيح دوران مؤقتة ±40° لكل مفصل، و`render_preview {"times": [...], "max_side": 960}`: لا فجوة، ولا جزء يظهر حيث لا يجب، والحد واحد. ثم وضعيات
   البيان. ثم احذف المفاتيح المؤقتة.
5. `save_project {"path": "<...>/v1/rig.ecproj"}`، ثم `character_lib.py check` بلا `--parts-only`.

## 6. بعد الاعتماد

- ارفع مجلد الإصدار مع `manifest.json` و`ref/` و`sheet.png` و`check.txt` إلى Drive.
- `python3 tools/character_lib.py register <library>/characters/<id> --drive "BOLDTOON-library/characters/<id>" --reel <video-id>`، واعرض سطور
  `assets/characters.jsonl` الجديدة على رافت لطلب دمج صغير. وأضف الريل إلى `used_in` في البيان.

## 7. إضافة تعبير أو وضعية أو زاوية

1. مجلد `v<k+1>` نسخة من السابق، ورفع `version` ومسارات البيان إليه.
2. لوحة مولّدة للإضافة وحدها، ومرجعها لوحة الدوران المعتمدة.
3. ارسم الإضافة في طبقات جديدة، ولا تعدّل القديمة. ثم التصدير، ثم البيان، ثم الهيكل (§5) للجديد وحده.
4. `character_lib.py check` كاملًا و`sheet`، وجولتان، ثم §6.

## 8. المراجعة في كل جولة

الأولى: الأجزاء كلها فوق لوحتها بالمقاس الكامل، ثم لوحة الشخصية، ثم الهيكل بوضعيتين.

- هل هي الشخصية نفسها في كل زاوية وتعبير ووضعية، وتُعرف من سيلويتها؟
- هل المفاصل بلا فجوة في أقصى دورانها؟ وهل الحد بسُمك ولون واحد في كل جزء؟
- هل يُقرأ التعبير على الهاتف؟
- هل تتحرك بحياة، أم كقطعة كرتون؟
