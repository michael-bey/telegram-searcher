import os
import logging
import subprocess
from typing import Set

logger = logging.getLogger(__name__)

def cleanup_session_journal(session_path: str) -> None:
    """Clean up SQLite journal files that might cause locks."""
    session_journal = f"{session_path}.session-journal"
    if os.path.exists(session_journal):
        logger.warning(f"Found stale journal file {session_journal}, removing it...")
        try:
            os.remove(session_journal)
            logger.info("Removed stale journal file")
        except Exception as e:
            logger.warning(f"Could not remove journal file: {e}")

def get_processes_holding_file(file_path: str) -> Set[int]:
    """Find processes holding a specific file using lsof."""
    pids = set()
    if not os.path.exists(file_path):
        return pids
        
    try:
        # Use lsof to find processes holding the session file
        result = subprocess.run(
            ["lsof", file_path],
            capture_output=True,
            text=True,
            timeout=2
        )
        if result.returncode == 0 and result.stdout:
            lines = [l for l in result.stdout.strip().split('\n') if l and not l.startswith('COMMAND')]
            for line in lines:
                parts = line.split()
                if len(parts) > 1:
                    try:
                        pid = int(parts[1])
                        if pid != os.getpid():
                            pids.add(pid)
                    except ValueError:
                        pass
    except (subprocess.TimeoutExpired, FileNotFoundError, Exception):
        pass  # lsof not available or other error, skip check
        
    return pids

def check_session_locks(session_path: str) -> None:
    """Check for other processes holding the session file and log warnings."""
    session_file = f"{session_path}.session"
    pids = get_processes_holding_file(session_file)
    
    if pids:
        logger.warning(
            f"Warning: Found {len(pids)} other process(es) (PIDs: {', '.join(map(str, pids))}) "
            f"holding the session file. This may cause database locks. "
            f"Consider killing them: kill {' '.join(map(str, pids))}"
        )
