# מדריך הפעלה – collector

מערכת לאיסוף נתונים שרצה לבד לאורך זמן: מטפלת ב-Timeouts, מנסה שוב כשיש תקלה, בודקת שהנתונים תקינים ומסמנת חריגות.

המדריך מראה איך להריץ את הפרויקט ולראות כל יכולת בפעולה, בעזרת מקור נתונים מדומה שמייצר תקלות בכוונה.

---

## 1. מה צריך להתקין

**שום דבר.** צריך רק Python בגרסה 3.8 ומעלה (כבר מותקן במחשב הזה). אין ספריות חיצוניות ואין `pip install`.

כדי לבדוק, פותחים טרמינל (PowerShell) ומריצים:

```
python --version
```

צריך להופיע `Python 3.8` או גרסה חדשה יותר.

> **חשוב:** את כל הפקודות במדריך מריצים מתוך תיקיית הפרויקט:
> ```
> cd C:\Users\Cyber_Magshimim\Desktop\project
> ```

---

## 2. בדיקה שהכול עובד (כ-5 שניות)

```
python -m unittest discover -s tests -t .
```

בסוף צריך להופיע:

```
Ran 16 tests ...
OK
```

באמצע יופיעו הודעות אזהרה ושגיאות. **זה תקין**: הבדיקות יוצרות תקלות בכוונה כדי לוודא שהמערכת מטפלת בהן.

---

## 3. ההדגמה הראשית: 15 סבבי איסוף (כ-30 שניות)

```
python -m collector run -c config.example.json --loop --interval 1 --max-cycles 15
```

מה הפקודה עושה: מריצה 15 סבבי איסוף, סבב בכל שנייה. מקור הנתונים המדומה מתוכנת לייצר תקלות:

- נכשל ב-30% מהניסיונות
- נתקע ב-10% מהניסיונות
- מחזיר מחירים קיצוניים ב-5% מהרשומות
- מחזיר רשומות פגומות ב-5% מהרשומות

### מה לחפש בפלט

| מה רואים בפלט | מה זה אומר |
|---|---|
| `attempt 1 ok (20 records)` | האיסוף הצליח בניסיון הראשון |
| `attempt 1: RetryableError: simulated transient failure` | תקלה זמנית, אז המערכת תנסה שוב |
| `retrying in 0.7s` | המתנה לפני הניסיון הבא. זמן ההמתנה גדל מניסיון לניסיון |
| `attempt 3 timeout: exceeded 5.0s` | **Timeout:** הניסיון נתקע, ואחרי 5 שניות המערכת הרגה אותו והמשיכה |
| `ANOMALY invalid_record/medium ... price: -1 < min 0` | **אימות:** רשומה עם ערך לא חוקי |
| `ANOMALY invalid_record/medium ... expected number, got 'n/a'` | **אימות:** סוג נתון שגוי |
| `ANOMALY outlier/high ... price=462.49 (robust z=84.7)` | **חריגה:** מחיר רחוק מאוד מההיסטוריה של אותו פריט |
| `cycle 4 done ...: {'prices-demo': 'ok'}` | סיכום הסבב |

> **שימו לב:** זיהוי חריגות (`outlier`) מתחיל רק מהסבב ה-11. המערכת צריכה קודם 10 סבבים של היסטוריה כדי לדעת מה "רגיל". אם לא הופיעה חריגה, מריצים את הפקודה שוב. ההיסטוריה נשמרת, אז הפעם יהיו יותר סבבים לבדוק.

כיוון שהתקלות אקראיות, כל הרצה נראית קצת אחרת.

---

## 4. דוח מסכם

```
python -m collector report -c config.example.json --hours 1
```

הדוח מציג:

- **Runs:** כמה סבבים רצו, באיזה סטטוס הם הסתיימו, כמה ניסיונות נדרשו בסך הכול וכמה רשומות נאספו.
- **Latest anomalies:** 50 החריגות האחרונות, עם רמת חומרה (`high` או `medium`).

