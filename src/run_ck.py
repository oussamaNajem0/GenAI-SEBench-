"""
GenAI-SEBench: CK Metrics Extraction Orchestrator
Automates the execution of the CK static analysis tool on mined Java commits.
"""

import os
import json
import subprocess
import glob
from pathlib import Path
from tqdm import tqdm

# Configuration
RAW_DATA_DIR = "data/raw"
METRICS_DIR = "data/metrics"
REPOS_DIR = "repos"  # Where we temporarily clone the repos
CK_JAR_PATH = "tools/ck.jar"

def setup_directories():
    """Ensure required output directories exist."""
    os.makedirs(METRICS_DIR, exist_ok=True)
    os.makedirs(REPOS_DIR, exist_ok=True)
    
    if not os.path.exists(CK_JAR_PATH):
        raise FileNotFoundError(f"CK tool not found at {CK_JAR_PATH}. Please download it.")

def clone_or_update_repo(project_name: str, repo_url: str) -> str:
    """Clone the repository if it doesn't exist, or fetch latest."""
    repo_path = os.path.join(REPOS_DIR, project_name)
    if not os.path.exists(repo_path):
        print(f"[*] Cloning {project_name}...")
        subprocess.run(["git", "clone", repo_url, repo_path], check=True, capture_output=True)
    else:
        # Just to ensure we have the latest metadata before checking out specific hashes
        subprocess.run(["git", "-C", repo_path, "fetch", "--all"], check=True, capture_output=True)
    return repo_path

def run_ck_analysis(repo_path: str, commit_hash: str, output_prefix: str):
    """Checkout a specific commit and run the CK tool."""
    # Checkout the specific commit
    try:
        subprocess.run(["git", "-C", repo_path, "checkout", "-f", commit_hash], 
                        check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        print(f"[-] Failed to checkout commit {commit_hash} in {repo_path}. Skipping.")
        return False

    # Run CK
    # Usage: java -jar ck.jar <project_dir> <use_jars(true/false)> <max_files> <variables_and_fields(true/false)> <output_dir>
    # We output to the METRICS_DIR with a prefix (e.g., junit4_abc123)
    cmd = [
        "java", "-jar", CK_JAR_PATH,
        repo_path,
        "false", "0", "true", 
        os.path.join(METRICS_DIR, output_prefix)
    ]
    
    try:
        # We suppress output as CK can be very noisy
        subprocess.run(cmd, check=True, capture_output=True)
        return True
    except subprocess.CalledProcessError as e:
        print(f"[-] CK analysis failed for {output_prefix}: {e.stderr.decode('utf-8')[:200]}")
        return False

def process_project(jsonl_file: str):
    """Process a single JSONL file containing mined commits."""
    project_name = os.path.basename(jsonl_file).replace("_bugfixes.jsonl", "")
    
    # Read repo URL from our projects.csv (Quick lookup)
    import pandas as pd
    try:
        df_projects = pd.read_csv("data/projects.csv")
        repo_url = df_projects.loc[df_projects['project_name'] == project_name, 'repo_url'].iloc[0]
    except (FileNotFoundError, IndexError):
        print(f"[-] Could not find repo URL for {project_name} in projects.csv. Skipping.")
        return

    repo_path = clone_or_update_repo(project_name, repo_url)
    
    # Load commits
    with open(jsonl_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()
        
    print(f"\n[*] Running static analysis for {len(lines)} commits in {project_name}...")
    
    successful_runs = 0
    for line in tqdm(lines, desc=f"Analyzing {project_name}"):
        record = json.loads(line)
        commit_hash = record["commit_hash"]
        output_prefix = f"{project_name}_{commit_hash}_"
        
        # Check if we already processed this commit to allow resuming
        expected_output = os.path.join(METRICS_DIR, f"{output_prefix}class.csv")
        if os.path.exists(expected_output):
            successful_runs += 1
            continue
            
        if run_ck_analysis(repo_path, commit_hash, output_prefix):
            successful_runs += 1
            
    print(f"[+] CK Analysis complete for {project_name}. Successful runs: {successful_runs}/{len(lines)}")

def main():
    setup_directories()
    
    jsonl_files = glob.glob(os.path.join(RAW_DATA_DIR, "*_bugfixes.jsonl"))
    if not jsonl_files:
        print("[-] No mined JSONL files found in data/raw/. Did you run mine_commits.py?")
        return
        
    for jsonl_file in jsonl_files:
        process_project(jsonl_file)

if __name__ == "__main__":
    main()