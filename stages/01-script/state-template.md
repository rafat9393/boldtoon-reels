# حالة الفيديو

انسخ هذا القالب إلى `BOLDTOON-videos/<video-id>/00-state.md` في تهيئة المرحلة 01 (`WORKFLOW.md` §5). يُحدَّث عند كل انتقال، ويزيد `state_version`
واحدًا: في `save_mode: auto` تُعدَّل الحقول المتغيرة ويُضاف سطر السجل، وفي `new-file` و`print` يُكتب كاملًا. الحقول بأسمائها الإنجليزية كما هي.

```
workflow: WORKFLOW.md (boldtoon-reels)
repo_ref: main@<أول 7 أحرف من آخر commit، أو «غير معروف»>
state_version: 1
updated_on: YYYY-MM-DD HH:MM (Asia/Amman)
updated_by: <المنفذ>
video_id: <video-id>
topic: <موضوع النص بسطر، كما فهمه المنفذ>
genre: <النوع، كما قررته المرحلة 01>
source: source/summary.txt (<عدد الكلمات> كلمة)
save_mode: auto | new-file | print
stage_done: <آخر مرحلة اعتُمدت: none، 01 ... 08>
stage_current: <المرحلة الجارية>
stage_status: in_progress | delivered | changes_requested | approved
output_version: <إصدار مخرج المرحلة الجارية: v1، v2...>
stage_next: <المرحلة التالية>
gate: gate-1-script | gate-2-scenes | gate-3-style-cast | gate-4-scene-images | gate-5-layers | gate-6-model-scene | gate-7-scenes | gate-8-reel
voice: awaited | supplied (voice/<الملف>، voice/<ملف التوقيتات>)   (يُطلب مع البوابة 1، والمرحلة 02 لا تبدأ دونه)
image_model: <اسم نموذج الصور الذي ولّد به المنفذ، من التوليد الفعلي في أول المرحلة 03>
cast: <معرّفات الشخصيات وإصداراتها في المكتبة، أو «بلا شخصيات»>
library: ~/boldtoon/library/ (نسخة العمل)، وBOLDTOON-library/ على Drive
gate_status: n/a | pending | approved
reel_length_s: <مجموع مدد المشاهد المعتمدة>
```

## مجلد العمل (`WORKFLOW.md` §2.1)

| البيئة | المسار الكامل | أُنشئ | آخر فحص: الأمر والناتج | التاريخ |
|---|---|---|---|---|
| | ~/boldtoon/videos/<video-id>/ | | `cd ... && pwd && cat .video-id` ← | |

## الأدوات المثبتة

| الأداة | الإصدار | المسار | التحقق | التاريخ |
|---|---|---|---|---|
| PhotoCraft | 0.24.6 | ~/boldtoon/tools/bin/photocraft-cli | SHA256SUMS | |
| EffectCraft | 0.27.0 | ~/boldtoon/tools/bin/effectcraft-cli | SHA256SUMS | |
| FilmCraft | 0.21.1 | ~/boldtoon/tools/bin/filmcraft-cli | SHA256SUMS | |
| Cairo وReadex Pro | google/fonts ba5b6e5 | ~/boldtoon/tools/fonts/ | بصمة الخط | |
| Pillow (مع raqm) وnumpy | 13.0.0، 2.5.3 | ~/boldtoon/tools/venv/ | | |
| مولّد الصور | <اسم النموذج> | بيئة المنفذ | توليد فعلي واحد في أول المرحلة 03 | |
| ffmpeg وffprobe | | النظام | | |

## فحص الأدوات (`WORKFLOW.md` §3.1)

| المرحلة | الأداة | النتيجة (من `tools_check.py`) | التاريخ |
|---|---|---|---|
| 01 | | | |

## البوابات

| البوابة | ما اعتُمد (الإصدار) | التاريخ |
|---|---|---|
| 1: الاسكربت | | |
| 2: النظام والطاقم والمشاهد وعناصرها | | |
| 3: النمط وورقة الأسلوب والشخصيات | | |
| 4: صور المشاهد | | |
| 5: الطبقات والبطاقات | | |
| 6: المشهد النموذج | | |
| 7: حركة المشاهد | | |
| 8: الريل والحزمة | | |

## تقدم المشاهد (المراحل 04 إلى 07)

| المشهد | المدة | الصورة المولّدة (04) | الطبقات وفحصها (05) | الجولات (06/07) | `media_check.py seq` | ملاحظة |
|---|---|---|---|---|---|---|
| S01 | | | | | | |

## ما خالف المهارات

أمر أو خطوة في مهارة أو بطاقة لم تعمل كما كُتبت، أو عملت بطريقة أخرى (PhotoCraft وEffectCraft وFilmCraft ومولّد الصور لم تُشغَّل بعد في هذا
المشروع، فأول ريل يعايرها). سطر لكل واحدة: المرحلة، وما تقوله المهارة، وما حدث فعلًا، وما نجح بدلًا منه. لا يُكتب في المستودع (`WORKFLOW.md` §2)؛
رافت ينقله إلى القواعد. وما ثبت من المشهد النموذج للبقية يبقى في `scenes/model.md`.

| المرحلة | المهارة أو البطاقة | ما تقوله | ما حدث | ما نجح |
|---|---|---|---|---|

## ملاحظات رافت المفتوحة

- لا شيء.

## السجل

سطر لكل كتابة، الأحدث آخرًا. لا يُحذف منه شيء.

| state_version | التاريخ | المرحلة | الحدث | المخرج وإصداره | ملاحظة |
|---|---|---|---|---|---|
| 1 | | 01 | بدأت التهيئة | 00-state.md | |
