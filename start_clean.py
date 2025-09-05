#!/usr/bin/env python3
"""
Clean startup script that filters out WINCH signal noise from logs
"""
import subprocess
import sys
import signal
import threading

def filter_logs(process):
    """Filter out WINCH signal messages from the log output"""
    while True:
        try:
            line = process.stdout.readline()
            if not line:
                break
            
            line_str = line.decode('utf-8').strip()
            
            # Skip WINCH signal messages
            if "Handling signal: winch" not in line_str and line_str:
                print(line_str)
                sys.stdout.flush()
        except Exception as e:
            print(f"Error reading logs: {e}")
            break

def main():
    # Start gunicorn process
    cmd = ["gunicorn", "--bind", "0.0.0.0:5000", "--reuse-port", "--reload", "main:app"]
    
    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=1
        )
        
        # Start log filtering thread
        log_thread = threading.Thread(target=filter_logs, args=(process,), daemon=True)
        log_thread.start()
        
        # Wait for process to complete
        process.wait()
        
    except KeyboardInterrupt:
        print("\nShutting down...")
        process.terminate()
        process.wait()
    except Exception as e:
        print(f"Error starting application: {e}")

if __name__ == "__main__":
    main()