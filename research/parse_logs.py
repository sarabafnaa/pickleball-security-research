import sys
import re

for i in range(1, 4):
    log_file = f"/Users/sarabafna/pickleball/research/logs/phase2_5_current_suite_run{i}.log"
    print(f"=== RUN {i} ===")
    try:
        with open(log_file, "r") as f:
            lines = f.readlines()
            
        current_fixture = None
        retries = 0
        joern_errors = 0
        for line in lines:
            line = re.sub(r'\x1b\[[0-9;]*m', '', line)
            if line.startswith("[*] Test fixture:"):
                current_fixture = line.strip().split(": ")[1]
                retries = 0
                joern_errors = 0
            elif "Retrying policy inference" in line:
                retries += 1
            elif "NullPointerException" in line or ("error inferring policy" in line and "after retries" not in line):
                joern_errors += 1
            elif "[+] PASS" in line:
                print(f"{current_fixture}: PASS (retries: {retries}, joern_errors: {joern_errors})")
            elif "[-] FAIL" in line:
                print(f"{current_fixture}: FAIL (retries: {retries}, joern_errors: {joern_errors})")
            elif "error creating CPG" in line:
                print(f"{current_fixture}: CPG ERROR (retries: {retries}, joern_errors: {joern_errors})")
            elif "error inferring policy for model" in line and "after retries" in line:
                print(f"{current_fixture}: JOERN ABORT (retries: {retries}, joern_errors: {joern_errors})")
    except Exception as e:
        print(f"Error reading {log_file}")
