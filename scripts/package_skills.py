#!/usr/bin/env python3
"""Validate skill resources and build the Guide, Audit and combined ZIP packages."""
from __future__ import annotations

import argparse
from graphlib import CycleError, TopologicalSorter
import hashlib
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import unquote, urlsplit
import zipfile

import yaml

ROOT = Path(__file__).resolve().parents[1]
EXECUTION = ('academic-writing-guide', 'academic-writing-audit')
ALL_SKILLS = ('academic-writing',) + EXECUTION
DOMAINS = ('evidence', 'organization', 'titles', 'prose', 'prose-format', 'visuals', 'citations', 'consistency')
SCRIPTS = ('lint_tex.py', 'lint_text.py', 'language_checks.py')
EMBED_SOURCES = {'CORE': 'shared/core.md', 'READING': 'shared/protocols/reading.md'}
EMBED_LINE = re.compile(
    r'^\[[^\]\n]+\]\((?P<path>[^\s)]+)\)[ \t]+(?P<marker><!-- EMBED:(?P<name>[A-Z]+) -->)[ \t]*$',
    re.M,
)
ROUTE_SECTION = re.compile(r'^## 按当前操作加载[ \t]*\n(.*?)(?=^#{1,2} |\Z)', re.M | re.S)
SKIP = {'.git', 'dist', '__pycache__', '.DS_Store', '.pytest_cache', '.venv'}
RULE_ID = re.compile(r'^## ((?:EVID|ORG|PROSE|VIS|CITE|CONS)-\d{2})\b', re.M)
LINK = re.compile(r'(?<!!)\[[^\]\n]*\]\(([^\s)]+)(?:\s+"[^"]*")?\)')


class PackageError(ValueError):
    """A required source resource or reference needs correction."""


def files(root: Path):
    for path in sorted(root.rglob('*')):
        parts = path.relative_to(root).parts
        if any(p in SKIP or p.startswith('._') or p.endswith('.pyc') for p in parts):
            continue
        if parts[:2] == ('evals', 'runs'):
            continue
        if path.is_file():
            yield path


def markdown_lines(text: str):
    """Yield each line and whether it is outside a fenced example."""
    fence = None
    for line in text.splitlines(keepends=True):
        marker = re.match(r'^\s*(`{3,}|~{3,})', line)
        yield line, fence is None and marker is None
        if fence:
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence):
                fence = None
        elif marker:
            fence = marker[1]


def rewrite_outside_fences(text: str, replace) -> str:
    """Visit the repository's inline Markdown links, leaving code examples intact."""
    return ''.join(LINK.sub(replace, line) if visible else line
                   for line, visible in markdown_lines(text))


def local_target(source: Path, path: str) -> Path:
    # Keep lexical file names so source symlinks become normal packaged files.
    return Path(os.path.abspath(source.parent / unquote(path)))


def check_links(root: Path) -> None:
    for source in files(root):
        if source.suffix != '.md':
            continue

        def check(match):
            url = urlsplit(match[1])
            if url.scheme or url.netloc:
                return match[0]
            target = local_target(source, url.path) if url.path else source
            if not target.exists():
                raise PackageError(f'{source}: missing link target {match[1]}')
            if url.fragment and target.suffix == '.md' and target.is_file():
                body = target.read_text(encoding='utf-8')
                anchors = re.findall(r'<a id="([^"]+)"></a>', body)
                if unquote(url.fragment) not in anchors:
                    raise PackageError(f'{source}: missing anchor {match[1]}')
            return match[0]

        rewrite_outside_fences(source.read_text(encoding='utf-8'), check)


def validate_entry(path: Path, name: str) -> None:
    text = path.read_text(encoding='utf-8-sig')
    front = re.match(r'\A---\s*\n(.*?)\n---\s*\n', text, re.S)
    if front is None:
        raise PackageError(f'{path}: expected YAML frontmatter')
    try:
        fields = yaml.safe_load(front[1])
    except yaml.YAMLError as error:
        raise PackageError(f'{path}: {error}') from error
    if not isinstance(fields, dict) or fields.get('name') != name:
        raise PackageError(f'{path}: name must be {name}')
    description = fields.get('description')
    if not isinstance(description, str) or not 1 <= len(description.strip()) <= 1024:
        raise PackageError(f'{path}: description must contain 1–1024 characters')
    if not text[front.end():].strip():
        raise PackageError(f'{path}: missing skill instructions')


