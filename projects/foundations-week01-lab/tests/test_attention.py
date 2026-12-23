import math

import pytest
import torch
import torch.nn as nn
import torch.nn.functional as F

from src.attention import *

ATOL = 1e-6
RTOL = 1e-5


@pytest.fixture
def sdpa_inputs():
    gen = torch.Generator().manual_seed(0)
    B, T, S = 32, 10, 15
    d, dv = 4, 2
    q = torch.randn(B, T, d,  generator=gen)
    k = torch.randn(B, S, d,  generator=gen)
    v = torch.randn(B, S, dv, generator=gen)
    return B, T, S, q, k, v


def test_sdpa_matches_hand_computed_2x2():
    q = torch.eye(2)
    k = torch.eye(2)
    v = torch.tensor([[1.0, 2.0], [3.0, 4.0]])

    # actual: our implementation
    out, attn = sdpa(q, k, v, return_attn=True)

    # expected: diag = exp(1 / sqrt(2)), off_diag = exp(0) = 1.
    exp_s = math.exp(1 / math.sqrt(2))
    c = exp_s / (exp_s + 1)
    expected_attn = torch.tensor([
        [c, 1 - c],
        [1 - c, c]
    ])
    expected_out = expected_attn @ v

    assert torch.allclose(out, expected_out, atol=ATOL, rtol=RTOL)
    assert torch.allclose(attn, expected_attn, atol=ATOL, rtol=RTOL)


def test_sdpa_matches_pytorch(sdpa_inputs):
    B, T, S, q, k, v = sdpa_inputs
    out = sdpa(q, k, v)

    assert out.shape == (B, T, v.shape[-1])
    assert torch.allclose(
        F.scaled_dot_product_attention(q, k, v),
        out,
        atol=ATOL, rtol=RTOL,
    )


def test_sdpa_attention_weights_shape_and_sum_to_1(sdpa_inputs):
    B, T, S, q, k, v = sdpa_inputs
    _, attn = sdpa(q, k, v, return_attn=True)

    assert attn.shape == (B, T, S)
    assert torch.allclose(attn.sum(dim=-1), torch.ones_like(attn[..., 0]))


def test_sdpa_identity_recovers_attn_weights(sdpa_inputs):
    B, T, S, q, k, v = sdpa_inputs
    I = torch.eye(S, device=q.device, dtype=q.dtype)
    _, attn = sdpa(q, k, v, return_attn=True)

    assert torch.allclose(sdpa(q, k, I), attn, atol=ATOL, rtol=RTOL)


@pytest.mark.parametrize("dtype", [torch.float16, torch.float32, torch.float64])
def test_sdpa_preserves_input_dtype(dtype):
    gen = torch.Generator().manual_seed(1)
    q = torch.randn(2, 3, 4, generator=gen, dtype=dtype)
    k = torch.randn(2, 5, 4, generator=gen, dtype=dtype)
    v = torch.randn(2, 5, 2, generator=gen, dtype=dtype)

    out, attn = sdpa(q, k, v, return_attn=True)
    assert out.dtype == dtype
    assert attn.dtype == dtype


def test_sdpa_is_stable_for_large_scores():
    q = torch.tensor([[[10_000.0, 0.0], [0.0, 10_000.0]]])
    k = q.clone()
    v = torch.tensor([[[1.0, 2.0], [3.0, 4.0]]])

    out, attn = sdpa(q, k, v, return_attn=True)

    assert torch.isfinite(out).all()
    assert torch.isfinite(attn).all()
    assert torch.allclose(attn, torch.eye(2).unsqueeze(0), atol=ATOL, rtol=RTOL)
    assert torch.allclose(out, v, atol=ATOL, rtol=RTOL)


def test_sdpa_gradcheck():
    """docs: Check gradients computed via small finite differences against analytical gradients"""
    gen = torch.Generator().manual_seed(2)
    q = torch.randn(1, 2, 3, generator=gen, dtype=torch.float64, requires_grad=True)
    k = torch.randn(1, 3, 3, generator=gen, dtype=torch.float64, requires_grad=True)
    v = torch.randn(1, 3, 2, generator=gen, dtype=torch.float64, requires_grad=True)

    assert torch.autograd.gradcheck(sdpa, (q, k, v))


