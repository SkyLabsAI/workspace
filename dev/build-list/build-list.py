#!/usr/bin/env -S uv run --script
# /// script
# requires-python = "==3.12.*"
# dependencies = [
#     "pyyaml>=6.0.3",
#     "sexpdata>=1.0.2",
# ]
# ///

# See README.md

import yaml
import os
import os.path
import sys
import argparse
from pathlib import Path
import re
import subprocess
import time
import sexpdata

def replace_extension(fn, is_alias):
    (name, ext) = os.path.splitext(fn)
    match ext:
        case '.t' if is_alias:
            return name
        case _ if is_alias:
            return fn
        case '.v':
            # name = os.path.join('_build',  name)
            return name + ".vo"
        case '.cpp' | '.hpp':
            # name = os.path.join('_build', name)
            return name + '_' + ext[1:] + '.vo'
        case _:
            return fn

def node(tag, args):
    return [sexpdata.Symbol(tag)] + args

def parse_target(fn):
    tgt_type = False
    (_, ext) = os.path.splitext(fn)
    if fn.startswith('@@'):
        fn = fn[2:]
        tgt_type = '@@'
    elif fn.startswith('@'):
        fn = fn[1:]
        tgt_type = '@'
    elif '*' in fn:
        tgt_type = 'pattern'
    else:
        tgt_type = 'file'
    return (tgt_type, os.path.realpath(fn))

def invalid_target_error(tgt, relative_to):
    print(f'invalid target {tgt}')
    print(f'expected one of:')
    print(f'  - a file path relative to {relative_to}')
    print(f'  - a glob pattern ending with *')
    print(f'  - a verbatim dune construct:')
    print(f'    "verbatim: ["rule", "arg1", "arg2"] "')
    print(f'    will insert "(rule arg1 arg2)" in the dune file')
    sys.exit(-1)

def list_to_node(sexp):
    if isinstance(sexp, str):
        return sexp
    elif isinstance(sexp, list):
        hd = sexp[0]
        args = [ list_to_node(a) for a in sexp[1:] ]
        return node(hd, args)
    else:
        print(f'invalid sexp: {sexp}')
        sys.exit(-1)

def make_alias_target(tgt_name, tgts, relative_to):
    deps = []
    tgts = tgts or []
    for init_tgt in tgts:
        if isinstance(init_tgt, str):
            (tgt_type, tgt) = parse_target(init_tgt)
            pwd = os.path.realpath('.')
            tgt = replace_extension(tgt, is_alias=tgt_type in ['@','@@'])
            tgt_rel_path = os.path.relpath(tgt, relative_to)
            if tgt_type == '@':
                deps.append(node('alias_rec', [tgt_rel_path]))
            elif tgt_type == '@@':
                deps.append(node('alias', [tgt_rel_path]))
            elif tgt_type == 'pattern':
                tgt = os.path.join(tgt, '*')
                deps.append(node('glob_files_rec', [tgt_rel_path]))
            else:
                deps.append(node('file', [tgt_rel_path]))
        elif (    isinstance(init_tgt, dict)
              and len(init_tgt) == 1 ):
            verb = init_tgt.get('verbatim') or init_tgt.get('verb')
            if not verb:
                invalid_target_error(init_tgt, relative_to)
                return None
            deps.append(list_to_node(verb))
        else:
            invalid_target_error(init_tgt, relative_to)

    name = node('name', [tgt_name])
    deps = node('deps', deps)
    return node('alias', [name, deps])

def find_root(path):
    """Find the dune workspace that `path` resides in."""
    parent = os.path.dirname(path)
    while parent != path and not os.path.isfile(os.path.join(path, 'dune-workspace')):
        path = parent
        parent = os.path.dirname(path)
    return path

def make_arg_parser():
    parser = argparse.ArgumentParser(
        prog='build-list.py',
        description="Generate Dune aliases from YAML lists of build targets.",
        epilog="Use build-list.py wait --help to monitor an existing watch build.")

    parser.add_argument('filename', nargs='*')
    parser.add_argument('-o', '--output', type=str)
    parser.add_argument('--relative-to', type=str,
                        help='Specify target path relative to this path. Default: .')
    parser.add_argument('-C', '--root', type=str,
                        help='Specify the root of dune workspace. If omitted, find the closest dominating \'dune-workspace\' file')
    return parser

