import json
import math
import os
import pickle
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


def build_bm25_index(chunks, index_dir: Path):
    try:
        from rank_bm25 import BM25Okapi
    except Exception:
        return None

    corpus = [tokenize(c.get("text", "")) for c in chunks]
    bm25 = BM25Okapi(corpus)
    with (index_dir / "bm25.pkl").open("wb") as f:
        pickle.dump({"bm25": bm25, "corpus": corpus}, f)
    return "bm25"


def build_tfidf_index_sklearn(chunks, index_dir: Path):
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
    except Exception:
        return None
    texts = [c.get("text", "") for c in chunks]
    vectorizer = TfidfVectorizer(tokenizer=tokenize)
    tfidf = vectorizer.fit_transform(texts)
    with (index_dir / "tfidf.pkl").open("wb") as f:
        pickle.dump({"vectorizer": vectorizer, "matrix": tfidf}, f)
    return "tfidf"


def build_tfidf_index_simple(chunks, index_dir: Path):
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
    with (index_dir / "tfidf_simple.pkl").open("wb") as f:
        pickle.dump({"idf": idf, "doc_vecs": doc_vecs}, f)
    return "tfidf_simple"




def load_bm25(index_dir: Path):
    p = index_dir / "bm25.pkl"
    if not p.exists():
        return None
    with p.open("rb") as f:
        data = pickle.load(f)
    return data["bm25"], data["corpus"]


def load_tfidf(index_dir: Path):
    p = index_dir / "tfidf.pkl"
    if not p.exists():
        return None
    with p.open("rb") as f:
        data = pickle.load(f)
    return data["vectorizer"], data["matrix"]


def load_tfidf_simple(index_dir: Path):
    p = index_dir / "tfidf_simple.pkl"
    if not p.exists():
        return None
    with p.open("rb") as f:
        data = pickle.load(f)
    return data["idf"], data["doc_vecs"]




def score_bm25(bm25, corpus, query):
    return bm25.get_scores(tokenize(query))


def score_tfidf(vectorizer, matrix, query):
    qvec = vectorizer.transform([query])
    return (matrix @ qvec.T).toarray().ravel()


def score_tfidf_simple(idf, doc_vecs, query):
    q_tokens = tokenize(query)
    tf = {}
    for t in q_tokens:
        tf[t] = tf.get(t, 0) + 1
    qvec = {t: (tf[t] / len(q_tokens)) * idf.get(t, 0.0) for t in tf}
    scores = []
    for dv in doc_vecs:
        score = 0.0
        for t, w in qvec.items():
            score += w * dv.get(t, 0.0)
        scores.append(score)
    return scores




def cyrillic_ratio(text: str) -> float:
    letters = re.findall(r"[A-Za-zА-Яа-яЁё]", text)
    cyr = re.findall(r"[А-Яа-яЁё]", text)
    if not letters:
        return 0.0
    return len(cyr) / len(letters)


def apply_relevance_weights(scores, chunks):
    weighted = []
    for s, ch in zip(scores, chunks):
        ct = ch.get("content_type", "other")
        text = ch.get("text", "")
        ratio = cyrillic_ratio(text)
        boost = 1.0
        if ct in ("method", "definition", "template"):
            boost *= 1.15
        if ct == "other":
            boost *= 0.85
        if ratio < 0.6:
            boost *= 0.7
        weighted.append(s * boost)
    return weighted


def expand_query(query: str) -> str:
    q = query.lower()
    expansions = []
    if "грузовые машины" in q:
        expansions.extend(["грузовой транспорт", "автопарк", "логистика"])
    if "перевозка щебня" in q:
        expansions.extend(["перевозка сыпучих материалов", "грузоперевозки", "стройматериалы"])
    if expansions:
        return query + " " + " ".join(expansions)
    return query


def business_keywords(business_type: str):
    bt = (business_type or "").lower()
    if bt in ("transportation", "transport", "logistics"):
        return ["перевозк", "логист", "транспорт", "автопарк", "груз"]
    if bt in ("services", "service"):
        return ["услуг", "клиент", "сервис", "качество"]
    if bt in ("retail", "торговля"):
        return ["розниц", "магазин", "продаж", "ассортимент"]
    if bt in ("manufacturing", "производство"):
        return ["производств", "мощност", "себестоим", "оборудован"]
    return []


