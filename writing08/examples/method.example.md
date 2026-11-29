# Our method: content-adaptive block-sparse attention (CABS)

CABS selects, for every query block, the k key blocks with the highest pooled similarity, so the sparsity pattern adapts to the input.
The selection costs O(n log n) and the attention itself O(n sqrt(n)).
CABS needs no task-specific global tokens and no fixed maximum length.