אם מספר הניסיונות (attempts) גדול ממספר הסבבים (runs), סימן שהיו תקלות ושהמערכת התאוששה מהן לבד.

כל ההתראות נשמרות גם בקובץ `alerts.jsonl`, שורה אחת לכל התראה. אפשר לפתוח אותו בכל עורך טקסט.

---

## 5. הדגמת "מפסק" (Circuit Breaker), כ-5 שניות

כשמקור נתונים מושבת לגמרי, אין טעם לנסות אותו שוב ושוב. ההדגמה הזו משתמשת במקור שתמיד נכשל:

```
python -m collector run -c config.breaker-demo.json --loop --interval 1 --max-cycles 4
```

מה יקרה:

| סבב | מה קורה |
|---|---|
| 1 | 3 ניסיונות, כולם נכשלים, ונוצרת התראת `collection_failed` |
| 2 | אותו דבר |
| 3 | `circuit breaker open, skipping`: המערכת מדלגת על המקור בלי לנסות בכלל |
| 4 | עדיין מדלגת |

המפסק נשאר פתוח 10 דקות (`cooldown`), ואחר כך המערכת מנסה את המקור שוב.

---

## 6. ריצה ארוכה ללא השגחה

זה מצב העבודה האמיתי. הפקודה רצה בלי הגבלה, עם סבב כל 5 דקות:

```
python -m collector run -c config.example.json --loop --interval 300
```

- **עצירה:** לוחצים `Ctrl+C`. המערכת מסיימת את הסבב הנוכחי ויוצאת בצורה מסודרת, בלי לאבד נתונים.
- **יומן:** הכול נרשם גם לקובץ `collector.log`. הקובץ מתחלף אוטומטית כשהוא מגיע ל-5MB, ולכן לא ימלא את הדיסק.
- **הרצה מתוזמנת:** אפשר במקום זה להריץ סבב בודד (בלי `--loop`) דרך Windows Task Scheduler. אם משהו נכשל, הפקודה מחזירה קוד יציאה 1.

---

## 7. איפוס, כדי להתחיל הדגמה מחדש

מוחקים את הקבצים שההרצות יצרו (ב-PowerShell):

```
Remove-Item collector.db*, collector.log*, alerts.jsonl, breaker-demo.db*, breaker-demo.log* -ErrorAction SilentlyContinue
```

הקוד עצמו לא נפגע. ההרצה הבאה פשוט תתחיל בלי היסטוריה.

---

## 8. לשחק עם ההגדרות

כל ההתנהגות נקבעת בקובץ `config.example.json`, בלי לגעת בקוד. כמה ניסויים מומלצים:

| מה משנים | תוצאה צפויה |
|---|---|
| `"fail_rate": 0.8` | הרבה יותר ניסיונות חוזרים, וחלק מהסבבים ייכשלו לגמרי |
| `"hang_rate": 0.5` | הרבה הודעות `timeout` |
| `"timeout": 2` | ניסיונות שנתקעו ייהרגו מהר יותר |
| `"max_attempts": 1` | בלי ניסיונות חוזרים: כל תקלה תכשיל את הסבב |
| `"outlier_rate": 0.3` | הרבה יותר התראות `outlier` |
| `"min_records": 25` | כל סבב יסומן `invalid`, כי המקור מחזיר רק 20 רשומות |
| `"z_threshold": 6` | פחות התראות חריגה, ורק על חריגות קיצוניות |

> **טיפ:** אחרי שינוי בהגדרות כדאי לבצע איפוס (סעיף 7), כדי שההיסטוריה הישנה לא תשפיע על התוצאות.

---

## 9. איפה זה קורה בקוד

| יכולת | קובץ |
|---|---|
| Timeout: כל ניסיון רץ בתהליך נפרד, שנהרג אם הוא חורג מהזמן | `collector/runner.py`, הפונקציה `run_with_timeout` |
| ניסיונות חוזרים והמתנה הולכת וגדלה | `collector/runner.py`, הפונקציות `run_job` ו-`backoff_delay` |
| אימות הנתונים | `collector/validate.py` |
| זיהוי חריגות | `collector/anomaly.py`, הפונקציה `robust_z` |
| מפסק, וחיבור כל השלבים יחד | `collector/pipeline.py` |
| שמירה במסד נתונים (SQLite) | `collector/store.py` |
| פקודות, ריצה בלולאה ועצירה מסודרת | `collector/__main__.py` |
| מקורות נתונים, כולל המקור המדומה | `collector/sources.py` |

