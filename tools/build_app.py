"""Build shareable desktop executables (Windows .exe, macOS .app, Linux binary) with PyInstaller.

Shared builds automatically exclude claude_plan() (personal Claude Code sign-in) so users bring
their own ANTHROPIC_API_KEY, a local Ollama model, or browser AIs in the website builder.

    python -m tools.build_app              build a single-file executable in dist/
    python -m tools.build_app --onedir     build a folder bundle in dist/Finch/
    python -m tools.build_app --portable   also package the older/Portable/ web app zip in dist/
"""
import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
DATA = ['finch/websites/fonts', 'finch/websites/looks.json', 'finch/websites/builder.json', 'finch/ai/chooser.json']
COLLECT_DATA = ['faster_whisper', '_sounddevice_data']
HIDDEN = ['finch.assistant', 'finch.ai.brain', 'finch.ai.chooser', 'finch.ai.practice', 'finch.ai.providers', 'finch.apps.voice',
          'finch.websites.browser_ai', 'finch.websites.builder', 'finch.websites.looks', 'anthropic']
WIN_HIDDEN = ['finch.apps.windows_apps', 'comtypes', 'comtypes.stream', 'comtypes.gen.UIAutomationClient',
              'win32api', 'win32con', 'win32gui', 'win32process', 'win32ui', 'psutil']
EXCLUDE = ['pytest', 'unittest', 'matplotlib', 'scipy', 'pandas', 'torch',
           'IPython', 'jupyter', 'notebook', 'PyQt5', 'PyQt6', 'PySide2', 'PySide6']


def package_portable(dist):
    """Zip the static Portable/ web app so it can be shared independently."""
    out = dist / 'Finch-portable-web.zip'
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zf:
        for item in sorted((HERE / 'older/Portable').rglob('*')):
            if item.is_file():
                zf.write(item, Path('Finch-Portable') / item.relative_to(HERE / 'older/Portable'))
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
            dest = src.name if src.is_dir() else '.'
            args.extend(['--add-data', f'{src}{sep}{dest}'])
    for mod in HIDDEN + (WIN_HIDDEN if sys.platform == 'win32' else []):
        args.extend(['--hidden-import', mod])
    for pkg in COLLECT_DATA:
        if importlib.util.find_spec(pkg):
            args.extend(['--collect-data', pkg])
    for mod in EXCLUDE:
        args.extend(['--exclude-module', mod])
    args.extend(['--paths', str(HERE), str(HERE / 'finch' / '__main__.py')])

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
