## 1 Introduction

Self-attention compares every pair of positions, so the cost of a Transformer grows quadratically with sequence length [1]. This limits summarisation of long scientific articles, where inputs exceed the lengths a dense model can hold in memory.

## 2 Related Work

**Fixed sparse patterns.** Longformer combines sliding-window attention with global tokens and scales linearly [2], and BigBird adds random attention to window and global attention [3]; both fix the pattern before seeing the input, and Longformer processes documents of up to 4,096 tokens [2].

**Approximate attention.** Reformer hashes queries and keys to reach O(L log L) [4], while Linformer projects keys and values to a low-rank space [5]; the former introduces approximation error and the latter assumes a fixed maximum length [4], [5].

## 3 Research Gap

Existing sparse patterns are either fixed in advance or require task-specific global tokens [2], [3], and the approximate methods trade exactness or length flexibility for speed [4], [5].

## 4 Contributions

- We propose CABS, which selects key blocks per query block so that the sparsity pattern adapts to the input.
- CABS needs no task-specific global tokens and no fixed maximum length.
- On arXiv summarisation CABS reaches 41.3 ROUGE-L with 15.2 GB of memory, compared with 40.6 and 18.9 GB for BigBird.

## References

[1] A. Vaswani et al., “Attention is All you Need,” in *Advances in Neural Information Processing Systems*, vol. 30, pp. 5998–6008, 2017.
[2] I. Beltagy, M. E. Peters, and A. Cohan, “Longformer: The Long-Document Transformer,” *arXiv preprint arXiv:2004.05150*, 2020.
[3] M. Zaheer et al., “Big Bird: Transformers for Longer Sequences,” in *Advances in Neural Information Processing Systems*, vol. 33, pp. 17283–17297, 2020.
[4] N. Kitaev, Ł. Kaiser, and A. Levskaya, “Reformer: The Efficient Transformer,” in *International Conference on Learning Representations*, 2020.
[5] S. Wang, B. Z. Li, M. Khabsa, H. Fang, and H. Ma, “Linformer: Self-Attention with Linear Complexity,” *arXiv preprint arXiv:2006.04768*, 2020.
