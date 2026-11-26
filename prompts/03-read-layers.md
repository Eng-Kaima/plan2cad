# שלב 7 — קריאת שכבות מקובץ DWG של לקוח (אוטוקד 2026 מלא, COM)

עבודה ב-`C:\kaima_test`. אל תשתמש ב-autocad-mcp. אל תשמור שום קובץ DWG.

1. `git fetch origin ccr-80c5bf6a-5ppw5e` ב-repo `Eng-Kaima/kaima-system`, והעתק ל-`C:\kaima_test`:
   - `pilot/plan2cad/kaima_test/t7_layers.py`
   - `pilot/plan2cad/stage7/input/client_sample.dwg`
2. `py -m pip install pywin32` (אם חסר).
3. `py t7_layers.py C:\kaima_test\client_sample.dwg C:\kaima_test\out\client_layers.json`
   - הקובץ נפתח לקריאה בלבד ונסגר בלי שמירה. אם אוטוקד היה סגור — הסקריפט פותח וסוגר אותו.
   - שגיאה → דווח את השגיאה המלאה. ייתכן שהשם בעברית — אם Open נכשל, העתק לשם `client_sample.dwg` (כבר כך) ונסה שוב.
4. בדוק: מספר השכבות > 0; לפחות שכבה אחת עם `n_entities` > 0.
5. דחוף את `client_layers.json` ל-`pilot/plan2cad/stage7/client_layers.json` בענף `ccr-80c5bf6a-5ppw5e` (commit + push).
6. בסיום — פתח מחדש את משימת `[גאולה]` שמוזכרת בתיאור המשימה (סעיף `בסיום`), וסגור את משימת `[המוח]`.
