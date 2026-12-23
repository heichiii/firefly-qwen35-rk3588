"""Freeze three additional unselected 512-token chat inputs before comparing configurations."""
import json
from pathlib import Path
from compare import encode

items = [
    ("zh-design", "请撰写一份给课程答辩委员会的实验设计评审，逐段解释有哪些混杂因素，以及怎样设计对照组。材料如下：", "fixtures/roadmap-original.md"),
    ("code", "Explain this implementation to a systems engineer. Trace how state is initialized, how an error can propagate, and how you would test its behavior. Be specific and give examples.", "cache/upstream/src/engine.rs"),
    ("en-method", "Write a detailed engineering review of the following model card. Discuss how the weight format and numerical choices affect inference, which claims are measured, and what evidence is missing.", Path.home() / "models/community/README.md"),
]
prompts={}
for key,instruction,source in items:
    h=encode(instruction+"\n\nPLACEHOLDER",True)
    marker=encode("PLACEHOLDER")
    at=next(i for i in range(len(h)) if h[i:i+len(marker)]==marker)
    body=encode(Path(source).read_text())
    tail=h[at+len(marker):]
    ids=h[:at]+body[:512-at-len(tail)]+tail
    assert len(ids)==512
    prompts[key]=ids
Path("results/holdout-inputs.json").write_text(json.dumps(prompts))
