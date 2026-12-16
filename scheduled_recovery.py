"""Resume same-date saved writing and voice takes before a scheduled retry."""
import json
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def checkpoint(folder, date):
    root = Path(folder)
    # A completed master must be recovered for publication, never regenerated.
    if (root / f'podcast_{date}.mp3').exists():
        return 'completed_master'
    # Prefer the exact script closest to TTS. A substantive length checkpoint
    # must not be discarded in favor of an earlier, shorter fact candidate.
    for name in (f'script_pre_tts_{date}.txt', 'script_editorial_blocked.txt',
                 f'script_fact_repaired_{date}.txt',
                 f'script_length_checkpoint_{date}.txt',
                 f'script_fact_candidate_{date}.txt'):
        p = root / name
        if p.is_file() and p.stat().st_size and all((root / f).exists() for f in
                ('grounded_story_slate.json','story_slate_decision.json')):
            return name
    return None


def require_not_superseded(master_sha, date, root=Path('.')):
    """A documented factual repair cannot be bypassed by a scheduled restore."""
    for path in (Path(root)/'producer_desk'/'recovery_edits').glob(date+'-repair-*.json'):
        plan = json.loads(path.read_text())
        if plan.get('date') == date and plan.get('source_sha256') == master_sha:
            raise RuntimeError('Completed master has an authorized targeted repair plan: '+str(path)+
                               '. Preserve it; do not rescore or publish the superseded master.')


def main():
    date = os.environ['RECOVERY_RUN_DATE']
    repo = os.environ['GITHUB_REPOSITORY']
    current = int(os.environ['GITHUB_RUN_ID'])
    def gh(*args):
        return subprocess.check_output(['gh', *args], text=True)
    runs = json.loads(gh('api', f'repos/{repo}/actions/workflows/daily_podcast.yml/runs?per_page=30'))['workflow_runs']
    candidates = [r for r in runs if r['id'] != current and
        r.get('head_branch') == 'main' and r.get('created_at','').startswith(date)
        and r.get('conclusion') in ('failure','timed_out')]
    for run in sorted(candidates, key=lambda r:r['id'], reverse=True)[:5]:
        dest = Path(tempfile.mkdtemp(prefix='scheduled-recovery-', dir=os.environ['RUNNER_TEMP']))
        try:
            gh('run','download',str(run['id']),'--repo',repo,'--name',
               'the-ai-edge-v3-1-hybrid-tts-artifacts','--dir',str(dest))
        except subprocess.CalledProcessError:
            continue
        name = checkpoint(dest,date)
        if name == 'completed_master':
            from recover_completed_episode import restore
            master = dest / f'podcast_{date}.mp3'
            digest = hashlib.sha256(master.read_bytes()).hexdigest()
            require_not_superseded(digest, date)
            restore(dest, date, digest)
            print(json.dumps({'recovery_run': run['id'], 'recovery': 'completed_master',
                              'sha256': digest, 'new_tts_calls': 0}))
            return
        if not name:
            continue
        target = dest / f'script_fact_repaired_{date}.txt'
        if dest / name != target:
            shutil.copy2(dest / name,target)
        with open(os.environ['GITHUB_ENV'],'a') as env:
            env.write(f'EPISODE_RECOVERY_DIR={dest}\n')
        # Freshness and date validation still run in load_recovery before use.
        cache = Path('.tts_cache'); cache.mkdir(exist_ok=True)
        try:
            gh('run','download',str(run['id']),'--repo',repo,'--name',
               'voice-recovery-'+str(run['id']),'--dir',str(cache))
        except subprocess.CalledProcessError:
            pass
        print(json.dumps({'recovery_run':run['id'],'checkpoint':name,'date':date}))
        return
    print(json.dumps({'date':date,'recovery':'no_same_day_checkpoint'}))


if __name__ == '__main__':
    main()
