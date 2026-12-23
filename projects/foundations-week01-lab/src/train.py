import json
from pathlib import Path
import sys

import typer

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.model import run_ablation

CLI_OPTIONS = {
    "seed": dict(
        default=0,
        help="Random seed for initialization and training batches."
    ),
    "use_rope": dict(
        default=False,
        help="Use rotary position encoding."
    ),
    "balanced_loss": dict(
        default=False,
        help="Give ordinary positions and wraparound equal total loss weight.",
    ),
    "steps": dict(
        default=300,
        min=1,
        help="Number of optimization steps.",
    ),
    "train_length": dict(
        default=5,
        min=1,
        help="Training sequence length.",
    ),
    "valid_length": dict(
        default=None,
        min=1,
        help="Validation length; defaults to the training length.",
    ),
    "batch_size": dict(
        default=128,
        min=1,
        help="Training batch size.",
    ),
    "d_model": dict(
        default=32,
        min=1,
        help="Attention model width.",
    ),
    "dropout": dict(
        default=0.0,
        min=0.0,
        max=1.0,
        help="Attention-weight dropout probability.",
    ),
    "output": dict(
        default=None,
        help="Optional JSON path for metrics and mean attention weights.",
    ),
    "quiet": dict(
        default=False,
        help="Disable the training progress bar.",
    ),
}

app = typer.Typer(
    add_completion=False,
    help="Train and evaluate one circular-left-shift ablation."
)


@app.command()
def main(
    seed: int                   = typer.Option(**CLI_OPTIONS["seed"]),
    use_rope: bool              = typer.Option(**CLI_OPTIONS["use_rope"]),
    balanced_loss: bool         = typer.Option(**CLI_OPTIONS["balanced_loss"]),
    steps: int                  = typer.Option(**CLI_OPTIONS["steps"]),
    train_length: int           = typer.Option(**CLI_OPTIONS["train_length"]),
    valid_length: int | None    = typer.Option(**CLI_OPTIONS["valid_length"]),
    batch_size: int             = typer.Option(**CLI_OPTIONS["batch_size"]),
    d_model: int                = typer.Option(**CLI_OPTIONS["d_model"]),
    dropout: float              = typer.Option(**CLI_OPTIONS["dropout"]),
    output: Path | None         = typer.Option(**CLI_OPTIONS["output"]),
    quiet: bool                 = typer.Option(**CLI_OPTIONS["quiet"]),
) -> None:
    run = run_ablation(
        seed=seed,
        use_rope=use_rope,
        steps=steps,
        T=train_length,
        T_valid=valid_length,
        batch_size=batch_size,
        d_model=d_model,
        dropout=dropout,
        balanced_loss=balanced_loss,
        show_progress=not quiet,
    )
    payload = {
        "seed": seed,
        "use_rope": use_rope,
        "train_length": train_length,
        "valid_length": train_length if valid_length is None else valid_length,
        "steps": steps,
        "batch_size": batch_size,
        "d_model": d_model,
        "dropout": dropout,
        "balanced_loss": balanced_loss,
        "token_acc": run["token_acc"],
        "exact_acc": run["exact_acc"],
        "position_acc": run["position_acc"].tolist(),
        "last_position_acc": run["last_position_acc"],
        "ordinary_acc": run["ordinary_acc"],
        "mean_attn_weights": run["mean_attn_weights"].tolist(),
    }
    report = json.dumps(payload, indent=2)
    typer.echo(report)
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(report + "\n")


if __name__ == "__main__":
    app()
