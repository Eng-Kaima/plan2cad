# plan2cad

**מתמונת תוכנית אדריכלית לשרטוט DXF מדויק — לפי שרשראות המידה הכתובות.**
מאת kaima.md · רישיון Apache-2.0 (ר' `NOTICE`)

צילום או סריקה של תוכנית → שלב 0 (שרשראות מידה, קונטור, חללים) → 15 קטגוריות שרטוט (קירות חוץ, רצפה ומרפסות, עמודים, חלונות, דלתות חוץ, קיר במבט, מחיצות, דלתות פנים, מדרגות, כלים סניטריים, ריהוט, מטבח, מידות, טקסטים, חתכים) → `DXF` בשכבות AIA. כל שלב מאושר בכלי אינטראקטיבי, והשרטוט מסונכרן עם אוטוקד דרך קובץ בדרייב.

## דרישות
- Claude עם Claude Code (סשן ענן).
- מחבר **Google Drive** מחובר ב-claude.ai, ו-Google Drive לדסקטופ במחשב (לפתיחה באוטוקד). Dropbox ו-OneDrive — לא נתמכים: מחבר Dropbox יוצר רק קובץ טקסט שתוכנו נכתב בתוך הבקשה (אין העלאת קובץ), ומחבר Microsoft 365 קורא בלבד.
- אוטוקד (גם LT) — לשלב העריכה בלבד.

## התקנה (פעם אחת)
ב-claude.ai או באפליקציית Claude, בלי שורות קוד:
1. נכנסים אל **Customize > Plugins** (הכתובת: [claude.ai/customize/plugins](https://claude.ai/customize/plugins)).
2. לוחצים **Add**, אחריו **Add marketplace**, ומזינים: `Eng-Kaima/plan2cad`
3. בוחרים את **plan2cad** ברשימה ולוחצים **Add**.
4. פותחים סשן **חדש** — הפלאגין נטען בסשנים שנפתחים אחרי ההתקנה.

ההתקנה היא בחשבון, ולכן היא זו שמשרתת סשן ענן. אין קישור או פרומפט שמתקין פלאגין: תמיד לוחצים **Add**.

<details><summary>Claude Code בטרמינל (למפתחים)</summary>

```
claude plugin marketplace add Eng-Kaima/plan2cad
claude plugin install plan2cad@kaima-md
```
בתוך סשן: `/plugin marketplace add Eng-Kaima/plan2cad` ואז `/plugin install plan2cad@kaima-md`. התקנה במחשב אינה זמינה בסשן ענן.
</details>

מדריך מלא: [`docs/guide.md`](docs/guide.md).

## שימוש
1. פתח סשן ענן וכתוב `plan2cad`.
2. פתח את הקישור לכלי — מכאן עובדים רק בכלי (גם מהנייד).
3. העלה תמונה, אשר את שלב 0 ואת הקטגוריות.
4. במחשב: פתח באוטוקד את הקובץ שהכלי מציג (`...\plan2cad\<עבודה>\work_vN.dxf`), ערוך, שמור כ-DXF ולחץ "ערכתי באוטוקד".

## מבנה
| תיקייה | תוכן |
|---|---|
| `skills/plan2cad/` | ההוראות לסשן |
| `engine/` | המנוע (Python) |
| `store/` | שכבת האחסון (גרסאות קבצים בדרייב) |
| `ui/` | תבנית הכלי |
| `prompts/` | פרומפטים וכללי שרטוט |
| `examples/run3/` | דוגמה ובדיקת קבלה |
| `tests/` | `python tests/test_engine.py`, `python tests/test_store.py`; למפתחים — בדיקות הכלי בדפדפן: `node tests/ui/run.js` (Playwright) |
