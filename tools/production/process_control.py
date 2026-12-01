"""Bound local subprocess trees so interrupted jobs cannot leave rendering children.

Windows port: a new process group + `taskkill /T /F` replaces start_new_session + killpg.
"""
import subprocess

FLAGS = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)


def kill_tree(pid):
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)


def run_owned(arguments, timeout, **kwargs):
    kwargs.setdefault("creationflags", FLAGS)
    with subprocess.Popen(arguments, **kwargs) as child:
        try:
            stdout, stderr = child.communicate(timeout=timeout)
        except BaseException:
            kill_tree(child.pid)
            child.communicate()
            raise
        return subprocess.CompletedProcess(arguments, child.returncode, stdout, stderr)
