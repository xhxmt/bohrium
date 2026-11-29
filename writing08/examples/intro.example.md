## 1 Introduction

Self-attention compares every pair of positions, so the cost of a Transformer grows quadratically with sequence length [@vaswani2017attention] {{vaswani2017attention#a3}}. This limits summarisation of long scientific articles, where inputs exceed the lengths a dense model can hold in memory.

## 2 Related Work

**Fixed sparse patterns.** Longformer combines sliding-window attention with global tokens and scales linearly [@beltagy2020longformer] {{beltagy2020longformer#a1}}, and BigBird adds random attention to window and global attention [@zaheer2020bigbird] {{zaheer2020bigbird#a1}}; both fix the pattern before seeing the input, and Longformer processes documents of up to 4,096 tokens [@beltagy2020longformer] {{beltagy2020longformer#a2}}.

**Approximate attention.** Reformer hashes queries and keys to reach O(L log L) [@kitaev2020reformer] {{kitaev2020reformer#a1}}, while Linformer projects keys and values to a low-rank space [@wang2020linformer] {{wang2020linformer#a1}}; the former introduces approximation error and the latter assumes a fixed maximum length [@kitaev2020reformer; @wang2020linformer] {{kitaev2020reformer#a2}} {{wang2020linformer#a2}}.

## 3 Research Gap

Existing sparse patterns are either fixed in advance or require task-specific global tokens [@beltagy2020longformer; @zaheer2020bigbird] {{beltagy2020longformer#a3}} {{zaheer2020bigbird#a3}}, and the approximate methods trade exactness or length flexibility for speed [@kitaev2020reformer; @wang2020linformer] {{kitaev2020reformer#a2}} {{wang2020linformer#a2}}.

## 4 Contributions

- We propose CABS, which selects key blocks per query block so that the sparsity pattern adapts to the input {{O1#s1}}.
- CABS needs no task-specific global tokens and no fixed maximum length {{O1#s3}}.
- On arXiv summarisation CABS reaches 41.3 ROUGE-L with 15.2 GB of memory, compared with 40.6 and 18.9 GB for BigBird {{O2#s2}} {{O2#s5}} {{O2#s3}} {{O2#s6}}.
