import math
import re
from collections import Counter


class BM25:
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.idf: dict[str, float] = {}
        self.avgdl: float = 0.0
        self.doc_count: int = 0

    def tokenize(self, text: str) -> list[str]:
        """Convert text to lowercase and extract only alphanumeric words."""
        if not text:
            return []
        return re.findall(r"\w+", text.lower())

    def fit(self, corpus: list[str]):
        """
        Precompute IDF (Inverse Document Frequency) and average document length.
        corpus is a list of all document texts in your database.
        """
        self.doc_count = len(corpus)
        if self.doc_count == 0:
            return

        total_length = 0
        df: Counter = Counter()

        for doc in corpus:
            tokens = self.tokenize(doc)
            total_length += len(tokens)

            unique_tokens = set(tokens)
            for token in unique_tokens:
                df[token] += 1

        self.avgdl = total_length / self.doc_count

        for term, freq in df.items():
            numerator = self.doc_count - freq + 0.5
            denominator = freq + 0.5
            self.idf[term] = math.log((numerator / denominator) + 1.0)

    def score(self, query: str, doc: str) -> float:
        """Score a single document against a search query using BM25 formula."""
        if self.avgdl == 0:
            return 0.0

        query_tokens = self.tokenize(query)
        doc_tokens = self.tokenize(doc)
        doc_len = len(doc_tokens)

        doc_tf = Counter(doc_tokens)
        score = 0.0

        for token in query_tokens:
            if token not in self.idf:
                continue

            tf = doc_tf[token]
            idf = self.idf[token]

            numerator = tf * (self.k1 + 1)
            denominator = tf + self.k1 * (1 - self.b + self.b * (doc_len / self.avgdl))

            score += idf * (numerator / denominator)

        return score
