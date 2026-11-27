import importlib.util
import json
import random
from pathlib import Path

from logmind.cloudops_prompt import completion, messages
from logmind.schemas import PromptInput

ROOT = Path(__file__).resolve().parents[1]


def load_render(path):
    spec = importlib.util.spec_from_file_location("bundle_render", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_render_matches_prompt_module(tmp_path):
    import sys

    sys.path.insert(0, str(ROOT / "scripts"))
    import cloudops_build_bundle as b

    (tmp_path / "render.py").write_text(b.RENDER_PY)
    render = load_render(tmp_path / "render.py")
    menu = json.loads((ROOT / "data/cloudops/root_cause_menu.json").read_bytes())
    view = PromptInput(
        incident_id="cb-x", observations=[{"id": "a", "kind": "status", "text": "t é"}]
    )
    names = random.Random(1).sample(sorted(menu), 9)
    assert render.messages(
        json.dumps(view.model_dump(), ensure_ascii=False), names, menu
    ) == messages(view, names, menu)
    assert render.completion("cb-x", names[0]) == completion(view, names[0])
