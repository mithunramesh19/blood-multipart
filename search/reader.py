"""Extract one contiguous answer from the first three retrieved passages."""
import os
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


class QuestionTooLong(ValueError):
    pass


class Reader:
    def __init__(self):
        root = Path(os.environ["QA_DIR"])
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=512, stride=64, strategy="only_second")
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        self.model = ort.InferenceSession(root / "model_quantized.onnx", options,
                                          providers=["CPUExecutionProvider"])

    def check_question(self, question):
        # Each pair needs three special tokens and more context than the stride.
        # Keep the question in the truncatable (second) slot for this count.
        # Even a clipped 512-token input still exceeds the 444-token limit.
        if len(self.tokenizer.encode("", question, add_special_tokens=False)) > 444:
            raise QuestionTooLong("Question exceeds the reader window")

    def answer(self, question, hits):
        """Return (document, character offset, verbatim answer) or None without context.

        This SQuAD 1 reader has no calibrated abstention threshold. Compare
        summed start/end logits across windows, breaking ties by retrieval order.
        """
        self.check_question(question)
        best = None
        score = -np.inf
        for doc, base, text in hits[:3]:
            if not text.strip():
                continue
            pair = self.tokenizer.encode(question, text)
            for window in [pair, *pair.overflowing]:
                context = [i for i, seq in enumerate(window.sequence_ids) if seq == 1]
                if not context:
                    continue
                first, last = context[0], context[-1] + 1
                starts, ends = self.model.run(["start_logits", "end_logits"], {
                    "input_ids": np.array([window.ids], dtype=np.int64),
                    "attention_mask": np.array([window.attention_mask], dtype=np.int64),
                })
                offsets = window.offsets
                for i in range(first, last):
                    # Only context tokens, at most 30 wordpieces per answer.
                    j = i + ends[0, i:min(i + 30, last)].argmax()
                    candidate = starts[0, i] + ends[0, j]
                    if candidate > score:
                        score = candidate
                        a, b = offsets[i][0], offsets[j][1]
                        best = doc, base + a, text[a:b]
        return best


def validate_citation(docs, hits, prediction):
    doc, start, text = prediction
    if (not text or not 0 <= doc < len(docs) or start < 0 or
            not docs[doc].startswith(text, start) or
            not any(d == doc and start >= a and passage.startswith(text, start - a)
                    for d, a, passage in hits)):
        raise ValueError("Citation does not resolve inside a retrieved passage")
