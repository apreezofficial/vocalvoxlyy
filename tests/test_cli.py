from vocalvoxlyy.cli.main import main
from vocalvoxlyy.voices import library
from test_profile import make


def test_voices_and_inspect(capsys, tmp_path):
    library.add(make())
    assert main(["voices", "list"]) == 0
    assert "precious" in capsys.readouterr().out
    assert main(["inspect", "precious"]) == 0
    assert '"model": "test-tone"' in capsys.readouterr().out
    assert main(["voices", "export", "precious", "--output", str(tmp_path / "copy.voxlyy")]) == 0
    assert main(["voices", "delete", "precious", "--yes"]) == 0
    assert main(["voices", "import", str(tmp_path / "copy.voxlyy")]) == 0


def test_errors_are_reported_without_traceback(capsys):
    assert main(["inspect", "nobody"]) == 1
    assert "not found" in capsys.readouterr().err


def test_create_without_consent_fails(recording, capsys):
    assert main(["create", "--audio", str(recording), "--name", "x"]) == 1
    assert "consent" in capsys.readouterr().err.lower()