def test_sdpa_full_dropout_zeroes_output_but_preserves_weights(sdpa_inputs):
    B, T, S, q, k, v = sdpa_inputs
    out, attn_weights = sdpa(q, k, v, dropout=1.0, return_attn=True)

    assert torch.equal(out, torch.zeros_like(out))
    assert torch.allclose(
        attn_weights.sum(dim=-1),
        torch.ones_like(attn_weights[..., 0]),
    )


def test_sdpa_zero_dropout_matches_no_dropout(sdpa_inputs):
    B, T, S, q, k, v = sdpa_inputs
    assert torch.equal(sdpa(q, k, v, dropout=0.0), sdpa(q, k, v))


def test_sdpa_zero_mask_equal(sdpa_inputs):
    B, T, S, q, k, v = sdpa_inputs
    mask = q.new_zeros(T, S)

    assert torch.allclose(
        sdpa(q, k, v),
        sdpa(q, k, v, mask=mask),
        atol=ATOL, rtol=RTOL,
    )

def test_sdpa_finite_additive_mask_matches_manual_formula(sdpa_inputs):
    B, T, S, q, k, v = sdpa_inputs
    mask = q.new_zeros(T, S)
    mask[:, 1] = -0.75
    expected_attn = torch.softmax(
        (q @ k.transpose(-2, -1)) / math.sqrt(q.shape[-1]) + mask,
        dim=-1,
    )
    out, attn = sdpa(q, k, v, mask=mask, return_attn=True)
    assert torch.allclose(attn, expected_attn, atol=ATOL, rtol=RTOL)
    assert torch.allclose(out, expected_attn @ v, atol=ATOL, rtol=RTOL)


def test_sdpa_random_mask_matches_pytorch(sdpa_inputs):
    B, T, S, q, k, v = sdpa_inputs
    gen = torch.Generator().manual_seed(3)
    allowed = torch.rand(T, S, generator=gen) > 0.5
    allowed[:, 0] = True    # in the off-chance that all is disallowed
    mask = q.new_zeros(T, S).masked_fill(~allowed, float("-inf"))
    out = sdpa(q, k, v, mask=mask)

    assert out.shape == (B, T, v.shape[-1])
    assert torch.allclose(
        F.scaled_dot_product_attention(q, k, v, attn_mask=mask),
        out,
        atol=ATOL,
        rtol=RTOL,
    )

def test_sdpa_causal_mask_manual(sdpa_inputs):
    B, T, S, q, k, v = sdpa_inputs
    mask = torch.triu(q.new_full((T, S), float("-inf")), diagonal=1)
    out, attn = sdpa(q, k, v, mask=mask, return_attn=True)
    i = torch.arange(T).unsqueeze(1)
    j = torch.arange(S).unsqueeze(0)
    expected_attn = torch.softmax(
        (q @ k.transpose(-2, -1)) / math.sqrt(q.shape[-1]) + mask,
        dim=-1,
    )
    assert torch.count_nonzero(attn[..., j > i]) == 0
    assert torch.allclose(attn.sum(dim=-1), torch.ones_like(attn[..., 0]))
    assert torch.allclose(attn, expected_attn, atol=ATOL, rtol=RTOL)
    assert torch.allclose(out, expected_attn @ v, atol=ATOL, rtol=RTOL)


@pytest.fixture
def mha_inputs():
    gen = torch.Generator().manual_seed(4)
    B, T, S = 2, 4, 6
    d_model, num_heads = 12, 3
    q = torch.randn(B, T, d_model, generator=gen)
    k = torch.randn(B, S, d_model, generator=gen)
    v = torch.randn(B, S, d_model, generator=gen)
    mask = q.new_zeros(T, S)
    mask[:, -1] = float("-inf")
    return B, T, S, d_model, num_heads, q, k, v, mask


def test_multihead_attention_preserves_expected_shapes(mha_inputs):
    B, T, S, d_model, H, q, k, v, mask = mha_inputs

    mha = MultiheadAttention(d_model=d_model, num_heads=H)
    out, attn = mha(q, k, v, return_attn=True)
    out_without_attn = mha(q, k, v)

    assert out.shape == (B, T, d_model)
    assert attn.shape == (B, H, T, S)
    assert torch.equal(out_without_attn, out)


