"""Pure-Python final delivery seal. Codex runs AFTER source and Claude visual QA.

python -B prepare.py --source <Run_source> --run Run_20261202_Import01 --output <new seal.json>
No app processes are created. Refuses incomplete gates and existing output files.
"""
import argparse
import json
from pathlib import Path
import re
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from contract import load_delivery, read, require, sha, verify_acceptance


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True)
    parser.add_argument('--run', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--acceptance', required=True, help='Codex independent acceptance JSON after actual Claude delivery review')
    args = parser.parse_args()
    require(re.fullmatch(r'Run_[A-Za-z0-9_]+', args.run), 'Run must match Run_[A-Za-z0-9_]+')
    docs = load_delivery(args.source)
    acceptance = read(args.acceptance)
    verify_acceptance(acceptance, docs)
    here = Path(__file__).resolve().parent
    output = Path(args.output).resolve()
    require(output.is_relative_to(here) and output.suffix == '.json', 'Seal must be a fresh JSON inside owned importer folder')
    seal = {'schema': 2, 'run': args.run, 'source_folder': str(docs['folder']),
            'destination': '/Game/Cinematics/BlackCatEnding/' + args.run + '/Animations',
            'source_fingerprints': docs['fingerprints'],
            'importer_fingerprints': {str(p): sha(p) for p in sorted(here.glob('*.py'))},
            'review_acceptance': acceptance,
            'scope': 'Exactly two new animations; no mesh/skeleton/map edits; runtime visual QA remains separate.'}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf8') as stream:
        json.dump(seal, stream, indent=2)
    print(json.dumps({'seal': str(output), 'sha256': sha(output), 'source_files': len(docs['fingerprints']), 'destination': seal['destination']}))


if __name__ == '__main__':
    main()
