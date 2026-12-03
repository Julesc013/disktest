"""0.8.1 runtime regressions using real PTYs and disposable processes only."""
import unittest

from test_runner_07 import PtySession


class BoundaryPauseInputTests(unittest.TestCase):
    def session(self):
        session = PtySession(self, point=True)
        self.addCleanup(session.close)
        session.wait('Firmware activity continues.')
        session.answer('nonsense')
        session.wait('Choose Yes or No; Enter means No.')
        return session

    def test_invalid_boundary_answer_can_be_corrected_to_resume(self):
        session = self.session()
        session.answer('r')
        session.wait('POINT_RESULT', deadline=2)
        self.assertIn('RESUME_CHECK_OK', session.text)

    def test_invalid_boundary_answer_can_be_corrected_to_skip(self):
        session = self.session()
        session.answer('s')
        session.wait('SkipStep: Operator skipped this step', deadline=2)
        self.assertNotIn('RESUME_CHECK_OK', session.text)

    def test_invalid_boundary_answer_can_be_corrected_to_cancel(self):
        session = self.session()
        session.answer('c')
        session.wait('Quit this run?')
        session.answer('yes')
        session.wait('OperatorQuit: Operator confirmed quit at a safe boundary', deadline=2)
        self.assertNotIn('RESUME_CHECK_OK', session.text)


if __name__ == '__main__':
    unittest.main()
