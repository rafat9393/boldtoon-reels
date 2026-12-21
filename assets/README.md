# سجل الشخصيات

`characters.jsonl`: سطر JSON لكل إصدار معتمد من شخصية في مكتبة الشخصيات، يكتبه `tools/character_lib.py register`، ويُبحث فيه بـ
`tools/character_lib.py lookup` قبل صنع أي شخصية (`skills/character-library/SKILL.md` §1). يُرفع إلى المستودع بطلب دمج صغير بعد البوابة التي
اعتمدت الشخصية أو الإضافة إليها.

| الحقل | ما فيه |
|---|---|
| `id`، `name`، `version` | معرّف الشخصية الثابت، واسمها، وإصدارها |
| `description` | وصفها الثابت بسطر، كما يُكتب في كل طلب توليد |
| `drive` | مجلدها في `BOLDTOON-library/characters/` على Drive |
| `views`، `expressions`، `poses` | الزوايا والتعبيرات والوضعيات المرسومة في هذا الإصدار |
| `outline` | لون حدها وسُمكه |
| `reel`، `registered` | الريل الذي صُنعت أو أُضيف إليها فيه، وتاريخ التسجيل |

الشخصية نفسها لا تُحفظ هنا: مكانها المكتبة على Drive ونسخة عملها في `~/boldtoon/library/characters/<id>/` (`WORKFLOW.md` §2).
