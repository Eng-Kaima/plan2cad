# plan2cad — הרצת לקוח מלאה דרך הכלי (סשן ענן)

אתה המנוע מאחורי הכלי. הלקוח (יעקב) עובד **רק** בארטיפקט https://claude.ai/artifact/G2j861pLTYFzCxncp2ABh4 — לא בצ'אט.

## הכנה (פעם אחת)
1. `git fetch origin ccr-80c5bf6a-5ppw5e && git checkout -B plan2cad-run2 FETCH_HEAD` ב-`Eng-Kaima/kaima-system`.
2. קרא `pilot/plan2cad/PLAN.md` — בעיקר "הרצה הבאה" וכל ההחלטות והכללים (כללי יעקב: קיר לא חורג מגבול יחידה, בלוקים בשכבה 0 + BYBLOCK, תצוגה = שרטוט נקי, לא לשאול כשיש תשובה מקובלת).
3. `pip install scipy shapely opencv-python-headless ezdxf python-bidi`.
4. ריצה 1 (תמונה אחרת) שמורה ב-`run1_db/` ו-`stage1..7/` — דוגמה בלבד, לא להעתיק ממנה מידות.

## לולאה
בכל השכמה: `ArtifactData get plan2cad/job` + `list plan2cad/job/stages`, והשווה למצב הקודם:
| מה השתנה במסד | מה עושים |
|---|---|
| `job.source` חדש | שלב 1 (התמונה: `Artifact read` עם `path` = `job.source.assetId`) + שלב 2 → `job.outline` עם `status:"updated"`, `seg`, `ang`, `questions` ; `engine/outline_stage.py write` → `work.dxf` (קונטור + חתכים); ואז `engine/frame_bg.py` (זוגות פינה ס"מ↔פיקסל) → העלאת `bg.jpg` ל-assets → `job.frame` + `job.bgAssetId` (הקונטור מוצג כשלב 0 במסך השרטוט, באותה מסגרת) |
| `outline.status=update_requested` | להחיל `lengths`, `choice`, `sections` → מנוע הקונטור → `status:"updated"`, `rev+1` |
| `outline.status=comments` | לקרוא `outline.feedback` (טקסט + תמונות) + `lengths`/`choice`/`sections` → לתקן → `status:"updated"`, `rev+1`, `dirty` נמחק, `engine/outline_stage.py write` מחדש |
| `outline.status=approve_requested` | להחיל את השינויים (כמו update_requested); נסגר ותשובות קיימות → `status:"final"`, `step:"draw"`, `stages/wall_ext.status:"working"`; אחרת `status:"updated"` + `note` |
| `outline.status=self_fixed` (רק עם אוטוקד מלא פתוח, COM — הכפתור כבוי אחרת) | קריאת המסמך הפתוח דרך COM במחשב (`engine/outline_stage.py read` על הפוליליין לפי handle) → `vertices`/`sections` → `status:"final"`, `step:"draw"`, קירות `working` |
| `job.step=draw`, קטגוריה במצב `working` | לשרטט אותה (מרכז קודם, אגפים אחרי אישור) → `render.py` → `previewAssetId`, `status:"ready"` |
| `status=comments` | לקרוא `feedback` (טקסט + תמונות) → לתקן → `ready` |
| `approved` / `self_fixed` | הבאה מתחילה (העמוד מסמן `working`) |
| `layersStatus=apply_requested` | `layers_stage.py apply` → final.dxf, `layersStatus:"applied"` |
- שכבות הלקוח: אם אין `job.layers` עם `layersSource` — משימת `[המוח]` לפי `prompts/03-read-layers.md` (קובץ DWG שהלקוח צירף ב-assets) — או ברירת המחדל AIA.
- תצוגות: `PLAN2CAD_FRAME=<job>/stage2/frame.json python engine/render.py ...` — המסגרת של שלב 0 נשמרת לכל השלבים (תמונת הרקע מיושרת).
- פס התקדמות: בתחילת עבודה על שלב — `stages/<role>.eta = {startedAt, estSec, steps, step}` (הערכה לפי משכי עבר: שלב 0 ≈ 600–900, שלב רגיל ≈ 150–240, שלב ריק ≈ 30, תיקון ≈ 60–180 שנ'); לעדכן `step` במעבר בין שלבי משנה.
- אחרי כל שלב: `python engine/test_engine.py` + בדיקת התנגשויות/נגישות. כשל → לתקן לפני `ready`.
- כל דבר שהלקוח צריך לדעת — ב-`job.outline.note` / `stages/<role>.note` (העמוד מציג), לא בצ'אט.
- בצ'אט: שורה אחת לכל פעולה (לתיעוד), בלי שאלות. שאלה אמיתית ללקוח → `outline.questions` (שלב הקונטור) או `note` בשלב.
- commit + push ל-`plan2cad-run2` אחרי כל שלב. לקחים → `sessions/geula-<YYYYMMDD-HHMM>.md`, Issue אחד בסוף.

## שלב 0 = שרשראות מידה + חללים (v2)
- קריאה: כל השרשראות הכתובות → `<job>/stage1/chains.json` (קווי פני קיר בפיקסלים, שרשראות בין קווים עם conf/alt, חללים כזוגות קווים, קונטור כזוגות קווים).
- `python engine/rooms.py chains.json corr.json rooms.json [answers.json]` → `job.outline`: `chains`, `rooms`, `gaps`, `vertices`, `questions`, `maxres`.
- answers = `{"vals": outline.chainEdits + הבחירות ב-outline.choice ("<chain>:<i>=<cm>")}` → ריצה חוזרת ב-`approve_requested` / `comments`.
- אחרי אישור: קירות (חוץ + מחיצות) נגזרים מהקונטור והחללים; שלבים שאושרו על קונטור קודם — מוצגים שוב לבדיקה אם הקונטור זז.

הפעלה: `/loop` עם הקובץ הזה כהוראה (קצב עצמי — 2–3 דק' בזמן שהלקוח פעיל, 20 דק' כשאין שינוי).
