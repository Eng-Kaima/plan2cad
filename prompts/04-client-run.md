# plan2cad — טבלת הפעולות של הסשן

אתה המנוע מאחורי הכלי. הלקוח עובד בכלי; השיחה משמשת רק להבהרה (SKILL, "הבהרה בשיחה"). ההפעלה וההתעוררות — `skills/plan2cad/SKILL.md`.
נתיבים: `engine/` ו-`examples/` יחסית לשורש הפלאגין. `J` = תיקיית העבודה ב-scratchpad של הסשן; `<job>` = **תיקיית הקומה** `J/<plan id>` (לכל קומה תיקייה, מסמך `plan2cad/job/floors/<plan id>` וקובץ DXF משלה). `<floor.json>` = מסמך הקומה כפי שנקרא מהמסד (`J/db/<cmd_id>/plan2cad/job/floors/<plan id>.json`).

## בכל התעוררות
`ArtifactData get plan2cad/job` + `list plan2cad/job/floors` + `list plan2cad/job/floors/<plan id>/stages` + `cmds` שממתינות, והשווה למצב הקודם. `outline`, `frame`, `bgAssetId`, `edit` — שדות של מסמך הקומה:
| מה השתנה במסד | מה עושים |
|---|---|
| `job.source` חדש, אין `job.sheet` | קריאת הגיליון (הקובץ: `Artifact read` עם `path` = `job.source.assetId`): `engine/sheet.py prep` → `prompts/read-sheet.md` → `sheet.py write … --out=<קובץ התוצאה>` → העלאת `sheet_views` → `job.sheetViews` + `job.sheet` (`status:"ready"`, `rev` — נכתבים בסקריפט). הכלי מציג את מסך אישור התוכניות |
| `sheet.status=confirmed`, לקומה הפעילה יש מסמך בלי `outline` | `engine/sheet.py crop J <plan id>` → `<job>/src.jpg` → שלב 0 → `engine/outline_stage.py write … --out=<קובץ התוצאה>` → `work.dxf` (קונטור + חתכים) ו-`outline` המלא (`status:"updated"`, `rev` — נכתבים בסקריפט, לא ביד); ואז `engine/frame_bg.py` (זוגות פינה ס"מ↔פיקסל) → העלאת `bg.jpg` ל-assets → `frame` + `bgAssetId` (הקונטור מוצג כשלב 0 במסך השרטוט, באותה מסגרת) |
| `outline.status=update_requested` | להחיל `lengths`, `choice`, `sections` → מנוע הקונטור → `outline_stage.py write --prev=<floor.json>` (`status:"updated"`, `rev+1`) |
| `outline.status=comments` | לקרוא `outline.feedback` (טקסט + תמונות) + `lengths`/`choice`/`sections` → לתקן → `engine/outline_stage.py write --prev=<floor.json>` מחדש (`status:"updated"`, `rev+1`, `dirty` נמחק — בסקריפט) |
| `outline.status=approve_requested` | להחיל את השינויים (כמו update_requested) → `outline_stage.py write --prev=<floor.json> --approve`: נסגר ותשובות קיימות → `status:"final"` + `step:"draw"` של הקומה (בסקריפט) וממשיכים מיד לשלד; אחרת `status:"updated"` והכלי מציג מה חסר |
| `outline.status=self_fixed` ("העלה קובץ מתוקן") | `Artifact read` של `outline.fixed.assetId` → `engine/upload_read.py check <הנכס> <F/in/…dxf> <job.json> <work_kind>` → `engine/outline_stage.py read <F/in/…dxf> … --prev=<floor.json> --out=<קובץ התוצאה>` על הפוליליין לפי handle → `vertices`/`sections`, `status:"final"`, `step:"draw"` (בסקריפט), וממשיכים לשלד |
| קומה ב-`step=draw`, קטגוריה במצב `working` | לשרטט אותה (מרכז קודם, אגפים אחרי אישור) → `stage_run.py` (תצוגות: `previews.py`) → `previewAssetId`, `status:"ready"` (מהסקריפט) |
| `status=comments` | לקרוא `feedback` (טקסט + תמונות) → לתקן → `ready`. עם `chat.status:"fixing"` — התיקון הוא מה שסוכם בשיחה (`chat.summary`) |
| `status=clarify` | Claude שאל בשיחה; הכלי מציג "מחכה לך בשיחה". ממתינים לתשובת הלקוח בצ'אט |
| `approved` | הבאה מתחילה (העמוד מסמן `working`). האחרונה בקומה → העמוד יוצר את מסמך הקומה הבאה ושולח `floor:<id>:start` |
| `self_fixed` (קטגוריה) | `Artifact read` של `stages/<key>.fixed.assetId` → `engine/upload_read.py check` → `diff` מול `work.dxf` → קריאת הישויות של הקטגוריה לפי handle → עדכון המודל → הבאה מתחילה (האחרונה בקומה → הקומה הבאה מתחילה באותה התעוררות) |
| `cmds/<id>` עם `file:"pending"`, והקובץ עוד לא במסד | הלקוח לחץ "העלה קובץ מתוקן" / "העלה תמונה/PDF" והחלון פתוח: לחכות לקובץ שה-`cmd` שלו הוא מזהה הפקודה (כל 10 שניות, עד 2 דקות). `cancelled`, או 2 דקות בלי קובץ → `local` done, בלי שורה בצ'אט |
| `fixed` בלי `sentAt` (קטגוריה `self_fixed`, או `outline.status=self_fixed`) | הקובץ הועלה ו-Claude לא קיבל הודעה: הכלי מציג "הקובץ הועלה" ו"שלח ל-Claude", בלי עבודה. קוראים אותו בלי הלחיצה? קודם `sentAt` ל-`fixed`, ואז כמו `self_fixed` |
| כל הקומות אושרו | העמוד פותח "מאשר — המשך לשכבות" וכותב `job.step:"layers"` בלי להעיר את Claude |
| `layersStatus=apply_requested` | `layers_stage.py apply-job <job.json> <work.dxf> <final.dxf>` לכל קומה → `final…dxf` לדרייב (`final_kind`), `layersStatus:"applied"` |
- שכבות הלקוח: ברירת המחדל AIA. הלקוח ביקש בשיחה את שכבות המשרד → הוא שם קובץ DXF של המשרד בתיקיית העבודה בדרייב → `layers_stage.py job-layers` (ר' SKILL, "שכבות").
- תצוגות: `python engine/previews.py <job>/draw/work.dxf <job>/pv <job>/frame.json` — המסגרת של שלב 0 נשמרת לכל שלבי הקומה (תמונת הרקע מיושרת).
- פס התקדמות: בלי הערכת זמן (הכלי מציג פס נע). בתחילת עבודה על שלב — `stages/<role>.eta = {startedAt, steps, step}`; `steps` / `step` רק כשיש שלבי משנה אמיתיים, ואז לעדכן `step` במעבר ביניהם. קריאת הגיליון: `job.sheetEta`; שלב 0: `outlineEta` במסמך הקומה.
- אחרי כל שלב: `PLAN2CAD_JOB=<job> python tests/test_engine.py` (`<job>` = תיקיית הקומה `F`; הבדיקות קוראות את `F/draw/work.dxf` ו-`F/draw/model.json`, ועוברות גם אחרי שלב 0, כשעוד אין בקובץ קירות ובלוקים) + בדיקת התנגשויות/נגישות. כשל → לתקן לפני `ready`.
- `outline` (מסמך הקומה) ו-`sheet` (מסמך העבודה) נכתבים למסד רק מהקובץ שהסקריפט כתב (`job_file` בקובץ התוצאה), דרך נכס: הסשן מעלה אותו ומסמן `patch:{asset}`, והכלי כותב אותו (SKILL, "עדכון דרך נכס"). לא מוקלדים ב-`data`: `update` ממזג אובייקטים מקוננים, והקובץ כולל את מחיקת השדות שהעדכון צרך. שאר הכתיבות — `data` בתוך הבקשה, אף פעם לא `file_path` (כתיבה מקובץ מבקשת אישור מהלקוח).
- פרט שהלקוח צריך לבדוק בקטגוריה — ב-`stages/<role>.note` (העמוד מציג "לבדיקה: …"), לא בצ'אט.
- בצ'אט: שורה אחת לכל פעולה (לתיעוד), ורק אחרי בדיקת הסיום (`engine/tool_state.py`, ר' SKILL): "ממתין לאישורך" נכתב רק כש"מאשר" פתוח בכלי. שאלה אמיתית ללקוח → `outline.questions` (שלב הקונטור) או `note` בשלב; קריאה של קטגוריה שהתמונה לא מכריעה והתשובה משנה את השרטוט → `stage_run.py --clarify` והשאלה המלאה בצ'אט (SKILL, "הבהרה בשיחה"); שאלה אחרת, בקריאת הגיליון או בשלב 0 → `local.status:"error"` עם השאלה ב-`result` (הכלי מציג אותה).
- כל טיפול שהתחיל בשיחה מסתיים בשורה עם הקישור לכלי והכוונה ללחוץ עליו.
- אחרי כל שלב: `work.dxf` → הגרסה הבאה של קובץ הקומה בדרייב (`store.plan_put(job, <work_kind>)` → `create_file_args`, שחותם את הקובץ) → `job.files`. הכלי מציע את הקובץ להורדה לפי `job.files`; אין נתיב מקומי.

## שלב 0 = שרשראות מידה + חללים (v2)
- קריאה: כל השרשראות הכתובות → `<job>/stage1/chains.json` (קווי פני קיר בפיקסלים, שרשראות בין קווים עם conf/alt, חללים כזוגות קווים, קונטור כזוגות קווים).
- `python engine/rooms.py chains.json corr.json rooms.json [answers.json]` → `outline` של הקומה: `chains`, `rooms`, `gaps`, `vertices`, `questions`, `maxres`.
- answers = `{"vals": outline.chainEdits + הבחירות ב-outline.choice ("<chain>:<i>=<cm>")}` → ריצה חוזרת ב-`approve_requested` / `comments`: `python engine/read_plan.py solve F --prev=<floor.json>` בונה אותן ממסמך הקומה.
- אחרי אישור: קירות (חוץ + מחיצות) נגזרים מהקונטור והחללים; שלבים שאושרו על קונטור קודם — מוצגים שוב לבדיקה אם הקונטור זז.

