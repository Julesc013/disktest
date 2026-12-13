"""Shared invocation fixtures. Test cases own the expected outcomes."""
import contextlib
import io
from unittest import mock
from disktest import engine
from disktest import simulation


def invoke(args, choose=None):
    out, prompts, runners = io.StringIO(), [], []
    real_runner = simulation.SimRunner
    def factory(*a, **kw):
        result = real_runner(*a, **kw)
        runners.append(result)
        return result
    def answer(prompt):
        prompts.append(prompt)
        if len(prompts) > 30:
            raise AssertionError('Unbounded prompt loop: ' + repr(prompts))
        if prompt.startswith('Does this model'):
            return 'yes'
        if prompt.startswith('Quit this run?'):
            return 'yes'  # These transcript cases deliberately finish their selected stop.
        value = choose(prompt, prompts) if choose else ''
        return '1' if prompt.startswith('Device') and not value else value
    with contextlib.redirect_stdout(out), mock.patch('builtins.input', side_effect=answer), \
            mock.patch.object(simulation, 'SimRunner', side_effect=factory):
        code = engine.main(args)
    return code, out.getvalue(), prompts, runners
