import string
import torch
from torch import nn
from torch.nn import functional as F
from tqdm.auto import tqdm

from aiweeks.utils import set_seed
from src.attention import MultiheadAttentionRope

VOCAB_SIZE = len(string.ascii_lowercase)


class CircularLeftShiftModel(nn.Module):
    def __init__(self, VOCAB_SIZE, d_model=32, n_heads=4, dropout=0.0, use_rope=False):
        super().__init__()
        self.emb = nn.Embedding(VOCAB_SIZE, d_model)
        self.mha = MultiheadAttentionRope(d_model, n_heads, dropout=dropout, use_rope=use_rope)
        self.clf = nn.Linear(d_model, VOCAB_SIZE)

    def forward(self, ids, return_attn=False):
        # (B, T) -> (B, T, d_model) -> (B, T, d_model) -> (B, T, V)
        x = self.emb(ids)
        if return_attn:
            out, attn_weights = self.mha(x, x, x, return_attn=True)
            return self.clf(out), attn_weights
        return self.clf(self.mha(x, x, x))


def run_ablation(
    seed,
    use_rope,
    steps=300,
    T=5,
    T_valid=None,
    batch_size=128,
    d_model=32,
    dropout=0.0,
    show_progress=True,
    balanced_loss=False,
):
    set_seed(seed)
    model = CircularLeftShiftModel(VOCAB_SIZE, d_model, dropout=dropout, use_rope=use_rope)
    optim = torch.optim.Adam(model.parameters(), lr=1e-2)

    # Train shift model on random strings of length T.
    # Reset this generator for every run: ablations see the same batches.
    gen = torch.Generator().manual_seed(seed)

    for _ in tqdm(range(steps), disable=not show_progress):
        train_idx = torch.randint(VOCAB_SIZE, (batch_size, T), generator=gen)
        logits = model(train_idx)                   # (B, T) -> (B, T, V)
        target = train_idx.roll(-1, dims=1)         # (B, T)

        if balanced_loss and T > 1:
            # Give wraparound have the total weight of the loss.
            # Note that target is already shifted, so compare same idx
            loss_ordinary = F.cross_entropy(
                logits[:, :-1, :].reshape(-1, VOCAB_SIZE),
                target[:, :-1].reshape(-1),
            )
            loss_wrap = F.cross_entropy(logits[:, -1, :], target[:, -1])
            loss = 0.5 * (loss_ordinary + loss_wrap)
        else:
            # At T=1 there is only one output, so no split is needed.
            loss = F.cross_entropy(
                logits.reshape(-1, VOCAB_SIZE),
                target.reshape(-1),
            )
        optim.zero_grad()
        loss.backward()
        optim.step()

    # Keep valid inputs fixed across train seeds and dropout using generator.
    model.eval()
    T_valid = T if T_valid is None else T_valid
    valid_gen = torch.Generator().manual_seed(10_000 + T_valid)
    valid_idx = torch.randint(VOCAB_SIZE, (4096, T_valid), generator=valid_gen)

    with torch.no_grad():
        valid_logits, valid_attn_weights = model(valid_idx, return_attn=True)
        valid_pred = valid_logits.argmax(dim=-1)
        valid_correct = valid_pred == valid_idx.roll(-1, dims=1)
        position_acc = valid_correct.float().mean(dim=0).cpu()
        mean_attn_weights = valid_attn_weights.mean(dim=(0, 1)).cpu()

    return {
        "model": model,
        "token_acc": valid_correct.float().mean().item(),
        "exact_acc": valid_correct.all(dim=-1).float().mean().item(),
        "position_acc": position_acc,
        "ordinary_acc": position_acc[:-1].mean().item() if T_valid > 1 else None,
        "last_position_acc": position_acc[-1].item(),
        "mean_attn_weights": mean_attn_weights,
    }
