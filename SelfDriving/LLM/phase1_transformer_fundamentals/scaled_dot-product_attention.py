import torch
import torch.nn.functional as F
import time



def scaled_dot_product_attention(Q, K, V, mask=None):
    """
    Args:
        Q: (batch, seq_len, d_k)
        K: (batch, seq_len, d_k)
        V: (batch, seq_len, d_v)
        mask: (batch, 1, seq_len) -- 1=可见, 0=不可见
    Returns:
        output:  (batch, seq_len, d_v)
        weights: (batch, seq_len, seq_len)
    """
    d_k = Q.size(-1)
    scores = torch.matmul(Q, K.transpose(-2, -1)) / (d_k ** 0.5)
    if mask is not None:
        scores = scores.masked_fill(mask == 0, float('-inf'))
    weights = F.softmax(scores, dim=-1)
    output = torch.matmul(weights, V)
    return output, weights


if __name__ == "__main__":

    time_start = time.time()

    Q = torch.tensor([[[1.0, 0, 1, 0],
                        [0, 1, 0, 1]]])
    K = Q.clone()
    V = Q.clone()

    output, weights = scaled_dot_product_attention(Q, K, V)
    print("=== Attention Weights ===")
    print(weights)
    print("\n=== Output ===")
    print(output)

    causal_mask = torch.tensor([[[1, 0],
                                  [1, 1]]])
    output_masked, weights_masked = scaled_dot_product_attention(Q, K, V, mask=causal_mask)
    time_end = time.time()
    print("\n=== Causal Mask Weights ===")
    print(weights_masked)
    print(f"\nTime taken: {time_end - time_start:.4f} seconds")
    