# plan2cad — טבלת הפעולות של הסשן

אתה המנוע מאחורי הכלי. הלקוח עובד בכלי; השיחה משמשת רק להבהרה (SKILL, "הבהרה בשיחה"). ההפעלה וההתעוררות — `skills/plan2cad/SKILL.md`.
נתיבים: `engine/` ו-`examples/` יחסית לשורש הפלאגין. `J` = תיקיית העבודה ב-scratchpad של הסשן; `<job>` = **תיקיית הקומה** `J/<plan id>` (לכל קומה תיקייה, מסמך `plan2cad/job/floors/<plan id>` וקובץ DXF משלה). `<floor.json>` = מסמך הקומה כפי שנקרא מהמסד (`J/db/<cmd_id>/plan2cad/job/floors/<plan id>.json`).

## בכל התעוררות
`ArtifactData get plan2cad/job` + `list plan2cad/job/floors` + `list plan2cad/job/floors/<plan id>/stages` + `cmds` שממתינות, והשווה למצב הקודם. `outline`, `frame`, `bgAssetId`, `localHint` — שדות של מסמך הקומה:
| מה השתנה במסד | מה עושים |
|---|---|
| `job.source` חדש, אין `job.sheet` | קריאת הגיליון (הקובץ: `Artifact read` עם `path` = `job.source.assetId`): `engine/sheet.py prep` → `prompts/read-sheet.md` → `sheet.py write … --out=<קובץ התוצאה>` → העלאת `sheet_views` → `job.sheetViews` + `job.sheet` (`status:"ready"`, `rev` — נכתבים בסקריפט). הכלי מציג את מסך אישור התוכניות |
| `sheet.status=confirmed`, לקומה הפעילה יש מסמך בלי `outline` | `engine/sheet.py crop J <plan id>` → `<job>/src.jpg` → שלב 0 → `engine/outline_stage.py write … --out=<קובץ התוצאה>` → `work.dxf` (קונטור + חתכים) ו-`outline` המלא (`status:"updated"`, `rev` — נכתבים בסקריפט, לא ביד); ואז `engine/frame_bg.py` (זוגות פינה ס"מ↔פיקסל) → העלאת `bg.jpg` ל-assets → `frame` + `bgAssetId` (הקונטור מוצג כשלב 0 במסך השרטוט, באותה מסגרת) |
| `outline.status=update_requested` | להחיל `lengths`, `choice`, `sections` → מנוע הקונטור → `outline_stage.py write --prev=<floor.json>` (`status:"updated"`, `rev+1`) |
| `outline.status=comments` | לקרוא `outline.feedback` (טקסט + תמונות) + `lengths`/`choice`/`sections` → לתקן → `engine/outline_stage.py write --prev=<floor.json>` מחדש (`status:"updated"`, `rev+1`, `dirty` נמחק — בסקריפט) |
| `outline.status=approve_requested` | להחיל את השינויים (כמו update_requested) → `outline_stage.py write --prev=<floor.json> --approve`: נסגר ותשובות קיימות → `status:"final"` + `step:"draw"` של הקומה (בסקריפט) וממשיכים מיד לשלד; אחרת `status:"updated"` והכלי מציג מה חסר |
| `outline.status=self_fixed` ("ערכתי באוטוקד") | הורדת הגרסה האחרונה של קובץ הקומה מהדרייב (`store.latest(job, <work_kind>)`) → `engine/outline_stage.py read … --prev=<floor.json> --out=<קובץ התוצאה>` על הפוליליין לפי handle → `vertices`/`sections`, `status:"final"`, `step:"draw"` (בסקריפט), וממשיכים לשלד |
| קומה ב-`step=draw`, קטגוריה במצב `working` | לשרטט אותה (מרכז קודם, אגפים אחרי אישור) → `stage_run.py` (תצוגות: `previews.py`) → `previewAssetId`, `status:"ready"` (מהסקריפט) |
| `status=comments` | לקרוא `feedback` (טקסט + תמונות) → לתקן → `ready`. עם `chat.status:"fixing"` — התיקון הוא מה שסוכם בשיחה (`chat.summary`) |
| `status=clarify` | Claude שאל בשיחה; הכלי מציג "מחכה לך בשיחה". ממתינים לתשובת הלקוח בצ'אט |
| `approved` | הבאה מתחילה (העמוד מסמן `working`). האחרונה בקומה → העמוד יוצר את מסמך הקומה הבאה ושולח `floor:<id>:start` |
| `self_fixed` (קטגוריה) | הורדת הגרסה האחרונה של קובץ הקומה → קריאת הישויות של הקטגוריה לפי handle → עדכון המודל → הבאה מתחילה (האחרונה בקומה → הקומה הבאה מתחילה באותה התעוררות) |
| כל הקומות אושרו | העמוד פותח "מאשר — המשך לשכבות" וכותב `job.step:"layers"` בלי להעיר את Claude |
| `layersStatus=apply_requested` | `layers_stage.py apply-job <job.json> <work.dxf> <final.dxf>` לכל קומה → `final…dxf` לדרייב (`final_kind`), `layersStatus:"applied"` |
- שכבות הלקוח: ברירת המחדל AIA. הלקוח ביקש בשיחה את שכבות המשרד → הוא שם קובץ DXF של המשרד בתיקיית העבודה בדרייב → `layers_stage.py job-layers` (ר' SKILL, "שכבות").
- תצוגות: `python engine/previews.py <job>/draw/work.dxf <job>/pv <job>/frame.json` — המסגרת של שלב 0 נשמרת לכל שלבי הקומה (תמונת הרקע מיושרת).
- פס התקדמות: בתחילת עבודה על שלב — `stages/<role>.eta = {startedAt, estSec, steps, step}` (הערכה לפי משכי עבר: קריאת הגיליון ≈ 120, שלב 0 ≈ 600–900, שלב רגיל ≈ 150–240, שלב ריק ≈ 30, תיקון ≈ 60–180 שנ'); לעדכן `step` במעבר בין שלבי משנה. קריאת הגיליון: `job.sheetEta`; שלב 0: `outlineEta` במסמך הקומה.
- אחרי כל שלב: `python tests/test_engine.py` (עם `PLAN2CAD_JOB=<job>`) + בדיקת התנגשויות/נגישות. כשל → לתקן לפני `ready`.
- `outline` (מסמך הקומה) ו-`sheet` (מסמך העבודה) נכתבים למסד רק מהקובץ שהסקריפט כתב (`job_file` בקובץ התוצאה; `update` עם `file_path`), לא ב-`data`: `update` ממזג אובייקטים מקוננים, והקובץ כולל את מחיקת השדות שהעדכון צרך.
- פרט שהלקוח צריך לבדוק בקטגוריה — ב-`stages/<role>.note` (העמוד מציג "לבדיקה: …"), לא בצ'אט.
- בצ'אט: שורה אחת לכל פעולה (לתיעוד), ורק אחרי בדיקת הסיום (`engine/tool_state.py`, ר' SKILL): "ממתין לאישורך" נכתב רק כש"מאשר" פתוח בכלי. שאלה אמיתית ללקוח → `outline.questions` (שלב הקונטור) או `note` בשלב; קריאה של קטגוריה שהתמונה לא מכריעה והתשובה משנה את השרטוט → `stage_run.py --clarify` והשאלה המלאה בצ'אט (SKILL, "הבהרה בשיחה"); שאלה אחרת, בקריאת הגיליון או בשלב 0 → `local.status:"error"` עם השאלה ב-`result` (הכלי מציג אותה).
- כל טיפול שהתחיל בשיחה מסתיים בשורה עם הקישור לכלי והכוונה ללחוץ עליו.
- אחרי כל שלב: `work.dxf` → הגרסה הבאה של קובץ הקומה בדרייב (`store.plan_put(job, <work_kind>)`), ו-`localHint = store.local_hint(job, kind=<work_kind>)` במסמך הקומה.

## שלב 0 = שרשראות מידה + חללים (v2)
- קריאה: כל השרשראות הכתובות → `<job>/stage1/chains.json` (קווי פני קיר בפיקסלים, שרשראות בין קווים עם conf/alt, חללים כזוגות קווים, קונטור כזוגות קווים).
- `python engine/rooms.py chains.json corr.json rooms.json [answers.json]` → `outline` של הקומה: `chains`, `rooms`, `gaps`, `vertices`, `questions`, `maxres`.
- answers = `{"vals": outline.chainEdits + הבחירות ב-outline.choice ("<chain>:<i>=<cm>")}` → ריצה חוזרת ב-`approve_requested` / `comments`: `python engine/read_plan.py solve F --prev=<floor.json>` בונה אותן ממסמך הקומה.
- אחרי אישור: קירות (חוץ + מחיצות) נגזרים מהקונטור והחללים; שלבים שאושרו על קונטור קודם — מוצגים שוב לבדיקה אם הקונטור זז.

