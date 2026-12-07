from vanta_demo.agent import loop


def test_uia_tools_withheld_from_gemini(monkeypatch):
    monkeypatch.delenv("VANTA_UIA_TO_GEMINI", raising=False)
    assert not loop._uia_allowed("gemini")
    assert loop._uia_allowed("groq")
    assert loop._run_tool("uia_snapshot", {}, None, "gemini").startswith("REFUSED")


def test_uia_opt_in(monkeypatch):
    monkeypatch.setenv("VANTA_UIA_TO_GEMINI", "1")
    assert loop._uia_allowed("gemini")
