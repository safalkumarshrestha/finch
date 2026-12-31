"""Build shareable desktop executables (Windows .exe, macOS .app, Linux binary) with PyInstaller.

Shared builds automatically exclude claude_plan() (personal Claude Code sign-in) so users bring
their own ANTHROPIC_API_KEY, a local Ollama model, or browser AIs in the website builder.

    python build_app.py              build a single-file executable in dist/
    python build_app.py --onedir     build a folder bundle in dist/Finch/
    python build_app.py --portable   also package the Portable/ web app zip in dist/
"""
import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = ['fonts', 'looks.json', 'builder.json', 'chooser.json']
COLLECT_DATA = ['faster_whisper', '_sounddevice_data']
HIDDEN = ['looks', 'browser_ai', 'builder', 'assistant', 'brain', 'chooser', 'practice', 'voice', 'providers', 'anthropic']
WIN_HIDDEN = ['windows_apps', 'comtypes', 'comtypes.stream', 'comtypes.gen.UIAutomationClient',
              'win32api', 'win32con', 'win32gui', 'win32process', 'win32ui', 'psutil']
EXCLUDE = ['pytest', 'unittest', 'matplotlib', 'scipy', 'pandas', 'torch',
           'IPython', 'jupyter', 'notebook', 'PyQt5', 'PyQt6', 'PySide2', 'PySide6',
           'test_assistant', 'test_assistant_window', 'test_brain', 'test_browser_ai',
           'test_builder', 'test_chooser', 'test_controls', 'test_core', 'test_fusion', 'test_learned_tasks',
           'test_looks', 'test_native', 'test_portable', 'test_practice_browser', 'test_release', 'test_skills',
           'test_strategy', 'test_switch_loop', 'test_targets', 'test_task_plan', 'test_vision', 'test_voice',
           'test_windows_apps', 'test_workbench', 'test_world']


def package_portable(dist):
    """Zip the static Portable/ web app so it can be shared independently."""
    out = dist / 'Finch-portable-web.zip'
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zf:
        for item in sorted((HERE / 'Portable').rglob('*')):
            if item.is_file():
                zf.write(item, Path('Finch-Portable') / item.relative_to(HERE / 'Portable'))
    print(f'Portable web package: {out}')
    return out


def build(onedir=False, include_portable=False):
    dist = HERE / 'dist'
    sep = os.pathsep
    args = [
        sys.executable, '-m', 'PyInstaller',
        '--noconfirm', '--clean',
        '--name', 'Finch',
        '--windowed',
        '--onedir' if onedir else '--onefile',
    ]
    for item in DATA:
        src = HERE / item
        if src.exists():
            dest = item if src.is_dir() else '.'
            args.extend(['--add-data', f'{src}{sep}{dest}'])
    for mod in HIDDEN + (WIN_HIDDEN if sys.platform == 'win32' else []):
        args.extend(['--hidden-import', mod])
    for pkg in COLLECT_DATA:
        if importlib.util.find_spec(pkg):
            args.extend(['--collect-data', pkg])
    for mod in EXCLUDE:
        args.extend(['--exclude-module', mod])
    args.append(str(HERE / 'assistant_window.py'))

    subprocess.run(args, cwd=HERE, check=True)

    if sys.platform == 'darwin' and not onedir:
        app = dist / 'Finch.app'
        if app.exists():
            archive = shutil.make_archive(str(dist / 'Finch-macos'), 'zip', dist, 'Finch.app')
            print(f'macOS archive: {archive}')
    elif sys.platform.startswith('linux') and not onedir:
        bin_path = dist / 'Finch'
        if bin_path.exists():
            archive = shutil.make_archive(str(dist / 'Finch-linux'), 'gztar', dist, 'Finch')
            print(f'Linux archive: {archive}')

    if include_portable:
        package_portable(dist)

    target = dist / ('Finch.exe' if sys.platform == 'win32' and not onedir else 'Finch')
    print(f'Built: {target}')
    return target


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--onedir', action='store_true', help='Build a directory bundle instead of a single file')
    cli.add_argument('--portable', action='store_true', help='Also create Finch-portable-web.zip in dist/')
    args = cli.parse_args()
    build(onedir=args.onedir, include_portable=args.portable)


if __name__ == '__main__':
    main()
