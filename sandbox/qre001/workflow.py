"""Render adapter: exactly one argument-free synthetic task."""
import json
from render import Retry, TaskContext, Workflows
from runner import ROOT, run, verify_manifest

app = Workflows(default_retry=Retry(max_retries=0, wait_duration_ms=1000), default_timeout=30, default_plan='flex')

@app.task
def evidence_runner(ctx: TaskContext) -> dict:
    revision = verify_manifest(json.loads((ROOT / 'build-manifest.json').read_text()))
    receipt = run(revision, ctx.metadata.task_run_id)
    return receipt

if __name__ == '__main__':
    app.start()
