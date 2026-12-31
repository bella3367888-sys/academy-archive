"""탭 아이콘(.pti)에 버튼용 min-height 44px 가 걸려 세로로 늘어나지 않는지."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_icon_has_no_tap_min_height():
    css = (ROOT / "assets" / "academy_polish.css").read_text(encoding="utf-8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if ".pti" in sel:
            assert "min-height" not in body
