import json

from hlsentiment.cli import main


def test_synthetic_run_writes_labelled_outputs(tmp_path):
    assert main(["--synthetic", "--out", str(tmp_path)]) == 0
    assert "SYNTHETIC" in (tmp_path / "summary.md").read_text()
    metrics = json.loads((tmp_path / "metrics.json").read_text())
    assert metrics["synthetic"] is True
    assert len(list((tmp_path / "figures").glob("*.png"))) == 5


def test_missing_data_fails_cleanly(tmp_path, capsys):
    assert main(["--trades", str(tmp_path / "x.csv"), "--out", str(tmp_path)]) == 1
    assert "data/README.md" in capsys.readouterr().err
