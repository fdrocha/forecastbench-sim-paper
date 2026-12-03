"""Regenerate the manuscript's generated files in place, from the data folder and this checkout's scripts."""
from pathlib import Path
import json, os, shutil, subprocess, sys, tempfile, time
from .experiments import CONDITIONALS_ENV
from .datacheck import pin

ASSETS = Path(__file__).parent/'assets'

# In dependency order: the combined step refits the combined score and writes the cross-world tables from the
# other three steps' files.
STEPS = ['micropolis', 'freeciv', 'starsim', 'combined', 'case-study']
INPUTS = 'datasets/paper-inputs'
FREECIV = 'datasets/freeciv-source/worlds/freeciv/fbsim_v3'
FREECIV_RUN = 'run2_paper'
FREECIV_CANDIDATES = 'datasets/freeciv-candidates'
FREECIV_FRACTIONS = 'datasets/freeciv-source-deliveries/freeciv-v3-daca5a15-v1/sets/draw_v1/selection_fractions_bank_tails_mirrors.json'
MICROPOLIS_NATCOND = 'datasets/micropolis-natcond'
MICROPOLIS_INTCOND = 'datasets/micropolis-intcond'
FREECIV_INTCOND = 'datasets/freeciv-intcond'

def _env(out, extra=()):
    """Environment for a step's scripts: the offline guard first on the path, no production data or engine."""
    env = dict(os.environ)
    # Do not inherit a coauthor's live paper destination or provider config.
    env.pop('PAPER_REPO_PATH', None)
    env.update(PYTHONDONTWRITEBYTECODE='1', MPLBACKEND='Agg', MPLCONFIGDIR=str(out/'mpl'),
               PYTHONPATH=os.pathsep.join([str(ASSETS/'offline'), *map(str, extra), *sys.path]),
               MICROPOLIS_CORE_PATH=str(out/'engine-unavailable'), FBSIM_DATA_DIR=str(out/'no-production-data'))
    return env

def analysis_root(data, analysis):
    """Assemble the Starsim analysis checkout from assets and the archive's cached calls."""
    shutil.copytree(ASSETS/'analysis', analysis)
    old = data/'datasets/analysis-original/results/causal'; dst = analysis/'results/causal'
    # Exact cached call files and required historical reference distributions, no launchers.
    for rel in ['rerun_lowest', 'data/worlds']:
        shutil.copytree(old/rel, dst/rel, dirs_exist_ok=True)
    for name in ['worlds.json', 'worlds_hold.json', 'models.csv']:
        shutil.copyfile(old/'starsim_causal'/name, dst/'starsim_causal'/name)
    return analysis

def stage(inputs, paper):
    """Copy each file of paper-inputs to the same path under the manuscript's data/, if its content differs."""
    changed = []
    for p in sorted(inputs.rglob('*')):
        if not p.is_file(): continue
        dst = paper/'data'/p.relative_to(inputs)
        if dst.is_file() and dst.read_bytes() == p.read_bytes(): continue
        dst.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(p, dst); changed.append(dst)
    return changed

def uncommitted(paper):
    """Uncommitted changes under the manuscript's data/ and figures/, as git status lines; empty outside git."""
    if not (paper/'.git').exists(): return []
    out = subprocess.run(['git', '-C', str(paper), 'status', '--porcelain', '--', 'data', 'figures'], capture_output=True, text=True, check=True)
    return out.stdout.splitlines()

