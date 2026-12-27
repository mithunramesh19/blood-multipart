import unittest

from pipeline.unseen import additional, audit, cohort


class UnseenTests(unittest.TestCase):
    def test_holdout(self):
        docs, cases = cohort()
        self.assertEqual(len(cases), 48)
        self.assertEqual(len({c['id'] for c in cases}), 48)
        for case in cases:
            self.assertTrue(case['gold'])
            for offset, text in case['gold']:
                self.assertTrue(text and docs[case['doc']].startswith(text, offset))

    def test_additional_questions(self):
        _, primary = cohort()
        docs, followup = additional()
        self.assertEqual(len(followup), 192)
        self.assertEqual(len({q["id"] for q in primary + followup}), 240)
        # Two different IDs share a literal question. Count it explicitly.
        self.assertEqual(len({q["question"] for q in primary + followup}), 239)
        for case in followup:
            self.assertTrue(case["gold"])
            for offset, text in case["gold"]:
                self.assertTrue(text and docs[case["doc"]].startswith(text, offset))

    def test_overlap(self):
        def article(title, context):
            return [dict(title=title, paragraphs=[dict(context=context, qas=[])])]

        old = article('A_B', 'one two')
        for new in (article('a b', 'other'), article('C', 'One\n TWO')):
            with self.assertRaises(ValueError):
                audit(old, new)
