import math

import pytest
import torch
from src.positional import RotaryEmbedding

ATOL = 1e-6
RTOL = 1e-5


def test_rope_preserves_shape_norm_and_position_zero():
    gen = torch.Generator().manual_seed(0)
    x = torch.randn(2, 3, 5, 8, generator=gen)
    rope = RotaryEmbedding(head_dim=8)
    rotated = rope(x)

    assert rotated.shape == x.shape
    assert torch.allclose(rotated.norm(dim=-1), x.norm(dim=-1), atol=ATOL, rtol=RTOL)
    assert torch.equal(rotated[..., 0, :], x[..., 0, :])    # all t = 0 => angle = 0


def test_rope_score_depends_on_relative_offset():
    gen = torch.Generator().manual_seed(1)
    q = torch.randn(1, 1, 8, generator=gen)
    k = torch.randn(1, 1, 8, generator=gen)
    rope = RotaryEmbedding(head_dim=8)

    # calculate dot product manually
    # for one vector, expect: t -> t + 5 same dot product (think of R2 and R4 as initial offsets)
    score_2_to_7 = (rope(q, torch.tensor([2])) * rope(k, torch.tensor([7]))).sum()
    score_4_to_9 = (rope(q, torch.tensor([4])) * rope(k, torch.tensor([9]))).sum()

    assert torch.allclose(score_2_to_7, score_4_to_9, atol=ATOL, rtol=RTOL)


def test_rope_matches_known_rotation():
    rope = RotaryEmbedding(head_dim=4, base=100)
    x = torch.tensor([[1.0, 0.0, 0.0, 1.0]])
    expected = torch.tensor([[
        math.cos(1.0), math.sin(1.0),
       -math.sin(0.1), math.cos(0.1),
    ]])

    actual = rope(x, torch.tensor([1]))
    assert torch.allclose(actual, expected, atol=ATOL, rtol=RTOL)


def test_rope_negative_positions_undo_rotation():
    gen = torch.Generator().manual_seed(2)
    x = torch.randn(2, 3, 5, 8, generator=gen)
    positions = torch.tensor([1, 3, 7, 10, 20])
    rope = RotaryEmbedding(head_dim=8)

    recovered = rope(rope(x, positions), -positions)
    assert torch.allclose(recovered, x, atol=ATOL, rtol=RTOL)


@pytest.mark.parametrize("leading_shape", [(), (2,), (2, 3)])
def test_rope_explicit_positions_and_broadcasting(leading_shape):
    gen = torch.Generator().manual_seed(3)
    T, d = 5, 8
    x = torch.randn(*leading_shape, T, d, generator=gen)
    rope = RotaryEmbedding(head_dim=d)
    assert torch.equal(rope(x), rope(x, positions=torch.arange(T)))

    # rotating a batch [(*) x T x d] = rotating each [T x d] seq indep.
    pos = torch.tensor([2, 4, 8, 9, 13])
    expected = torch.stack([rope(seq, pos) for seq in x.reshape(-1, T, d)])
    expected = expected.reshape(x.shape)
    assert torch.allclose(rope(x, pos), expected, atol=ATOL, rtol=RTOL)


def test_rope_rejects_odd_head_dimension():
    with pytest.raises(ValueError, match="even head dimension"):
        RotaryEmbedding(head_dim=3)


def test_rope_rejects_mismatched_input_width():
    rope = RotaryEmbedding(head_dim=8)
    with pytest.raises(ValueError, match="expected head dimension"):
        rope(torch.ones(2, 5, 4))


@pytest.mark.parametrize("position_shape", [(4,), (5, 1), (2, 5)])
def test_rope_rejects_invalid_position_shape(position_shape):
    rope = RotaryEmbedding(head_dim=8)
    with pytest.raises(ValueError, match="positions must have shape"):
        rope(torch.ones(2, 5, 8), torch.zeros(position_shape))


def test_rope_gradcheck():
    gen = torch.Generator().manual_seed(4)
    x = torch.randn(1, 3, 4, generator=gen, dtype=torch.float64, requires_grad=True)
    rope = RotaryEmbedding(head_dim=4).double()
    positions = torch.tensor([2, 5, 9])
    assert torch.autograd.gradcheck(lambda value: rope(value, positions), (x,))