def _commands(step, data, paper, tmp, include_conditionals=False):
    """(env, commands) for a step; a command is an argv list or a callable."""
    py = sys.executable
    if step == 'micropolis':
        # The baselines and the conditionals first: analyze_paper.py draws the baselines in the capability figure (their
        # JSON beside the inputs, which it delivers with the data), and the conditionals' summaries only when they are
        # included in the main results. The conditionals' own figures, tables and macros are always written.
        # analyze_paper.py writes beside its CSVs, so it gets a disposable copy of the inputs.
        shutil.copytree(data/INPUTS/'micropolis', tmp/'inputs')
        env = _env(tmp, [ASSETS/'micropolis']); env['PAPER_REPO_PATH'] = str(paper)
        cmds = [[py, str(ASSETS/'micropolis/scripts/analyze_paper.py'), '--datadir', str(tmp/'inputs'), '--outdir', str(tmp/'figures'), '--no-extra']]
        common = ['--datadir', str(tmp/'inputs'), '--model-names', str(data/INPUTS/'model_names.csv'), '--paper-root', str(paper)]
        natcond = [py, str(ASSETS/'micropolis/scripts/micropolis_natcond.py'), '--natcond', str(data/MICROPOLIS_NATCOND)] + common
        intcond = [py, str(ASSETS/'micropolis/scripts/micropolis_intcond.py'), '--intcond', str(data/MICROPOLIS_INTCOND)] + common
        return env, [[py, str(ASSETS/'micropolis/scripts/micropolis_baselines.py'), '--datadir', str(tmp/'inputs'),
                      '--out', str(tmp/'inputs'/'micropolis_baselines.json')], natcond, intcond] + cmds
    if step == 'freeciv':
        src = data/FREECIV; results = src/'results'; A = ASSETS/'freeciv'
        # micropolis on the path: freeciv_intcond.py shares the Micropolis conditionals' helpers
        env = _env(tmp, [ASSETS/'micropolis']); env.update(FBSIM_SOURCE_ROOT=str(src), FBSIM_RUN=FREECIV_RUN, FBSIM_PAPER_ROOT=str(paper))
        # The interventional conditionals, last and for the new-studies appendix only; skipped on older data folders.
        intcond = [py, str(A/'freeciv_intcond.py'), '--intcond', str(data/FREECIV_INTCOND), '--datadir', str(data/INPUTS/'micropolis'),
                   '--model-names', str(data/INPUTS/'model_names.csv'), '--paper-root', str(paper)]
        if not (data/FREECIV_INTCOND).is_dir():
            def skip_freeciv_intcond():
                print(f'WARNING: no {FREECIV_INTCOND} in the data folder; the FreeCiv interventional conditionals are not scored.')
            intcond = skip_freeciv_intcond
        # The baselines first, from the generator's candidates: the per-model table and the capability figure draw them.
        out = tmp/'freeciv_baselines.json'
        def deliver_freeciv_baselines():
            shutil.copyfile(out, paper/'data/freeciv/freeciv_baselines.json')
        baselines = [[py, str(A/'make_freeciv_baselines.py'), '--sets', str(src/'sets/draw_v1'), '--reports', str(src/'reports'),
                      '--candidates', str(data/FREECIV_CANDIDATES), '--scores', str(results/FREECIV_RUN/'scores_v1/score_items.csv.gz'),
                      '--out', str(out)], deliver_freeciv_baselines]
        return env, baselines + [
            [py, str(A/s), '--paper-root', str(paper)] for s in ['deliver_backing.py', 'make_freeciv_tables.py', 'make_freeciv_difficulty_table.py', 'make_freeciv_family_table.py']] + [
            [py, str(A/'make_freeciv_forecast_files.py'), '--results', str(results/FREECIV_RUN), '--sets', str(src/'sets/draw_v1'), '--out', str(paper/'data/freeciv')],
            [py, str(A/'make_freeciv_grouping.py'), '--one', str(results/'run1_2026-09-09'), '--grouped', str(results/FREECIV_RUN),
             '--shuffled', str(results/'run2_shuffled'), '--paper-root', str(paper)],
            [py, str(A/'effort_check_report.py'), str(results/FREECIV_RUN), str(results/'run2_effort'), str(results/'run2b_2026-09-20/batched'),
             '--run1', str(results/'run1_2026-09-09'), '--out', str(paper/'data/freeciv/freeciv_effort_check.json')],
            [py, str(A/'validation_stats.py'), '--paper-root', str(paper)],
            [py, str(A/'make_freeciv_figs.py'), '--paper-root', str(paper)],
            [py, str(A/'selection_weights.py'), '--sets', str(src/'sets/draw_v1'), '--fractions', str(data/FREECIV_FRACTIONS),
             '--out', str(paper/'data/freeciv/freeciv_selection_weights.csv')],
            [py, str(A/'make_freeciv_macros.py'), '--paper-root', str(paper)], intcond]
    if step == 'starsim':
        analysis = analysis_root(data, tmp/'analysis')
        # The baselines first, from the audit's outputs: integrate_fixed_state.py draws them in its figure and table.
        audit = data/'datasets/starsim-audit/production_v1'
        return _env(tmp), [[py, str(ASSETS/'starsim'/'starsim_baselines.py'), '--audit-root', str(audit), '--analysis-root', str(analysis),
                            '--out', str(paper/'data/starsim/starsim_baselines.json')],
                           [py, str(ASSETS/'starsim'/'integrate_fixed_state.py'), '--paper-root', str(paper), '--analysis-root', str(analysis),
                            '--audit-root', str(audit), '--out', str(tmp/'generated')]]
    if step == 'case-study':
        # The full output (item-level arrays, receipts) stays in the temporary directory; only the plot's data and
        # figure go to the manuscript.
        def case_study():
            from . import case_study as cs
            out = tmp/'output'
            cs.run(*cs.archive_inputs(data), out)
            if json.loads((out/'run-status.json').read_text()).get('status') != 'PASS':
                raise ValueError('case study did not pass')
            for name, dst in cs.PAPER_FILES.items():
                shutil.copyfile(out/name, paper/dst)
        return _env(tmp), [case_study]
    C = ASSETS/'combined'
    # This diagnostic reconstructs the manuscript's nine cells and checks them
    # against the combined fit. It does not cover the additional studies.
    generalization = [] if include_conditionals else [
        [py, str(C/'generalization.py'), '--paper-root', str(paper),
         '--freeciv-scores', str(data/FREECIV/'results'/FREECIV_RUN/'scores_v1/score_items.csv.gz')]]
    return _env(tmp), [[py, str(C/'refit_combined.py'), '--paper-root', str(paper), '--out', str(tmp/'generated')],
                       [py, str(C/'simulator_scores.py'), '--paper-root', str(paper)]] + generalization + [
                       [py, str(C/'make_roster_table.py'), '--paper-root', str(paper)],
                       [py, str(C/'partial_correlations.py'), '--paper-root', str(paper)],
                       [py, str(C/'external_benchmarks.py'), '--paper-root', str(paper)],
                       [py, str(C/'make_validation_tables.py'), '--paper-root', str(paper)],
                       [py, str(C/'make_baseline_table.py'), '--paper-root', str(paper)]]

