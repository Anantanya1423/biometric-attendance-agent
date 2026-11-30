"""
Biometric Attendance - Agentic AI Assistant (prototype)
Coordinator + Query Agent + Anomaly Detector + Notifier Agent, RAG over policy docs.
Runs offline with the standard library. If ANTHROPIC_API_KEY is set and the
`anthropic` package is installed, answers are phrased by an LLM (grounded on
the retrieved policy + DB facts); otherwise a template answer is used.
"""
import math, os, re, random, sqlite3, json
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

DB = "attendance.db"
MIN_PCT = 75.0
WARN_BAND = 5.0

# ----------------------------------------------------------------- database
def connect():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; return c

def init_db(n_students=120, days=60, seed=7):
    if os.path.exists(DB): os.remove(DB)
    random.seed(seed); c = connect()
    c.executescript("""
    CREATE TABLE students(id TEXT PRIMARY KEY, email TEXT, phone TEXT);
    CREATE TABLE attendance(id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT,
        day TEXT, punch_in TEXT, punch_out TEXT, device_id TEXT, status TEXT);
    CREATE TABLE audit_log(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, actor TEXT, action TEXT, detail TEXT);
    CREATE TABLE change_requests(id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT, day TEXT,
        new_status TEXT, reason TEXT, requested_by TEXT, state TEXT DEFAULT 'PENDING');
    CREATE TABLE outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, channel TEXT, to_addr TEXT, message TEXT);
    """)
    start = date.today() - timedelta(days=days)
    for i in range(1, n_students + 1):
        sid = f"S{i:03d}"   # anonymised ID
        c.execute("INSERT INTO students VALUES(?,?,?)", (sid, f"{sid.lower()}@college.test", f"+91-90000{i:05d}"))
        p = random.choice([0.95, 0.9, 0.85, 0.8, 0.77, 0.72, 0.6])  # student's attendance tendency
        for d in range(days):
            day = start + timedelta(days=d)
            if day.weekday() >= 5: continue
            dev = f"DEV{(i % 3) + 1}"
            if random.random() < p:
                pin = datetime.combine(day, datetime.min.time()) + timedelta(hours=9, minutes=random.randint(0, 25), seconds=random.randint(0, 59))
                pout = pin + timedelta(hours=7)
                if random.random() < 0.02: pout = None            # missing punch-out
                c.execute("INSERT INTO attendance(student_id,day,punch_in,punch_out,device_id,status) VALUES(?,?,?,?,?,?)",
                          (sid, str(day), pin.isoformat(), pout.isoformat() if pout else None, dev, "PRESENT"))
            else:
                c.execute("INSERT INTO attendance(student_id,day,status) VALUES(?,?,'ABSENT')", (sid, str(day)))
    # inject a proxy-punch pattern: S010 and S011 punch within 1 sec on same device, 4 days
    rows = c.execute("SELECT day FROM attendance WHERE student_id='S010' AND status='PRESENT' LIMIT 4").fetchall()
    for r in rows:
        t = f"{r['day']}T09:05:30"
        for s in ("S010", "S011"):
            c.execute("DELETE FROM attendance WHERE student_id=? AND day=?", (s, r["day"]))
            c.execute("INSERT INTO attendance(student_id,day,punch_in,punch_out,device_id,status) VALUES(?,?,?,?,?,'PRESENT')",
                      (s, r["day"], t, f"{r['day']}T16:05:30", "DEV1"))
    # inject a device failure: DEV3 has no punches on one day
    bad = (start + timedelta(days=20)); 
    while bad.weekday() >= 5: bad += timedelta(days=1)
    c.execute("UPDATE attendance SET status='ABSENT', punch_in=NULL, punch_out=NULL WHERE device_id='DEV3' AND day=?", (str(bad),))
    c.commit(); c.close()

def audit(c, actor, action, detail):
    c.execute("INSERT INTO audit_log(ts,actor,action,detail) VALUES(?,?,?,?)",
              (datetime.now().isoformat(timespec="seconds"), actor, action, detail))

# ----------------------------------------------------------------- RAG
def tok(t): return re.findall(r"[a-z0-9%]+", t.lower())

