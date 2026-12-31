"""A question to somebody's own documents becomes an answer from these documents and nothing else.

    search    by words and by meaning, the best 30      ../store.py, find
    reorder   a model puts the best 8 of them on top    services/rerank.py
    answer    a model fills in a form: sentences,       answer.py
              and for each one a quote
    check     code looks each quote up, word for word   check.py

pipeline.py leads a question through them. The limit before them and the record behind them are the
same as for papers (stream.py).
"""
