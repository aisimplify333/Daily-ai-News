from delivery_watchdog import recover, retry_candidate

def run(**kwargs):
    return dict(id=5, name='Publish website with immutable media archive', head_sha='head',
                status='completed', conclusion='failure', run_attempt=1, **kwargs)

def test_no_duplicate_or_stale_or_unbounded_retry():
    for changes in ({'head_sha':'old'}, {'status':'in_progress'}, {'conclusion':'success'}, {'run_attempt':3}):
        r=run(); r.update(changes)
        assert retry_candidate([r], 'head') is None
    assert retry_candidate([run()], 'head')['id'] == 5

def test_reruns_only_failed_deployment():
    calls=[]
    def api(path, method='GET'):
        calls.append((path,method))
        if path=='branches/main': return {'commit':{'sha':'head'}}
        if path.startswith('actions/runs?'): return {'workflow_runs':[run()]}
        if path.endswith('/jobs'): return {'jobs':[{'name':'publish','conclusion':'failure'}]}
        return {}
    assert recover(api)['action']=='retried_failed_deployment'
    assert calls[-1] == ('actions/runs/5/rerun-failed-jobs','POST')

def test_new_commit_during_check_never_retries_old_site():
    heads=iter(['head','new'])
    def api(path, method='GET'):
        assert method=='GET'
        if path=='branches/main': return {'commit':{'sha':next(heads)}}
        if path.startswith('actions/runs?'): return {'workflow_runs':[run()]}
        return {'jobs':[{'name':'publish','conclusion':'failure'}]}
    assert recover(api)['reason']=='newer_commit_owns_delivery'


def test_never_retries_oversized_legacy_archive():
    legacy = run()
    legacy['name'] = 'pages build and deployment'
    assert retry_candidate([legacy], 'head') is None