class PolicyRetriever:
    """Tiny TF-IDF retriever (swap for FAISS/Chroma + embeddings in production)."""
    def __init__(self, path="policy.txt"):
        raw = open(path, encoding="utf-8").read()
        self.chunks = [s.strip() for s in re.split(r"\n(?=## )", raw) if s.strip()]
        self.docs = [Counter(tok(ch)) for ch in self.chunks]
        n = len(self.docs); df = Counter(w for d in self.docs for w in d)
        self.idf = {w: math.log((n + 1) / (df[w] + 0.5)) for w in df}
    def search(self, q, k=2):
        qv = Counter(tok(q)); scores = []
        for ch, d in zip(self.chunks, self.docs):
            dot = sum(qv[w] * d[w] * self.idf.get(w, 0) ** 2 for w in qv)
            nd = math.sqrt(sum((d[w] * self.idf[w]) ** 2 for w in d)) or 1
            scores.append((dot / nd, ch))
        return [ch for s, ch in sorted(scores, reverse=True)[:k] if s > 0]

# ----------------------------------------------------------------- optional LLM
def llm_phrase(question, facts, policy):
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key: return None
    try:
        import anthropic
        r = anthropic.Anthropic(api_key=key).messages.create(
            model=os.getenv("LLM_MODEL", "claude-sonnet-4-6"), max_tokens=400,
            system="You are a college attendance assistant. Answer ONLY from the FACTS and POLICY given. "
                   "Be brief and friendly. If the info is missing, say so.",
            messages=[{"role": "user", "content": f"FACTS:\n{facts}\n\nPOLICY:\n{policy}\n\nQUESTION: {question}"}])
        return r.content[0].text
    except Exception:
        return None

# ----------------------------------------------------------------- stats helper
def stats(c, sid):
    r = c.execute("SELECT COUNT(*) t, SUM(status='PRESENT') p FROM attendance WHERE student_id=?", (sid,)).fetchone()
    t, p = r["t"], r["p"] or 0
    return t, p, (100 * p / t if t else 0.0)

# ----------------------------------------------------------------- agents
class QueryAgent:
    def __init__(self, rag): self.rag = rag
    def answer(self, c, sid, question):
        t, p, pct = stats(c, sid)
        q = question.lower()
        facts = [f"Student {sid}: attended {p} of {t} sessions = {pct:.1f}% (minimum {MIN_PCT:.0f}%)."]
        if pct >= MIN_PCT:
            can_skip = int(p / (MIN_PCT / 100) - t)
            facts.append(f"They can miss about {max(can_skip,0)} more sessions and stay at/above {MIN_PCT:.0f}%.")
        else:
            need = math.ceil((MIN_PCT / 100 * t - p) / (1 - MIN_PCT / 100))
            facts.append(f"They need about {need} consecutive present sessions to reach {MIN_PCT:.0f}%.")
        policy = "\n\n".join(self.rag.search(question)) or "No matching policy found."
        facts = "\n".join(facts)
        # only attach policy text if the question looks policy-related or student is short
        use_policy = any(w in q for w in ["policy","rule","condon","medical","proxy","device","correct","alert","eligible","exam","why"]) or pct < MIN_PCT
        out = llm_phrase(question, facts, policy)
        if out: return out
        return facts + (f"\n\nRelevant policy:\n{policy}" if use_policy else "")

class AnomalyDetector:
    def scan(self, c):
        found = []
        for r in c.execute("SELECT student_id, day FROM attendance WHERE status='PRESENT' AND punch_out IS NULL"):
            found.append(("MISSING_PUNCH", r["student_id"], r["day"], "punch-out missing"))
        # proxy: >=2 students on same device within 2 seconds, on >=3 different days for same pair
        pair_days = defaultdict(set)
        rows = c.execute("SELECT student_id, day, device_id, punch_in FROM attendance WHERE punch_in IS NOT NULL ORDER BY device_id, punch_in").fetchall()
        for a, b in zip(rows, rows[1:]):
            if a["device_id"] == b["device_id"] and a["student_id"] != b["student_id"]:
                dt = abs((datetime.fromisoformat(b["punch_in"]) - datetime.fromisoformat(a["punch_in"])).total_seconds())
                if dt <= 2: pair_days[tuple(sorted((a["student_id"], b["student_id"])))].add(a["day"])
        for pair, days in pair_days.items():
            if len(days) >= 3:
                found.append(("PROXY_SUSPECT", "/".join(pair), f"{len(days)} days", "near-simultaneous punches on same device"))
        # device failure: device with zero punches on a day others had many
        per = defaultdict(lambda: defaultdict(int))
        for r in c.execute("SELECT device_id, day, COUNT(punch_in) n FROM attendance WHERE device_id IS NOT NULL GROUP BY device_id, day"):
            per[r["day"]][r["device_id"]] = r["n"]
        for day, devs in per.items():
            for dev, n in devs.items():
                if n == 0 and max(devs.values()) > 10:
                    found.append(("DEVICE_FAILURE", dev, day, "no punches recorded while other devices were active"))
        return found

