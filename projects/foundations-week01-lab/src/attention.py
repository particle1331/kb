import torch
import torch.nn.functional as F

def sdpa(q, k, v, mask=None, return_attn=False, dropout=0.0):
    """Scaled dot product attention."""
    T, S, d = q.shape[-2], k.shape[-2], q.shape[-1]
    mask = q.new_zeros(T, S) if mask is None else mask
    s = (q @ k.transpose(-2, -1)) / d ** 0.5 + mask
    exp_s = torch.exp(s - s.amax(dim=-1, keepdim=True))
    a = exp_s / exp_s.sum(dim=-1, keepdim=True)
    o = F.dropout(a, p=dropout) @ v
    return o if not return_attn else (o, a)   # preserve pre-dropout weights


import torch.nn as nn

class MultiheadAttention(nn.Module):
    def __init__(self, d_model: int, num_heads: int, dropout=0.0):
        super().__init__()
        assert d_model % num_heads == 0, "No. of heads divides d_model."

        self.d_model = d_model
        self.n_heads = num_heads
        self.d_head = d_model // num_heads
        self.dropout_p = dropout

        # Stack all weight matrices 1...H together for efficiency
        self.w_q = nn.Linear(d_model, d_model, bias=False)
        self.w_k = nn.Linear(d_model, d_model, bias=False)
        self.w_v = nn.Linear(d_model, d_model, bias=False)
        self.w_o = nn.Linear(d_model, d_model, bias=False)

    def _project_input(self, q, k, v):
        B, T, S  = q.shape[0], q.shape[1], k.shape[1]

        # Project onto subspaces
        q = self.w_q(q)         # (B, T, d_model) -> (B, T, d_model)
        k = self.w_k(k)         # (B, S, d_model) -> (B, S, d_model)
        v = self.w_v(v)         # (B, S, d_model) -> (B, S, d_model)

        # Refactor: (B, T, d_model) -> (B, T, H, d_head) -> (B, H, T, d_head)
        q = q.view(B, T, self.n_heads, self.d_head).transpose(1, 2)
        k = k.view(B, S, self.n_heads, self.d_head).transpose(1, 2)
        v = v.view(B, S, self.n_heads, self.d_head).transpose(1, 2)

        return q, k, v

    def _multiple_head_sdpa(self, q, k, v, mask=None, return_attn=False):
        B, T, S  = q.shape[0], q.shape[2], k.shape[2]

        # Calculate attention on the subspaces
        dropout_p = 0.0 if not self.training else self.dropout_p
        result = sdpa(q, k, v, mask, dropout=dropout_p, return_attn=return_attn)
        head, attn_weight = result if return_attn else (result, None)

        # Concat heads and transform to final output
        head = head.permute(0, 2, 1, 3)            # (B, H, T, d_head) -> (B, T, H, d_head)
        head = head.reshape(B, T, self.d_model)    # (B, T, H, d_head) -> (B, T, d_model)
        return self.w_o(head), attn_weight

    def forward(self, q, k, v, mask=None, return_attn=False):
        """Expected input shape for q, k, v: (B, seq_len, d_model)."""
        B, T, S  = q.shape[0], q.shape[1], k.shape[1]
        q, k, v = self._project_input(q, k, v)
        o, attn = self._multiple_head_sdpa(q, k, v, mask, return_attn)
        return (o, attn) if return_attn else o


from src.positional import RotaryEmbedding

class MultiheadAttentionRope(MultiheadAttention):
    def __init__(self, d_model: int, num_heads: int, dropout=0.0, use_rope=False):
        super().__init__(d_model, num_heads, dropout)
        self.rope = RotaryEmbedding(self.d_head) if use_rope else None

    def forward(self, q, k, v, mask=None, return_attn=False, q_pos=None, k_pos=None):
        B, T, S  = q.shape[0], q.shape[1], k.shape[1]
        q, k, v = self._project_input(q, k, v)

        # apply rotary embeddings <- diff from plain MHA
        if self.rope is not None:
            q_pos = torch.arange(T, device=q.device) if q_pos is None else q_pos
            k_pos = torch.arange(S, device=q.device) if k_pos is None else k_pos
            q = self.rope(q, q_pos)
            k = self.rope(k, k_pos)

        o, attn = self._multiple_head_sdpa(q, k, v, mask, return_attn)
        return (o, attn) if return_attn else o
