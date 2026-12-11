"""Actual RC9 execution/runner bridge with synthetic /proc and disposable regular files."""
import contextlib,io,json,os,signal,stat,subprocess,sys
from types import SimpleNamespace
from unittest import mock
from disktest_core import execution_flow,command_runner,command_builders,models,runtime_errors,storage_state,terminal_ui,constants
from test_enterprise_071 import TargetTree,synthetic_path_stats,block_record
from test_rc9_reader_recovery import opener
def replay(late,flags):
 tree=TargetTree()
 try:
  path=tree.root/'inert.bin'; n=4*constants.MIB; path.write_bytes(b'X'*(2*n))
  desc=opener(tree,flags=flags)
  out=io.StringIO();ui=terminal_ui.UI('never',out);runner=command_runner.Runner(ui,heartbeat=.1)
  config=models.Config(platform='generic-linux',profile='read',job_check='yes',self_test='none')
  exe=execution_flow.Execution(tree.device,config,runner,SimpleNamespace(last_smart={}),ui)
  exe.reader_wait=storage_state.ReaderWaitBudget(per_event=3,total=5,interval=.01)
  runner.tick_interval=0.0;runner.pause_mode='worker';calls=[]
  original=storage_state.collect_target_state
  def observed(device,pins,owners,pgid,**kw):
   records={str(desc):block_record()} if desc.is_symlink() else {}
   # Do not execute hardware inspection. The production decoder reads the
   # isolated proc/sys tree, with no physical block descriptors.
   real_getpgid=os.getpgid
   # The observed PID is synthetic, so its membership must come from
   # the isolated fixture rather than lookup of a nonexistent real PID.
   def getpgid(pid):
    return 41001 if pid==41001 else real_getpgid(pid)
   try:
    with synthetic_path_stats(records),mock.patch.object(os,'getpgid',side_effect=getpgid):
     return original(device,{},owners,pgid,proc_root=str(tree.proc),sys_root=str(tree.sys),**kw)
   finally:
    if desc.is_symlink() and flags=='02104000':desc.unlink()
  def tick():
   calls.append(1)
   if len(calls)!=1:return
   if late:
    status=os.waitid(os.P_PID,runner.active_pid,os.WEXITED|os.WNOWAIT)
    assert status.si_status==0
   exe.watch_target(force=True)
  runner.tick_check=tick
  real_popen=subprocess.Popen
  def spawn(*a,**kw):
   p=real_popen(*a,**kw);os.killpg(p.pid,signal.SIGSTOP);os.waitid(os.P_PID,p.pid,os.WSTOPPED|os.WNOWAIT);return p
  with path.open('r+b') as f:
   assert stat.S_ISREG(os.fstat(f.fileno()).st_mode)
   runner.pass_fds.append(f.fileno())
   argv=command_builders.zero_range_command(tree.device,'/proc/self/fd/%s'%f.fileno(),n,n)
   with mock.patch.object(storage_state,'collect_target_state',observed),contextlib.redirect_stderr(io.StringIO()):
    with (contextlib.nullcontext() if late else mock.patch.object(subprocess,'Popen',side_effect=spawn)):
     try:result=runner.run(argv,timeout=6);stopped=False
     except runtime_errors.TargetStateStop as err:result=err.command_result;stopped=True
  receipt={'late_exit':late,'flags_octal':flags,'status':result.returncode,'interrupted':result.interrupted,
           'stop_kind':result.stop_kind,'wait_seconds':exe.reader_wait.total_wait,'blocked':bool(runner.blocked_reason),
           'actual_exact_file':path.read_bytes()==b'X'*n+b'\0'*n,'native_launches':runner.history.count(argv),
           'terminal_observations':len(runner._terminal_observations),'settled':runner.active is None,
           'reported_clear':'Target consumer cleared' in out.getvalue()}
  if flags=='02104000':
   assert not stopped and not result.interrupted and receipt['actual_exact_file'] and receipt['native_launches']==1 and receipt['settled'] and receipt['wait_seconds']>0 and receipt['reported_clear'], receipt
  else:
   assert stopped and result.interrupted and receipt['blocked']
  return receipt
 finally:tree.close()
print(json.dumps({'scope':'Actual Execution.watch_target/clear_readers, native supervisor and GNU dd on temporary regular files only; synthetic proc/sys target state including synthetic process group lookup, and deterministic scheduling.',
'results':[replay(True,'02104000'),replay(False,'02104000'),replay(True,'02104002')]},indent=2))