לחיבור מקור נתונים אמיתי: ב-`config.example.json` יש משימה בשם `github-status` שמושכת נתונים מ-API אמיתי. מפעילים אותה על ידי שינוי `"enabled": false` ל-`true`. הפעם כבר צריך חיבור לאינטרנט.

---

## 10. הצצה לקוד: איך זה עובד מבפנים

חמשת קטעי הקוד הבאים הם הלב של המערכת. כל קטע לקוח מהקוד האמיתי של הפרויקט; בחלק מהם הורדו שורות לוג כדי שיהיה קל יותר לקרוא.

### א. Timeout: איך הורגים ניסיון שנתקע

קובץ: `collector/runner.py`, הפונקציה `run_with_timeout`

```python
out = mp.Queue()
proc = mp.Process(target=_child, args=(source_name, params, out), daemon=True)
proc.start()
deadline = time.monotonic() + timeout
try:
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AttemptTimeout("exceeded %.1fs" % timeout)
        try:
            msg = out.get(timeout=min(0.25, remaining))
            break
        except queue.Empty:
            if not proc.is_alive() and out.empty():
                raise AttemptFailed("worker died (exit code %s)" % proc.exitcode, True)
finally:
    if proc.is_alive():
        proc.terminate()
    proc.join(5)
```

**הסבר:**

- **תהליך נפרד:** `mp.Process` מריץ את איסוף הנתונים בתהליך נפרד של Python. אי אפשר לעצור Thread בכוח, אבל תהליך אפשר תמיד להרוג. לכן גם קוד שנתקע לגמרי לא יתקע את המערכת.
- **תור תוצאות:** `mp.Queue` הוא "צינור" שדרכו התהליך הנפרד שולח את התוצאה בחזרה.
- **מועד אחרון:** `deadline` הוא הרגע שבו נגמר הזמן. הלולאה בודקת את התור בפרוסות קטנות של רבע שנייה.
- **אם נגמר הזמן:** נזרקת שגיאת `AttemptTimeout`.
- **אם התהליך קרס:** כשהתהליך מת בלי לשלוח תוצאה, נזרקת שגיאה שמסומנת כזמנית (`True`), ולכן המערכת תנסה שוב.
- **ניקוי:** בלוק `finally` רץ תמיד, גם אחרי שגיאה. אם התהליך עדיין חי, `proc.terminate()` הורג אותו.

**בפלט רואים את זה כך:** `attempt 3 timeout: exceeded 5.0s`

### ב. ניסיונות חוזרים עם המתנה הולכת וגדלה

קובץ: `collector/runner.py`, הפונקציות `run_job` ו-`backoff_delay` (מקוצר)

```python
for attempt in range(1, max_attempts + 1):
    try:
        records = run_with_timeout(job["source"], job.get("params", {}), timeout)
        return {"status": "ok", "records": records, "attempts": attempt, "errors": errors}
    except AttemptTimeout as e:
        errors.append("attempt %d timeout: %s" % (attempt, e))
        retryable = True
    except AttemptFailed as e:
        errors.append("attempt %d: %s" % (attempt, e))
        retryable = e.retryable
    if not retryable:
        break
    if attempt < max_attempts:
        sleep(backoff_delay(attempt, base, cap))


def backoff_delay(attempt, base, cap):
    return random.uniform(0, min(cap, base * (2 ** (attempt - 1))))
```

**הסבר:**