def test_multihead_masked_attention_weight_expected_value(mha_inputs):
    B, T, S, d_model, H, q, k, v, mask = mha_inputs

    mha = MultiheadAttention(d_model, H)
    out, attn = mha(q, k, v, return_attn=True, mask=mask)
    projected_v = mha.w_v(v).view(B, S, H, -1).transpose(1, 2)
    expected_out = mha.w_o(
        (attn @ projected_v)
        .transpose(1, 2).reshape(B, T, d_model)
    )
    assert torch.allclose(out, expected_out, atol=ATOL, rtol=RTOL)
    assert torch.allclose(attn.sum(dim=-1), torch.ones_like(attn[..., 0]))
    assert torch.count_nonzero(attn[..., -1]) == 0


def test_multihead_single_head_reduces_to_projected_sdpa(mha_inputs):
    B, T, S, d_model, num_heads, q, k, v, mask = mha_inputs
    mha = MultiheadAttention(d_model, num_heads=1)  # <1>
    expected_out = mha.w_o(sdpa(mha.w_q(q), mha.w_k(k), mha.w_v(v), mask=mask))
    assert torch.allclose(mha(q, k, v, mask=mask), expected_out, atol=ATOL, rtol=RTOL)


def test_multihead_attention_matches_pytorch(mha_inputs):
    B, T, S, d_model, num_heads, q, k, v, mask = mha_inputs

    ours = MultiheadAttention(d_model, num_heads)
    reference = nn.MultiheadAttention(
        d_model,
        num_heads,
        bias=False,
        batch_first=True,
    )
    with torch.no_grad():
        reference.in_proj_weight.copy_(
            torch.cat([
                ours.w_q.weight,
                ours.w_k.weight,
                ours.w_v.weight,
            ])
        )
        reference.out_proj.weight.copy_(ours.w_o.weight)

    ours.eval()
    reference.eval()
    ours_out, ours_attn = ours(q, k, v, mask=mask, return_attn=True)
    reference_out, reference_attn = reference(
        q, k, v, attn_mask=mask, need_weights=True,
        average_attn_weights=False,
    )

    assert torch.allclose(ours_out, reference_out, atol=ATOL, rtol=RTOL)
    assert torch.allclose(ours_attn, reference_attn, atol=ATOL, rtol=RTOL)


def test_multihead_dropout_respects_training_mode(mha_inputs):
    B, T, S, d_model, num_heads, q, k, v, mask = mha_inputs
    mha = MultiheadAttention(d_model, num_heads, dropout=1.0)
    train_out, train_attn = mha(q, k, v, return_attn=True)

    mha.eval()
    eval_out, eval_attn = mha(q, k, v, return_attn=True)

    assert torch.equal(train_out, torch.zeros_like(train_out))
    assert torch.count_nonzero(eval_out) > 0
    assert torch.equal(train_attn, eval_attn)


def test_multihead_attention_rope_without_rope_matches_multihead(mha_inputs):
    B, T, S, d_model, num_heads, q, k, v, mask = mha_inputs

    mha = MultiheadAttention(d_model, num_heads)
    mha_rope = MultiheadAttentionRope(d_model, num_heads, use_rope=False)
    mha_rope.load_state_dict(mha.state_dict())

    expected, expected_attn = mha(q, k, v, mask=mask, return_attn=True)
    actual, actual_attn = mha_rope(q, k, v, mask=mask, return_attn=True)

    assert mha_rope.rope is None
    assert torch.allclose(actual, expected, atol=ATOL, rtol=RTOL)
    assert torch.allclose(actual_attn, expected_attn, atol=ATOL, rtol=RTOL)


def test_multihead_rope_default_positions(mha_inputs):
    B, T, S, d_model, H, q, k, v, mask = mha_inputs
    mha = MultiheadAttentionRope(d_model, H, use_rope=True)

    out, attn = mha(q, k, v, return_attn=True)
    explicit_out, explicit_attn = mha(
        q, k, v,
        return_attn=True,
        q_pos=torch.arange(T),
        k_pos=torch.arange(S)
    )
    assert out.shape == (B, T, d_model)
    assert attn.shape == (B, H, T, S)
    assert torch.equal(out, mha(q, k, v))
    assert torch.allclose(out, explicit_out, atol=ATOL, rtol=RTOL)
    assert torch.allclose(attn, explicit_attn, atol=ATOL, rtol=RTOL)