def get_filter_keywords(query: str, business_type: str = ""):
    q = query.lower()
    kws = []
    if "прогноз" in q and "продаж" in q:
        kws.extend(["продаж", "прогноз", "маркетинг"])
    if "финансов" in q or "баланс" in q:
        kws.extend(["финанс", "баланс", "отчет", "деньги"])
    if "маркетинг" in q:
        kws.extend(["маркетинг", "продвижен", "реклама"])
    kws.extend(business_keywords(business_type))
    return list(dict.fromkeys(kws))


def filter_by_keywords(chunks, keywords):
    if not keywords:
        return list(range(len(chunks)))
    matches = []
    for i, ch in enumerate(chunks):
        hp = (ch.get("heading_path") or "").lower()
        if any(k in hp for k in keywords):
            matches.append(i)
            continue
        text = (ch.get("text") or "").lower()
        if any(k in text[:200] for k in keywords):
            matches.append(i)
    return matches


def boost_first200(scores, chunks, keywords):
    if not keywords:
        return scores
    boosted = []
    for s, ch in zip(scores, chunks):
        text = (ch.get("text") or "").lower()[:200]
        if any(k in text for k in keywords):
            boosted.append(s * 1.2)
        else:
            boosted.append(s)
    return boosted


def retrieve(query, k=10, business_type: str = ""):
    """
    Retrieve top-k relevant chunks using BM25 ranking.
    Falls back to TF-IDF if BM25 is unavailable.
    """
    # Get project root (2 levels up from src/rag/)
    project_root = Path(__file__).parent.parent.parent
    base = project_root / "rag"
    index_dir = base / "index"
    index_dir.mkdir(parents=True, exist_ok=True)

    chunks = load_jsonl(base / "chunks.jsonl")
    expanded_query = expand_query(query)
    keywords = get_filter_keywords(expanded_query, business_type)
    candidate_idx = filter_by_keywords(chunks, keywords)
    candidate_chunks = [chunks[i] for i in candidate_idx] if candidate_idx else chunks

    # Load or build BM25/TF-IDF index
    bm25 = load_bm25(index_dir)
    tfidf = load_tfidf(index_dir)
    tfidf_simple = load_tfidf_simple(index_dir)

    if bm25 is None and tfidf is None and tfidf_simple is None:
        if build_bm25_index(chunks, index_dir) is None:
            if build_tfidf_index_sklearn(chunks, index_dir) is None:
                build_tfidf_index_simple(chunks, index_dir)
        bm25 = load_bm25(index_dir)
        tfidf = load_tfidf(index_dir)
        tfidf_simple = load_tfidf_simple(index_dir)

    # Compute scores using BM25 or TF-IDF fallback
    if bm25 is not None:
        scores = score_bm25(bm25[0], bm25[1], expanded_query)
    elif tfidf is not None:
        scores = score_tfidf(tfidf[0], tfidf[1], expanded_query)
    elif tfidf_simple is not None:
        scores = score_tfidf_simple(tfidf_simple[0], tfidf_simple[1], expanded_query)
    else:
        raise RuntimeError("No ranking index available (BM25 or TF-IDF).")

    # Filter to candidate chunks if filtering was applied
    if candidate_idx:
        scores = [scores[i] for i in candidate_idx]
        chunks = candidate_chunks

    # Apply relevance weighting and keyword boosting
    scores = apply_relevance_weights(scores, chunks)
    scores = boost_first200(scores, chunks, keywords)

    # Return top-k results
    top = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
    return [chunks[i] | {"score": float(scores[i])} for i in top]


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--query", default="методы прогнозирования продаж")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--business-type", default="")
    args = parser.parse_args()

    results = retrieve(args.query, k=args.k, business_type=args.business_type)
    for r in results:
        snippet = re.sub(r"\s+", " ", r.get("text", ""))[:180]
        line = f"{r['score']:.4f} | {r.get('heading_path','')} | {r.get('source_file','')} | {snippet}\n"
        sys.stdout.buffer.write(line.encode("utf-8", errors="backslashreplace"))


if __name__ == "__main__":
    main()
