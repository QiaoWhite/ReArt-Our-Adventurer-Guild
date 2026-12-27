"""Offline source build for Windows x64. See BUILD.md for prerequisites.

No registry edits, downloads, game launches or writes into a game installation.
The kit supplies art and loader binaries, never a substitute for compiled code.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED

HERE = Path(__file__).resolve().parent
RES = HERE / 'resources'
SRC = HERE / 'src'
PLUGIN = 'BepInEx/plugins/ReArt/'
RELEASE = RES / 'release-0.25.1.tsv'
GAME = RES / 'game-files-22403730.tsv'
CSC = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'

TABLES = {
    'Scenery': 'active-scenery.tsv',
    'OptionalScenery': 'native-scenery.tsv',
    'SceneryLayers': 'scenery-layers.tsv',
    'BodySheets': 'bodies16.tsv',
    'BodyParts': 'active-body.tsv',
    'TitleCast': 'title-mesh-sha.tsv',
    'TitleParts': 'animated-title.tsv',
    'ClassImages': 'class-images.tsv',
    'TitleEnvironment': 'title-environment.txt',
    'NpcFallback': 'npc-fallback.tsv',
    'Speech16': 'speech16.tsv',
    'Tactical16': 'tactical16.tsv',
}
MANAGED = (
    'mscorlib', 'System', 'System.Core', 'netstandard', 'UnityEngine',
    'UnityEngine.CoreModule', 'UnityEngine.UIModule', 'UnityEngine.TextRenderingModule',
    'UnityEngine.UI', 'UnityEngine.ImageConversionModule', 'UnityEngine.AnimationModule',
    'Unity.2D.Animation.Runtime', 'Newtonsoft.Json', 'Assembly-CSharp', 'Unity.TextMeshPro',
)
TOOLS = ['/r:System.Drawing.dll', '/r:System.Windows.Forms.dll']
CODE = {'ReArt.dll', 'GuildRepaint.exe'}


def sha(path):
    with path.open('rb') as fp:
        return hashlib.file_digest(fp, 'sha256').hexdigest()


def checked(path, digest):
    if not path.is_file() or sha(path) != digest:
        raise ValueError('Missing or mismatched input: ' + str(path))
    return path


def sources(group):
    # Preserve the original file order. The .NET Framework compiler uses
    # it to order metadata and to name generated iterator state machines.
    order = {
        'Plugin': ('Plugin Starters Portrait Battle BattleHeads FaceFraming Wardrobe Parts '
                   'CustomLooks Fringe SpritePack CityView TerrainArt SceneryArt BodyArt '
                   'TitleParty VisualRegistry TitleMesh TitleCast SpeechFrames FrameDelta DiscoveredSlots'),
        'Editor': 'Installer FrameDelta PackPreview VisualRegistry DiscoveredSlots',
        'Setup': 'LocalSetup GameCopy SetupWindow',
    }
    result = []
    for unit in order[group].split():
        file = SRC / group / (unit + '.cs')
        if not file.is_file():
            file = SRC / 'Shared' / (unit + '.cs')
        if not file.is_file():
            raise FileNotFoundError(unit + '.cs')
        result.append(file)
    return result


def compile_file(target, files, options, resources):
    print('Building', target.name, flush=True)
    args = [CSC, '/nologo', '/utf8output', '/codepage:65001', '/optimize+',
            '/out:' + str(target), *options]
    for key, path in resources.items():
        if ',' in str(path):
            raise ValueError('Use a project path without commas')
        args.append('/resource:' + str(path) + ',' + key)
    subprocess.run([*args, *files], check=True)


def editor(out):
    compile_file(out / 'GuildRepaint.exe', sources('Editor'),
                 ['/target:winexe', *TOOLS], {'Slots': RES / 'installer.tsv'})


def setup(out, spec):
    compile_file(out / 'ReArtSetup.exe', sources('Setup'),
                 ['/platform:x64', '/target:winexe', *TOOLS, '/r:System.IO.Compression.dll'],
                 {'Release': spec, 'GameFiles': GAME})


def plugin(out, managed, core):
    references = [managed / (n + '.dll') for n in MANAGED]
    references += [core / 'BepInEx.dll', core / '0Harmony.dll']
    for path in references:
        if not path.is_file():
            raise FileNotFoundError(path)
    compile_file(out / 'ReArt.dll', sources('Plugin'),
                 ['/noconfig', '/nostdlib', '/target:library', *('/r:' + str(p) for p in references)],
                 {k: RES / v for k, v in TABLES.items()})


def payload(original, new_archive, out, rows):
    """Copy approved art/data unmodified, replacing both EXE/DLL entries from source."""
    expected = {name for name in rows if name.startswith(PLUGIN)}
    seen = set()
    with ZipFile(original) as src, ZipFile(new_archive, 'x', ZIP_DEFLATED, compresslevel=4) as dst:
        for zi in src.infolist():
            name = zi.filename
            if name in seen:
                raise ValueError('Duplicate kit member: ' + name)
            seen.add(name)
            if name.startswith(PLUGIN) and name not in expected:
                raise ValueError('Unexpected mod entry: ' + name)
            if name in {PLUGIN + s for s in CODE}:
                data = (out / Path(name).name).read_bytes()
                rows[name] = [hashlib.sha256(data).hexdigest(), str(len(data))]
            else:
                data = src.read(zi)
                if name in rows and rows[name] != [hashlib.sha256(data).hexdigest(), str(len(data))]:
                    raise ValueError('Unexpected release data: ' + name)
            dst.writestr(name, data)
    if not expected.issubset(seen):
        raise ValueError('Incomplete payload')


def build(temp, game, kit, tools_only):
    if not CSC.is_file():
        raise FileNotFoundError('Use Windows x64 with .NET Framework 4.x and csc.exe')
    lines = RELEASE.read_text(encoding='ascii').splitlines()
    header = lines[0].split('\t')
    rows = {}
    for line in lines[1:]:
        key, digest, length = line.split('\t')
        if key in rows or '..' in key.split('/') or ':' in key or '\\' in key or key.startswith('/'):
            raise ValueError('Bad payload path: ' + key)
        rows[key] = [digest, length]
    if len(rows) != 2195 or len(header) != 9:
        raise ValueError('Unexpected release manifest')
    editor(temp)
    if tools_only:
        setup(temp, RELEASE)
        return
    managed = game / 'Our Adventuring Guild_Data/Managed'
    checked(managed / 'Assembly-CSharp.dll', header[5])
    if kit is None:
        core = game / 'BepInEx/core'
        for name in ('0Harmony.dll', 'BepInEx.dll'):
            checked(core / name, rows['BepInEx/core/' + name][0])
        plugin(temp, managed, core)
        setup(temp, RELEASE)
        return

    original = checked(kit / header[1], header[2])
    loader = checked(kit / header[3], header[4])
    with tempfile.TemporaryDirectory(dir=temp) as folder:
        core = Path(folder)
        with ZipFile(loader) as archive:
            for name in ('0Harmony.dll', 'BepInEx.dll'):
                key = 'BepInEx/core/' + name
                (core / name).write_bytes(archive.read(key))
                checked(core / name, rows[key][0])
        plugin(temp, managed, core)

    package = temp / 'kit'
    package.mkdir()
    new_archive = package / original.name
    payload(original, new_archive, temp, rows)
    header[2] = sha(new_archive)
    spec = temp / 'new-release.tsv'
    records = ['\t'.join(header)] + ['\t'.join([k, *v]) for k, v in rows.items()]
    spec.write_bytes(('\r\n'.join(records) + '\r\n').encode('ascii'))
    setup(temp, spec)
    shutil.copyfile(temp / 'ReArtSetup.exe', package / 'ReArtSetup.exe')
    shutil.copyfile(loader, package / loader.name)
    # Only the public guides and complete upstream notices are included.
    docs = ['README.md', 'CREDITS.md', 'Retained-Parts.tsv', 'START-HERE.html']
    third = ['BepInEx.Harmony.txt', 'BepInEx.txt', 'Harmony.txt', 'HarmonyX.txt',
             'Microsoft.Cci.Pdb.txt', 'Mono.Cecil.txt', 'MonoMod.txt', 'UnityDoorstop.txt',
             'UnityDoorstop-4.6.0-source.zip']
    for key in [*docs, *('ThirdParty/' + n for n in third)]:
        dst = package / key
        dst.parent.mkdir(exist_ok=True)
        shutil.copyfile(kit / key, dst)
    shutil.copyfile(HERE / 'LICENSE', package / 'LICENSE.txt')
    components = ['ReArtSetup.exe', new_archive.name, loader.name, 'LICENSE.txt']
    (package / 'SHA256SUMS.txt').write_text(
        ''.join(sha(package / key) + '  ' + key + '\n' for key in components), encoding='ascii')
    archive_path = temp / 'GuildRepaint-0.25.1-local-build.zip'
    with ZipFile(archive_path, 'x', ZIP_STORED) as z:
        for path in sorted(package.rglob('*')):
            if path.is_file():
                z.write(path, path.relative_to(package).as_posix())
    archive_path.with_suffix('.sha256').write_text(sha(archive_path) + '  ' + archive_path.name + '\n', encoding='ascii')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--game', type=Path, help='Clean game directory or a copy with the pinned loader')
    cli.add_argument('--kit', type=Path, help='Extracted official player kit, to create a matching rebuild')
    cli.add_argument('--out', type=Path, default=HERE / 'dist', help='New directory to create')
    cli.add_argument('--tools-only', action='store_true', help='Build editor and installer without the game')
    args = cli.parse_args()
    if args.tools_only and (args.game or args.kit):
        cli.error('--tools-only does not take --game or --kit')
    if not args.tools_only and not args.game:
        cli.error('Provide --game or use --tools-only')
    out = args.out.resolve()
    game = args.game.resolve() if args.game else None
    kit = args.kit.resolve() if args.kit else None
    if out.exists() or any(out.is_relative_to(root) for root in (game, kit) if root):
        cli.error('Use a new output directory outside the game and kit')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        candidate = Path(temp) / 'build'
        candidate.mkdir()
        build(candidate, game, kit, args.tools_only)
        candidate.rename(out)
    print('Created', out)


if __name__ == '__main__':
    main()
