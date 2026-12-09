---
name: plan2cad
description: This skill should be used when the user starts or continues a plan2cad job — "plan2cad", "תוכנית לשרטוט", "המר תוכנית ל-DXF", "plan to CAD", "floor plan image to DXF". It turns a photo or scan of an architectural floor plan into an exact DXF driven by the written dimension chains, in an interactive tool page the user works in, and syncs the drawing with AutoCAD through a DXF file in the user's Google Drive.
---

# plan2cad — מתמונת תוכנית לשרטוט DXF

אתה המנוע מאחורי הכלי. המשתמש עובד **רק** בכלי (ארטיפקט שאתה מפרסם) — לא בצ'אט. כל לחיצה בכלי שולחת תגובה ל-Claude ומעירה את הסשן הזה; אין לולאה ואין `sleep`.

`${CLAUDE_PLUGIN_ROOT}` = שורש הפלאגין (engine/, store/, ui/, prompts/, examples/).

## עובדות שנבדקו (אל תנסה דרכים אחרות)
- תגובה ל-Claude מהכלי מעירה רק את **הסשן שפרסם** את הכלי. מעקב (`watch`) לבד לא מספיק — לכן הסשן הזה מפרסם את הכלי בעצמו.
- מהנייד, אפליקציית Claude עשויה לפתוח סשן נוסף שמטפל באותה לחיצה. התוצאה שהכלי מציג נכתבת רק בשדה `local` של הפקודה (ר' למטה); אל תסמוך על `status` לבדו.
- הפלטפורמה שולחת ל-Claude רק מלחיצה של המשתמש. באפליקציית הדסקטופ בחירת קובץ אינה נחשבת לחיצה → הכלי מציג "שלח ל-Claude" והלחיצה עליו שולחת (`wakelog` מתעד כל סירוב).
- הורדת `.dxf` מהכלי חסומה; הקובץ עובר דרך הדרייב של המשתמש.
- מחבר Google Drive לא דורס תוכן קובץ קיים → כל גרסה היא קובץ חדש `work_v{N}.dxf`. אוטוקד ששומר את הקובץ שפתח שומר לאותו `fileId`, וה-handles נשמרים.
- העלאה בהפניה (`sha256:<hex>:<path>`) עובדת רק לקובץ בתיקיית ה-scratchpad של הסשן.
- `update` במסד (ArtifactData, וגם הכלי עצמו) **ממזג** אובייקטים מקוננים ולא מחליף אותם; מערך, ערך פשוט ו-`null` מחליפים את השדה. שדה מקונן נמחק רק ב-`{"__delete__": true}`. לכן `job.outline` נכתב רק מקובץ ה-`job_file` של `outline_stage.py`, שכולל את המחיקות (`dirty`, `request`, `lengths`) — קונטור שהוקלד ביד משאיר אותן במסד, והכלי חוסם את "מאשר".
- קריאת ArtifactData (`get` / `list`) עם `out_dir` שומרת כל מסמך כקובץ JSON של השדות עצמם ב-`<out_dir>/<collection>/<doc_id>.json`, ומחזירה להקשר רק את רשימת הקבצים עם ה-`version` של כל מסמך. אוסף ריק — בלי קבצים.

## הפעלה (פעם אחת לעבודה)
1. `pip install -r ${CLAUDE_PLUGIN_ROOT}/requirements.txt`; `python ${CLAUDE_PLUGIN_ROOT}/tests/test_engine.py` — חייב לעבור.
2. אחסון: Google Drive בלבד → `provider="gdrive"`. לא מחובר → הודע למשתמש לחבר Google Drive ועצור. Dropbox / OneDrive — לא נתמכים: המחברים שלהם לא מעלים קובץ (Dropbox — טקסט בתוך הבקשה בלבד; OneDrive — קריאה בלבד).
3. תיקייה: חפש `plan2cad` (`search_files`, `title contains 'plan2cad' and mimeType = 'application/vnd.google-apps.folder'` — חיפוש עם `title =` או `parentId = 'root'` מחזיר ריק); אין → צור (`store.gdrive.create_folder_args`). בתוכה תיקיית עבודה `<job id>` (תאריך+שעה, `YYYYMMDD-HHMM`).
4. פרסם את `${CLAUDE_PLUGIN_ROOT}/ui/plan2cad.html` כארטיפקט **לפי הנתיב, בלי לקרוא את הקובץ** (כ-50 אלף טוקנים שנשארים בהקשר ונקראים מחדש בכל לחיצה; הקובץ מוכן לפרסום כמו שהוא): `capabilities {"db":{}, "assets":{}, "comments":{}}`, icon `"map"`. תן למשתמש את הקישור — שורה אחת.
5. כתוב `plan2cad/job` במסד הכלי: `{id, jobName:id, provider, folder_id, root_folder_id, files:{}, step:"trace"}` (`step` חייב להיות ערך שהכלי מכיר: `trace` / `draw` / `layers`).
6. סיים את התור.

## חלוקת עבודה — הסשן הזה הוא מנתב בלבד (חובה)
העלות של עבודה נקבעת בעיקר מגודל ההקשר של הסשן הזה: כל לחיצה בכלי קוראת אותו מחדש. לכן **הסשן הראשי לא קורא תמונות ולא מריץ את המנוע** — כל העבודה הכבדה של פקודה עוברת ל**סוכן משנה אחד** (Agent, `general-purpose`, חזית) עם הקשר נקי, שמחזיר קובץ תוצאה קטן.
- **בסשן הראשי מותר:** ArtifactData (המסד), `Artifact read` של נכס לקובץ מקומי (רק הנתיב חוזר), העלאת קבצים (assets / דרייב — לפי נתיב), קריאת קובץ התוצאה (JSON קטן). **אסור:** Read של תמונה, חיתוך, `read_plan`, `skeleton_stage`, קריאת קבצי JSON גדולים.
- **מודל לסוכן לפי קטגוריה** (בדיקות עיוורות מול מפתח תשובות; קטגוריה עוברת למודל זול רק אחרי בדיקה כזו):
  | קריאה | מודל (`model` ב-Agent) | בדיקה |
  |---|---|---|
  | פתחים (`window`, `door_ext`), כלים סניטריים (`sanitary`) | `sonnet` | run3 פתחים 10/10; round4 כלים 3/3 |
  | שלב 0, מחיצות, דלתות פנים, מדרגות, עמודים/במבט/מרפסות, הערות לקוח | ברירת מחדל (חזק) | sonnet: מחיצות 6/8, דלתות פנים 0/3, מדרגות — מהלך שני במקום שגוי, מרפסות 2/3 |
  פקודה שכוללת כמה קריאות — המודל החזק מביניהן.
- **התדריך לסוכן** (תבנית — מלא את הסוגריים):
  ```
  plan2cad worker. CLAUDE_PLUGIN_ROOT=<root>. Job folder J=<path> (all earlier files are there).
  Command: <cmd>. Client input: <feedback text / choices / local paths of attached images, or "none">.
  Do exactly what SKILL.md (<root>/skills/plan2cad/SKILL.md) says for this command — sections
  "קריאת התמונה" / "קטגוריות השרטוט" and the prompts/ files they name, including every visual check.
  Never read examples/. For a category step: write the reading JSON, then ONE command does the rest —
  python engine/stage_run.py J <category> <cmd_id> --job-id=<job id> --heb=<hebFont> --result="<one Hebrew line>"
  (reading -> cm + check image, skeleton with every reading present, previews, J/out/<cmd_id>.json).
  Read the CHECK image(s) it prints; fix the JSON and run it again (max 2 rounds). Each CANDIDATE n [x0,y0,x1,y1]
  is ink nothing drawn covers (coverage_check.jpg, red): crop it (read_plan.py crop, --k 4) and decide — belongs to
  this category -> add it and run again; a later category / text / dimension / not drawing content -> leave it.
  Put each decision in the stage note ("מועמד n: …"). Stage 0: after the solve ONE command writes work.dxf, the update
  of job.outline as a file (J/out/<cmd_id>.job.json — status and rev are set by the script) and the result file that
  names it ("job_file"). Never type status or rev, never build job.outline by hand, never edit the .job.json:
  python engine/outline_stage.py write J/rooms.json J/draw <job id> --out=J/out/<cmd_id>.json --result="<one Hebrew line>"
    [--prev=J/db/<cmd_id>/plan2cad/job.json when the job already has an outline] [--approve for outline:approve_requested]
  Then add to the result file only what the script does not know ("job": outlineEta, frame, hebFont; "bg").
  Other commands: run engine/previews.py yourself and write J/out/<cmd_id>.json: {"result": "<one Hebrew line for the client>",
    "job": {<fields of plan2cad/job to set: frame, hebFont, …>},
    "stages": {"<key>": {"status": "...", "note": "..."}},
    "previews": {"<key>": "<png path>"}, "work_dxf": "<path or null>", "bg": "<jpg path or null>"}
  Reply only with that file's path.
  ```
- **אחרי שהסוכן חוזר:** קרא את `out/<cmd_id>.json` → העלה את `previews` ו-`bg` (Artifact, `asset:true`, `file_paths` — קריאה אחת) → `work_dxf` לדרייב (סעיף 5 למטה) → **batch אחד** של ArtifactData: `job`, `stages/<key>` (עם `previewAssetId`), `cmds/<id>.local` → יש `job_file` בקובץ התוצאה (שלב 0)? מיד אחרי ה-batch: `update` של `plan2cad/job` עם `file_path` = הקובץ הזה, **כמו שהוא** — הקונטור המלא עם `status`, `rev` ומחיקת השדות שהקונטור החדש צרך; `job.outline` לא מוקלד ב-`data` → **בדיקת סיום** (למטה) → שורה אחת בצ'אט.
- **כתיבת `stages`:** כל `previews` מעודכנים בכל פעם (`previewAssetId` לכל קטגוריה); `status` נכתב רק לקטגוריה שאינה `approved`/`self_fixed`. אחרי השלד — כל קטגוריה שאין לה קריאה (`wall_ext`, `dims`, `text`, `sections`) ← `ready` מיד; קריאה שמכסה כמה קטגוריות (פתחים, תוספות) ← כולן `ready`.
- **אישור בלי עבודה נשאר בכלי:** הכלי מעיר את Claude באישור רק כשהקטגוריה הבאה עוד `pending` (צריך לקרוא/לשרטט). קטגוריה הבאה כבר `ready` → האישור נכתב במסד בלבד, בלי התעוררות. התעוררות `stage:<key>:approved` שבכל זאת מגיעה בלי עבודה — עדכון סטטוס בלבד, בלי סוכן.

## בכל התעוררות
ההתעוררות היא תגובה ל-Claude מהכלי, בנוסח `plan2cad cmd <id>: <cmd>`. אל תענה בשרשור התגובות ואל תפתור אותו — התשובה היא במסד.
1. קרא (ArtifactData) `plan2cad/job`, `plan2cad/job/stages`, ו-`cmds` שאין להן `local`.
   הכלי שולח את התגובה **לפני** שהוא כותב את הפקודה ולפני שההעלאה מסתיימת: אם `cmds` עדיין ריק או `job.source` עוד לא קיים — בדוק שוב כל 10 שניות, עד 2 דקות (זו ההמתנה היחידה המותרת).
   פקודה `outline:comments` / `outline:approve_requested` / `outline:self_fixed`: באותה הודעה גם `get` של `plan2cad/job` עם `out_dir=<job>/db/<cmd_id>` → `<job>/db/<cmd_id>/plan2cad/job.json` — הקונטור הקודם עם שדות הלקוח, כקובץ לסוכן (`--prev`), בלי להקליד אותו.
2. לכל פקודה: `update` → `local:{status:"working"}`; בצע; `update` → `local:{status:"done"|"error", result:"<שורה>", t_done:<ms>}`. כל כתיבה עם `if_version`. הכלי מציג רק את `local`; שורת `result` של `error` נשארת מוצגת ללקוח ליד "בדוק מצב".
3. העבודה עצמה — בסוכן משנה (ר' "חלוקת עבודה"). `cmd` הוא רמז; המצב האמיתי הוא במסד — פעל לפי טבלת "מה השתנה במסד" ב-`prompts/04-client-run.md`:
   | cmd | משמעות |
   |---|---|
   | `source` | הועלתה תמונה (`job.source.assetId`) → **קריאה** (ר' למטה) → שלב 0. בתחילתו כתוב `job.outlineEta = {startedAt, estSec:720}` |
   | `outline:<status>` | פעולה בשלב 0 (`approve_requested` / `final` / `comments` / `self_fixed`) |
   | `stage:<key>:<status>` | פעולה בקטגוריה (`approved` / `comments` / `self_fixed`) |
   | `refresh` | רענון השרטוט הנוכחי |
   | `layers:apply_requested` | החלת שכבות → `final.dxf` |
   | `change:<cat>:<adopt\|restore>` | החלטה על שינוי שזוהה בקובץ |
   | `check` | "בדוק מצב": הכלי מציג עבודה ושום דבר לא זז (הפקודה הסתיימה והשלב לא התעדכן, או חריגה של פי 2 מהזמן המשוער) → סנכרון (למטה) |
4. `self_fixed` ("ערכתי באוטוקד"): בלי COM. `download_file_content` לגרסה האחרונה (`store.latest(job,"work")["file_id"]`) → `ezdxf.readfile` → עדכון המודל לפי handle (`engine/outline_stage.py read` וכו') → המשך כרגיל. בשלב 0: `python engine/outline_stage.py read <work_vN.dxf> <job>/draw/model.json --prev=<job>/db/<cmd_id>/plan2cad/job.json --out=<job>/out/<cmd_id>.json` כותב את העדכון המלא (`status:"final"`, `step:"draw"`) ל-`job_file` של קובץ התוצאה.
5. אחרי כל שינוי במודל (הסוכן מחזיר `work_dxf`): `work.dxf` בתיקיית ה-scratchpad → `store.plan_put(job,"work")` → `create_file` עם `store.gdrive.create_file_args` → `store.record_put` → `job.localHint = store.local_hint(job)` → שמור `job` במסד. הכפתור "פתח באוטוקד" בכלי מעתיק את הנתיב הזה.
6. **בדיקת סיום** (הסעיף הבא), ורק אחריה — שורה אחת בצ'אט לכל פקודה. סיים את התור.

## בדיקת סיום — לפני כל שורה בצ'אט (חובה)
הכלי לבדו קובע מה פתוח ללקוח: "מאשר" נפתח רק לשלב שמוכן לבדיקה. הצ'אט כותב רק מה שהכלי מציג.
1. אחרי ה-batch של הפקודה — קריאה חוזרת לקבצים, שתי קריאות ArtifactData באותה הודעה: `get` (`collection:"plan2cad"`, `doc_id:"job"`) ו-`list` (`collection:"plan2cad/job/stages"`), שתיהן עם `out_dir=<job>/db/<cmd_id>` — **תיקייה חדשה לכל פקודה** (קריאה לא מוחקת קובץ של מסמך שנמחק בינתיים). רק רשימת הקבצים חוזרת להקשר, לא התוכן.
2. `python engine/tool_state.py <job>/db/<cmd_id>` → שורה אחת: `TOOL stage=… | shows="<מה שכתוב בכלי>" | approve=open|closed | verdict=… [| fix: …]`.

| verdict | מצב הכלי | בצ'אט |
|---|---|---|
| `waiting_approval` | "מאשר" פתוח | "ממתין לאישורך" — **רק** במצב הזה |
| `waiting_client` | מחכה לפעולה אחרת של הלקוח: קובץ, תשובה לשאלה, מידה שלא נסגרת, החלטה על שינוי, שכבות | מה שכתוב ב-`shows` |
| `done` | הסתיים | — |
| `busy` / `inconsistent` (exit 1) | עדיין מציג עבודה, או מצב שללקוח אין ממנו יציאה | **אסור** "ממתין לאישורך". כתוב למסד את מה שחסר לפי `fix` והרץ שוב את הבדיקה; לא הצליח → `local.status:"error"` עם שורה ללקוח |

- `status` של הקונטור נכתב רק דרך `outline_stage.py` (`write` / `read`), ושל קטגוריה — דרך `stage_run.py`; תיקון לפי `fix` = להריץ את הסקריפט ולשלוח למסד את מה שכתב (`job_file` / קובץ התוצאה), לא להקליד סטטוס.
- שאלה ללקוח נשאלת בכלי (`outline.questions`, `note`). שאלה שאין לה מקום בכלי (למשל כמה תוכניות בגיליון) → `local.status:"error"` ו-`result` = השאלה בשורה אחת; הכלי מציג אותה. שאלה בצ'אט בלבד משאירה את הכלי על "מנתח את התמונה…".

## `check` — "בדוק מצב"
1. בדיקת הסיום על מה שיש במסד עכשיו (הקריאה החוזרת + `tool_state.py`).
2. השווה לתיקיית העבודה: קובץ `out/<cmd_id>.json` של פקודה קודמת שלא נכתב למסד, או נכתב חלקית → כתוב אותו עכשיו (ה-batch הרגיל, כולל העלאות וה-`job_file`). העבודה עצמה לא הסתיימה או נכשלה → הרץ אותה מחדש בסוכן משנה כמו הפקודה המקורית, ובתחילתה כתוב `eta` חדש (`job.outlineEta` / `stages/<key>.eta` עם `startedAt` של עכשיו) — הכלי חוזר להציג התקדמות.
3. בדיקת סיום שוב. `local.result` = שורה אחת: מה נמצא ומה נעשה.

## קריאת התמונה (שלב 0) — Claude קורא, הקוד בודק
`<job>` = תיקייה ב-scratchpad. התמונה: `Artifact read` עם `path` = `job.source.assetId` → קובץ מקומי.
1. `python engine/read_plan.py prep <image> <job>` → `work.jpg`, `overview.jpg`.
2. מעבר א — `prompts/read-overview.md` על `overview.jpg` → `overview.json` (כיוון, יחידות, מיקום שרשראות וחללים).
3. מעבר ב — `prompts/read-chain.md`: חיתוך מוגדל לכל שרשרת (`read_plan.py crop`) → ערכים + קווי פני קיר → `chains.json`.
4. הרכבה — `prompts/read-assemble.md`: חללים, קונטור → `read_plan.py check` → `read_plan.py solve` → `rooms.json` + `overlay.jpg` → **בדיקה חזותית** (עד 2 סבבים).
5. `python engine/outline_stage.py write <job>/rooms.json <job>/draw <job id> --out=<job>/out/<cmd_id>.json --result="<שורה>"` → `work.dxf` (→ דרייב) + `<job>/out/<cmd_id>.job.json` — **העדכון המלא של `job.outline`**, שקובץ התוצאה מפנה אליו ב-`job_file`: שדות הפתרון (`chains`, `rooms`, `gaps`, `vertices`, `questions`, `unassigned`, `maxres`, `warnings` → `note`), `rev` ו-`status:"updated"`.
   **`status` ו-`rev` נכתבים רק בסקריפט.** הכלי פותח את "מאשר" לפי `status`; לא מקלידים אותם ולא מרכיבים את `job.outline` ביד.
- כשכבר יש קונטור במסד (תיקון לפי הערות, אישור עם שינויים): `--prev=<job>/db/<cmd_id>/plan2cad/job.json` — שדות הלקוח נשמרים (`choice`, `answers`, `chainEdits`, `sections`, `feedback`), `rev` מתקדם, ו-`lengths` / `dirty` / `request` נמחקים (הגיאומטריה החדשה כבר כוללת אותם).
- תשובות לשאלות `space:<id>` (`outline.choice`) מגיעות עם `outline:approve_requested`/`comments`: `room` → הוסף את החלל (חיתוך, `read-assemble.md` סעיף 5); `solid` → `chains.json.solid`; `solve` מחדש ו-`outline_stage.py write --prev=…`. השאלה נעלמת כשהשטח מכוסה.
- `outline:approve_requested` → `write … --prev=… --approve`: הפוליגון נסגר וכל השאלות נענו → `status:"final"` ו-`job.step:"draw"` באותה כתיבה, וממשיכים מיד לשלד (שלב A); אחרת `status:"updated"` והכלי מציג ללקוח מה חסר.
- **אסור** להעתיק מ-`examples/` — הן לבדיקות בלבד. תמונה שזהה לדוגמה (אותו sha256) — עדיין קוראים אותה.
- בכל מעבר — עדכן `job.outlineEta.step/steps` (פס ההתקדמות).

## קטגוריות השרטוט — שלב A (שלד מהמודל, בלי קריאה נוספת)
אחרי שהלקוח אישר את שלב 0: `python engine/skeleton_stage.py <job>/rooms.json <job>/draw <job_id> [sections.json]` → `work.dxf` + `model.json` (`categories`, `issues`, `counts`).
- נותן מיד: קירות חוץ (`wall_ext`), מחיצות (`wall_int`), רצפה/תקרה (`slab`), מידות (`dims`), טקסטים (`text`), חתכים (`sections`). הקטגוריות בכלי עוברות לפי הסדר, כל אחת `ready` לאישור — מאותו קובץ.
- `issues` → `note` של הקטגוריה הרלוונטית (שטח שלא סומן, קיר חוץ חסר, מידה שהמודל סוטה ממנה). **המידה הכתובה היא המקור גם בפנים** — DIMENSION מציג את הערך הכתוב; סטייה מסומנת, לא מוסתרת.
- **מידות נמדדות** (מהתמונה, אין ערך כתוב) — בשכבה נפרדת `A-ANNO-DIMS-MEAS` (אפשר לכבות); מידות כתובות — `A-ANNO-DIMS`.
- **מחיצות בלי מידה** (`wall_int`): `prompts/read-partitions.md` (בדיקה חזותית → `partitions.json` → `read_plan.py partitions` → `skeleton_stage --partitions`). מחיצה שנקראה מהתמונה מקבלת מידות נמדדות ומסומנת ללקוח.
- **דלתות פנים ומעברים** (`door_int`): `prompts/read-doors-int.md` (אחרי המחיצות) → `doors_int.json` → `read_plan.py doors-int` (בדיקה חזותית) → `skeleton_stage --doors-int`.
- **מדרגות** (`stairs`): `prompts/read-stairs.md` → `stairs.json` → `read_plan.py stairs` (בדיקה חזותית) → `skeleton_stage --stairs`. השלחים במרווח שווה לפי מספר הרומים.
- **כלים סניטריים** (`sanitary`): `prompts/read-fixtures.md` → `fixtures.json` → `read_plan.py fixtures` (בדיקה חזותית) → `skeleton_stage --fixtures`. בלוקים בגדלים סטנדרטיים (שכבה 0 + BYBLOCK, ה-INSERT על A-FLOR-PFIX).
- **חלונות ודלתות חוץ** (`window`, `door_ext`): `prompts/read-openings.md` (חיתוך לכל קיר חוץ → `openings.json` → `read_plan.py openings` → `skeleton_stage --openings`). רוחב כתוב קובע; רוחב נמדד מסומן ללקוח. דלת ממלאת את הפתח בדיוק (כנף מלחי אחד, קשת עד הלחי השני).
- **בדיקת כיסוי (אוטומטית, בכל הרצה של `stage_run`):** `read_plan.py coverage <job>` → `coverage_check.jpg` + `coverage.json` — קווים ארוכים (≥40 ס"מ) בתוך הקונטור שאין עליהם כלום בשרטוט (סובלנות 12 ס"מ, שרשראות מידה מחוץ לבדיקה). הסקריפט רק מצביע; הקורא מחליט מחיתוך. לא בודק מחוץ לקונטור (קיר במבט, מרפסות) — שם הבדיקה החזותית בלבד.
- **בדיקה סופית:** `read_plan.py drawing-check <job>` — כל השרטוט על התמונה (`drawing_check.jpg`); כל קו בתמונה מכוסה. מועמד כיסוי שנשאר בסוף → `note` ללקוח ("לבדיקה: …"), לא מוחקים ולא ממציאים.
- **סדר:** קריאת כל קטגוריה כשהיא מגיעה לתורה בכלי. **כל** הרצה של `skeleton_stage` מקבלת את כל קבצי הקריאה שכבר קיימים (`--openings --partitions --doors-int --stairs --fixtures --columns --wall-view --furniture --kitchen --balconies`), כך שכל `work_vN.dxf` שלם.
- **עמודים, קיר במבט, ריהוט, מטבח, מרפסות** (`column`, `wall_view`, `furniture`, `kitchen`; מרפסות → `slab` + `wall_ext`): `prompts/read-extras.md` → `read_plan.py extras` (בדיקה חזותית) → `skeleton_stage --columns --wall-view --furniture --kitchen --balconies`. אין בתוכנית → הקטגוריה `ready` ריקה עם `note:"אין בתוכנית"`.
- **ממחשבים את התוכנית — לא יותר.** ב-DXF רק מה שבתוכנית המקורית (שמות חדרים, כותרת כפי שכתובים). לא מוסיפים מידות חדר, שטחים, הערות או תוספות משלך, ולא מציעים אותן ללקוח.
- **תצוגה בכלי (חובה, אחרי כל שרטוט):** `job.frame` → `frame.json`; `python engine/previews.py <job>/draw/work.dxf <job>/pv frame.json` → `preview_<key>.png` לכל קטגוריה (מצטבר עד הקטגוריה, היא בצבע, רקע שקוף, במסגרת של תמונת הרקע). העלה (`Artifact` עם `asset:true`, `file_paths`) → `stages/<key>.previewAssetId`. אל תכתוב renderer משלך.
- `work.dxf` → דרייב (`work_vN.dxf`) אחרי כל קטגוריה שאושרה. הקובץ לא השתנה מאז הגרסה הקודמת → לא מעלים גרסה חדשה (רק `result` שאומר זאת).
- **עברית בקובץ:** `job.hebFont` = `unicode` (ברירת מחדל, Arial) או `miryl` (אוטוקד ישן, SHX) → `--heb=` ל-`skeleton_stage`. הלקוח צירף DXF דוגמה → `heb.detect` על טבלת הסגנונות שלו; אחרת שאלה אחת בשלב השכבות. כל טקסט במנוע עובר דרך `heb.encode`.

## כללי שרטוט
כל הכללים ב-`prompts/04-client-run.md` (סעיפי "שלב 0", "כללים") בתוקף: המידה הכתובה היא המקור; קיר לא חורג מגבול יחידה; בלוקים בשכבה 0 + BYBLOCK והשכבה על ה-INSERT; שכבות AIA; לא ממציאים ריהוט; כל שינוי בשלב שאושר מוצג גם שם.

## בדיקת קבלה
`examples/run3/`: `rooms.py` על `chains.json` + `corr.json` → זהה ל-`rooms.json` (8 חללים). רץ ב-`tests/test_engine.py::test_run3_rooms`.
