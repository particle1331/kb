import torch
from torch import nn


def rotate_half(x):
    """Rotate each adjacent coordinate pair (a, b) to (-b, a)."""
    if x.shape[-1] % 2 != 0:
        raise ValueError("RoPE requires an even head dimension")

    pairs = x.unflatten(-1, (-1, 2))
    x_even, x_odd = pairs.unbind(dim=-1)
    return torch.stack((-x_odd, x_even), dim=-1).flatten(-2)


class RotaryEmbedding(nn.Module):
    """Apply rotary position encoding to (..., sequence, head_dim) tensors."""

    def __init__(self, head_dim: int, base: float = 10_000.0):
        super().__init__()
        if head_dim % 2 != 0:
            raise ValueError("RoPE requires an even head dimension")

        self.dh = head_dim
        r = torch.arange(0, self.dh // 2, dtype=torch.float32)
        inv_freq = base ** (-2 * r / self.dh)
        self.register_buffer("inv_freq", inv_freq)

    def forward(self, x, positions=None):
        if x.shape[-1] != self.dh:
            raise ValueError(f"expected head dimension {self.dh}")

        T = x.shape[-2]
        pos = torch.arange(T, device=x.device) if positions is None else positions
        if pos.shape != (T,):
            raise ValueError("positions must have shape [seq_len(x),]")

        # broadcast grid: tω_r [t = row idx (pos), r = col idx (embed)]
        angles = (
            pos.to(device=x.device, dtype=self.inv_freq.dtype)[:, None]
            * self.inv_freq[None, :]
        )

        # trig grid: interleave (i.e. same cos/sin for consec. embed idx)
        # this extends the above grid to full [T x d_h] == x.shape[-2:]
        cos = angles.cos().repeat_interleave(2, dim=-1).to(dtype=x.dtype)
        sin = angles.sin().repeat_interleave(2, dim=-1).to(dtype=x.dtype)

        # Add leading singleton axes for batch and heads to broadcast to x.
        broadcast_shape = (1,) * (x.ndim - 2) + cos.shape
        cos = cos.reshape(broadcast_shape)
        sin = sin.reshape(broadcast_shape)
        return x * cos + rotate_half(x) * sin
