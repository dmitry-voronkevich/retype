from pathlib import Path

try:
    import tomllib
except ImportError:
    import tomli as tomllib

from packaging.requirements import Requirement
from packaging.utils import parse_wheel_filename
import yaml


ROOT = Path(__file__).resolve().parents[1]


def test_windows_ci_uses_supported_python_and_locked_test_group():
    workflow = yaml.safe_load((ROOT / '.github/workflows/run-tests.yml').read_text())
    job = workflow['jobs']['run-tests']
    assert workflow['env']['PYTHON_VERSION'] == '3.11'
    assert job['runs-on'] == 'windows-latest'
    assert job['env']['QT_QPA_PLATFORM'] == 'windows'
    steps = job['steps']
    assert any(step.get('uses') == 'actions/setup-python@v5' for step in steps)
    assert any(step.get('uses') == 'astral-sh/setup-uv@v5' for step in steps)
    assert any(step.get('run') == 'uv sync --locked --group test' for step in steps)
    assert any(step.get('run') == 'uv run --locked --group test pytest' for step in steps)


def test_lockfile_has_a_windows_pyqt_runtime_wheel():
    with (ROOT / 'pyproject.toml').open('rb') as source:
        project = tomllib.load(source)
    with (ROOT / 'uv.lock').open('rb') as source:
        lockfile = tomllib.load(source)
    requirements = [Requirement(item) for item in project['project']['dependencies']]
    windows = [item for item in requirements if item.name.lower() == 'pyqt5-qt5'
               and item.marker.evaluate({'sys_platform': 'win32'})]
    assert len(windows) == 1
    assert str(windows[0].specifier) == '==5.15.2'
    package = next(item for item in lockfile['package']
                   if item['name'] == 'pyqt5-qt5' and item['version'] == '5.15.2')
    assert any('win_amd64' in {tag.platform for tag in parse_wheel_filename(
        wheel['url'].rsplit('/', 1)[-1])[3]} for wheel in package['wheels'])