- **הלולאה:** מנסה עד `max_attempts` פעמים. ברגע שניסיון מצליח, `return` יוצא מיד עם הנתונים.
- **רישום שגיאות:** כל שגיאה נרשמת ברשימה `errors`, כדי שבסוף יהיה ברור מה קרה בכל ניסיון.
- **שגיאה קבועה:** אם השגיאה לא זמנית (`retryable = False`), למשל כתובת שגויה, `break` עוצר מיד. אין טעם לנסות שוב.
- **הגבול גדל:** `2 ** (attempt - 1)` מכפיל את גבול ההמתנה בכל ניסיון: 1, 2, 4, 8… כפול `base`. כך שרת שמתקשה מקבל יותר זמן להתאושש.
- **תקרה:** `min(cap, ...)` מגביל את ההמתנה למקסימום.
- **מספר אקראי:** `random.uniform(0, ...)` בוחר זמן המתנה אקראי מתחת לגבול. כך, אם הרבה משימות נכשלות באותו רגע, הן לא ינסו שוב כולן ביחד.

**בפלט רואים את זה כך:** `retrying in 0.3s`, ואחר כך `0.6s`, ואחר כך `1.4s`

### ג. אימות רשומה

קובץ: `collector/validate.py`, הפונקציה `validate_record` (מקוצר)

```python
for name, rule in schema.get("fields", {}).items():
    value = record.get(name)
    if value is None:
        if rule.get("required"):
            issues.append("%s: missing" % name)
        continue
    expected = rule.get("type")
    if expected and not _TYPES[expected](value):
        issues.append("%s: expected %s, got %r" % (name, expected, value))
        continue
    if "min" in rule and value < rule["min"]:
        issues.append("%s: %r < min %r" % (name, value, rule["min"]))
```

**הסבר:**

- **החוקים באים מההגדרות:** הקוד עובר על כל שדה שמוגדר ב-`schema` בקובץ ההגדרות, למשל `"price": {"type": "number", "min": 0}`. החוקים לא כתובים בקוד עצמו, ולכן משנים אותם בלי לגעת בקוד.
- **בדיקות לפי הסדר:** קודם האם השדה קיים, אחר כך האם הסוג נכון, ואחר כך האם הערך בטווח.
- **בדיקת סוג נכשלה:** `continue` מדלג על שאר הבדיקות של השדה. אין טעם לבדוק אם `'n/a'` קטן מ-0.
- **התוצאה:** הפונקציה מחזירה רשימת בעיות. רשימה ריקה פירושה שהרשומה תקינה.

**בפלט רואים את זה כך:** `price: -1 < min 0`, `price: expected number, got 'n/a'`

### ד. זיהוי חריגות

קובץ: `collector/anomaly.py`, הפונקציה `robust_z`

```python
def robust_z(value, history, min_history=10):
    if len(history) < min_history:
        return None
    med = statistics.median(history)
    mad = statistics.median(abs(x - med) for x in history)
    if mad == 0:
        return None if value == med else float("inf")
    return 0.6745 * (value - med) / mad
```

**הסבר:**

- **השאלה:** הפונקציה מחשבת "כמה הערך הזה חריג" ביחס להיסטוריה של אותו פריט.
- **אין מספיק היסטוריה:** מחזירה `None` ולא מנחשת. בגלל זה חריגות מופיעות רק מהסבב ה-11.
- **חציון (median):** הערך האמצעי בהיסטוריה. משתמשים בו ולא בממוצע, כי חריגה ישנה אחת יכולה להזיז את הממוצע מאוד, אבל כמעט לא מזיזה את החציון.
- **פיזור (MAD):** הסטייה הטיפוסית מהחציון.
- **התוצאה:** המרחק מהחציון, חלקי הפיזור. הקבוע 0.6745 מתאים את הסולם לסולם הסטטיסטי המוכר (z-score).
- **מתי מסמנים:** תוצאה מעל 3.5 בערך מוחלט מסומנת כחריגה, ומעל 7 כחריגה חמורה (`high`).

**בפלט רואים את זה כך:** `price=462.49 (robust z=84.7)`. המחיר הרגיל הוא בערך 100, ולכן זו חריגה קיצונית.

### ה. המפסק (Circuit Breaker)

קובץ: `collector/pipeline.py`, הפונקציה `_breaker_open`

