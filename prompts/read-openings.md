# קריאת פתחים בקירות חוץ (חלונות, דלתות חוץ)

אחרי שלב 0 מאושר (`rooms.json`, `corr.json` קיימים):
```
python engine/read_plan.py edges <job>      # edges.json + crops/edge_<i>.png — חיתוך לכל קיר חוץ, רשת בפיקסלים של work.jpg
```
לכל `edge_<i>.png` (Read) — מצא את כל הפתחים בקיר הזה בלבד.

## מה לחפש
- **חלון**: הקיר נקטע, ובמקומו קווים דקים מקבילים (זכוכית/מסגרת) בעובי הקיר.
- **דלת חוץ**: הקיר נקטע + כנף (קו) וקשת. פתח ליציאה למרפסת = **דלת**, גם בלי קשת.
- קיר נקטע **בלי קווי זכוכית** בכניסה למבנה (למבואה, הול, חדר מדרגות, מסדרון) = **דלת**, גם בלי כנף וקשת — כלל: בכניסה יש דלת גם אם הסמל חסר. `conf: "likely"`, `note: "סמל חסר"`.
- **רוחב כתוב** ליד הפתח או בשרשרת המידות שעוברת לאורך הקיר (למשל 1.40, 0.90) → `width_cm`. אין כתוב → `width_cm: null` (יימדד מהתמונה ויסומן ללקוח).
- לא ממציאים: אין סימן פתח בתמונה → אין פתח.

## מה לקרוא לכל פתח
- `a_px`, `b_px` — שתי הלחיים (קצוות הפתח) על **קו החוץ** של הקיר, בפיקסלים של work.jpg (לפי הרשת).
- דלת: `hinge` — הצד של הציר: `"start"` אם הציר ליד `a` של הקיר (ר' `edges.json`: `a` → `b`), אחרת `"end"`; `swing`: `"in"` (ברירת מחדל) / `"out"`.
- `conf` ok|likely|x, `note` קצר.

## פלט — `<job>/openings.json`
```json
[{"edge": 3, "type": "window", "a_px": [287, 788], "b_px": [361, 788], "width_cm": 140, "conf": "ok"},
 {"edge": 0, "type": "door", "a_px": [330, 522], "b_px": [376, 522], "width_cm": 90, "hinge": "start", "swing": "in", "conf": "likely", "note": "רוחב לא קריא"}]
```
ואז:
```
python engine/read_plan.py openings <job>   # → openings_cm.json (מיקום לאורך הקיר בס"מ; הרוחב הכתוב קובע, המרכז מהתמונה)
python engine/skeleton_stage.py <job>/rooms.json <job>/draw <job_id> --openings=<job>/openings_cm.json
```
## בדיקה חזותית
`python engine/read_plan.py overlay <job>` לא מצייר פתחים — פתח את `draw/work.dxf` דרך `engine/render.py` אם קיים, או השווה את `openings_cm.json` לחיתוכים: כל פתח בתמונה → יש לו שורה; אין שורה בלי פתח. פתח ש-`skeleton_stage` דיווח "לא שורטט" → בדוק את הקיר (קונטור/חלל חסר).
