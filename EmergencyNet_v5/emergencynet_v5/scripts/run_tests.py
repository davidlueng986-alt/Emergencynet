"""Pytest-compatible test runner that handles fixtures, parametrize, raises(match=)."""
import importlib.util
import inspect
import sys
import re
import traceback
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent  # script lives in scripts/, package is ../
TESTS = ROOT / "tests"
sys.path.insert(0, str(ROOT))


class _Ctx:
    def __init__(self, exc_types, match=None):
        self.exc_types = exc_types if isinstance(exc_types, tuple) else (exc_types,)
        self.match = match
        self.value = None
    def __enter__(self): return self
    def __exit__(self, et, ev, tb):
        if et is None:
            raise AssertionError(f"Expected {self.exc_types}, got nothing")
        if not issubclass(et, self.exc_types):
            return False
        self.value = ev
        if self.match and not re.search(self.match, str(ev)):
            raise AssertionError(f"Expected pattern {self.match!r} in {ev!r}")
        return True


# ----- pytest shim -----
class _Param:
    def __init__(self, *vals):
        self.vals = vals
class _Mark:
    @staticmethod
    def parametrize(argspec, params, ids=None, **_kw):
        argnames = [a.strip() for a in argspec.split(",")] if isinstance(argspec, str) else list(argspec)
        def deco(fn):
            fn._parametrize = (argnames, list(params))
            return fn
        return deco
    @staticmethod
    def skip(*a, **kw):
        def deco(fn):
            fn._skip = True
            return fn
        return deco

class _MockPytest:
    fixture = staticmethod(lambda *a, **kw: (a[0] if a and callable(a[0]) else (lambda fn: fn)))
    @staticmethod
    def raises(exc, match=None):
        return _Ctx(exc, match=match)
    @staticmethod
    def fail(msg=""): raise AssertionError(msg)
    @staticmethod
    def approx(val, rel=None, abs=None):
        class _A:
            def __init__(self, v): self.v = v
            def __eq__(self, o): return abs is not None and (o-self.v).__abs__() < (abs or 1e-6) or (rel is not None and abs((o-self.v)/self.v) < rel)
        return _A(val)
    mark = _Mark
    
sys.modules['pytest'] = _MockPytest()
import pytest

# ----- runner -----
passed = failed = skipped = 0
failures = []

def _supply_fixture(name, _stack=[]):
    if name == "tmp_path":
        return Path(tempfile.mkdtemp(prefix="ent_test_"))
    return None

def _run_callable(fn, name, *, instance=None):
    """Run fn, with parametrize and tmp_path support."""
    global passed, failed, skipped
    if getattr(fn, "_skip", False):
        skipped += 1
        return
    
    # Parametrize?
    pm = getattr(fn, "_parametrize", None)
    if pm:
        argnames, params = pm
        for p in params:
            if not isinstance(p, (list, tuple)):
                p = (p,)
            kwargs = dict(zip(argnames, p))
            try:
                if instance is not None:
                    fn(instance, **kwargs)
                else:
                    fn(**kwargs)
                passed += 1
            except Exception:
                failed += 1
                failures.append((name + "[" + ",".join(str(x)[:20] for x in p) + "]", traceback.format_exc()))
        return
    
    # Inspect signature for fixtures (e.g. tmp_path)
    sig = inspect.signature(fn)
    kwargs = {}
    skip_fixture_count = 1 if instance is not None else 0
    params = list(sig.parameters.values())[skip_fixture_count:]
    for p in params:
        v = _supply_fixture(p.name)
        if v is not None:
            kwargs[p.name] = v
        elif p.default is inspect.Parameter.empty:
            pass  # let it fail
    
    try:
        if instance is not None:
            fn(instance, **kwargs)
        else:
            fn(**kwargs)
        passed += 1
    except Exception:
        failed += 1
        failures.append((name, traceback.format_exc()))


for test_file in sorted(TESTS.glob("test_*.py")):
    spec = importlib.util.spec_from_file_location(test_file.stem, test_file)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception:
        failed += 1
        failures.append((f"{test_file.name}<load>", traceback.format_exc()))
        continue
    
    for name in dir(mod):
        if name.startswith("test_"):
            obj = getattr(mod, name)
            if callable(obj):
                _run_callable(obj, f"{test_file.name}::{name}")
        elif name.startswith("Test"):
            cls = getattr(mod, name)
            if isinstance(cls, type):
                for m in dir(cls):
                    if m.startswith("test_"):
                        method = getattr(cls, m)
                        if callable(method):
                            inst = cls()
                            _run_callable(method, f"{test_file.name}::{name}.{m}", instance=inst)

print(f"\n{'='*60}")
print(f"Tests: {passed} passed, {failed} failed, {skipped} skipped")
if failures:
    print(f"\nFAILURES (first 20):")
    for fn, tb in failures[:20]:
        print(f"\n--- {fn} ---")
        for line in tb.strip().split("\n")[-5:]:
            print(f"  {line}")
print(f"{'='*60}")
sys.exit(0 if failed == 0 else 1)