@pytest.mark.parametrize("use_rope", [False, True])
def test_multihead_rope_dropout_respects_training_mode(mha_inputs, use_rope):
    B, T, S, d_model, H, q, k, v, mask = mha_inputs
    mha = MultiheadAttentionRope(d_model, H, use_rope=use_rope, dropout=1.0)

    mha.train()
    train_out, train_attn = mha(q, k, v, return_attn=True)
    mha.eval()
    eval_out, eval_attn = mha(q, k, v, return_attn=True)

    assert torch.equal(train_out, torch.zeros_like(train_out))
    assert torch.count_nonzero(eval_out) > 0
    assert torch.equal(train_attn, eval_attn)   # check attn weights = pre-dropout
    assert torch.allclose(train_attn.sum(dim=-1), torch.ones_like(train_attn[..., 0]))


def test_multihead_rope_zero_positions_match_plain_attention(mha_inputs):
    B, T, S, d_model, H, q, k, v, mask = mha_inputs
    mha_rope = MultiheadAttentionRope(d_model, H, use_rope=True)
    mha = MultiheadAttention(d_model, H)

    # load weights (start with mha_rope, so only keys diff updated)
    state = mha_rope.state_dict()
    state.update(mha.state_dict())
    mha_rope.load_state_dict(state)

    actual_out, actual_attn = mha_rope(
        q, k, v, mask=mask, return_attn=True,
        q_pos=torch.zeros(T), k_pos=torch.zeros(S)
    )
    expected_out, expected_attn = mha(q, k, v, mask=mask, return_attn=True)
    assert torch.allclose(actual_out, expected_out, atol=ATOL, rtol=RTOL)
    assert torch.allclose(actual_attn, expected_attn, atol=ATOL, rtol=RTOL)


def test_multihead_rope_common_position_shift_preserves_output(mha_inputs):
    B, T, S, d_model, H, q, k, v, mask = mha_inputs
    mha = MultiheadAttentionRope(d_model, H, use_rope=True)
    q_pos = 2 * torch.arange(T) + 3
    k_pos = 3 * torch.arange(S) + 1

    out, attn = mha(
        q, k, v, mask=mask, return_attn=True,
        q_pos=q_pos, k_pos=k_pos
    )
    shifted_out, shifted_attn = mha(
        q, k, v, mask=mask, return_attn=True,
        q_pos=q_pos + 7, k_pos=k_pos + 7
    )
    assert torch.allclose(shifted_out, out, atol=ATOL, rtol=RTOL)
    assert torch.allclose(shifted_attn, attn, atol=ATOL, rtol=RTOL)


def test_multihead_rope_last_query_matches_full_sequence(mha_inputs):
    B, T, S, d_model, H, q, k, v, mask = mha_inputs
    mha = MultiheadAttentionRope(d_model, H, use_rope=True)
    full_out, full_attn = mha(q, k, v, return_attn=True)
    last_out, last_attn = mha(
        q[:, [-1], :], k, v, return_attn=True,
        q_pos=torch.tensor([T - 1]), k_pos=torch.arange(S)
    )
    assert torch.allclose(last_out, full_out[:, [-1], :], atol=ATOL, rtol=RTOL)
    assert torch.allclose(last_attn, full_attn[..., [-1], :], atol=ATOL, rtol=RTOL)


def test_multihead_rope_uses_unrotated_values(mha_inputs):
    B, T, S, d_model, H, q, k, v, mask = mha_inputs
    mha = MultiheadAttentionRope(d_model, H, use_rope=True)
    out, attn = mha(
        q, k, v, return_attn=True,
        q_pos=torch.arange(T) + 2, k_pos=torch.arange(S) + 3,
    )
    projected_v = mha.w_v(v).view(B, S, H, -1).transpose(1, 2)
    expected = mha.w_o((attn @ projected_v).transpose(1, 2).reshape(B, T, d_model))

    assert torch.allclose(out, expected, atol=ATOL, rtol=RTOL)


def test_multihead_rope_masked_values_cannot_change_output(mha_inputs):
    B, T, S, d_model, H, q, k, v, mask = mha_inputs
    mha = MultiheadAttentionRope(d_model, H, use_rope=True)
    positions = dict(q_pos=torch.arange(T), k_pos=torch.arange(S))
    out, attn = mha(q, k, v, mask=mask, return_attn=True, **positions)
    changed_v = v.clone()
    changed_v[:, -1] += 1000
    changed_out = mha(q, k, changed_v, mask=mask, **positions)

    assert torch.count_nonzero(attn[..., -1]) == 0
    assert torch.allclose(attn.sum(dim=-1), torch.ones_like(attn[..., 0]))
    assert torch.allclose(changed_out, out, atol=ATOL, rtol=RTOL)
