"""Build locally with your installed platform SDK. No publishing or device installation."""
from pathlib import Path
from subprocess import run
from shutil import which
import argparse
base=Path(__file__).resolve().parent/'Native'
def tool(name):
    found=which(name)
    if not found:raise SystemExit(f'Missing {name}. See Native/README.txt for prerequisites.')
    return found
def build(platform):
    if platform=='android':
        folder=base/'Android'
        run([tool('gradle'),'--no-daemon',':app:assembleDebug'],cwd=folder,check=True)
        result=folder/'app/build/outputs/apk/debug/app-debug.apk'
    else:
        folder=base/'iOS'
        xcode=tool('xcodebuild')
        run([tool('xcodegen'),'generate'],cwd=folder,check=True)
        run([xcode,'-project','FinchReader.xcodeproj','-scheme','FinchReader',
             '-sdk','iphonesimulator','-configuration','Debug','-derivedDataPath','build',
             '-destination','generic/platform=iOS Simulator','CODE_SIGNING_ALLOWED=NO','build'],cwd=folder,check=True)
        result=folder/'build/Build/Products/Debug-iphonesimulator/FinchReader.app'
    if not result.exists():raise SystemExit('Build command exited without expected output.')
    print(result)
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('platform',choices=['android','ios'])
    build(parser.parse_args().platform)