```python
def _breaker_open(self, job):
    cfg = job.get("circuit_breaker", {})
    threshold = cfg.get("failures", 5)
    cooldown = cfg.get("cooldown", 900)
    if self.store.consecutive_failures(job["name"]) < threshold:
        return False
    last = self.store.last_run_time(job["name"]) or 0
    return time.time() - last < cooldown
```

**הסבר:**

- **מתי בודקים:** לפני כל סבב, המערכת שואלת את מסד הנתונים כמה ריצות של המשימה נכשלו ברצף.
- **מעט כישלונות:** אם יש פחות כישלונות מהסף (ברירת המחדל: 5), המפסק סגור והמשימה רצה כרגיל.
- **הרבה כישלונות:** אם הגענו לסף, בודקים כמה זמן עבר מהריצה האחרונה. כל עוד לא עבר זמן הצינון (`cooldown`), המפסק פתוח והמשימה מדולגת.
- **אחרי הצינון:** המערכת מנסה שוב. אם המקור חזר לעבוד, הרצף נשבר והכול חוזר לשגרה.
- **למה במסד הנתונים:** המצב נשמר שם ולא בזיכרון, ולכן המפסק ממשיך לעבוד גם אחרי הפעלה מחדש של התוכנה.

**בפלט רואים את זה כך:** `circuit breaker open, skipping`

---

## 11. הבדיקות האוטומטיות: איך מוודאים שהכול עובד

הבדיקות נמצאות בקובץ `tests/test_collector.py`. הן כתובות עם `unittest`, ספריית הבדיקות שמגיעה עם Python. יש 16 בדיקות, מחולקות לקבוצות:

| קבוצה | מה בודקת |
|---|---|
| `TimeoutTests` | שניסיון תקוע נהרג, ששגיאה קבועה לא מסומנת לניסיון חוזר |
| `RetryTests` | ניסיונות חוזרים, ויתור אחרי המקסימום, תקרת זמן ההמתנה |
| `ValidationTests` | חוקי אימות לרשומה בודדת ולקבוצת רשומות |
| `AnomalyTests` | חישוב החריגה וזיהוי חריגת מחיר וחריגת כמות |
| `PipelineTests` | כל השלבים ביחד: חריגות, אימות, מפסק, עמידות לקריסה |

הרצת בדיקה אחת בלבד, עם פירוט:

```
python -m unittest tests.test_collector.TimeoutTests.test_hung_source_is_killed -v
```

### בדיקה 1: ניסיון שנתקע באמת נהרג

```python
def test_hung_source_is_killed(self):
    t0 = time.monotonic()
    with self.assertRaises(runner.AttemptTimeout):
        runner.run_with_timeout("mock_flaky", {"hang_rate": 1, "hang_seconds": 60}, timeout=2)
    self.assertLess(time.monotonic() - t0, 10)
```

**הסבר:**

- **המצב:** `hang_rate: 1` גורם למקור המדומה להיתקע תמיד, למשך 60 שניות.
- **הזמן המותר:** `timeout=2`, כלומר המערכת אמורה לוותר אחרי 2 שניות.
- **בדיקה ראשונה:** `assertRaises` דורש שתיזרק שגיאת `AttemptTimeout`. אם לא תיזרק, הבדיקה נכשלת.
- **בדיקה שנייה:** `assertLess(..., 10)` מוודא שכל העניין לקח פחות מ-10 שניות, ולא 60. כך מוכח שהתהליך התקוע באמת נהרג.
- **בדיקה אמיתית:** זו בדיקה "אמיתית": היא מריצה תהליך נפרד שנתקע באמת, בלי זיופים.

### בדיקה 2: ניסיונות חוזרים, עם זיוף (mock)

```python
def test_retries_then_succeeds(self):
    effects = [runner.AttemptTimeout("t"), runner.AttemptFailed("boom", True), [{"id": "a"}]]
    sleeps = []
    with mock.patch.object(runner, "run_with_timeout", side_effect=effects):
        res = runner.run_job(self.JOB, sleep=sleeps.append)
    self.assertEqual(res["status"], "ok")
    self.assertEqual(res["attempts"], 3)
    self.assertEqual(len(sleeps), 2)
```

