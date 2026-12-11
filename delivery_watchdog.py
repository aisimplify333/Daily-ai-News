"""Recover only current bounded archive deployments. No content or audio generation."""
import json
import os
import urllib.request
from pathlib import Path


def retry_candidate(runs, head):
    current = [r for r in runs if r.get('head_sha') == head
               and r.get('name') == 'Publish website with immutable media archive']
    if not current:
        return None
    run = max(current, key=lambda r: r['id'])
    if run.get('status') != 'completed' or run.get('conclusion') != 'failure':
        return None
    return run if run.get('run_attempt', 1) < 3 else None


def recover(api):
    head = api('branches/main')['commit']['sha']
    runs = api('actions/runs?per_page=100')['workflow_runs']
    run = retry_candidate(runs, head)
    if not run:
        return {'action': 'none', 'reason': 'no_current_failed_deployment_with_retry_budget'}
    jobs = api(f"actions/runs/{run['id']}/jobs")['jobs']
    if not any(j['name'] == 'publish' and j.get('conclusion') == 'failure' for j in jobs):
        return {'action': 'none', 'reason': 'failure_is_not_deployment_only'}
    # Recheck the branch after reading jobs: never revive an obsolete site.
    if api('branches/main')['commit']['sha'] != head:
        return {'action': 'none', 'reason': 'newer_commit_owns_delivery'}
    api(f"actions/runs/{run['id']}/rerun-failed-jobs", method='POST')
    return {'action': 'retried_failed_deployment', 'run_id': run['id'],
            'previous_attempt': run.get('run_attempt', 1), 'new_tts_calls': 0}


def main():
    repo = os.environ['GITHUB_REPOSITORY']
    token = os.environ['GH_TOKEN']
    def api(path, method='GET'):
        request = urllib.request.Request(f'https://api.github.com/repos/{repo}/{path}',
            data=b'' if method == 'POST' else None, method=method,
            headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
                     'X-GitHub-Api-Version': '2022-11-28'})
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read()
            return json.loads(body) if body else {}
    result = recover(api)
    print(json.dumps(result))
    Path('delivery_watchdog_report.json').write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
