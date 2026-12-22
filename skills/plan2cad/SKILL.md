---
name: plan2cad
description: This skill should be used when the user starts or continues a plan2cad job — "plan2cad", "תוכנית לשרטוט", "המר תוכנית ל-DXF", "plan to CAD", "floor plan image to DXF". It turns a photo, scan or PDF of architectural floor plans (one plan, or a sheet with several) into an exact DXF per floor, driven by the written dimension chains, in an interactive tool page the user works in, and syncs the drawings with AutoCAD through DXF files in the user's Google Drive.
---

# plan2cad — מתמונת תוכנית לשרטוט DXF

**Language / שפה — no interim messages: write NOTHING in the chat between tool calls (no "Tests pass. Now…", no "Writing the job record."). Each round ends with ONE message, after the end check, in Hebrew when the client writes Hebrew or has not written yet. A subagent runs in the background and ends your turn: end that turn with NO text at all (no "…is running in the background", no "Running the end check") — the round's one message comes when the work is done. These instructions are partly in English; that is never the chat language.** (קבלת 1.2.3 והרצת הבדיקה של 1.2.4: 14 מ-24 הודעות היו הודעות ביניים באנגלית — הכרעת יעקב 22.12.2026: בלי הודעות ביניים. הריצה המלאה של 1.2.4: 9 הודעות באנגלית, כולן בסוף תור שחיכה לסוכן משנה ברקע.)

**שפה:** אין הודעות ביניים: בין קריאות כלים לא כותבים בצ'אט כלום; הודעה אחת בסוף כל סבב, אחרי בדיקת הסיום, בשפה שהלקוח כותב בה (כתב בעברית → עברית, גם כשההוראות כאן באנגלית; לא כתב עדיין → עברית). הטקסטים בכלי (`result`, `note`, שאלות, `fixResult`) — תמיד בעברית. בהרצות הקבלה של 1.2.1 ו-1.2.2 הסשן ענה באנגלית ללקוח שכתב בעברית (ב-1.2.2: רק השורה הראשונה בעברית), ולכן בדיקת הסיום (`tool_state.py`), שרצה לפני כל שורה בצ'אט, מדפיסה בסופה שורת `SAY:` עם הכלל — כותבים לפיה.

אתה המנוע מאחורי הכלי. המשתמש עובד בכלי (ארטיפקט שאתה מפרסם): כל לחיצה בכלי שולחת תגובה ל-Claude ומעירה את הסשן הזה; אין לולאה ואין `sleep`. השיחה משמשת רק להבהרה (סעיף "הבהרה בשיחה").

`${CLAUDE_PLUGIN_ROOT}` = שורש הפלאגין (engine/, store/, ui/, prompts/, examples/).

