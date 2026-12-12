"""BM25Plus from rank_bm25 by Dorian Brown, Apache-2.0. See LICENSE.
Modified by BSA to score pre-tokenized documents without NumPy or process pools.
"""
import math


class BM25Plus:
    def __init__(self, corpus, k1=1.5, b=0.75, delta=1):
        self.k1 = k1
        self.b = b
        self.delta = delta
        self.corpus_size = 0
        self.doc_freqs = []
        self.idf = {}
        self.doc_len = []
        self._calc_idf(self._initialize(corpus))

    def _initialize(self, corpus):
        nd = {}  # word -> number of documents with word
        num_doc = 0
        for document in corpus:
            self.doc_len.append(len(document))
            num_doc += len(document)

            frequencies = {}
            for word in document:
                if word not in frequencies:
                    frequencies[word] = 0
                frequencies[word] += 1
            self.doc_freqs.append(frequencies)

            for word, freq in frequencies.items():
                try:
                    nd[word] += 1
                except KeyError:
                    nd[word] = 1

            self.corpus_size += 1

        self.avgdl = num_doc / self.corpus_size if self.corpus_size else 0
        return nd

    def _calc_idf(self, nd):
        for word, freq in nd.items():
            idf = math.log(self.corpus_size + 1) - math.log(freq)
            self.idf[word] = idf

    def get_scores(self, query):
        if not self.avgdl:
            return [0.0] * self.corpus_size
        scores = []
        for length, counts in zip(self.doc_len, self.doc_freqs):
            normalizer = self.k1 * (1 - self.b + self.b * length / self.avgdl)
            score = 0.0
            for term in query:
                frequency = counts.get(term, 0)
                score += self.idf.get(term, 0) * (
                    self.delta + frequency * (self.k1 + 1) / (normalizer + frequency))
            scores.append(score)
        return scores
