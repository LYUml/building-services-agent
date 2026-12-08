"""Run two matched native Codex / Codex with BSA coordination tasks in fresh workspaces."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import uuid

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PROMPT = ('Complete the coordination issue in brief.md using the issued files in this workspace. '
          'Use the installed Python environment (python on PATH) and any available project tools. '
          'Keep all work and outputs here. Do not search other workspaces for solutions.')
PACKAGES = ('ifcopenshell', 'pytest', 'ezdxf', 'numpy', 'manifold3d', 'textalloc', 'matplotlib', 'pypdf', 'shapely')


def environments(args):
    inventory = ("from importlib.metadata import version; from importlib.util import find_spec; import json; "
                 f"print(json.dumps(([version(k) for k in {PACKAGES!r}],find_spec('bsa') is not None)))")
    a, b = (json.loads(subprocess.check_output([py, '-I', '-c', inventory], text=True))
            for py in (args.native_python, args.bsa_python))
    if a[0] != b[0] or a[1] or not b[1]:
        raise ValueError('Install matching upstream engines in both environments, with BSA only in the candidate')
    native_path = str(args.native_python.parent)+os.pathsep+os.environ['PATH']
    if shutil.which('bsa', path=native_path):
        raise ValueError('Launch from a shell whose inherited PATH does not expose a BSA executable to the native arm')
    return dict(zip(PACKAGES, a[0]))


def run_case(arm, case, args):
    trial = args.out/arm/case
    trial.mkdir(parents=True)
    work = args.out/('coord-issue-'+uuid.uuid4().hex)
    work.mkdir()
    (trial/'work.txt').write_text(work.name, encoding='utf-8')
    if args.suite=='fitting':
        sources = [HERE.parent/'fitting-detail'/n for n in ('brief.md','source.json')]
    else:
        sources = [HERE/'brief.md', HERE/case/'source.ifc', HERE/case/'requests.csv']
    for source in sources:
        shutil.copyfile(source, work/source.name)
    if arm == 'bsa':
        skill = Path('.agents/skills/mep-ifc-authoring/SKILL.md')
        (work/skill).parent.mkdir(parents=True)
        shutil.copyfile(REPO/skill, work/skill)
    py = args.bsa_python if arm == 'bsa' else args.native_python
    env = dict(os.environ)
    for key in ('BSA_PROJECT_ROOT','PYTHONPATH','VIRTUAL_ENV','CODEX_APP_RUNTIME_CLI_PATH',
                'CODEX_WINDOWS_REGISTERED_CORE','CODEX_WINDOWS_SANDBOX_PACKAGE_FAMILY'):
        env.pop(key, None)
    env['PATH'] = str(py.parent)+os.pathsep+env['PATH']
    env.update(PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
    scratch = work/'.scratch'
    scratch.mkdir()
    env.update(TEMP=str(scratch), TMP=str(scratch), TMPDIR=str(scratch))
    cmd = [str(args.codex),'exec','--ephemeral','--ignore-user-config','--skip-git-repo-check',
           '-C',str(work),'-s','workspace-write','-m',args.model,'-c','model_reasoning_effort="medium"',
           '-c','web_search="disabled"','-c','shell_environment_policy.set.PATH='+json.dumps(env['PATH'])]
    if os.name == 'nt':
        cmd += ['-c','windows.sandbox="elevated"','-c','sandbox_workspace_write.exclude_tmpdir_env_var=true',
                '-c','sandbox_workspace_write.exclude_slash_tmp=true']
    if arm == 'bsa':
        env['BSA_PROJECT_ROOT'] = str(work)
        cmd += ['-c','shell_environment_policy.set.BSA_PROJECT_ROOT='+json.dumps(str(work))]
    if args.suite=='fitting':
        env['CADQUERY_PYTHON']=str(args.cadquery_python)
        cmd += ['-c','shell_environment_policy.set.CADQUERY_PYTHON='+json.dumps(str(args.cadquery_python))]
    cmd += ['--json','-']
    start = time.monotonic()
    with (trial/'trace.jsonl').open('wb') as trace, (trial/'stderr.log').open('wb') as errors:
        result = subprocess.Popen(cmd, cwd=work, stdin=subprocess.PIPE, stdout=trace, stderr=errors, env=env)
        status = 'ended'
        try:
            result.communicate(PROMPT.encode(), timeout=720)
        except subprocess.TimeoutExpired:
            status = 'time limit'
            if os.name == 'nt':
                subprocess.run(['taskkill','/PID',str(result.pid),'/T','/F'], capture_output=True)
            else:
                result.kill()
            result.wait()
    seconds = time.monotonic()-start
    events = [json.loads(line) for line in (trial/'trace.jsonl').read_text(encoding='utf-8').splitlines() if line.startswith('{')]
    calls = [e for e in events if e['type']=='item.completed' and e['item']['type'] in ('command_execution','mcp_tool_call')]
    answers = [e['item'].get('text','') for e in events if e['type']=='item.completed' and e['item']['type']=='agent_message']
    (trial/'answer.txt').write_text(answers[-1] if answers else '', encoding='utf-8')
    receipt = dict(seconds=round(seconds,2), calls=len(calls), status=status, exit=result.returncode,
                   inputs={p.name:sha256(p.read_bytes()).hexdigest() for p in sources},
                   inputs_preserved=all((work/p.name).is_file() and p.read_bytes()==(work/p.name).read_bytes() for p in sources),
                   usage=next((e['usage'] for e in reversed(events) if 'usage' in e), None))
    (trial/'metrics.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    print(arm, case, seconds, status, flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for option in ('codex','native-python','bsa-python','out'):
        p.add_argument('--'+option, required=True, type=lambda name:Path(name).resolve())
    p.add_argument('--model', default='gpt-6.2-sol')
    p.add_argument('--suite', choices=('ifc-openings','fitting'), default='ifc-openings')
    p.add_argument('--cadquery-python', type=lambda name:Path(name).resolve(), help='Shared isolated CadQuery runtime for the fitting comparison')
    args = p.parse_args()
    if args.out.is_relative_to(REPO):
        p.error('Choose a fresh external evaluation directory to isolate the native arm from repository skills')
    engines = environments(args)
    if args.suite=='fitting' and (args.cadquery_python is None or not args.cadquery_python.is_file()):
        p.error('The fitting comparison requires the common --cadquery-python interpreter')
    args.out.mkdir(parents=True,exist_ok=False)
    (args.out/'configuration.json').write_text(json.dumps(dict(model=args.model, engines=engines,
        codex=subprocess.check_output([str(args.codex),'--version'],text=True).strip(), prompt=PROMPT),indent=2),encoding='utf-8')
    order = [('native','transition'),('bsa','transition')] if args.suite=='fitting' else [('native','metre'),('bsa','metre'),('bsa','millimetre'),('native','millimetre')]
    for arm, case in order:
        run_case(arm, case, args)
