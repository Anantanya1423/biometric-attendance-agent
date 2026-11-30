import os, sys, unittest
BACKEND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend")
sys.path.insert(0, BACKEND); os.chdir(BACKEND)
from attendance_agent import init_db, connect, Coordinator, AnomalyDetector

class AgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db(); cls.co = Coordinator()

    def test_student_gets_own_percentage(self):
        out = self.co.handle("student", "S005", "What is my attendance?")
        self.assertIn("S005", out); self.assertIn("%", out)

    def test_condonation_question_retrieves_policy(self):
        out = self.co.handle("student", "S005", "What is the condonation policy?")
        self.assertIn("medical", out.lower())

    def test_student_cannot_scan_or_alert(self):
        self.assertIn("denied", self.co.handle("student", "S005", "run anomaly scan").lower())
        self.assertIn("denied", self.co.handle("student", "S005", "send alerts").lower())

    def test_detects_planted_proxy_and_device_failure(self):
        kinds = {k for k, *_ in AnomalyDetector().scan(connect())}
        self.assertIn("PROXY_SUSPECT", kinds); self.assertIn("DEVICE_FAILURE", kinds)

    def test_change_needs_admin_approval(self):
        c = connect(); day = c.execute("SELECT day FROM attendance WHERE student_id='S012' AND status='ABSENT' LIMIT 1").fetchone()["day"]; c.close()
        self.co.handle("staff", "T1", f"request change S012 {day} present device failure")
        self.assertIn("denied", self.co.handle("staff", "T1", "approve 1").lower())
        self.assertIn("Approved", self.co.handle("admin", "A1", "approve 1"))
        c = connect(); st = c.execute("SELECT status FROM attendance WHERE student_id='S012' AND day=?", (day,)).fetchone()["status"]; c.close()
        self.assertEqual(st, "PRESENT")

    def test_alerts_logged_in_audit(self):
        self.co.handle("staff", "T1", "send alerts")
        c = connect(); n = c.execute("SELECT COUNT(*) FROM audit_log WHERE action='SEND'").fetchone()[0]; c.close()
        self.assertGreater(n, 0)

if __name__ == "__main__": unittest.main()