**הסבר:**

- **הזיוף:** `mock.patch.object` מחליף זמנית את `run_with_timeout` בפונקציה מזויפת.
- **תסריט קבוע:** `side_effect=effects` קובע מה הזיוף יחזיר בכל קריאה. בפעם הראשונה Timeout, בפעם השנייה שגיאה זמנית, ובפעם השלישית נתונים. כך הבדיקה צפויה תמיד, ולא תלויה במזל.
- **בלי המתנה אמיתית:** במקום להמתין באמת, `sleep=sleeps.append` רק רושם כמה פעמים המערכת ביקשה להמתין. לכן הבדיקה רצה מיד.
- **מה מוודאים:** שהתוצאה הסופית `ok`, שנדרשו בדיוק 3 ניסיונות, ושהיו בדיוק 2 המתנות (בין ניסיון 1 ל-2, ובין 2 ל-3).

### בדיקה 3: זיהוי חריגה מתחיל רק אחרי שנבנתה היסטוריה

```python
def test_flags_outlier_after_history_builds(self):
    normal = [[{"id": "a", "price": 100 + i % 3}, {"id": "b", "price": 50}, {"id": "c", "price": 10}]
              for i in range(10)]
    spike = [{"id": "a", "price": 1000}, {"id": "b", "price": 50}, {"id": "c", "price": 10}]
    pipe, job = self.make(normal + [spike])
    for _ in range(10):
        self.assertEqual(pipe.run_job(job), "ok")
    self.assertEqual(self.anomalies(pipe), [])
    self.assertEqual(pipe.run_job(job), "ok")
    self.assertEqual(self.anomalies(pipe), ["outlier"])
```

**הסבר:**

- **הנתונים:** `normal` הם 10 סבבים רגילים, שבהם המחיר של פריט `a` הוא 100, 101 או 102. `spike` הוא סבב אחד שבו המחיר קופץ ל-1000.
- **הכנה:** `self.make(...)` היא פונקציית עזר. היא בונה מערכת עם מסד נתונים בזיכרון (`":memory:"`), כך שהבדיקה לא יוצרת קבצים, ומזייפת את מקור הנתונים כך שיחזיר את הסבבים האלה לפי הסדר.
- **שלב ראשון:** אחרי 10 סבבים רגילים, הבדיקה מוודאת **שאין אף התראה**. זו הוכחה שאין "אזעקות שווא".
- **שלב שני:** אחרי סבב הקפיצה, הבדיקה מוודאת **שיש בדיוק התראה אחת** מסוג `outlier`.

### בדיקה 4: המפסק נפתח אחרי כישלונות ברצף

```python
def test_circuit_breaker_opens(self):
    pipe, job = self.make(runner.AttemptTimeout("t") for _ in range(100))
    self.assertEqual(pipe.run_job(job), "failed")
    self.assertEqual(pipe.run_job(job), "failed")
    self.assertEqual(pipe.run_job(job), "skipped")
```

**הסבר:**

- **מקור שתמיד נכשל:** המקור המזויף מחזיר Timeout בכל ניסיון.
- **הגדרת המפסק:** ב-`make` הוא מוגדר להיפתח אחרי 2 כישלונות.
- **מה מוודאים:** שתי הריצות הראשונות נכשלות (`failed`). בריצה השלישית המערכת כבר לא מנסה בכלל, ומחזירה `skipped`.
- **קצר וברור:** ארבע שורות שמתארות בדיוק את ההתנהגות שרואים בהדגמה של סעיף 5.

> **למה חשוב שיהיו בדיקות?** כשמשנים קוד, מריצים את הבדיקות ומגלים מיד אם משהו נשבר. למשל, בזמן הפיתוח הבדיקות עזרו לתפוס באג שגרם להתראות כמות שגויות, והבדיקה `test_invalid_records_do_not_trigger_volume_alert` נכתבה כדי שהוא לא יחזור.