def standard_ids(root: Path) -> set[str]:
    ids: set[str] = set()
    for domain in DOMAINS:
        path = root / 'shared/standards' / f'{domain}.md'
        text = path.read_text(encoding='utf-8')
        found = RULE_ID.findall(text)
        if not found:
            raise PackageError(f'{path}: missing standard IDs')
        for ident in found:
            if ident in ids or f'<a id="{ident.lower()}"></a>' not in text:
                raise PackageError(f'{path}: duplicated ID or missing anchor {ident}')
            ids.add(ident)
    return ids


def local_links(source: Path, text: str) -> set[Path]:
    targets: set[Path] = set()

    def collect(match):
        url = urlsplit(match[1])
        if not url.scheme and not url.netloc and url.path:
            targets.add(local_target(source, url.path))
        return match[0]

    rewrite_outside_fences(text, collect)
    return targets


def entry_paths(root: Path) -> dict[str, Path]:
    return {'academic-writing': root / 'SKILL.md'} | {
        name: root / 'skills' / name / 'SKILL.md' for name in EXECUTION
    }


def check_embed_slots(root: Path, entry: Path, text: str) -> None:
    for name in EMBED_SOURCES:
        marker = f'<!-- EMBED:{name} -->'
        count = text.count(marker)
        if count != 1:
            reason = 'missing' if count == 0 else 'duplicate'
            raise PackageError(f'{entry}: {reason} embed marker {marker}')
    for line, visible in markdown_lines(text):
        if '<!-- EMBED:' not in line:
            continue
        match = EMBED_LINE.fullmatch(line.rstrip('\n')) if visible else None
        if not match or match['name'] not in EMBED_SOURCES:
            raise PackageError(f'{entry}: embed marker must follow its source link on a separate line')
        if local_target(entry, match['path']) != root / EMBED_SOURCES[match['name']]:
            raise PackageError(f'{entry}: wrong source for {match["marker"]}')


def check_routes(root: Path, entries: dict[str, Path]) -> None:
    shared = {root / 'assets/writing-state.md'}
    shared.update(
        path for folder in ('standards', 'protocols', 'tooling')
        for path in files(root / 'shared' / folder)
        if path.suffix == '.md' and path.relative_to(root).as_posix() not in EMBED_SOURCES.values()
    )
    coordinator = entries['academic-writing']
    role_targets = local_links(coordinator, EMBED_LINE.sub('', coordinator.read_text(encoding='utf-8-sig')))
    if role_targets != {entries[name] for name in EXECUTION}:
        raise PackageError(f'{coordinator}: coordinator must link directly to both role entries')

    for name in EXECUTION:
        entry = entries[name]
        text = ''.join(line if visible else '\n'
                       for line, visible in markdown_lines(entry.read_text(encoding='utf-8-sig')))
        sections = ROUTE_SECTION.findall(text)
        if len(sections) != 1:
            raise PackageError(f'{entry}: expected one loading table under 按当前操作加载')
        rows = '\n'.join(line for line in sections[0].splitlines() if line.startswith('|'))
        targets = local_links(entry, rows)
        required = shared | {
            path for path in files(entry.parent / 'references') if path.suffix == '.md'
        }
        if missing := required - targets:
            names = ', '.join(path.relative_to(root).as_posix() for path in sorted(missing))
            raise PackageError(f'{entry}: missing direct route for {names}')
        if targets - required:
            raise PackageError(f'{entry}: loading table must link to local reference files')


def check_reference_cycles(root: Path) -> None:
    resources = {root / 'SKILL.md'}
    resources.update(
        path for folder in ('skills', 'shared', 'assets')
        for path in files(root / folder) if path.suffix == '.md'
    )
    graph = {
        path: (local_links(path, path.read_text(encoding='utf-8-sig')) & resources) - {path}
        for path in sorted(resources)
    }
    try:
        TopologicalSorter(graph).prepare()
    except CycleError as error:
        cycle = ' -> '.join(path.relative_to(root).as_posix() for path in error.args[1])
        raise PackageError(f'link cycle: {cycle}') from error


def validate_source(root: Path) -> None:
    root = root.resolve()
    entries = entry_paths(root)
    for name, entry in entries.items():
        validate_entry(entry, name)
        check_embed_slots(root, entry, entry.read_text(encoding='utf-8-sig'))
    for resource in ('LICENSE', 'shared/protocols/context.md', *EMBED_SOURCES.values()):
        if not (root / resource).is_file():
            raise PackageError(f'Missing resource: {resource}')
    for script in SCRIPTS:
        if not (root / 'scripts' / script).is_file():
            raise PackageError(f'Missing script: {script}')
    standard_ids(root)
    check_links(root)
    check_routes(root, entries)
    check_reference_cycles(root)


