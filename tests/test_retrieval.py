import json
import math
import re
import sys
from pathlib import Path


def load_jsonl(path: Path):
    items = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            items.append(json.loads(line))
    return items


def tokenize(text: str):
    return re.findall(r"[A-Za-zА-Яа-яЁё]+", text.lower())


def bm25_rank(chunks, query):
    try:
        from rank_bm25 import BM25Okapi
    except Exception:
        return None
    corpus = [tokenize(c.get("text", "")) for c in chunks]
    bm25 = BM25Okapi(corpus)
    scores = bm25.get_scores(tokenize(query))
    return scores


def tfidf_rank_sklearn(chunks, query):
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
    except Exception:
        return None
    texts = [c.get("text", "") for c in chunks]
    vectorizer = TfidfVectorizer(tokenizer=tokenize)
    tfidf = vectorizer.fit_transform(texts)
    qvec = vectorizer.transform([query])
    scores = (tfidf @ qvec.T).toarray().ravel()
    return scores


def tfidf_rank_simple(chunks, query):
    docs = [tokenize(c.get("text", "")) for c in chunks]
    doc_freq = {}
    for doc in docs:
        for t in set(doc):
            doc_freq[t] = doc_freq.get(t, 0) + 1
    N = len(docs)
    idf = {t: math.log((N + 1) / (df + 1)) + 1 for t, df in doc_freq.items()}

    def tfidf_vec(tokens):
        tf = {}
        for t in tokens:
            tf[t] = tf.get(t, 0) + 1
        return {t: (tf[t] / len(tokens)) * idf.get(t, 0.0) for t in tf}

    doc_vecs = [tfidf_vec(doc) for doc in docs]
    qvec = tfidf_vec(tokenize(query))

    scores = []
    for dv in doc_vecs:
        score = 0.0
        for t, w in qvec.items():
            score += w * dv.get(t, 0.0)
        scores.append(score)
    return scores


def main():
    path = Path("rag/chunks.jsonl")
    chunks = load_jsonl(path)
    query = "методы прогнозирования продаж"

    scores = bm25_rank(chunks, query)
    if scores is None:
        scores = tfidf_rank_sklearn(chunks, query)
    if scores is None:
        scores = tfidf_rank_simple(chunks, query)

    top = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:3]
    out_lines = []
    for idx in top:
        ch = chunks[idx]
        snippet = re.sub(r"\s+", " ", ch.get("text", ""))[:200]
        meta = ch.get("metadata", {}) or {}
        page_range = meta.get("page_range") or "n/a"
        out_lines.append(
            f"score={scores[idx]:.4f}\n"
            f"heading_path={ch.get('heading_path','')}\n"
            f"source_file={ch.get('source_file','')}\n"
            f"page_range={page_range}\n"
            f"snippet={snippet}\n"
            f"---"
        )

    out = "\n".join(out_lines) + "\n"
    sys.stdout.buffer.write(out.encode("utf-8", errors="backslashreplace"))


if __name__ == "__main__":
    main()
