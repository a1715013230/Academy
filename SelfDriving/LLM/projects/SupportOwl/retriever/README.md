# Retriever Notes

Pipeline:

1. build version-aware chunks
2. split docs and changelog into separate evidence stores
3. index BM25
4. index dense vectors
5. fuse rankings with RRF
6. rerank top-50 to top-8

Experiments to compare:

- docs-only retrieval
- docs + changelog retrieval
- hybrid retrieval
- hybrid + reranker
- no retrieval vs retrieval

Design constraint:

- Retrieval should prefer evidence that matches the user-specified library version.