class NotifierAgent:
    def send(self, c, sid, msg, channel="email"):
        s = c.execute("SELECT email, phone FROM students WHERE id=?", (sid,)).fetchone()
        to = s["email"] if channel == "email" else s["phone"]
        c.execute("INSERT INTO outbox(ts,channel,to_addr,message) VALUES(?,?,?,?)",
                  (datetime.now().isoformat(timespec="seconds"), channel, to, msg))  # replace with SMTP/SMS API
        audit(c, "notifier", "SEND", f"{channel} to {sid}")
    def run_alerts(self, c):
        n = 0
        for s in c.execute("SELECT id FROM students").fetchall():
            t, p, pct = stats(c, s["id"])
            if pct < MIN_PCT:
                self.send(c, s["id"], f"ALERT: your attendance is {pct:.1f}%, below the {MIN_PCT:.0f}% minimum.", "sms"); n += 1
            elif pct < MIN_PCT + WARN_BAND:
                self.send(c, s["id"], f"Warning: attendance is {pct:.1f}%, close to the {MIN_PCT:.0f}% minimum.", "email"); n += 1
        return n

# ----------------------------------------------------------------- coordinator
class Coordinator:
    ROLES = {"student", "staff", "admin"}
    def __init__(self):
        self.rag, self.anom, self.notif = PolicyRetriever(), AnomalyDetector(), NotifierAgent()
        self.query = QueryAgent(self.rag)
    def handle(self, role, user_id, text):
        c = connect(); t = text.lower().strip(); audit(c, f"{role}:{user_id}", "REQUEST", text[:200])
        try:
            if "scan" in t or "anomal" in t or "irregular" in t:
                if role == "student": return "Access denied: only staff/admin can run anomaly scans."
                res = self.anom.scan(c); audit(c, "anomaly", "SCAN", f"{len(res)} findings")
                return "\n".join(f"[{k}] {w} ({d}) - {m}" for k, w, d, m in res) or "No anomalies found."
            if "send alert" in t or "notify" in t:
                if role == "student": return "Access denied."
                return f"{self.notif.run_alerts(c)} alerts queued."
            m = re.match(r"request change (S\d+) (\d{4}-\d{2}-\d{2}) (present|absent) (.+)", text, re.I)
            if m:
                if role == "student": return "Access denied."
                c.execute("INSERT INTO change_requests(student_id,day,new_status,reason,requested_by) VALUES(?,?,?,?,?)",
                          (m[1].upper(), m[2], m[3].upper(), m[4], user_id))
                return "Change request saved as PENDING. An administrator must approve it."
            m = re.match(r"approve (\d+)", t)
            if m:
                if role != "admin": return "Access denied: administrator approval required."
                r = c.execute("SELECT * FROM change_requests WHERE id=? AND state='PENDING'", (m[1],)).fetchone()
                if not r: return "No such pending request."
                c.execute("UPDATE attendance SET status=? WHERE student_id=? AND day=?", (r["new_status"], r["student_id"], r["day"]))
                c.execute("UPDATE change_requests SET state='APPROVED' WHERE id=?", (r["id"],))
                audit(c, f"admin:{user_id}", "APPROVE_CHANGE", json.dumps(dict(r))); return "Approved and applied."
            # default: Query Agent
            sid = user_id if role == "student" else (re.search(r"S\d{3}", text.upper()) or [None])[0]
            if role != "student" and not sid: return "Please mention a student ID, e.g. S005."
            return self.query.answer(c, sid, text)
        finally:
            c.commit(); c.close()

# ----------------------------------------------------------------- CLI
if __name__ == "__main__":
    import sys
    if not os.path.exists(DB) or "--reset" in sys.argv: init_db()
    co = Coordinator()
    print("Biometric Attendance Agent. Login as: student S001 | staff T1 | admin A1 (type 'quit' to exit)")
    role, uid = input("role user_id> ").split()
    while True:
        q = input(f"{role}:{uid}> ")
        if q.strip() == "quit": break
        print(co.handle(role, uid, q), "\n")
