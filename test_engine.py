import unittest, json
import research_engine as e

class EngineTest(unittest.TestCase):
    def test_rank(self):
        self.assertGreater(e.rank("neural network","neural network",""),e.rank("neural network","other",""))
    def test_evidence(self):
        def model(prompt):
            if "Extract research facts" in prompt:
                return json.dumps({"facts":[{"field":"methodology","claim":"Used a test method","quote":"We used a test method in this study."},{"field":"results","claim":"Fake","quote":"This quote does not exist."}]})
            return json.dumps({"gaps":[{"text":"Candidate gap","evidence":["S1:1"]},{"text":"Fake","evidence":["S9:1"]}]})
        r=e.build("test",[dict(id="S1",title="Paper",text="We used a test method in this study.",scope="Abstract")],model)
        self.assertEqual(len(r["evidence"]),1)
        self.assertEqual(len(r["synthesis"]["gaps"]),1)
        self.assertIn("Candidate gap",e.markdown(r))
        self.assertTrue(r["graph"]["nodes"])
        self.assertTrue(any(x["type"] == "paper" for x in r["graph"]["nodes"]))
    def test_cross_source(self):
        def model(prompt):
            if "Extract research facts" in prompt:
                return json.dumps({"facts":[{"field":"results","claim":"Result","quote":"We used a test method in this study."}]})
            return json.dumps({"contradictions":[{"text":"Conflict","evidence":["S1:1"]}]})
        r=e.build("test",[dict(id="S1",title="P",text="We used a test method in this study.")],model)
        self.assertEqual(r["synthesis"]["contradictions"],[])
    def test_missing(self):
        with self.assertRaises(ValueError): e.build("test",[],lambda p:"")
if __name__=="__main__": unittest.main()