def file_mapping(root: Path, stage: Path, name: str) -> dict[Path, Path]:
    target = stage / name
    mapping = {root / 'LICENSE': target / 'LICENSE'}
    if name == 'academic-writing':
        mapping[root / 'SKILL.md'] = target / 'SKILL.md'
    else:
        source = root / 'skills' / name
        mapping.update({p: target / p.relative_to(source) for p in files(source)})
        for folder in ('shared', 'assets'):
            mapping.update({p: target / folder / p.relative_to(root / folder)
                            for p in files(root / folder)})
        for script in SCRIPTS:
            mapping[root / 'scripts' / script] = target / 'scripts' / script
    return mapping


def rewrite_links(text: str, source: Path, destination: Path,
                  mapping: dict[Path, Path]) -> str:
    def replace(match):
        url = urlsplit(match[1])
        if url.scheme or url.netloc or not url.path:
            return match[0]
        target = local_target(source, url.path)
        if target not in mapping:
            raise PackageError(f'{source}: package needs resource {match[1]}')
        relative = Path(os.path.relpath(mapping[target], destination.parent)).as_posix()
        if url.query:
            relative += '?' + url.query
        if url.fragment:
            relative += '#' + url.fragment
        return match[0].replace(match[1], relative, 1)
    return rewrite_outside_fences(text, replace)


def render_entry(root: Path, source: Path, destination: Path,
                 mapping: dict[Path, Path], text: str) -> str:
    entry = rewrite_links(EMBED_LINE.sub(r'\g<marker>', text), source, destination, mapping)
    for name, resource in EMBED_SOURCES.items():
        path = root / resource
        content = path.read_text(encoding='utf-8-sig').strip()
        if not content.startswith('# ') or '<!-- EMBED:' in content:
            raise PackageError(f'{path}: embedded source must start with a heading and contain no embed markers')
        section = ''.join(re.sub(r'^(#{1,5}) ', r'#\1 ', line) if visible else line
                          for line, visible in markdown_lines(content))
        entry = entry.replace(f'<!-- EMBED:{name} -->', rewrite_links(section, path, destination, mapping))
    if '<!-- EMBED:' in entry:
        raise PackageError(f'{source}: unexpanded embed marker')
    return entry


def stage_all(root: Path, stage: Path) -> None:
    entries = {path: stage / name / 'SKILL.md' for name, path in entry_paths(root).items()}
    for name in ALL_SKILLS:
        mapping = file_mapping(root, stage, name)
        links = mapping | entries if name == 'academic-writing' else mapping
        for source, destination in mapping.items():
            if source in entries:
                text = source.read_text(encoding='utf-8-sig')
                data = render_entry(root, source, destination, links, text).encode('utf-8')
            elif source.suffix == '.md':
                text = source.read_bytes().decode('utf-8-sig')
                data = rewrite_links(text, source, destination, links).encode('utf-8')
            else:
                data = source.read_bytes()
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
    check_links(stage)


def build(root: Path, output: Path) -> None:
    root = root.resolve()
    validate_source(root)
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='academic-writing-') as temp:
        stage = Path(temp)
        stage_all(root, stage)
        packages = {name: (name,) for name in EXECUTION}
        packages['academic-writing-skills'] = ALL_SKILLS
        for name, members in packages.items():
            with zipfile.ZipFile(output / f'{name}.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
                for member in members:
                    for path in files(stage / member):
                        archive.write(path, path.relative_to(stage).as_posix())
    sums = ''.join(f'{hashlib.sha256((output / (name + ".zip")).read_bytes()).hexdigest()}  {name}.zip\n'
                   for name in packages)
    (output / 'SHA256SUMS').write_text(sums, encoding='utf-8')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-only', action='store_true', help='validate source resources and links')
    parser.add_argument('--output-dir', default='dist', help='directory for generated ZIP packages')
    args = parser.parse_args(argv)
    try:
        if args.check_only:
            validate_source(ROOT)
            print('Source resources and links passed.')
        else:
            output = Path(args.output_dir)
            build(ROOT, output if output.is_absolute() else ROOT / output)
            print(f'Built Guide, Audit and bundle: {output}')
        return 0
    except (OSError, ValueError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    sys.exit(main())
