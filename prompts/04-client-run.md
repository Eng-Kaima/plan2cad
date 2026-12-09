# plan2cad — טבלת הפעולות של הסשן

אתה המנוע מאחורי הכלי. הלקוח עובד **רק** בכלי — לא בצ'אט. ההפעלה וההתעוררות — `skills/plan2cad/SKILL.md`.
נתיבים: `engine/` ו-`examples/` יחסית לשורש הפלאגין. `<job>` = תיקיית עבודה מקומית ב-scratchpad של הסשן.

## בכל התעוררות
`ArtifactData get plan2cad/job` + `list plan2cad/job/stages` + `cmds` שממתינות, והשווה למצב הקודם:
| מה השתנה במסד | מה עושים |
|---|---|
| `job.source` חדש | שלב 1 (התמונה: `Artifact read` עם `path` = `job.source.assetId`) + שלב 2 → `engine/outline_stage.py write … --out=<קובץ התוצאה>` → `work.dxf` (קונטור + חתכים) ו-`job.outline` המלא (`status:"updated"`, `rev` — נכתבים בסקריפט, לא ביד); ואז `engine/frame_bg.py` (זוגות פינה ס"מ↔פיקסל) → העלאת `bg.jpg` ל-assets → `job.frame` + `job.bgAssetId` (הקונטור מוצג כשלב 0 במסך השרטוט, באותה מסגרת) |
| `outline.status=update_requested` | להחיל `lengths`, `choice`, `sections` → מנוע הקונטור → `outline_stage.py write --prev=<job.json>` (`status:"updated"`, `rev+1`) |
| `outline.status=comments` | לקרוא `outline.feedback` (טקסט + תמונות) + `lengths`/`choice`/`sections` → לתקן → `engine/outline_stage.py write --prev=<job.json>` מחדש (`status:"updated"`, `rev+1`, `dirty` נמחק — בסקריפט) |
| `outline.status=approve_requested` | להחיל את השינויים (כמו update_requested) → `outline_stage.py write --prev=<job.json> --approve`: נסגר ותשובות קיימות → `status:"final"` + `step:"draw"` (בסקריפט) וממשיכים מיד לשלד; אחרת `status:"updated"` והכלי מציג מה חסר |
| `outline.status=self_fixed` ("ערכתי באוטוקד") | הורדת הגרסה האחרונה של `work_vN.dxf` מהדרייב (`store.latest`) → `engine/outline_stage.py read … --prev=<job.json> --out=<קובץ התוצאה>` על הפוליליין לפי handle → `vertices`/`sections`, `status:"final"`, `step:"draw"` (בסקריפט), וממשיכים לשלד |
| `job.step=draw`, קטגוריה במצב `working` | לשרטט אותה (מרכז קודם, אגפים אחרי אישור) → `render.py` → `previewAssetId`, `status:"ready"` |
| `status=comments` | לקרוא `feedback` (טקסט + תמונות) → לתקן → `ready` |
| `approved` | הבאה מתחילה (העמוד מסמן `working`) |
| `self_fixed` (קטגוריה) | הורדת `work_vN.dxf` האחרון → קריאת הישויות של הקטגוריה לפי handle → עדכון המודל → הבאה מתחילה |
| `layersStatus=apply_requested` | `layers_stage.py apply` → final.dxf, `layersStatus:"applied"` |
- שכבות הלקוח: אם הלקוח צירף DXF דוגמה ב-assets — `layers_stage.py suggest` על טבלת השכבות שלו; אחרת ברירת המחדל AIA.
- תצוגות: `PLAN2CAD_FRAME=<job>/stage2/frame.json python engine/render.py ...` — המסגרת של שלב 0 נשמרת לכל השלבים (תמונת הרקע מיושרת).
- פס התקדמות: בתחילת עבודה על שלב — `stages/<role>.eta = {startedAt, estSec, steps, step}` (הערכה לפי משכי עבר: שלב 0 ≈ 600–900, שלב רגיל ≈ 150–240, שלב ריק ≈ 30, תיקון ≈ 60–180 שנ'); לעדכן `step` במעבר בין שלבי משנה.
- אחרי כל שלב: `python tests/test_engine.py` (עם `PLAN2CAD_JOB=<job>`) + בדיקת התנגשויות/נגישות. כשל → לתקן לפני `ready`.
- `job.outline` נכתב למסד רק מהקובץ שהסקריפט כתב (`job_file` בקובץ התוצאה; `update` עם `file_path`), לא ב-`data`: `update` ממזג אובייקטים מקוננים, והקובץ כולל את מחיקת השדות שהקונטור החדש צרך.
- כל דבר שהלקוח צריך לדעת — ב-`job.outline.note` / `stages/<role>.note` (העמוד מציג), לא בצ'אט.
- בצ'אט: שורה אחת לכל פעולה (לתיעוד), בלי שאלות, ורק אחרי בדיקת הסיום (`engine/tool_state.py`, ר' SKILL): "ממתין לאישורך" נכתב רק כש"מאשר" פתוח בכלי. שאלה אמיתית ללקוח → `outline.questions` (שלב הקונטור) או `note` בשלב; שאלה שאין לה מקום בכלי → `local.status:"error"` עם השאלה ב-`result` (הכלי מציג אותה).
- אחרי כל שלב: `work.dxf` → `work_v{N+1}.dxf` לדרייב (`store`), `job.localHint = store.local_hint(job)`.

## שלב 0 = שרשראות מידה + חללים (v2)
- קריאה: כל השרשראות הכתובות → `<job>/stage1/chains.json` (קווי פני קיר בפיקסלים, שרשראות בין קווים עם conf/alt, חללים כזוגות קווים, קונטור כזוגות קווים).
- `python engine/rooms.py chains.json corr.json rooms.json [answers.json]` → `job.outline`: `chains`, `rooms`, `gaps`, `vertices`, `questions`, `maxres`.
- answers = `{"vals": outline.chainEdits + הבחירות ב-outline.choice ("<chain>:<i>=<cm>")}` → ריצה חוזרת ב-`approve_requested` / `comments`.
- אחרי אישור: קירות (חוץ + מחיצות) נגזרים מהקונטור והחללים; שלבים שאושרו על קונטור קודם — מוצגים שוב לבדיקה אם הקונטור זז.