def parse_args():
    parser = make_arg_parser()
    args = parser.parse_args()

    args.filename = [ os.path.realpath(fn) for fn in args.filename ]
    error = False
    for fn in args.filename:
        if not os.path.isfile(fn):
            print(f'File not found: {fn}')
            error = True
    if not args.root:
        if len(args.filename) > 0:
            args.root = find_root(args.filename[0])
            print(f'args.root: {args.root} (calculated)')
        else:
            args.root = os.path.realpath('.')
            print(f'args.root: {args.root} (.)')
    else:
        args.root = os.path.realpath(args.root)

    if args.output:
        args.output = os.path.realpath(args.output)
        out_dir = os.path.dirname(args.output)
        if not os.path.isdir(out_dir):
            print('Directory does not exist: {out_dir}')
            error = True
    elif len(args.filename) == 1:
        args.output = os.path.join(os.path.dirname(args.filename[0]), "dune.inc")
    else:
        print("Missing: output file name")
        error = True
    if args.relative_to:
        args.relative_to = os.path.realpath(args.relative_to)
        rel_dir = os.path.dirname(args.relative_to)
        if not os.path.isdir(rel_dir):
            print('Directory does not exist: {rel_dir}')
            error = True
    if error:
        sys.exit(-1)
    return args

def wait_targets(entries, root):
    """Map workspace-relative outputs to the source paths Dune may report."""
    targets = {}
    for entry in entries:
        if not isinstance(entry, (str, dict)) or not entry:
            raise ValueError(f'Invalid target: {entry!r}')
        if isinstance(entry, dict) or entry.startswith('@') or '*' in entry:
            print(f'Skipping non-file dependency: {entry}', file=sys.stderr)
            continue
        source = (root / entry).resolve().relative_to(root)
        target = Path(replace_extension(str(source), is_alias=False))
        sources = targets.setdefault(target, set())
        sources.add(source)
        if target.suffix in ('.vo', '.output'):
            sources.add(target.with_suffix('.v'))
    return targets


def diagnostic_paths(output, root):
    # Dune reports Rocq errors against the source, often as an absolute path.
    paths = set()
    names = re.findall(r'^File "([^"]+)", lines? ', output, re.MULTILINE)
    names += re.findall(r'^(?:Error: )?No rule found for (.+)$', output, re.MULTILINE)
    for name in names:
        path = (root / name).resolve()
        for base in (root / '_build/default', root):
            if path.is_relative_to(base):
                paths.add(path.relative_to(base))
                break
    return paths


def built(root, target, sources):
    artifact = root / '_build/default' / target
    try:
        stamp = artifact.stat().st_mtime_ns
        return artifact.is_file() and all(
            not (root / src).is_file() or (root / src).stat().st_mtime_ns <= stamp
            for src in sources if src != target
        )
    except FileNotFoundError:
        return False


def wait_for_files(root, targets):
    pending = dict(targets)
    failed = False
    while pending:
        ping = subprocess.run(['dune', 'rpc', 'ping'], cwd=root, capture_output=True, text=True)
        if ping.returncode:
            print(ping.stderr.strip() or 'Dune RPC unavailable', file=sys.stderr)
            print('Still pending:', *pending, file=sys.stderr)
            return 1
        result = subprocess.run(['dune', 'diagnostics'], cwd=root, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if result.returncode:
            print(result.stdout, file=sys.stderr)
            return 1
        errors = diagnostic_paths(result.stdout, root)
        for target, sources in list(pending.items()):
            if target in errors or sources & errors:
                print(f'Error: {target}', flush=True)
                failed = True
            elif built(root, target, sources):
                print(f'Built: {target}', flush=True)
            else:
                continue
            del pending[target]
        if pending:
            time.sleep(2)
    return int(failed)


def wait_command(argv):
    parser = argparse.ArgumentParser(prog='build-list.py wait',
        description='Wait for file targets in an existing Dune watch build.')
    parser.add_argument('name', nargs='?', default='build-list',
                        help='Build list name in dev/build-list (default: build-list)')
    parser.add_argument('-C', '--root', default=os.environ.get('WORKSPACE') or find_root(os.getcwd()),
                        help='Workspace root (default: $WORKSPACE or nearest dune-workspace)')
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    name = args.name.removesuffix('.yml')
    if not name or Path(name).name != name:
        parser.error('expected a build list name')
    path = root / 'dev/build-list' / (name + '.yml')
    print(path, flush=True)
    try:
        entries = yaml.safe_load(path.read_text())
        if not isinstance(entries, list):
            parser.error('expected a YAML list of targets')
        targets = wait_targets(entries, root)
        if not targets:
            parser.error('no file targets to wait for')
        return wait_for_files(root, targets)
    except (OSError, ValueError, yaml.YAMLError) as error:
        parser.error(str(error))


def main():
    if sys.argv[1:2] == ['wait']:
        sys.exit(wait_command(sys.argv[2:]))
    args = parse_args()
    os.chdir(args.root)

    targets = []
    for fn in args.filename:
        (target_name, _) = os.path.splitext(os.path.basename(fn))
        with open(fn, 'r') as file_in:
            data = yaml.load(file_in, Loader=yaml.SafeLoader)
            alias = make_alias_target(target_name, data, relative_to=args.relative_to)
            targets.append(alias)

    with open(args.output, 'w') as file_out:
        for alias in targets:
            sexpdata.dump(alias, file_out, pretty_print=True)
            file_out.write('\n')

if __name__ == '__main__':
    main()
