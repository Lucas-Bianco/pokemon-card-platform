"""Teaches the facing check which way up a card is, from the card app's catalog pictures.

    ../backend/.venv/Scripts/python.exe scripts/train_facing.py PICTURES_FOLDER

One in six sets is held back and never trained on. The scores printed are for those sets only.
Writes src/cardsorter/facing.npz. Needs PyTorch, which the machine itself doesn't.
"""

import sys
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import torch
from torch import nn

OUT = Path(__file__).parents[1] / "src/cardsorter/facing.npz"
WIDE, HIGH = 30, 42


def held_back(path: Path) -> bool:
    return zlib.crc32(path.stem.rsplit("-", 1)[0].encode()) % 6 == 0


def load(path: Path) -> np.ndarray:
    raw = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
    return cv2.cvtColor(cv2.resize(raw, (2 * WIDE, 2 * HIGH), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)


def roughen(x: torch.Tensor) -> torch.Tensor:
    """As the camera may see them: cut a little wrong, darker or tinted, blurred, with a shiny stripe."""
    n, d = len(x), x.device
    turn = torch.randn(n, device=d) * 0.03
    size = 1 + torch.randn(n, device=d) * 0.03
    move = torch.randn(n, 2, device=d) * 0.03
    grid = torch.stack([
        torch.stack([size * turn.cos(), -turn.sin(), move[:, 0]], 1),
        torch.stack([turn.sin(), size * turn.cos(), move[:, 1]], 1),
    ], 1)
    x = nn.functional.grid_sample(
        x, nn.functional.affine_grid(grid, (n, 3, HIGH, WIDE), align_corners=False),
        padding_mode="border", align_corners=False,
    )
    x = x * (0.5 + 0.8 * torch.rand(n, 1, 1, 1, device=d)) * (1 + 0.1 * torch.randn(n, 3, 1, 1, device=d))
    down = torch.linspace(-1, 1, HIGH, device=d)[None, None, :, None]
    along = torch.linspace(-1, 1, WIDE, device=d)[None, None, None, :]
    at, wide = 2 * torch.rand(n, 1, 1, 1, device=d) - 1, 0.05 + 0.2 * torch.rand(n, 1, 1, 1, device=d)
    shine = 0.5 * torch.rand(n, 1, 1, 1, device=d) * (torch.rand(n, 1, 1, 1, device=d) < 0.5)
    across = (torch.rand(n, 1, 1, 1, device=d) < 0.5).float()
    line = across * down + (1 - across) * along
    return (x + shine * torch.exp(-(((line - at) / wide) ** 2)) + 0.02 * torch.randn_like(x)).clamp(0, 1)


def ready(x: torch.Tensor) -> torch.Tensor:
    return (x - x.mean((1, 2, 3), keepdim=True)) / (x.std((1, 2, 3), keepdim=True) + 0.02)


def main() -> None:
    files = sorted(Path(sys.argv[1]).glob("*.png"))
    with ThreadPoolExecutor(8) as pool:
        pictures = np.stack(list(pool.map(load, files)))
    test = np.array([held_back(f) for f in files])
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    data = torch.from_numpy(pictures).permute(0, 3, 1, 2)
    train, hold = data[~test].to(dev).float() / 255, data[test].to(dev).float() / 255
    print(f"{len(train)} pictures to learn from, {len(hold)} held back from {len({f.stem.rsplit('-', 1)[0] for f in files if held_back(f)})} sets")
    torch.manual_seed(1)
    net = nn.Sequential(
        nn.Conv2d(3, 16, 5, 2), nn.ReLU(), nn.Conv2d(16, 32, 3, 2), nn.ReLU(), nn.Flatten(),
        nn.Linear(32 * 9 * 6, 48), nn.ReLU(), nn.Dropout(0.2), nn.Linear(48, 1),
    ).to(dev)

    def upright(x: torch.Tensor) -> torch.Tensor:
        """Above zero is the right way up. Turning the card over always turns the answer over."""
        x = ready(x)
        return (net(x) - net(x.flip(2, 3)))[:, 0]

    steps, size = 6000, 512
    best = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=0.02)
    plan = torch.optim.lr_scheduler.OneCycleLR(best, 4e-3, steps)
    for step in range(steps):
        x = roughen(train[torch.randint(len(train), (size,), device=dev)])
        loss = nn.functional.softplus(-upright(x)).mean()
        best.zero_grad()
        loss.backward()
        best.step()
        plan.step()
    net.eval()
    with torch.no_grad():
        said = torch.cat([upright(roughen(part)) for _ in range(5) for part in hold.split(2048)])
    for limit in (0, 1, 2, 3, 4, 5):
        print(f"limit {limit}: wrong {(said < -limit).float().mean():.4%}  unsure {(said.abs() <= limit).float().mean():.3%}")
    names = [f.stem for f in files if held_back(f)]
    worst = said.view(5, -1).mean(0).argsort()[:25]
    print("hardest:", [(names[i], round(said.view(5, -1).mean(0)[i].item(), 1)) for i in worst.tolist()])
    w = [p.detach().cpu().numpy().astype(np.float16) for p in net.parameters()]
    np.savez_compressed(OUT, **dict(zip(["c1", "b1", "c2", "b2", "f1", "g1", "f2", "g2"], w)))
    print(OUT.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
