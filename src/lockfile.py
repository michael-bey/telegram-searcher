import os
import sys
import fcntl
import signal


def _is_process_running(pid: int) -> bool:
    """Check if a process is still running."""
    try:
        # Send signal 0 to check if process exists
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError):
        return False


def acquire_lock(lockfile_path: str = "./data/.lock") -> bool:
    """Acquire a lock file to prevent multiple instances.
    
    Returns True if lock acquired, False if another instance is running.
    """
    os.makedirs(os.path.dirname(lockfile_path), exist_ok=True)
    
    # Check if lock file exists and if the process is still running
    if os.path.exists(lockfile_path):
        try:
            with open(lockfile_path, "r") as f:
                old_pid = int(f.read().strip())
            if not _is_process_running(old_pid):
                # Old process is dead, remove stale lock file
                os.remove(lockfile_path)
        except (ValueError, IOError):
            # Lock file is corrupted or unreadable, remove it
            try:
                os.remove(lockfile_path)
            except:
                pass
    
    try:
        # Create or open lock file
        lock_fd = os.open(lockfile_path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC)
        
        # Try to acquire exclusive lock (non-blocking)
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        
        # Write PID to lock file
        os.write(lock_fd, str(os.getpid()).encode())
        os.fsync(lock_fd)
        
        # Keep file descriptor open (lock is released when process exits)
        # Store it in a module-level variable so it stays open
        acquire_lock._lock_fd = lock_fd
        
        return True
    except (BlockingIOError, OSError):
        # Lock file is locked by another process
        try:
            os.close(lock_fd)
        except:
            pass
        return False


def release_lock():
    """Release the lock file."""
    if hasattr(acquire_lock, '_lock_fd'):
        try:
            fcntl.flock(acquire_lock._lock_fd, fcntl.LOCK_UN)
            os.close(acquire_lock._lock_fd)
            del acquire_lock._lock_fd
        except:
            pass