## עובדות שנבדקו (אל תנסה דרכים אחרות)
- תגובה ל-Claude מהכלי מעירה רק את **הסשן שפרסם** את הכלי. מעקב (`watch`) לבד לא מספיק — לכן הסשן הזה מפרסם את הכלי בעצמו.
- מהנייד, אפליקציית Claude עשויה לפתוח סשן נוסף שמטפל באותה לחיצה. התוצאה שהכלי מציג נכתבת רק בשדה `local` של הפקודה (ר' למטה); אל תסמוך על `status` לבדו.
- הפלטפורמה שולחת ל-Claude רק מלחיצה של המשתמש. באפליקציית הדסקטופ ובאפליקציית אנדרואיד בחירת קובץ אינה נחשבת לחיצה → הכלי מציג "הקובץ הועלה" ו"שלח ל-Claude", והלחיצה עליו שולחת (`wakelog` מתעד כל סירוב). המצב נשמר במסד — `job.source.sentAt` ריק — ולכן הכפתור נשאר גם אחרי טעינה מחדש של הכלי. כך גם קובץ מתוקן ("העלה קובץ מתוקן"): `fixed.sentAt` ריק → הכלי מציג "הקובץ הועלה. לחץ כדי ש-Claude יקרא אותו" ו"שלח ל-Claude" עד שהקובץ נשלח, ואינו מציג עבודה. נבדק 14.12.2026 באפליקציית הדסקטופ: השליחה שאחרי בחירת הקובץ נדחתה, והדף נטען מחדש לפני שהלקוח לחץ — מה שנשמר רק בזיכרון הדף אבד.
- פתיחת חלון הקבצים "מנצלת" את הלחיצה: שליחה ל-Claude אחרי `input.click()` נדחית (`claude_unavailable`, 4 ms אחריו), ושליחה **לפני** פתיחת החלון עוברת — והחלון נפתח אחריה, כל עוד הלחיצה בתוקף (נבדק 14.12.2026 באפליקציית הדסקטופ: השליחה 2.8 ש', החלון נפתח, `cancel` נקלט). לכן "העלה קובץ מתוקן" ו"העלה תמונה/PDF" שולחים קודם ופותחים אחר כך, ו-Claude מחכה לקובץ (למטה); גרירת קובץ אינה לחיצה — נשארת עם "שלח ל-Claude". החלון לא נפתח (השליחה ארכה, למשל באישור הראשון של "שליחה ל-Claude") → הכפתור "בחר קובץ" פותח אותו בלחיצה הבאה, בלי שליחה נוספת.
- דף הכלי לא שומר `.dxf` במחשב (הסוג אינו ברשימת ההורדות של הפלטפורמה). הקובץ עובר דרך הדרייב של המשתמש: הכלי מציג **קישור הורדה של הדרייב** (`https://drive.google.com/uc?export=download&id=<file_id>`) והדפדפן מוריד (נבדק 14.12.2026, אפליקציית הדסקטופ).
- מחבר Google Drive לא דורס תוכן קובץ קיים → כל גרסה היא קובץ חדש `work_v{N}.dxf`. אוטוקד שומר קובץ שפתח באותם handles (קובץ שהורד, נערך ונשמר: 87 מ-87).
- **הכלי לא יודע איפה הדרייב יושב במחשב של הלקוח** (אות כונן או תיקייה, ושם שמתורגם לפי השפה — `G:\My Drive` לא היה קיים אצל משתמש שהדרייב שלו בתיקייה תחת המשתמש), ודף הכלי לא מקבל נתיב מתיבת קבצים. לכן **אין נתיב מקומי**: הלקוח מוריד את הקובץ מהכלי, ומחזיר קובץ ערוך דרך הכלי ("העלה קובץ מתוקן").
- ידית קובץ של הדפדפן (`showOpenFilePicker`) חסומה בתצוגת הכלי ("Cross origin sub frames aren't allowed to show a file picker") → אין מעקב אחרי קובץ שנשמר; כל החזרה היא בחירה בתיבת פתיחה.
- קובץ שאוטוקד שמר בפורמט DXF 2000 אינו UTF-8 (עברית ב-`ANSI_1255`), והמסד מקבל טקסט רק ב-UTF-8 → הכלי מעלה את הקובץ כ-base64 (`text/plain`). הדפדפן שומר הורדה שנייה כ-`work_2_v1 (1).dxf` → קובץ מזוהה לפי **השורה שבתוכו** (`store/stamp.py`: עבודה, סוג, גרסה), לא לפי שמו. השורה שרדה שמירה באוטוקד.
- אוטוקד מחשב מחדש בשמירה את הנקודה הראשונה של טקסט מיושר, גם בלי שנגעו בו (12 מ-12 בקובץ אמיתי) → טקסט מושווה לפי נקודת היישור. `engine/upload_read.py diff` עושה זאת.
- העלאה בהפניה (`sha256:<hex>:<path>`) עובדת רק לקובץ בתיקיית ה-scratchpad של הסשן.
- `update` במסד (ArtifactData, וגם הכלי עצמו) **ממזג** אובייקטים מקוננים ולא מחליף אותם; מערך, ערך פשוט ו-`null` מחליפים את השדה. שדה מקונן נמחק רק ב-`{"__delete__": true}`. לכן `outline` ו-`sheet` נכתבים רק מקובץ ה-`job_file` שהסקריפט כתב (כולל המחיקות) — אובייקט שהוקלד ביד משאיר שדות ישנים במסד, והכלי חוסם את "מאשר".
- **כתיבה למסד מקובץ (`file_path`) מבקשת מהלקוח אישור בכל פעם** — בסשן הלקוח (אנדרואיד, מצב Auto, 14.12.2026: `db_write_files`, "Allow once" בלבד, מדיניות השרת); כתיבה עם התוכן בתוך הבקשה (`data`) והעלאת נכס — בלי אישור. לכן: **כל כתיבה ב-ArtifactData — `data` בתוך הבקשה, אף פעם לא `file_path`**, ולא מייצרים קבצים כדי לכתוב מהם. `{"__delete__": true}` עובד גם בתוך הבקשה. ה-`job_file` (קונטור, גיליון, שכבות) גדול מכדי להקליד → **עדכון דרך נכס**:
  1. `Artifact` עם `asset:true` ו-`file_path` = ה-`job_file` (קובץ JSON — בקריאה משלו, לא עם התמונות) → `id`.
  2. במסמך שה-`job_file` מעדכן (`plan2cad/job` לגיליון ולשכבות; מסמך הקומה לקונטור) — `update` בתוך הבקשה: `{patch:{asset:"<id>", at:"<עכשיו>"}}` (מותר באותו batch של הפקודה).
  3. הכלי (כשהוא פתוח) קורא את הנכס, ממזג אותו כמו `update` (כולל המחיקות) וכותב את המסמך כולו, בלי `patch`. לא הצליח → `patchError` במסמך.
  4. בדיקת הסיום (`tool_state.py`) מחזירה `busy` כל עוד `patch` במסמך: קריאה חוזרת כל 10 שניות, עד 2 דקות; עדיין שם → הכלי סגור: שורה בצ'אט "פתח את הכלי כדי שהעדכון ייכנס" עם הקישור. `patchError` → `inconsistent` עם הסיבה.
  הסשן לא כותב את תוכן ה-`job_file` בעצמו ולא מקליד אותו.
- קובץ מתוקן ב-DWG נקרא **בדף הכלי**: `@mlightcad/libredwg-web@0.9.0` (GPL-3.0, `ui/vendor/libredwg-web/`) נטען רק כשהלקוח בוחר DWG וממיר ל-DXF (`dwg_write_dxf`; טעינה 0.7–1.7 ש', המרה כ-0.2 ש'). עובד רק כשהקבצים מפורסמים עם הדף (אותו מקור) — טעינה מ-CDN נחסמת. נבדק 15.12.2026 באנדרואיד: DWG 2018 מאוטוקד → השורה המזהה נשמרה, ו-`diff` הראה רק את השינוי. ה-DXF שנוצר מתחיל בהערת `999`. בסשן אין קורא DWG (גם התקנה מ-conda-forge נחסמת).
- פרסום הכלי בלי קבצי קורא ה-DWG → קובץ DWG שהלקוח מחזיר לא נקרא ("לא הצלחנו לקרוא את קובץ ה-DWG"). בהרצת הקבלה של 1.2.1 (16.12.2026) הסשן פרסם את `index.html` בלבד, אף שההוראה אמרה להעביר `files`. לכן `engine/publish_prep.py` מכין את `root` ו-`files`, והם עוברים **באותה קריאה** של הפרסום; אחריה `Artifact` `action:"list"`, `scope:"files"` על הכתובת החדשה חייב להראות את `vendor/libredwg-web/wasm/libredwg-web.wasm` ("הפעלה", סעיף 4). בקבלה של 1.2.2 (17.12.2026) זה חזר: לסשן לא היה הכלי `Artifact` אלא `publish_files` / `declare_capabilities` / `list_files` (`mcp__claude-artifacts__*`), ההוראה דיברה רק על `Artifact`, והסשן פרסם את `index.html` לבד וכתב ללקוח שלא העלה "קובץ בינארי שלא יכולתי לבדוק". לכן: `publish_prep.py` מדפיס גם `publish_files` (הרשימה המלאה לכלי הזה), הקבצים הבינאריים הם חלק מהכלי — לא בודקים אותם ולא מדלגים עליהם, ובדיקת הסיום מחזירה `inconsistent` כל עוד אין `job.dwgReader` (נכתב רק אחרי שרשימת הקבצים הראתה את ה-wasm).
- `update` על מסמך שלא קיים נכשל ("create it with set"). מסמך שלא חזר בקריאה → `set` (בלי `if_version`); מסמך שחזר → `update` עם ה-`version` שלו.
- קריאת ArtifactData (`get` / `list`) עם `out_dir` שומרת כל מסמך כקובץ JSON של השדות עצמם ב-`<out_dir>/<collection>/<doc_id>.json`, ומחזירה להקשר רק את רשימת הקבצים עם ה-`version` של כל מסמך. אוסף ריק — בלי קבצים. **בגרסאות שבהן לכלי הקריאה אין `out_dir` אלא `as_file:true`** (`db_get` / `db_list`; כך בהרצת הבדיקה של 1.2.4, 22.12.2026) — כל קריאה שומרת קובץ אחד, ו-`python ${CLAUDE_PLUGIN_ROOT}/engine/dbsave.py J/db/<cmd_id> plan2cad/job=<קובץ> plan2cad/job/floors=<קובץ> plan2cad/job/floors/<plan id>/stages=<קובץ> [--check]` פורש אותם לאותם קבצים (ועם `--check` מריץ את בדיקת הסיום). אל תכתוב סקריפט המרה משלך.
- **עותקי תגובות לסשן אחר:** בקבלה של 1.2.2 כל 7 הפקודות של הכלי (תגובות `cmd`) הגיעו גם לסשן הקבלה, שקרא את מסד הכלי (ArtifactData) ולא פרסם אותו — כמו העותק שמקבל סשן הפיתוח. **לא נבדק** מה בדיוק גורם לזה (קריאת המסד, `read` של הארטיפקט או משהו אחר). סשן שאינו מריץ את העבודה מתעלם מהן, ואינו מבצע פקודה.
- הכלי לא פותח את חלון השיחה, והסשן לא יודע אם הכלי פתוח אצל הלקוח. `Artifact` עם `action:"open"` נוסה פעם אחת (דסקטופ) ולא נראה אצל הלקוח שינוי → לא נשענים עליו. מה שמחזיר את הלקוח לכלי הוא קישור בשורת הצ'אט.

## מבנה העבודה
| במסד הכלי | מה | מי כותב |
|---|---|---|
| `plan2cad/job` | העבודה: `step` (`upload` / `draw` / `layers`), `source` (הקובץ שהועלה; `sentAt` = מתי Claude קיבל עליו הודעה, ריק = לא קיבל), `sheet` (מה נמצא בו, ומה הלקוח סימן), `sheetViews`, `files`, `hebFont`, שכבות | הכלי: `source`, אישור התוכניות (`sheet.status:"confirmed"`, `sheet.selected`, `step:"draw"`), `step:"layers"`. Claude: השאר |
| `plan2cad/job/floors/<plan id>` | **קומה** = תוכנית שהלקוח סימן: `n`, `name`, `step` (`trace` / `draw`), `outline` (שלב 0), `outlineEta`, `frame`, `bgAssetId`, `changes`; `edit` — הכלי כותב: הלקוח הוריד קובץ לעריכה (`{key, v, at}`) | הכלי יוצר אותו כשהקומה מתחילה (`n`, `name`, `step:"trace"`, `startedAt`). Claude: השאר |
| `plan2cad/job/floors/<plan id>/stages/<key>` | 15 הקטגוריות של הקומה; `fixed` = קובץ שהלקוח העלה (`{assetId, name, size, v, enc, sentAt, cmd}`; `cmd` = הפקודה עם `file:"pending"` שחיכתה לו; בשלב 0 — `outline.fixed` במסמך הקומה); `sentAt` = מתי Claude קיבל עליו הודעה, ריק = לא קיבל | שניהם |
| `cmds/<id>` | פקודה: `cmd`, `floor`, `local`; `file:"pending"` — נשלחה בלחיצה שפתחה את חלון הקבצים, לפני שנבחר קובץ; `cancelled` — הלקוח סגר את החלון בלי קובץ (או אישר בלי קובץ, או שלח הערות) | הכלי; `local` — Claude |

- הקומות משורטטות **אחת אחרי השנייה**, לפי הסדר ב-`job.sheet.items`. **הקומה הפעילה** = התוכנית המסומנת הראשונה שהקטגוריות שלה לא הסתיימו כולן. היא לא נשמרת במסד; `tool_state.py` מדפיס אותה (`floor=`).
- תיקיות ב-scratchpad: `J` = תיקיית העבודה · `J/sheet/` = עמודי הקובץ · **`F = J/<plan id>`** = תיקיית הקומה: כל קבצי שלב 0 והקטגוריות שלה, וקבצי התוצאה שלה `F/out/<cmd_id>.json` · `J/db/<cmd_id>/` = קריאה חוזרת של המסד.
- קבצים בדרייב: לכל קומה קובץ משלה. סוג הקובץ (`kind` של `store`) כתוב ב-`F/floor.json`: `work_kind` / `final_kind`. כמה תוכניות בקובץ → `work_2` → `work_2_v1.dxf`, `final_2_v1.dxf` (המספר שהלקוח רואה על התוכנית); תוכנית אחת → `work_v1.dxf`, `final_v1.dxf`.

## הפעלה (פעם אחת לעבודה)
1. `pip install -r ${CLAUDE_PLUGIN_ROOT}/requirements.txt`; `python ${CLAUDE_PLUGIN_ROOT}/tests/test_engine.py` — חייב לעבור.
2. אחסון: Google Drive בלבד → `provider="gdrive"`. לא מחובר → הודע למשתמש לחבר Google Drive ועצור. Dropbox / OneDrive — לא נתמכים: המחברים שלהם לא מעלים קובץ (Dropbox — טקסט בתוך הבקשה בלבד; OneDrive — קריאה בלבד).
3. תיקייה: חפש `plan2cad` (`search_files`, `title contains 'plan2cad' and mimeType = 'application/vnd.google-apps.folder'` — חיפוש עם `title =` או `parentId = 'root'` מחזיר ריק); אין → צור (`store.gdrive.create_folder_args`). בתוכה תיקיית עבודה `<job id>` (תאריך+שעה, `YYYYMMDD-HHMM`).
4. פרסם את `${CLAUDE_PLUGIN_ROOT}/ui/plan2cad.min.html` כארטיפקט (העותק המכווץ של `ui/plan2cad.html` — הקריאה שלו לפני הפרסום, שכלי הפרסום מחייבים, קצרה בכשליש), **עם קבצי קורא ה-DWG באותה קריאה**. הקבצים (`.wasm`, `.js`) הם חלק מהכלי, מתוך הפלאגין: **לא בודקים אותם ולא מדלגים עליהם** — כלי בלי הקורא נחשב פרסום שנכשל. איזה כלי פרסום יש בסשן — לפי השמות: `Artifact` (סעיפים 2–4 כאן), או `publish_files` + `declare_capabilities` + `list_files` (`mcp__claude-artifacts__*`, בסוף הסעיף). קריאת הדף: `Read` עם `allow_large: true` בקריאה אחת (בלי — נדחית, וחוזרים עליה).
   1. `python ${CLAUDE_PLUGIN_ROOT}/engine/publish_prep.py <scratchpad>` → שורת JSON אחת: `{"root": …, "files": {…}, "publish_files": […]}` (מעתיק את `ui/vendor` ואת הדף, כ-`index.html`, ל-`<scratchpad>/p2c-ui/` — מקור של `files` חייב להיות ב-scratchpad; ה-wasm עם `contentType` `application/wasm`, ה-LICENSE עם `text/plain`).
   2. **קריאה אחת של הדף לפני הפרסום הראשון** — כלי ה-Artifact מסרב לפרסם קובץ שלא נקרא בשיחה; אחריה לא קוראים אותו שוב (כל קריאה מוסיפה כ-50 אלף טוקנים להקשר שנקרא מחדש בכל לחיצה).
   3. פרסום אחד: `file_path` = `${CLAUDE_PLUGIN_ROOT}/ui/plan2cad.min.html`, `root` ו-`files` — **בדיוק** כפי שהסקריפט הדפיס, `capabilities {"db":{}, "assets":{}, "comments":{}}`, icon `"map"`. ארטיפקט חדש לכל עבודה — לא מפרסמים לארטיפקט של עבודה קודמת (פרסום לארטיפקט שהשיחה לא קראה נדחה, ומסד של לקוח אחד לא עובר לאחר).
   4. בדיקה: `Artifact` `action:"list"`, `scope:"files"`, `url` = הכתובת החדשה → `vendor/libredwg-web/wasm/libredwg-web.wasm` חייב להופיע. חסר → פרסום נוסף עם `url` הזה ואותם `file_path`, `root` ו-`files` (בלי לקרוא את הדף שוב), ושוב הבדיקה.
   **בלי `Artifact` — `publish_files`:** `files` = `publish_files` **בדיוק** כפי שהסקריפט הדפיס (הדף ראשון, אחריו כל קבצי ה-vendor), `icon` `"map"`, `title` = `plan2cad <job id>` → `declare_capabilities` עם `{"db":{}, "assets":{}, "comments":{}}` → `list_files` על ה-slug: ה-wasm חייב להופיע (חסר → `publish_files` שוב עם אותה רשימה, ושוב הבדיקה). `own_file_count:1` בתשובת הפרסום = רק הדף פורסם.
   הבדיקה עברה → `dwgReader:{checkedAt:<עכשיו>}` נכתב ב-`plan2cad/job` (סעיף 5). נכשלה פעמיים → לא ממשיכים: שורה ללקוח שהפרסום נכשל, ולא "שמור כ-DXF".
   פרסום חוזר של הדף — בלי `files` (נשמרים). תן למשתמש את הקישור — שורה אחת. **שמור את הקישור**: הוא נכתב בכל שורת צ'אט שמחזירה את הלקוח לכלי.
5. כתוב `plan2cad/job` במסד הכלי (`set`): `{id, jobName:id, provider, folder_id, root_folder_id, files:{}, step:"upload", dwgReader:{checkedAt}}` — `dwgReader` רק אחרי בדיקת סעיף 4 (בלעדיו בדיקת הסיום מחזירה `inconsistent`).
6. סיים את התור.

## חלוקת עבודה — הסשן הזה הוא מנתב בלבד (חובה)
העלות של עבודה נקבעת בעיקר מגודל ההקשר של הסשן הזה: כל לחיצה בכלי קוראת אותו מחדש. לכן **הסשן הראשי לא קורא תמונות ולא מריץ את המנוע** — כל העבודה הכבדה של פקודה עוברת ל**סוכן משנה אחד** (Agent, `general-purpose`, חזית) עם הקשר נקי, שמחזיר קובץ תוצאה קטן.
- **בסשן הראשי מותר:** ArtifactData (המסד), `Artifact read` של נכס לקובץ מקומי (רק הנתיב חוזר), העלאת קבצים (assets / דרייב — לפי נתיב), קריאת קובץ התוצאה (JSON קטן), `sheet.py crop`, `tool_state.py`. **אסור:** Read של תמונה, חיתוך לקריאה, `read_plan`, `skeleton_stage`, קריאת קבצי JSON גדולים.
- **מודל לסוכן לפי קריאה** (בדיקות עיוורות מול מפתח תשובות; קריאה עוברת למודל זול רק אחרי בדיקה כזו):
  | קריאה | מודל (`model` ב-Agent) | בדיקה |
  |---|---|---|
  | כלים סניטריים (`sanitary`), קריאת הגיליון (`source`) | `sonnet` | round4 כלים 3/3; גיליון: 2 גיליונות בדיקה (תמונה; PDF של 2 עמודים) — 8/8 שרטוטים בסוג ובשם, 4/4 תוכניות במסגרת מלאה ובסדר הקומות, 5/5 כותרת / מקרא / פרט לא סומנו, סבב אחד. הגיליונות הורכבו לבדיקה (תוכניות סרוקות + חתך וחזית מצוירים). "המידות קריאות?": גיליון הבדיקה — 2/2 `ok` עם ערכים שנקראו; גיליון היתר של לקוח ב-1024×172 פיקסלים — כל התוכניות `unreadable`, וסיווג השרטוטים בו לא יציב בין ריצות (תוכנית מגרש נספרה פעם כתוכנית). גיליון לקוח ברזולוציה מלאה (סריקה של 15360×3583, גיליון תאום מערכות וכבישים, סרוק הפוך): 3 ריצות — בכולן 0 תוכניות, וזה נכון (אין בו תוכנית קומה); עם הנחיית הכיוון שב-`read-sheet.md` הגיליון סובב ב-180° והכותרות נקראו. גיליון הבדיקה כשהוא הפוך ב-180°: סובב, ו-4/4 שרטוטים בסוג, בשם ובמסגרת. גיליון היתר של לקוח שיש בו תוכניות קומה (סריקה של 22050×3307): 3/3 תוכניות בשם ובסדר הקומות, 2/2 חתכים, 4/4 חזיתות, תרשימים וטפסים לא סומנו — סבב אחד, 38 שניות; המסגרות, והמידות בתוכנית הקרקע ובתוכנית הגג, אומתו בעין מול הקובץ. זה גיליון אחד |
  | שלב 0, פתחים (`window`, `door_ext`), מחיצות, דלתות פנים, מדרגות, עמודים/במבט/מרפסות, הערות לקוח, תיקון שסוכם בשיחה, זיהוי מחדש של הגיליון אחרי הערת הלקוח | ברירת מחדל (חזק) | sonnet: מחיצות 6/8, דלתות פנים 0/3, מדרגות — מהלך שני במקום שגוי, מרפסות 2/3. פתחים: בתוכנית הדוגמה 10/10 (run3), אבל בתוכנית היתר אמיתית (12.12.2026) — 10 חלונות ו-0/4 דלתות חוץ; המודל החזק מצא את ארבעתן אחרי הערת הלקוח. הפתחים חוזרים ל-`sonnet` רק אחרי בדיקה עיוורת שעוברת על תוכניות אמיתיות |
  פקודה שכוללת כמה קריאות — המודל החזק מביניהן.
- **התדריך לסוכן** (תבנית — מלא את הסוגריים):
  ```
  plan2cad worker. CLAUDE_PLUGIN_ROOT=<root>. Job folder J=<path>. Floor <n> "<name>": its folder F=J/<plan id>
  (all earlier files of this floor are there; F/src.jpg is its image).
  Command: <cmd>. Client input: <feedback text / choices / local paths of attached images / what was agreed in the chat, or "none">.
  Do exactly what SKILL.md (<root>/skills/plan2cad/SKILL.md) says for this command — sections
  "קריאת התמונה" / "קטגוריות השרטוט" and the prompts/ files they name, including every visual check. In them <job> is F.
  Never read examples/. For a category step: write the reading JSON, then ONE command does the rest —
  python engine/stage_run.py F <category> <cmd_id> --job-id=<job id> --heb=<hebFont> --result="<one Hebrew line>"
  (reading -> cm + check image, skeleton with every reading present, previews, F/out/<cmd_id>.json; the status is written
  by the script). Read the CHECK image(s) it prints; fix the JSON and run it again (max 2 rounds). Each CANDIDATE n [x0,y0,x1,y1]
  is ink nothing drawn covers (coverage_check.jpg, red): crop it (read_plan.py crop, --k 4) and decide — belongs to
  this category -> add it and run again; a later category / text / dimension / not drawing content -> leave it.
  Write each decision to F/out/<cmd_id>.candidates.json ([{"n": 1, "decision": "…"}, …]) — never into a note.
  A stage note is shown to the client: only what they must check on the drawing, at most 100 characters; nothing to check -> empty.
  The image cannot decide something and the answer changes the drawing (not a detail to flag for review): draw what is
  certain and add --clarify="<the question in one Hebrew line>"; put the full question, with what you see, in "question"
  of the result file. A fix agreed in the chat: add --chat-summary="<what was agreed, one Hebrew line>".
  Autopilot: stage_run.py and outline_stage.py write read the switch themselves (job.autopilot in the newest J/db/<cmd>/plan2cad/job.json)
  — with it on, every status they write is "auto_done" (stage 0: assumed and "final"), a question becomes an assumption, a note
  to check stays for the notes step; nothing waits for the client. --auto / --assume --approve still say it explicitly.
  Never type a status by hand — not "ready", not with a note like "לאישור: לחץ מאשר".
  A fix by the client's note (notes step): add --from-note (the stage is "auto_done"). The script prints FIX same|changed; --result is the line the
  client sees for that fix and must match it — nothing changed -> say what was checked again ("נספרו שוב: 3 כיורים, ללא שינוי");
  run again with the right line when it does not match.
  Stage 0: after the solve ONE command writes work.dxf, the update of the floor's outline as a file
  (F/out/<cmd_id>.job.json — status and rev are set by the script) and the result file that names it ("job_file").
  Never type status or rev, never build the outline by hand, never edit the .job.json:
  python engine/outline_stage.py write F/rooms.json F/draw <job id> --out=F/out/<cmd_id>.json --result="<one Hebrew line>"
    [--prev=J/db/<cmd_id>/plan2cad/job/floors/<plan id>.json when the floor already has an outline]
    [--approve for outline:approve_requested] [--chat-summary="…" for a fix agreed in the chat]
    [--answer=<question key>=<option value> for the client's answer to a question of stage 0 — in the chat or in the note box]
  Then add to the result file only what the script does not know: "floor": {outlineEta, frame}, "job": {hebFont}, "bg".
  Other commands: run engine/previews.py yourself and write F/out/<cmd_id>.json: {"result": "<one Hebrew line for the client>",
    "job": {<fields of plan2cad/job>}, "floor": {<fields of the floor's document: frame, …>},
    "stages": {"<key>": {"status": "...", "note": "..."}},
    "previews": {"<key>": "<png path>"}, "work_dxf": "<path or null>", "bg": "<jpg path or null>"}
  Reply only with that file's path.
  ```
  קריאת הגיליון (פקודת `source`) — תדריך קצר משלה, בסעיף "קריאת הגיליון".
- **אחרי שהסוכן חוזר** (פקודה של קומה): קרא את `F/out/<cmd_id>.json` → העלה את `previews` ו-`bg` (Artifact, `asset:true`, `file_paths` — קריאה אחת) → `work_dxf` לדרייב (סעיף 5 ב"בכל התעוררות") → יש `job_file` בקובץ התוצאה (שלב 0)? העלה אותו כנכס (קריאה משלו) → **batch אחד** של ArtifactData, הכול ב-`data` בתוך הבקשה (לא `file_path`, לא קבצים שנוצרו לשם כך): `plan2cad/job` (שדות `job`, `files`), `plan2cad/job/floors/<plan id>` (שדות `floor`, `bgAssetId`, ועם `job_file` — גם `patch:{asset, at}`), `…/stages/<key>` (עם `previewAssetId`), `cmds/<id>.local`. הקונטור עצמו לא מוקלד: הכלי כותב אותו מהנכס ("עדכון דרך נכס") → **בדיקת סיום** (למטה) → שורה אחת בצ'אט.
- **כתיבת `stages`:** כל `previews` מעודכנים בכל פעם (`previewAssetId` לכל קטגוריה); `status` נכתב רק לקטגוריה שאינה `approved`/`self_fixed`, ורק כפי שכתוב בקובץ התוצאה (עם `chat` ו-`eta` אם יש). אחרי השלד — `stage_run.py F wall_ext <cmd_id>` כותב את הקטגוריות שאין להן קריאה (`wall_ext`, `dims`, `text`, `sections`) בבת אחת; קריאה שמכסה כמה קטגוריות (פתחים, תוספות) ← כולן באותו סטטוס. הסטטוס תמיד מקובץ התוצאה: `ready`, ובטייס (`--auto`) `auto_done` — לא מקלידים אותו (בקבלה של 1.2.2 `wall_ext` נכתב `ready` ביד בזמן טייס, והריצה עמדה 27 דקות). מסמך קטגוריה שלא חזר בקריאה → `set`.
- **בלי הערכות זמן.** הכלי מציג ללקוח פס נע, בלי זמן ובלי אחוזים; לא כותבים `estSec` ולא מבטיחים זמן בצ'אט. `eta` / `outlineEta` / `sheetEta` = `{startedAt}`, ועם `steps` / `step` רק כשיש שלבי משנה אמיתיים (אז הפס מתמלא לפיהם). המדידות נאספות ב-`docs/timings.md` (`engine/timings.py`).
- **הערת שלב (`note`) קצרה, בעברית.** היא מוצגת ללקוח בכלי: רק מה שעליו לבדוק בשרטוט, עד 100 תווים; אין מה לבדוק → ריקה. `stage_run.py` כותב לכל קטגוריה של הריצה את ההערות שעוסקות בה (גם לקטגוריות שנקראו באותה קריאה ועוד לא על המסך; לא נקראה אף דלת חוץ → הערה ב-`door_ext`), ומקצר בעצמו את מה שהוא כותב (הרשימה המלאה נשארת ב-`issues` / `warnings` של קובץ התוצאה). הכרעות על מועמדי כיסוי ויומן עבודה — ב-`F/out/<cmd_id>.candidates.json`, לא בהערה ולא במסד.
- **אישור בלי עבודה נשאר בכלי:** הכלי מעיר את Claude באישור רק כשהקטגוריה הבאה עוד `pending` (צריך לקרוא/לשרטט). קטגוריה הבאה כבר `ready` → האישור נכתב במסד בלבד, בלי התעוררות. התעוררות `stage:<key>:approved` שבכל זאת מגיעה בלי עבודה — עדכון סטטוס בלבד, בלי סוכן.

## בכל התעוררות
ההתעוררות היא תגובה ל-Claude מהכלי, בנוסח `plan2cad cmd <id>: <cmd> [<plan id>]` — בסוגריים הקומה שהפקודה עוסקת בה (גם ב-`cmds/<id>.floor`).
1. קרא (ArtifactData, באותה הודעה) `plan2cad/job`, `plan2cad/job/floors`, `…/floors/<plan id>/stages` של הקומה שבפקודה, ו-`cmds` שאין להן `local`.
   הכלי שולח את התגובה **לפני** שהוא כותב את הפקודה ולפני שההעלאה מסתיימת: אם `cmds` עדיין ריק, או ש-`job.source` / `sheet.selected` / מסמך הקומה עוד לא נכתבו — בדוק שוב כל 10 שניות, עד 2 דקות (זו ההמתנה היחידה המותרת).
   **פקודה עם `file:"pending"`** (`source`, `stage:<key>:self_fixed`, `outline:self_fixed`) נשלחה בלחיצה שפתחה את חלון הקבצים — הקובץ עוד לא נבחר. מחכים לו באותה המתנה (כל 10 שניות, עד 2 דקות): הקובץ שלה הוא זה שה-`cmd` שלו הוא מזהה הפקודה — `job.source.cmd`, `stages/<key>.fixed.cmd`, `outline.fixed.cmd` (הכלי לוקח את ההמתנה רק ל-105 שניות, כך שקובץ שנרשם עליה תמיד מגיע בזמן). הגיע → מטפלים בו כרגיל. `cmds/<id>.cancelled` → `local:{status:"done", result:"בחירת הקובץ בוטלה"}`; עברו 2 דקות בלי קובץ → `local:{status:"done", result:"לא הגיע קובץ"}`. בשני המקרים: בלי שורה בצ'אט, ✓ וסגירת השרשור. קובץ שהלקוח בחר אחרי זה — הכלי שולח אותו בדרך הרגילה ("שלח ל-Claude" אם השליחה נדחית), כפקודה חדשה.
   פקודה שמתקנת משהו קיים (`outline:comments` / `outline:approve_requested` / `outline:self_fixed`, זיהוי מחדש של הגיליון): באותה הודעה גם קריאה עם `out_dir=J/db/<cmd_id>` — `list` של `plan2cad/job/floors` → `J/db/<cmd_id>/plan2cad/job/floors/<plan id>.json` (הקונטור הקודם עם שדות הלקוח), או `get` של `plan2cad/job` → `…/plan2cad/job.json` — כקובץ לסוכן (`--prev`), בלי להקליד אותו.
2. לכל פקודה: `update` → `local:{status:"working"}`; בצע; `update` → `local:{status:"done"|"error", result:"<שורה>", t_done:<ms>}`. כל כתיבה למסמך קיים עם `if_version`. הכלי מציג רק את `local`; שורת `result` של `error` נשארת מוצגת ללקוח ליד "בדוק מצב".
3. העבודה עצמה — בסוכן משנה (ר' "חלוקת עבודה"). `cmd` הוא רמז; המצב האמיתי הוא במסד — פעל לפי טבלת "מה השתנה במסד" ב-`prompts/04-client-run.md`:
   | cmd | משמעות |
   |---|---|
   | `source` | הועלה קובץ (`job.source`: תמונה או PDF) → **קריאת הגיליון** (למטה) → הכלי מציג את מסך אישור התוכניות |
   | `plans:confirmed [<id>]` | הלקוח סימן מה לשרטט (`job.sheet.selected`); מסמך הקומה הראשונה קיים → **שלב 0 של הקומה** `<id>` |
   | `floor:<id>:start [<id>]` | הקומה הקודמת הסתיימה ואושרה → שלב 0 של הקומה `<id>` |
   | `outline:<status> [<id>]` | פעולה בשלב 0 של הקומה (`approve_requested` / `final` / `comments` / `self_fixed`) |
   | `stage:<key>:<status> [<id>]` | פעולה בקטגוריה של הקומה (`approved` / `comments` / `self_fixed`) |
   | `layers:apply_requested` | החלת שכבות, לכל קומה → `final…dxf` |
   | `change:<cat>:<adopt\|restore> [<id>]` | החלטה על שינוי שזוהה בקובץ של הקומה |
   | `notes:fix:<key> [<id>]` / `notes:fix_all [<id>]` | שלב ההערות: תיקון לפי הערות הלקוח → "שלב ההערות" (למטה) |
   | `check` | "בדוק מצב": הכלי מציג עבודה ושום דבר לא זז (הפקודה הסתיימה והשלב לא התעדכן, או 90 דקות בלי שינוי) → סנכרון (למטה) |
   **תחילת קומה** (`plans:confirmed`, `floor:<id>:start`): קודם קריאה חוזרת של `plan2cad/job` לתיקייה של הפקודה (`J/db/<cmd_id>`) — המתג (`job.autopilot`) נכתב עם האישור, והסקריפטים לוקחים אותו מהקריאה האחרונה שיש בה `autopilot`; `sheet.status` עוד לא `confirmed` (הכתיבות באות אחרי הלחיצה) → קריאה חוזרת כל 10 שניות, עד דקה. `python engine/sheet.py crop J <id>` → `F/src.jpg` + `F/floor.json` → `update` למסמך הקומה: `outlineEta = {startedAt}` → שלב 0 בסוכן ("קריאת התמונה"). קומה פעילה שיש לה מסמך ואין לה `outline` אחרי פקודה אחרת (למשל "העלה קובץ מתוקן" בקטגוריה האחרונה של הקומה הקודמת) — מתחילה באותה התעוררות, באותו אופן: בדיקת הסיום תחזיר `busy` עם `fix` שאומר זאת.
4. `self_fixed` ("העלה קובץ מתוקן"): הלקוח הוריד את קובץ הקומה, ערך אותו באוטוקד והעלה אותו דרך הכלי. בלי COM, ובלי קריאה מהדרייב. המזהה: `stages/<key>.fixed.assetId` (בשלב 0: `outline.fixed.assetId`) → `Artifact read` עם `path` = המזהה → קובץ מקומי → `python engine/upload_read.py check <קובץ הנכס> F/in/<cmd_id>.dxf J/db/<cmd_id>/plan2cad/job.json <work_kind>` (מפענח את ה-base64, ובודק לפי השורה שבקובץ שזו הגרסה האחרונה של קובץ הקומה הזו) → `python engine/upload_read.py diff F/draw/work.dxf F/in/<cmd_id>.dxf` (מה השתנה, לפי handle ולפי שכבה) → `python engine/upload_read.py summary F/draw/work.dxf F/in/<cmd_id>.dxf` → **שורה אחת בעברית** ("הוזזה מחיצה אחת (+50 ס״מ)", "נוספו 2 קווים בשכבת חלונות", "לא נמצא שינוי") → עדכון המודל לפי handle (`engine/outline_stage.py read` וכו') מתוך `F/in/<cmd_id>.dxf` → המשך כרגיל. בשלב 0: `python engine/outline_stage.py read F/in/<cmd_id>.dxf F/draw/model.json --prev=J/db/<cmd_id>/plan2cad/job/floors/<plan id>.json --out=F/out/<cmd_id>.json --note="<שורת ה-summary>"` כותב את העדכון המלא (`status:"final"`, `step:"draw"` של הקומה, `note`) ל-`job_file` של קובץ התוצאה.
   - **שורת ה-summary** נכנסת ל-`note` של השלב (`stages/<key>.note`; בשלב 0 — `--note` למעלה), ל-`local.result` ולשורה בצ'אט: "הקובץ שהעלית נקרא: הוזזה מחיצה אחת (+50 ס״מ)." — לא רק "הועלה ואושר". בהרצת הקבלה של 1.2.1 הסשן דיווח רק "הועלה ואושר כתיקון שלך", אף שמחיצה זזה ב-50 ס״מ.
   - **קובץ שהועלה ולא נשלח** (`fixed` בלי `sentAt`; בדיקת הסיום מחזירה `shows="הקובץ הועלה"` ו-`waiting_client`): הכלי מחכה ללחיצה על "שלח ל-Claude", והלחיצה שולחת את פקודת ה-`self_fixed` וכותבת `sentAt`. סשן שהתעורר מסיבה אחרת (שיחה, פקודה אחרת) וקורא את הקובץ בלי הלחיצה — כותב קודם `sentAt:<עכשיו>` ל-`fixed` (ה-`fixed` כולו, עם השדה), אחרת הכלי ממשיך להציג "שלח ל-Claude"; ואז מטפל בקובץ כמו בפקודת `self_fixed`.
   - `fixed.from:"dwg"` — הלקוח העלה DWG, והכלי המיר אותו ל-DXF לפני ההעלאה (השם כבר `.dxf`). הטיפול זהה.
   - שינוי בקטגוריה שכבר אושרה (לפי ה-`diff`: שכבה → קטגוריה) → `changes.items` במסמך הקומה, והלקוח מכריע בכלי ("אמץ" / "שחזר").
   - הכלי בודק את השורה לפני שהוא מעלה, ולכן `check` שנכשל הוא נדיר (קובץ שלא נקרא). אז: `local.status:"error"` עם ה-`why` כ-`result`; השלב חוזר ל-`ready` בלי `fixed`; קטגוריה שהכלי פתח בעקבות הלחיצה חוזרת ל-`pending`; ושורה בצ'אט עם הקישור לכלי.
5. אחרי כל שינוי במודל (הסוכן מחזיר `work_dxf`): הקובץ בתיקיית ה-scratchpad → `kind` = `work_kind` מ-`F/floor.json` → `store.plan_put(job, kind)` → `create_file` עם `store.gdrive.create_file_args` (חותם את הקובץ בעבודה, בסוג ובגרסה לפני ההעלאה, במקום — גם `work.dxf` שממנו ממשיכים חתום) → `store.record_put(job, kind, …)` עם ה-`file_id` שחזר → `job.files` ל-`plan2cad/job`. בפקודות: `python ${CLAUDE_PLUGIN_ROOT}/engine/drive_put.py plan J/db/<cmd_id>/plan2cad/job.json <kind> <קובץ>` → שורת `CREATE` = הארגומנטים של `create_file`; אחריה `drive_put.py record <אותו job.json> <קובץ> <file_id>` → שורת `FILES` = `job.files`. אל תכתוב סקריפט משלך. הכלי מציג את הקובץ להורדה לפי `job.files`: בפס העליון ("הורד קובץ"), ובלוח הפעולה ("הורד קובץ לעריכה ישירה באוטוקד").
6. **בדיקת סיום** (הסעיף הבא), ורק אחריה — שורה אחת בצ'אט לכל פקודה.
7. **שרשור התגובה:** אחרי שהפקודה טופלה — `ArtifactComments` `action:"reply"` (`thread_id` מההתעוררות, `text:"✓"`) ואז `action:"resolve"` לאותו שרשור, באותה הודעה. התשובה ללקוח היא במסד ובכלי, לא בשרשור; הסגירה רק מונעת שרשורים פתוחים על הכלי. סיים את התור.

## בדיקת סיום — לפני כל שורה בצ'אט (חובה)
הכלי לבדו קובע מה פתוח ללקוח: "מאשר" נפתח רק למה שמוכן לאישור. הצ'אט כותב רק מה שהכלי מציג.
1. אחרי הכתיבות של הפקודה — קריאה חוזרת לקבצים, כל הקריאות באותה הודעה ועם `out_dir=J/db/<cmd_id>` (**תיקייה חדשה לכל פקודה** — קריאה לא מוחקת קובץ של מסמך שנמחק בינתיים): `get` (`collection:"plan2cad"`, `doc_id:"job"`), `list` (`collection:"plan2cad/job/floors"`), ו-`list` (`collection:"plan2cad/job/floors/<plan id>/stages"`) **לכל תוכנית מסומנת** (`job.sheet.selected`) שיש לה מסמך קומה. רק רשימת הקבצים חוזרת להקשר, לא התוכן.
2. `python engine/tool_state.py J/db/<cmd_id>` → שורת `TOOL floor=<plan id> stage=… | shows="<מה שכתוב בכלי>" | approve=open|closed | verdict=… [| fix: …]`, ואחריה שורת `SAY:` — שפת השורה בצ'אט. כותבים לפיה, גם בשיחה שאחרי הבדיקה.

| verdict | מצב הכלי | בצ'אט |
|---|---|---|
| `waiting_approval` | "מאשר" פתוח (תוכניות לאישור, שלב 0, קטגוריה, או מעבר לשכבות) | "ממתין לאישורך" — **רק** במצב הזה |
| `waiting_client` | מחכה לפעולה אחרת של הלקוח: קובץ, תשובה לשאלה, מידה שלא נסגרת, החלטה על שינוי, תשובה בשיחה, שכבות | מה שכתוב ב-`shows` (`"מחכה לך בשיחה"` → השאלה עצמה, ר' "הבהרה בשיחה") |
| `done` | הסתיים | — |
| `busy` / `inconsistent` (exit 1) | עדיין מציג עבודה, או מצב שללקוח אין ממנו יציאה | **אסור** "ממתין לאישורך". כתוב למסד את מה שחסר לפי `fix` והרץ שוב את הבדיקה; לא הצליח → `local.status:"error"` עם שורה ללקוח |

- `status` של הגיליון נכתב רק דרך `sheet.py write`, של הקונטור — דרך `outline_stage.py` (`write` / `read` / `chat-begin`), ושל קטגוריה — דרך `stage_run.py`; תיקון לפי `fix` = להריץ את הסקריפט ולשלוח למסד את מה שכתב (`job_file` / קובץ התוצאה), לא להקליד סטטוס.
- **השורה בצ'אט מדברת רק על מה שעל המסך** (`floor=` ו-`stage=` בשורת `TOOL`). קריאה אחת מכסה כמה קטגוריות (פתחים → חלונות ודלתות חוץ; תוספות → רצפה/תקרה, עמודים, קירות במבט, ריהוט, מטבח), והלקוח מגיע אליהן אחת אחת: ממצא בקטגוריה שעוד לא על המסך נכתב ב-`note` שלה (יוצג כשיגיע אליה), לא בצ'אט.
- שאלה ללקוח נשאלת בכלי כשיש לה מקום שם: אילו תוכניות לשרטט — מסך האישור; שטח לא מוגדר ומידה שלא מסתדרת — `outline.questions` (מוצגת כהבהרה, ר' "קריאת התמונה"); פרט לבדיקה — `note` של הקטגוריה. קריאה של קטגוריה שהתמונה לא מכריעה והתשובה משנה את השרטוט → "הבהרה בשיחה". שאלה אחרת, בקריאת הגיליון או בשלב 0 → `local.status:"error"` ו-`result` = השאלה בשורה אחת; הכלי מציג אותה.

## טייס אוטומטי (`job.autopilot`, דלוק כשחסר)
המתג בכלי; הכלי כותב אותו רק כשהוא מחכה ללקוח, ונועל אותו בזמן עבודה. **הדלקת המתג לא מעירה את Claude** (אין פקודת `autopilot:on`): היא נקראת בהתעוררות הבאה. כבוי → העבודה שלב אחרי שלב כמו בשאר הקובץ.
- **`ready` = מחכה ללקוח, תמיד.** בריצת טייס Claude כותב `status:"auto_done"` לכל קטגוריה שסיים (לא `ready`), גם לקטגוריות שהשלד נתן בלי קריאה ולכאלה שנקראו באותה קריאה.
- **ריצה רצופה בתור אחד:** מתחילה אחרי `plans:confirmed` כש-`job.autopilot` דלוק — שלב 0 ואז כל הקטגוריות, קומה אחרי קומה, בלי לעצור לאישור ובלי התעוררות ביניהם. לכל שלב: סוכן משנה כרגיל → הכתיבות הרגילות למסד (הכלי מציג את ההתקדמות מהן) → השלב הבא.
  - **הסקריפטים קוראים את המתג בעצמם** (1.2.4): `stage_run.py` ו-`outline_stage.py write` לוקחים את `job.autopilot` מהקריאה החוזרת האחרונה (`J/db/<cmd_id>/plan2cad/job.json`) — דלוק → כאילו `--auto` / `--assume --approve`. בקבלה של 1.2.3 הסשן לא העביר `--auto` (הערה "בסדר", שלב עם "לבדיקה") והריצה עמדה; עכשיו בדיקת הסיום מחזירה `inconsistent` לכל שלב שנכתב `ready` / `clarify` / `updated` בזמן הריצה (לפי `doneAt` מול `job.autopilotAt`), ו-`fix` אומר לכתוב `auto_done` ולהמשיך.
  - תדריך הסוכן בטייס: בשלב 0 `outline_stage.py write … --assume --approve`; בקטגוריה **`--auto` בכל ריצה** (בתדריך: "autopilot") — הסקריפט כותב `auto_done` לכל מה שהריצה שרטטה, `--clarify` נעשה הנחה, והערת "לבדיקה" נשארת לשלב ההערות. **טייס = שיקול דעת של Claude**: ספק, הערה או שאלה לא עוצרים — מחליטים, משרטטים ורושמים ב-`note`. **שאלה לא עוצרת**: התשובה הסבירה משורטטת ונשמרת כהנחה — בקונטור `outline.questions[i].assumed:true` + `answer`; בקטגוריה הערה שמתחילה ב-"הנחה:". אין "הבהרה בשיחה" בטייס.
  - קטגוריה שהסתיימה → `auto_done`. קומה הבאה → `set` של מסמך הקומה (`n, name, step:"trace", startedAt`) ותחילת קומה כרגיל.
  - בסוף הקומה האחרונה → `job.step:"notes"` באותו batch → בדיקת סיום → שורה אחת בצ'אט עם הקישור לכלי.
- **אישור בזמן שהטייס דלוק** (הלקוח הדליק את המתג בשלב שחיכה לאישור, ולחץ "מאשר"): התעוררות האישור הרגילה (`outline:approve_requested` / `outline:final` / `stage:<key>:approved`) → אחרי הטיפול הרגיל באישור, ו-`job.autopilot` דלוק → **ממשיכים את הריצה מהשלב הבא בטייס** (אותה לולאה, `auto_done` לכל שלב) עד סוף הקומה האחרונה ו-`notes`. השלב שהלקוח אישר נשאר בסטטוס שלו.
- כשהטייס דלוק, "מאשר" (וגם קובץ מתוקן שהועלה) מעיר תמיד; הכלי כבר סימן `auto_done` לשאר השלבים ה-`ready` של הקומה (שנקראו באותה קריאה), ו-`working` לשלב הבא. שלב `ready` שנמצא בריצה → `auto_done` מיד.
- **תשובה לשאלה בתוך הכלי:** `stage:<key>:comments` על קטגוריה שה-`chat.status` שלה `"asked"` = הלקוח ענה בתיבת "הערות" (`feedback.text`) על השאלה (`chat.text`), בלי מעבר לשיחה. מטפלים כמו בהערות לקוח, עם השאלה והתשובה, ו-`--chat-summary="<מה סוכם>"` — הכלי מציג "סוכם בשיחה: …". **הטייס דלוק → גם `--auto`**: השלב נסגר (`auto_done`) והריצה ממשיכה מהשלב הבא באותו תור, בלי לבקש "מאשר" (בקבלה של 1.2.2 הכלי ביקש "מאשר" אחרי מענה כזה). כך גם אחרי הערות לקוח (`stage:<key>:comments`) בזמן טייס — **גם הערה שלא מבקשת שינוי ("בסדר", "תקין")**: מריצים את הסקריפט (`--chat-summary="<מה סוכם>"`) והוא כותב `auto_done`; לא כותבים סטטוס או "לחץ מאשר" ביד.
- **קובץ מתוקן בזמן טייס** (`stage:<key>:self_fixed`, הכרעת יעקב 19.12.2026): אחרי הקריאה (סעיף 4 של "בכל התעוררות") השלב → `status:"auto_done"` (נבדק בשלב ההערות), והריצה ממשיכה לשרטט את השלב הבא באותו תור. שלב שנשאר `self_fixed` אחרי הקריאה בזמן טייס → בדיקת הסיום `inconsistent`.
- באמצע ריצה בדיקת הסיום עשויה להחזיר `busy` עם `fix` — זה השלב הבא לעשות, לא "ממתין לאישורך".
- **שלב ההערות (`job.step:"notes"`)** — מגיעים אליו בסוף ריצת טייס, או (מתג כבוי) כשהלקוח אישר את הקטגוריה האחרונה. הלקוח עובר על השלבים ומעיר; ההערה נשמרת לבד (`stages/<key>.clientNote` = `{text, at, images?}`; שלב 0 — `outline.clientNote`) **בלי להעיר את Claude**. שלב בלי הערה = תקין.
  - `notes:fix:<key>` / `notes:fix_all`: הכלי כבר כתב `status:"fixing"` (שלב 0: `outline.status:"fixing"`) לכל שלב לתיקון. קרא את כל השלבים ב-`fixing` בכל הקומות (עוד לא נכתבו → בדיקה כל 10 שניות, עד 2 דקות). כל שלב — סוכן משנה כמו הערות לקוח, עם `clientNote` (`text`, ונתיבי `images` אחרי `Artifact read`); בקטגוריה `stage_run.py … --from-note` (תדריך הסוכן). אחרי התיקון: קטגוריה → `status:"auto_done"`; שלב 0 → `outline_stage.py write --prev … --approve` (`final`); ובשניהם `fixedAt:<עכשיו>`, **`fixResult`**, `clientNote:null`, `eta:null`. `fixResult` = שורה אחת בעברית על מה שיצא מהתיקון — בקטגוריה מ-`stages.<key>.fixResult` של קובץ התוצאה (הסקריפט משווה את הגיאומטריה לפני ואחרי); בשלב 0 — `result` של קובץ התוצאה. **תיקון שלא שינה דבר מדווח** ("נספרו שוב: 3 כיורים, ללא שינוי"), לא נבלע: ההערה נמחקת רק עם `fixResult` לצידה. השורה בצ'אט בסוף כוללת את ה-`fixResult` של כל שלב שתוקן. `fix_all` — כל השלבים לפי הסדר, באותו תור. בסוף — בדיקת סיום.
  - הכלי מציג נקודה כחולה ליד שלב שתוקן (`fixedAt`) — היא נשארת גם אחרי לחיצה (יעקב, 1.2.2), עד הערה חדשה או תיקון נוסף; אין `seenFixAt`.
  - "מאשר · המשך לשכבות" (אין הערות) כותב `step:"layers"` בלי התעוררות.
- **מדידת עלות** — בהרצת קבלה: `get_session` (`cost_usd`) אחרי כל פקודה, ל-`docs/timings.md`.

## הבהרה בשיחה — וחזרה לכלי
הלקוח מגיע לשיחה בשתי דרכים: Claude ביקש (הקטגוריה ב-`clarify`: הכלי מציג "מחכה לך בשיחה" ואת שורת השאלה), או שהלקוח העדיף לכתוב (לחץ "הבהרה בשיחה" — הכלי מציג לו "כתוב ל-Claude בחלון השיחה" ולא שולח דבר). הודעה כזו מגיעה כהודעת צ'אט רגילה, בלי `cmd`.
- **Claude שואל:** הסוכן הריץ `stage_run.py … --clarify="<שורת השאלה>"`. אחרי הכתיבות ובדיקת הסיום (`waiting_client`, `shows="מחכה לך בשיחה"`) — הודעת צ'אט אחת עם השאלה המלאה (`question` בקובץ התוצאה): מה נראה בתמונה, ומה האפשרויות.
- **הודעה מהלקוח בשיחה** — קודם מזהים על מה: קריאת המסד ו-`tool_state.py` (כמו בבדיקת הסיום) → `floor=` ו-`stage=` הם הקומה והשלב שעל המסך. הלקוח ציין שלב אחר → שואלים אותו על איזה. מדברים עד שמוסכם מה לעשות, בלי לשרטט בינתיים.
- **אותו מסלול בכל מקרה** — גם כשהלקוח פתח את השיחה בעצמו ("הבהרה בשיחה" בלי שאלה ממתינה, `clarify` / `outline.chat` ריקים), וגם על שלב 0. בהרצת הקבלה של 1.2.1 שאלה של הלקוח על שלב 0 נענתה בצ'אט בלי הסקריפטים: `outline.chat` נשאר `null` והכלי לא הציג "סוכם בשיחה". כשהכלי עצמו שאל — זה עבד.
- **סוכם → מתחילים**, ובסדר הזה:
  1. פקודה משלך, כדי שהכלי ידע שמישהו עובד: `set` של `cmds/<ms עכשיו>` = `{cmd:"chat", floor:"<plan id>", t0:<ms>, status:"sent", local:{status:"working"}}`. בלי פקודה פתוחה הכלי מציג "העבודה מתעכבת" אחרי 20 שניות.
  2. נעילת השלב בכלי — `"מתקן לפי מה שסוכם בשיחה…"`: קטגוריה → `python engine/stage_run.py F <category> <id> --chat-begin --chat-summary="<מה סוכם, שורה אחת>"` וכתיבת `stages/<key>` לפי קובץ התוצאה (`data` בתוך הבקשה); שלב 0 → `python engine/outline_stage.py chat-begin --chat-summary="…" --out=F/out/<id>.json` וה-`job_file` למסמך הקומה דרך נכס ("עדכון דרך נכס"). לפני כן, בשלב 0 — `get` עם `out_dir=J/db/<id>` של מסמך הקומה (ה-`--prev` של שלב 4).
  3. שורה אחת בצ'אט: מה סוכם.
  4. התיקון בסוכן משנה, כמו הערות לקוח, עם `--chat-summary="…"` (קטגוריה: `stage_run.py`; שלב 0: `outline_stage.py write --prev=… --chat-summary="…"`). הסקריפט כותב `ready` / `updated` ואת הסיכום; הכלי מציג "סוכם בשיחה: …" מעל הכפתורים.
  5. הכתיבות הרגילות, `local:{status:"done"}` לפקודה שלך, בדיקת סיום.
- **לא נדרש שינוי בשרטוט** (ההבהרה אישרה את מה שמשורטט, או תשובה שלא משנה דבר): בלי שלב 2, אבל **הסקריפט רץ תמיד** — הפקודה משלך (1), ואז אותו סקריפט עם `--chat-summary="…"` (קטגוריה: `stage_run.py`; שלב 0: `outline_stage.py write F/rooms.json F/draw <job id> --prev=J/db/<id>/plan2cad/job/floors/<plan id>.json --chat-summary="…" --out=F/out/<id>.json`, וה-`job_file` דרך נכס). השרטוט נבנה מחדש זהה, הסיכום מופיע בכלי ו"מאשר" נפתח. תשובה בצ'אט בלי הסקריפט — הכלי לא יודע שסוכם דבר.
- **הלקוח כתב בשיחה שהעלה קובץ מתוקן, והכלי עוד מחכה ל"שלח ל-Claude"** (`fixed` בלי `sentAt`): מתחילים בלי הלחיצה. פקודה משלך (1) → `sentAt` ל-`fixed` → הטיפול ב-`self_fixed` (סעיף 4 של "בכל התעוררות") → שורה עם הקישור.
- **הלקוח כתב בשיחה שהעלה קובץ, והכלי עוד מחכה ל"שלח ל-Claude"** (`job.source` קיים, `sentAt` ריק, אין `job.sheet`): מתחילים בלי הלחיצה. פקודה משלך (1) → `update` של `plan2cad/job`: `{source:{sentAt:<עכשיו>}, sheetEta:{startedAt}}` (הכלי עובר ל"מזהה את התוכניות בקובץ…") → קריאת הגיליון כרגיל → שורה עם הקישור.
- **זיהוי שגוי של הגיליון** (הלקוח כותב, לפני שאישר את התוכניות: "2 היא חתך", "חסרה תוכנית הגג"): אין עריכה בכלי. פקודה משלך (1) → `update` של `plan2cad/job`: `{sheet:null, sheetEta:{startedAt}}` (הכלי חוזר ל"מזהה את התוכניות בקובץ…", ו"מאשר" נסגר) → הסוכן מתקן את `J/sheet/sheet.json` ומריץ `sheet.py write J --prev=J/db/<id>/plan2cad/job.json --out=J/out/<id>.json` (ה-`get` עם `out_dir` נעשה **לפני** ה-`sheet:null`) → ה-`job_file` ל-`plan2cad/job` דרך נכס ("עדכון דרך נכס"). אחרי שהלקוח אישר את התוכניות — הבחירה לא משתנה בגרסה הזו; קובץ אחר = עבודה חדשה.
- **כל טיפול שהתחיל בשיחה מסתיים בשורה אחת עם הקישור לכלי** — הסשן לא יודע אם הכלי פתוח אצל הלקוח, ולכן תמיד: `עודכן בכלי. לחץ על הקישור כדי לחזור אליו ולאשר: <קישור הכלי>`, או כשלא נדרש שינוי: `אין שינוי בשרטוט. לחץ על הקישור כדי לחזור לכלי ולאשר: <קישור הכלי>`. השורה נכתבת רק אחרי שבדיקת הסיום החזירה `waiting_approval`; אחרת — מה שהכלי מציג (`shows`), עם הקישור.

## `check` — "בדוק מצב"
1. בדיקת הסיום על מה שיש במסד עכשיו (הקריאה החוזרת + `tool_state.py`).
2. השווה לתיקיית העבודה: קובץ `out/<cmd_id>.json` של פקודה קודמת (ב-`J/out` או ב-`F/out`) שלא נכתב למסד, או נכתב חלקית → כתוב אותו עכשיו (ה-batch הרגיל, כולל העלאות וה-`job_file`). העבודה עצמה לא התחילה (קובץ שהועלה ואין `job.sheet`; קומה שיש לה מסמך ואין לה `outline`; קובץ מתוקן — `fixed` — שאין אחרי ה-`at` שלו פקודת `…:self_fixed` שהסתיימה, כלומר לא נקרא: קרא אותו לפי סעיף 4 של "בכל התעוררות"; קובץ — `fixed` או `job.source` — שה-`cmd` שלו הסתיים בלי לקרוא אותו, "לא הגיע קובץ": קרא אותו עכשיו), לא הסתיימה או נכשלה → הרץ אותה בסוכן משנה כמו הפקודה המקורית, ובתחילתה כתוב `eta` חדש עם `startedAt` של עכשיו (`job.sheetEta` / `outlineEta` במסמך הקומה / `stages/<key>.eta`) — הכלי חוזר להציג התקדמות.
3. בדיקת סיום שוב. `local.result` = שורה אחת: מה נמצא ומה נעשה.

## קריאת הגיליון (פקודת `source`) — מה יש בקובץ
הקובץ: `Artifact read` עם `path` = `job.source.assetId` → קובץ מקומי (תמונה או PDF, לפי `job.source.type`).
- סוכן משנה אחד, עם התדריך הזה (תוכנית / חתך / חזית: חתך וחזית מסומנים בכלי ולא משורטטים):
  ```
  plan2cad worker. CLAUDE_PLUGIN_ROOT=<root>. Job folder J=<path>. Command: source <cmd_id>.
  The client's file: <local path> (<type>).
  Do exactly what <root>/prompts/read-sheet.md says: python engine/sheet.py prep <file> J, read every overview image it
  lists, write J/sheet/sheet.json, then
  python engine/sheet.py write J --out=J/out/<cmd_id>.json --result="<one Hebrew line: what was found in the file>"
  Read every CHECK image it prints; fix sheet.json and run write again if a frame is wrong (max 2 rounds).
  Never read examples/. Reply only with the path of J/out/<cmd_id>.json.
  ```
- אחרי שחזר: העלה את `sheet_views` שבקובץ התוצאה (Artifact, `asset:true`, `file_paths` — קריאה אחת) → העלה את ה-`job_file` כנכס (קריאה משלו) → batch: `update` של `plan2cad/job`: `{sheetViews:[<asset id לכל עמוד, לפי הסדר>], patch:{asset:"<id של ה-job_file>", at}}` ו-`cmds/<id>.local` — הכלי כותב את `sheet` מהנכס, כמו שהוא (`sheet.status:"ready"`, `rev` — מהסקריפט) → בדיקת סיום: `stage=sheet`, `approve=open` → "ממתין לאישורך".
- לא נמצאה תוכנית → הכלי מציג "לא נמצאה תוכנית בקובץ — העלה קובץ אחר" (`waiting_client`). לא ממציאים תוכנית.
- גיליון ארוך וצר (גיליון היתר) נקרא על אריחים מוגדלים שהסקריפט מכין; העמוד נשמר ברזולוציה מלאה עד 50 מגה-פיקסל.
- **מידות לא קריאות = לא משרטטים.** המנוע קובע קנה מידה וקונטור רק מהמידות הכתובות (אין מסלול של ניתוח גרפי בלבד). בקריאת הגיליון הסוכן מגדיל כל תוכנית ברזולוציית הקובץ ומנסה לקרוא מידות; תוכנית שאף מידה בה לא נקראת נכתבת `unreadable` — הכלי מציג אותה עם התגית "לא קריא", בלי אפשרות לסמן אותה (לחיצה על התגית: "המידות ב… לא קריאות — נדרשת סריקה איכותית יותר"). כל התוכניות חסומות → הכלי מציג "המידות בקובץ לא קריאות — העלה סריקה איכותית יותר" (`waiting_client`), ושורת הצ'אט אומרת זאת. לא מעקפים: לא מסירים את הסימון כדי "לנסות בכל זאת".
- הלקוח מסמן בכלי אילו תוכניות לשרטט (גם כשיש אחת) ולוחץ "מאשר" → `plans:confirmed`.

## קריאת התמונה (שלב 0 של קומה) — Claude קורא, הקוד בודק
`<job>` בסעיף הזה ובבא אחריו = **תיקיית הקומה `F`**. התמונה של הקומה: `F/src.jpg` (`sheet.py crop` — התוכנית עם שרשראות המידה שלה, ברזולוציה מלאה).
1. `python engine/read_plan.py prep <job>/src.jpg <job>` → `work.jpg`, `overview.jpg`.
2. מעבר א — `prompts/read-overview.md` על `overview.jpg` → `overview.json` (כיוון, יחידות, מיקום שרשראות וחללים).
3. מעבר ב — `prompts/read-chain.md`: חיתוך מוגדל לכל שרשרת (`read_plan.py crop`) → ערכים + קווי פני קיר → `chains.json`.
4. הרכבה — `prompts/read-assemble.md`: חללים, קונטור → `read_plan.py check` → `read_plan.py solve` → `rooms.json` + `overlay.jpg` → **בדיקה חזותית** (עד 2 סבבים).
5. `python engine/outline_stage.py write <job>/rooms.json <job>/draw <job id> --out=<job>/out/<cmd_id>.json --result="<שורה>"` → `work.dxf` (→ דרייב) + `<job>/out/<cmd_id>.job.json` — **העדכון המלא של `outline` במסמך הקומה**, שקובץ התוצאה מפנה אליו ב-`job_file`: שדות הפתרון (`chains`, `rooms`, `gaps`, `vertices`, `questions`, `unassigned`, `maxres`, `warnings` → `note`), `rev` ו-`status:"updated"`.
   **`status` ו-`rev` נכתבים רק בסקריפט.** הכלי פותח את "מאשר" לפי `status`; לא מקלידים אותם ולא מרכיבים את `outline` ביד.
6. `python engine/frame_bg.py` (זוגות פינה ס"מ↔פיקסל) → `bg.jpg` + `frame.json` → בקובץ התוצאה: `"floor": {"frame": …}`, `"bg": "<נתיב>"` (→ `bgAssetId` במסמך הקומה). המסגרת של שלב 0 נשמרת לכל שלבי הקומה.
- כשכבר יש קונטור במסד (תיקון לפי הערות, אישור עם שינויים): `--prev=J/db/<cmd_id>/plan2cad/job/floors/<plan id>.json` — שדות הלקוח נשמרים (`choice`, `answers`, `chainEdits`, `sections`, `feedback`), `rev` מתקדם, ו-`lengths` / `dirty` / `request` נמחקים (הגיאומטריה החדשה כבר כוללת אותם).
- **שאלה בשלב 0 = הבהרה** (כמו בקטגוריה; יעקב, 1.2.2): אין לה כפתורים בכלי. שאלה פתוחה ב-`outline.questions` → הכלי מציג "נדרשת הבהרה: <השאלה>" ו"מחכה לך בשיחה", התיבה נקראת "הבהרה כאן:", ו"מאשר" סגור. הלקוח עונה בשיחה (סעיף "הבהרה בשיחה") או בתיבה — `outline:comments` עם `outline.feedback` כשיש שאלה פתוחה = תשובה. הבדיקה מחזירה `question` ו-`fix` עם `--answer`.
  - שאלת מידה / סכום (`T:0`, `VR:2`…): `outline_stage.py write … --prev=… --answer=<key>=<ערך האפשרות> --chat-summary="<מה סוכם>"` — נפתר מיד, והשאלה נשארת עם `answer`. מפתח שאינו שאלה פתוחה → הסקריפט עוצר. תשובה שאינה אחת האפשרויות (מידה אחרת) → `chains.json` / `chainEdits`, `solve` מחדש ו-`write` עם `--chat-summary` בלבד.
  - שאלת `space:<id>`: "חלל" → הוסף את החלל (חיתוך, `read-assemble.md` סעיף 5); "קיר" → `chains.json.solid`; `solve` מחדש ו-`outline_stage.py write --prev=… --chat-summary="…"`. השאלה נעלמת כשהשטח מכוסה.
  - בטייס אין שאלה פתוחה: `--assume` עונה לכולן ומסמן `assumed` (זה "שאלה בשלב 0 = הנחה מסומנת").
- מידה שהלקוח הקליד (`outline.chainEdits`; ומ-`outline.choice` של עבודה מגרסה קודמת): `python engine/read_plan.py solve F --prev=J/db/<cmd_id>/plan2cad/job/floors/<plan id>.json` פותר איתן (וכותב `F/answers.json`), ואז `outline_stage.py write --prev=…`. המידה מוצגת בכלי ובשרטוט בערך שהלקוח בחר, עם הערך הכתוב לצידו: "1242 (במקור 1264)".
- `outline:approve_requested` → `write … --prev=… --approve`: הפוליגון נסגר וכל השאלות נענו → `status:"final"` ו-`step:"draw"` של הקומה באותה כתיבה, וממשיכים מיד לשלד (שלב A); אחרת `status:"updated"` והכלי מציג ללקוח מה חסר.
- **אסור** להעתיק מ-`examples/` — הן לבדיקות בלבד. תמונה שזהה לדוגמה (אותו sha256) — עדיין קוראים אותה.
- בכל מעבר — עדכן `outlineEta.step/steps` במסמך הקומה (פס ההתקדמות).

## קטגוריות השרטוט — שלב A (שלד מהמודל, בלי קריאה נוספת)
אחרי שהלקוח אישר את שלב 0 של הקומה: `python engine/skeleton_stage.py <job>/rooms.json <job>/draw <job_id> [sections.json]` → `work.dxf` + `model.json` (`categories`, `issues`, `counts`).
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
- **סדר:** קריאת כל קטגוריה כשהיא מגיעה לתורה בכלי. **כל** הרצה של `skeleton_stage` מקבלת את כל קבצי הקריאה שכבר קיימים (`--openings --partitions --doors-int --stairs --fixtures --columns --wall-view --furniture --kitchen --balconies`), כך שכל `work…dxf` שלם.
- **עמודים, קיר במבט, ריהוט, מטבח, מרפסות** (`column`, `wall_view`, `furniture`, `kitchen`; מרפסות → `slab` + `wall_ext`): `prompts/read-extras.md` → `read_plan.py extras` (בדיקה חזותית) → `skeleton_stage --columns --wall-view --furniture --kitchen --balconies`. אין בתוכנית → הקטגוריה `ready` ריקה עם `note:"אין בתוכנית"`.
- **ממחשבים את התוכנית — לא יותר.** ב-DXF רק מה שבתוכנית המקורית (שמות חדרים, כותרת כפי שכתובים). לא מוסיפים מידות חדר, שטחים, הערות או תוספות משלך, ולא מציעים אותן ללקוח.
- **תצוגה בכלי (חובה, אחרי כל שרטוט):** `frame` של הקומה → `<job>/frame.json`; `python engine/previews.py <job>/draw/work.dxf <job>/pv <job>/frame.json` → `preview_<key>.png` לכל קטגוריה (מצטבר עד הקטגוריה, היא בצבע, רקע שקוף, במסגרת של תמונת הרקע). העלה (`Artifact` עם `asset:true`, `file_paths`) → `stages/<key>.previewAssetId` של הקומה. אל תכתוב renderer משלך.
- `work.dxf` → דרייב אחרי כל קטגוריה שאושרה. הקובץ לא השתנה מאז הגרסה הקודמת → לא מעלים גרסה חדשה (רק `result` שאומר זאת).
- **עברית בקובץ:** `job.hebFont` = `unicode` (ברירת מחדל, Arial) או `miryl` (אוטוקד ישן, SHX) → `--heb=` ל-`skeleton_stage`; אחת לכל הקומות. הלקוח צירף DXF דוגמה → `heb.detect` על טבלת הסגנונות שלו; אחרת שאלה אחת בשלב השכבות. כל טקסט במנוע עובר דרך `heb.encode`.

## שכבות (`layers:apply_requested`)
אחרי שכל הקומות אושרו, הלקוח עובר בכלי לשלב השכבות (מיפוי אחד לכל הקומות). לכל קומה: `python engine/layers_stage.py apply-job J/db/<cmd_id>/plan2cad/job.json F/draw/work.dxf F/final.dxf` (התגיות שהלקוח סידר במסך, `job.layers`, קובעות לאן עובר כל תפקיד) → דרייב עם `final_kind` מ-`F/floor.json` → אחרי כולן `job.layersStatus = "applied"`. הכלי מציג "העבודה הסתיימה — הקבצים מוכנים" (קומה אחת: "הקובץ מוכן"), ו"הורד קובץ" שבפס העליון מוריד מעכשיו את הקבצים הסופיים.
- **נעילה:** מהלחיצה על "העבר לשכבות וסיים" (`layersStatus` = `apply_requested` / `applied`) התגיות נעולות בכלי — `job.layers` נקרא פעם אחת ואינו משתנה בזמן ההעברה ואחריה.
- **שינוי אחרי ההעברה** — אין לו כפתור: הכלי מציג "לשינוי — כתוב ל-Claude בחלון השיחה". הלקוח ביקש בשיחה → `update` של `plan2cad/job`: `{layersStatus: null}` (המסך נפתח) → בדיקת סיום (`waiting_client`) → שורה בצ'אט עם הקישור לכלי. הוא משנה ולוחץ שוב → פקודה חדשה → גרסה חדשה של כל `final_<n>`.
- **שכבות המשרד** — הלקוח מבקש בשיחה (המסך מפנה אותו לשם): בקש ממנו להעלות קובץ של המשרד, שמור כ-DXF, לתיקיית העבודה בדרייב — `https://drive.google.com/drive/folders/<job.folder_id>` (DWG לא נקרא בסשן — אין קורא DWG בענן; הלקוח שומר כ-DXF. קובץ DWG בתיקייה → `layersError:"הקובץ נשמר כ-DWG. שמור אותו כ-DXF והעלה שוב."`) → `search_files` בתיקייה: `query` = `parentId = '<job.folder_id>' and not title contains 'work_' and not title contains 'final_'`, `orderBy` = `modifiedTime desc` (חיפוש כללי של `title contains 'dxf'` החזיר 5 תוצאות לעמוד, בלי הקובץ החדש — נבדק 13.12.2026) → `download_file_content` (שומר לקובץ מקומי) → `python engine/layers_stage.py job-layers <הקובץ> J/out/<id>.layers.json --source=<שם הקובץ>` → הקובץ ל-`plan2cad/job` דרך נכס ("עדכון דרך נכס") → המסך מציג את השכבות שלו ("השכבות נקראו מהקובץ <שם>"), לכל אחת התפקידים שהשם שלה מציע → בדיקת סיום, ושורה בצ'אט עם הקישור לכלי. קובץ שלא נקרא (לא DXF, פגום, בלי שכבות) → `update` של `plan2cad/job`: `{layersError:"<סיבה קצרה בעברית>"}` — המסך מציג אותה; קריאה מוצלחת מאפסת אותה. בלי קובץ של המשרד המסך מציג "השרטוט בשכבות ברירת המחדל" ומפנה לשיחה — אין קריאה מאוטוקד.

## כללי שרטוט
כל הכללים ב-`prompts/04-client-run.md` (סעיפי "שלב 0", "כללים") בתוקף: המידה הכתובה היא המקור; קיר לא חורג מגבול יחידה; בלוקים בשכבה 0 + BYBLOCK והשכבה על ה-INSERT; שכבות AIA; לא ממציאים ריהוט; כל שינוי בשלב שאושר מוצג גם שם.
- **שינוי בקטגוריה שאושרה:** ריצה של `stage_run` שמשנה גיאומטריה של קטגוריה שכבר אושרה (`approved`/`self_fixed`/`auto_done`) מחזירה אותה ב-`touched` של קובץ התוצאה ובהערה שלה (`stages.<key>.note`), בלי `status`. הסשן כותב את ההערה ולא משנה את הסטטוס.
- **ערך נגזר** (לא כתוב בתוכנית: סימטריה, עובי מהתמונה, פיצול) — `"derived": true` עם `note`. לעולם לא נכתב כ-DIMENSION ולא מחליף מידה כתובה: המידה הכתובה נשארת. חריג: מידות מחיצה שנמדדו מהתמונה — נשארות בשכבה הנפרדת `A-ANNO-DIMS-MEAS` (הכרעת יעקב).
- **טקסט:** רק טקסט שכתוב בתוכנית נכנס ל-DXF. שם חדר מסמל — `"written": false`, בכלי בלבד.
- **סריקה נטויה:** `sheet.py crop` מיישר סטייה של 0.2°–5° (`deskew_deg` ב-`F/floor.json`). בבדיקת הפתחים (`open_<edge>.png`) הקו האדום = קיר המודל; סוטה מקיר התמונה → הערה ללקוח, לא תיקון הפתח.
- **דלת הזזה חיצונית:** סוג `"slide"` ב-`door_ext` (`prompts/read-openings.md`).

## מצב בדיקה (`job.test`) — בדיקת קבלה קצרה
הלקוח (או המפתח) כותב "plan2cad בדיקה" / "plan2cad test" → עבודה רגילה לכל דבר (הפעלה, פרסום, מסד, דרייב, התעוררויות, בדיקת סיום), עם שלושה הבדלים:
1. בכתיבה הראשונה של `plan2cad/job` (הפעלה, סעיף 5) גם `test:true`, ו-`title` של הארטיפקט `plan2cad בדיקה <job id>`. הכלי מציג פס צהוב עם הצעד הבא ומסמן את הכפתור.
2. **אין סוכן משנה ואין קריאת תמונה.** במקום הסוכן — פקודה אחת בסשן הראשי, עם אותן אפשרויות שהיו עוברות לסקריפט הרגיל, וקובץ התוצאה נכתב למסד בדרך הרגילה:
   - `source` → `python ${CLAUDE_PLUGIN_ROOT}/engine/testmode.py sheet J <cmd_id>` (הקובץ שהועלה לא נקרא; תוכנית אחת).
   - שלב 0 של קומה → `sheet.py crop J <plan id>`, ואז `python …/engine/testmode.py outline F <cmd_id> --job-id=<job id> [--prev=… --answer=… --chat-summary=… --approve]` (בלי `frame_bg`). התוכנית: שני חדרים, והמידה הכוללת (1264) לא מתאימה לשרשרת (1242) → שאלה `T:0`. תשובת הלקוח בתיבה "1242" → `--answer=T:0=T:0=1242 --chat-summary="המידה הכוללת 1242 לפי הלקוח"`.
   - שלב השרטוט (כל פקודה של קטגוריה) → `python …/engine/testmode.py run F <cmd_id> --job-id=<job id> [--cat=<category>] [האפשרויות של stage_run]`: השלב של הפקודה, ועם המתג דלוק במסד — כל הקטגוריות הפתוחות, בסבב אחד, וקובץ `work_dxf` אחד להעלאה. בשלב ההערות: `--cat=<category> --from-note --result=…`. `door_int` נשאל ב-`--clarify` ו-`stairs` מקבל הערת "לבדיקה" — בטייס הם לא עוצרים. לא כותבים לולאה משלך.
   - שכבות — כרגיל.
3. בסוף (`layersStatus:"applied"`): קריאה חוזרת (עם `out_dir`, או `as_file` ואז `dbsave.py`), ואז `python …/engine/testcheck.py J/db/<cmd_id>` → טבלת ✓/✕ — מדביקים אותה בצ'אט כפי שהיא.
התסריט שהפס מוביל (13 צעדים, כחצי דקה של לחיצות): העלאה → "מאשר" (מתג כבוי) → תשובה "1242" בתיבה → "מאשר" לשלב 0 → הדלקת המתג → "בסדר" בהערות על קירות חוץ → ריצת טייס עד שלב ההערות → הערה "לספור שוב את הכיורים" + "תקן הערות לשלב" → "מאשר · המשך לשכבות" → "העבר לשכבות וסיים".

## בדיקת קבלה
`examples/run3/`: `rooms.py` על `chains.json` + `corr.json` → זהה ל-`rooms.json` (8 חללים). רץ ב-`tests/test_engine.py::test_run3_rooms`.
