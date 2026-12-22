"""A24/A28. No real account changes. Keep the invoking operator in charge of output."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import os
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import call, Mock, patch

from disktest import bootstrap


SUDO = dict(SUDO_USER="operator", SUDO_UID="1020", SUDO_GID="1100")
ACCOUNT = SimpleNamespace(pw_name="operator", pw_uid=1020, pw_gid=1100, pw_dir="/home/operator")


def system(uid=0, **env):
    host = Mock(spec=os)
    host.environ = dict(HOME="/root", XDG_CONFIG_HOME="/untrusted", XDG_STATE_HOME="/untrusted",
                        TMPDIR="/root/work", **env)
    host.getuid.return_value = host.geteuid.return_value = uid
    host.getresuid.return_value = (1020,)*3
    host.getresgid.return_value = (1100,)*3
    host.getgroups.return_value = []
    return host


class OperatorAccount(TestCase):
    def launch(self, host, expected, account=ACCOUNT):
        out, err = StringIO(), StringIO()
        with patch.object(bootstrap, "os", host), patch("pwd.getpwuid", return_value=account), \
                redirect_stderr(err), redirect_stdout(out):
            result = bootstrap.main(["--version"])
        self.assertEqual(result, expected, err.getvalue())
        self.assertEqual(out.getvalue().startswith("disktest "), expected == 0)
        self.assertEqual(bool(err.getvalue()), expected != 0)

    def test_restore_login_account_even_if_sudo_preserved_other_paths(self):
        host = system(**SUDO)
        self.launch(host, 0)
        self.assertEqual([c for c in host.method_calls if c[0].startswith("set")], [
            call.setgroups([]), call.setresgid(1100,1100,1100), call.setresuid(1020,1020,1020)])
        self.assertEqual(host.environ["HOME"], ACCOUNT.pw_dir)
        self.assertEqual(host.environ["USER"], ACCOUNT.pw_name)
        self.assertFalse({"TMPDIR","XDG_CONFIG_HOME","XDG_STATE_HOME","SUDO_UID"} & host.environ.keys())

    def test_do_not_enter_application_with_conflicting_or_partial_identity(self):
        for change in (dict(SUDO_USER="other"),dict(SUDO_GID="0"),dict(SUDO_UID=""),
                       dict(SUDO_UID="-1"),dict(SUDO_UID="1021"),dict(SUDO_GID="1101")):
            host = system(**{**SUDO, **change})
            with self.subTest(change=change):
                self.launch(host, 125)
                host.setgroups.assert_not_called()
        self.launch(system(SUDO_UID="1020"), 125)
        for path in ("", "/", "relative", "/home/../root"):
            self.launch(system(**SUDO), 125, SimpleNamespace(**{**vars(ACCOUNT),"pw_dir":path}))

    def test_unchanged_ids_retained_groups_and_failed_drops_never_run_the_cli(self):
        for failed in ("setgroups","setresgid","setresuid","getresuid","getresgid","getgroups"):
            with self.subTest(failed=failed):
                host = system(**SUDO)
                if failed.startswith("set"):
                    getattr(host, failed).side_effect = PermissionError("denied")
                else:
                    getattr(host, failed).return_value = [0] if failed=="getgroups" else (0,0,0)
                self.launch(host, 125)
                self.assertEqual(host.environ["HOME"], "/root")

    def test_direct_administrator_and_ordinary_invocations_keep_their_own_defaults(self):
        for host in (system(), system(1020,**SUDO)):
            before = host.environ.copy()
            self.launch(host, 0)
            self.assertEqual(host.environ, before)
            host.setresuid.assert_not_called()
            host.setgroups.assert_not_called()
