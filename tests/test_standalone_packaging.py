"""Directory build/staging contracts; no compiler, game or network needed."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest


ROOT = Path(__file__).resolve().parents[1]


def load_script(name):
    spec = spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_build_modes_keep_common_inputs(tmp_path):
    builder = load_script("build_exe_nuitka")
    args = SimpleNamespace(out=tmp_path, jobs=2, compiler="auto", no_report=True,
                           remove_output=False)
    onefile = builder.build_command(args)
    args.standalone = True
    folder = builder.build_command(args)
    assert "--onefile" in onefile and "--standalone" not in onefile
    assert "--standalone" in folder and not any(arg.startswith("--onefile") for arg in folder)
    assert [arg for arg in onefile if not arg.startswith("--onefile")] == [
        arg for arg in folder if arg != "--standalone"
    ]
    assert builder.DEFAULT_OUT != builder.DEFAULT_STANDALONE_OUT


def make_dist(parent):
    source = parent / "server.dist"
    files = {"AgentLoopServer.exe": b"test entry", "python312.dll": b"test runtime",
             "agent_loop/prompts/item.txt": b"test bundled prompt",
             "websockets/speedups.pyd": b"test extension"}
    for name, content in files.items():
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return source, files


def test_standalone_preserves_nested_payload_in_zip(tmp_path):
    pack = load_script("pack_release")
    source, files = make_dist(tmp_path)
    root = tmp_path / "staging" / pack.MOD_DIR_NAME
    data = root / "ModAssets"
    pack.stage_standalone(data, source)
    assert not (data / pack.EXE_NAME).exists()
    assert r'ModAssets\\AgentLoop' in (ROOT / "csharp/app/ModPaths.cs").read_text(encoding="utf-8")
    out = tmp_path / "zips"
    archive = pack.make_zip(root, out, "pilot", overwrite=False)
    with ZipFile(archive) as z:
        for name, content in files.items():
            assert z.read(f"{pack.MOD_DIR_NAME}/ModAssets/{pack.RUNTIME_DIR}/{name}") == content
    original = archive.read_bytes()
    with pytest.raises(FileExistsError):
        pack.make_zip(root, out, "pilot", overwrite=False)
    assert archive.read_bytes() == original


def test_pilot_cli_uses_fixture_assets_and_writes_a_new_zip(tmp_path, monkeypatch):
    pack = load_script("pack_release")
    source, files = make_dist(tmp_path)
    repo = tmp_path / "checkout"
    (repo / "prompts").mkdir(parents=True)
    (repo / "prompts" / "test.txt").write_text("pilot prompt", encoding="utf-8")
    (repo / "config.example.json").write_text('{"llm":{"api_key":""}}', encoding="utf-8")
    dll = repo / "csharp" / "bin" / "Release" / "MOD_Jgmg5L.dll"
    dll.parent.mkdir(parents=True)
    dll.write_bytes(b"fixture DLL")
    monkeypatch.setattr(pack, "REPO", repo)
    monkeypatch.setattr(pack, "NUITKA_VENV", tmp_path / "empty-venv")
    monkeypatch.setenv("GGBH_GAME_ROOT", str(tmp_path / "game-that-pilot-must-not-use"))
    monkeypatch.setattr(pack, "guess_game_root", lambda: pytest.fail("pilot probed real game"))
    monkeypatch.setattr(pack, "guess_mod_project", lambda: pytest.fail("pilot probed real editor"))
    stage, out = tmp_path / "stage", tmp_path / "output"
    monkeypatch.setattr("sys.argv", ["pack_release.py", "--standalone-dir", str(source),
                                     "--stage", str(stage), "--zip", "--out", str(out)])
    pack.main()
    root = stage / pack.MOD_DIR_NAME
    assert "本地试验包" in (root / "安装说明.txt").read_text(encoding="utf-8")
    with ZipFile(out / f"{pack.MOD_DIR_NAME}-standalone-pilot.zip") as archive:
        for name, content in files.items():
            assert archive.read(f"{pack.MOD_DIR_NAME}/ModAssets/{pack.RUNTIME_DIR}/{name}") == content
        assert archive.read(f"{pack.MOD_DIR_NAME}/ModAssets/config.json") == b'{"llm":{"api_key":""}}'


@pytest.mark.parametrize("invalid", ["missing-runtime", "included-config", "mixed-layout"])
def test_standalone_rejects_bad_or_mixed_input(tmp_path, invalid):
    pack = load_script("pack_release")
    source, _ = make_dist(tmp_path)
    data = tmp_path / "ModAssets"
    data.mkdir()
    if invalid == "missing-runtime":
        (source / "python312.dll").unlink()
    elif invalid == "included-config":
        (source / "config.json").write_text("{}", encoding="utf-8")
    else:
        (data / pack.EXE_NAME).write_bytes(b"existing onefile fixture")
    with pytest.raises(SystemExit):
        pack.stage_standalone(data, source)
    assert not (data / pack.RUNTIME_DIR).exists()


@pytest.mark.parametrize("extra", [("--deploy",), ("--install-to-project",), ("--allow-dev-paths",), ()])
def test_pilot_cli_cannot_deploy_or_replace_stage(tmp_path, monkeypatch, extra):
    pack = load_script("pack_release")
    source, _ = make_dist(tmp_path)
    stage = tmp_path / "stage"
    if not extra:
        stage.mkdir()
    monkeypatch.setattr("sys.argv", ["pack_release.py", "--standalone-dir", str(source),
                                     "--stage", str(stage), *extra])
    with pytest.raises(SystemExit) as exc:
        pack.main()
    assert exc.value.code == 2
    assert stage.exists() == (not extra)