def run(steps, data, paper, allow_dirty=False, include_conditionals=False):
    unknown = set(steps) - set(STEPS)
    if unknown: raise ValueError(f'Unknown step {", ".join(sorted(unknown))}; choose from {", ".join(STEPS)}')
    steps = [s for s in STEPS if s in steps] if steps else STEPS
    if not (paper/'main.tex').is_file(): raise ValueError(f'{paper} is not the manuscript checkout: no main.tex')
    inputs = data/INPUTS
    if not inputs.is_dir(): raise ValueError(f'Missing {inputs}; FBSIM_DATA_ROOT must be the data archive\'s data/ folder')
    dirty = uncommitted(paper)
    if dirty and not allow_dirty:
        raise ValueError('The manuscript has uncommitted changes under data/ or figures/, which build would overwrite:\n  '
                         + '\n  '.join(dirty) + '\nCommit or discard them, or pass --allow-dirty.')
    start = time.monotonic()
    print(f'paper:  {paper}\ninputs: {inputs}\nsteps:  {", ".join(steps)}')
    if differ := pin():
        print(f'WARNING: the installed scorers differ from the benchmark pin ({", ".join(differ)}); this is not a pinned build.')
    if include_conditionals and 'combined' in steps:
        print('Optional conditional studies enabled: the nine-cell generalization diagnostic is not regenerated; existing diagnostic files describe the original instrument.')
    for p in stage(inputs, paper): print(f'Staged {p.relative_to(paper)}')
    with tempfile.TemporaryDirectory(prefix='fbsim-build-') as t:
        for step in steps:
            tmp = Path(t)/step; tmp.mkdir()
            env, cmds = _commands(step, data, paper, tmp, include_conditionals)
            env[CONDITIONALS_ENV] = '1' if include_conditionals else '0'
            env.setdefault('SOURCE_DATE_EPOCH', '0')  # fixed PDF dates, so an unchanged figure leaves no diff
            for cmd in cmds:
                print(f'\n== {step}: {cmd.__name__ if callable(cmd) else Path(cmd[1]).name}', flush=True)
                cmd() if callable(cmd) else subprocess.run(cmd, env=env, check=True)
    print(f'\nBuilt {", ".join(steps)} in {time.monotonic()-start:.0f}s')
    if (paper/'.git').exists():
        subprocess.run(['git', '-C', str(paper), 'status', '--short', '--', 'data', 'figures'])
