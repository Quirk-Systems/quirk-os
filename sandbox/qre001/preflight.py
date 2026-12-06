"""Local receipt and Blueprint scope verification; optional full Render schema."""
import argparse
import json
from pathlib import Path
from jsonschema import Draft202012Validator
import yaml
from runner import ROOT, sources, validate

EXPECTED = {'services': [{'type': 'workflow', 'name': 'quirk-evidence-runner-sandbox',
                          'runtime': 'python', 'region': 'ohio', 'rootDir': 'sandbox/qre001',
                          'buildCommand': 'python -m pip install -r requirements.txt && python runner.py && python runner.py --build-manifest',
                          'startCommand': 'python workflow.py', 'autoDeployTrigger': 'off'}]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--receipt', type=Path, default=ROOT / 'local-receipt.json')
    parser.add_argument('--render-schema', type=Path, help='Locally retrieved official Render JSON schema')
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_text())
    validate(receipt)
    if not receipt['passed'] or receipt['source'] != sources():
        raise SystemExit('receipt does not establish passing results for current files')
    blueprint = yaml.safe_load((ROOT / 'render.yaml').read_text())
    if blueprint != EXPECTED:
        raise SystemExit('Blueprint outside QRE-001 approved pilot shape')
    if args.render_schema:
        Draft202012Validator(json.loads(args.render_schema.read_text())).validate(blueprint)
    print(json.dumps({'receipt_valid': True, 'source_match': True, 'blueprint_scope_valid': True,
                      'full_render_schema_checked': args.render_schema is not None}, sort_keys=True))


if __name__ == '__main__':
    main()
