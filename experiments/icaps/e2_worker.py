"""One resource-limited E2 case; independently checks the campaign lock."""
from __future__ import annotations


def main():
    import hashlib
    import json
    import os
    import resource
    import sys
    import time
    from fractions import Fraction
    from pathlib import Path
    from experiments.icaps.runner import load_config
    from experiments.icaps.e2_backend import cases, fingerprints, METHOD

    request = json.load(sys.stdin)
    config = load_config(Path(request['config_path']))
    signature = hashlib.sha256(json.dumps(config, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    if (config['execution']['enabled'] is not True or os.environ.get('CAD_ICAPS_ALLOCATED') != '1'
            or config['experiments']['E2']['methods'] != [METHOD]
            or request['config_sha256'] != signature or request['source_sha256'] != fingerprints()):
        raise RuntimeError('campaign lock, configuration or source fingerprint failed')
    run_id = request['run_id']
    if not run_id or not run_id.replace('-', '').replace('_', '').isalnum():
        raise ValueError('invalid run-id')
    limit = int(config['execution']['memory_limit_gib'] * (1024 ** 3))
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    from cad.evaluation.frontier_overlap_certificate import compile_frontier_flow
    from cad.evaluation.frontier_lp_adapter import adapt_frontier_flow, check_primal
    from cad.evaluation.frontier_numeric import search_frontier_bound
    from experiments.icaps.benchmark import generate

    case = dict(request['case'])
    instance_id = case.pop('case_id')
    if not instance_id or not instance_id.replace('-', '').replace('_', '').isalnum():
        raise ValueError('invalid instance-id')
    if request['case'] not in cases(config):
        raise ValueError('case not present in approved configuration')
    cert_dir = Path('experimental_results/icaps_v2/certificates') / run_id
    cert_path = cert_dir / f'{instance_id}.json'
    if cert_path.exists():
        saved = json.loads(cert_path.read_text(encoding='utf-8'))
        model_json = json.dumps(saved['model'], sort_keys=True, separators=(',', ':'))
        model_sha = hashlib.sha256(model_json.encode()).hexdigest()
        if (saved.get('config_sha256') != signature or saved.get('source_sha256') != request['source_sha256']
                or saved['model'].get('parameters') != case or saved.get('model_sha256') != model_sha
                or not isinstance(saved.get('response'), dict)):
            raise ValueError('existing certificate is inconsistent with this case')
        print(json.dumps(saved['response']))
        return
    start = time.monotonic()
    model = generate(**case)
    flow = compile_frontier_flow(model.blocks, model.weights, model.initial, model.budget, model.constraints)
    constructed = time.monotonic()

    # Product of the nominal uniform marginals induces a feasible path law.
    # The exact checker verifies every LP row, including marginal constraints.
    initial = next(iter(flow['states'][0]))
    mass = {initial: Fraction(1)}
    primal = {}
    for i, block in enumerate(flow['edges']):
        next_mass = {}
        world_mass = model.nominal_marginals[i]
        for state, world, successor, _reward in block:
            value = mass.get(state, Fraction(0)) * world_mass[world]
            if value:
                primal[(i, state, world)] = value
                next_mass[successor] = next_mass.get(successor, Fraction(0)) + value
        mass = next_mass
    program, mapping = adapt_frontier_flow(flow)
    objective = check_primal(program, {mapping[k]: v for k, v in primal.items()})
    if objective is None:
        raise ValueError('constructed primal failed exact validation')
    remaining = config['execution']['timeout_seconds'] - (time.monotonic() - start)
    if remaining <= 0:
        print(json.dumps({'status': 'timeout', 'reason': 'no time remains for numerical search'}))
        return
    result = search_frontier_bound(flow, primal, time_limit_seconds=min(remaining, 3600))
    elapsed = time.monotonic() - start

    def canonical(value):
        if isinstance(value, Fraction):
            return str(value)
        if isinstance(value, (tuple, list)):
            return [canonical(x) for x in value]
        if isinstance(value, frozenset):
            result = [canonical(x) for x in value]
            return sorted(result, key=lambda x: json.dumps(x, sort_keys=True))
        if isinstance(value, dict):
            return {str(k): canonical(v) for k, v in value.items()}
        return value

    model_description = {'parameters': case, 'metadata': model.metadata,
                         'weights': model.weights, 'initial': canonical(model.initial),
                         'blocks': [{'actions': [[a.name, a.target, a.required_origin] for a in b.actions],
                                     'worlds': [[{'failed': o.failed, 'facts': canonical(o.facts)}
                                                 for o in world] for world in b.worlds],
                                     'candidate_order': b.candidate_order,
                                     'reference_order': b.reference_order} for b in model.blocks],
                         'nominal_marginals': canonical(model.nominal_marginals),
                         'constraints': canonical(model.constraints)}
    model_json = json.dumps(model_description, sort_keys=True, separators=(',', ':'))
    model_sha = hashlib.sha256(model_json.encode()).hexdigest()
    cert_dir.mkdir(parents=True, exist_ok=True)
    metrics = {'lp_variables': sum(map(len, flow['edges'])),
               'frontier_states': sum(map(len, flow['states'])),
               'construction_seconds': constructed - start,
               'runtime_seconds': elapsed}
    response = {'status': 'completed' if result.status == 'verified' else 'unknown',
                'metrics': metrics, 'certificate_path': str(cert_path),
                'parameters': {'measured_frontier_width': model.metadata['measured_frontier_width']},
                'solver_status': result.status, 'reason': result.reason}
    certificate = {'model': model_description, 'model_sha256': model_sha,
                   'primal_edges': [[canonical(key), str(value)] for key, value in primal.items()],
                   'primal_objective': str(objective), 'dual_multipliers': canonical(result.multipliers),
                   'dual_bound': str(result.bound) if result.bound is not None else None,
                   'verification': result.status, 'reason': result.reason,
                   'config_sha256': signature, 'source_sha256': request['source_sha256'],
                   'response': response}
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=cert_dir,
                                     prefix=f'.{instance_id}.', delete=False) as out:
        json.dump(certificate, out, sort_keys=True)
        tmp = Path(out.name)
    try:
        os.link(tmp, cert_path)
    finally:
        tmp.unlink(missing_ok=True)
    print(json.dumps(response))


if __name__ == '__main__':
    main()
