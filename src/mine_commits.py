"""
GenAI-SEBench: Bug-Fix Commit Miner
Extracts bug-fix commits from target Java repositories using keyword heuristics.
"""

import os
import json
import pandas as pd
from pydriller import Repository
from tqdm import tqdm

# Configuration based on GenAI-SEBench methodology
PROJECTS_FILE = "data/projects.csv"
OUTPUT_DIR = "data/raw"
BUG_KEYWORDS = ["fix", "bug", "error", "defect", "patch"]

def is_bug_fix(commit_msg: str) -> bool:
    """Check if a commit message contains bug-fix heuristics."""
    msg_lower = commit_msg.lower()
    return any(keyword in msg_lower for keyword in BUG_KEYWORDS)

def mine_repository(project_name: str, repo_url: str):
    """Mine a single repository for bug-fix commits and modified Java files."""
    print(f"\n[*] Mining repository: {project_name} ({repo_url})")
    
    output_file = os.path.join(OUTPUT_DIR, f"{project_name}_bugfixes.jsonl")
    mined_commits = 0
    
    # We yield commits one by one to avoid memory overload on massive repos
    repo = Repository(repo_url)
    
    with open(output_file, 'w', encoding='utf-8') as f:
        # Note: PyDriller clones the repo to a temporary temp folder automatically
        for commit in tqdm(repo.traverse_commits(), desc=f"Processing {project_name}"):
            if is_bug_fix(commit.msg):
                
                # Filter to only include modified Java files
                java_files_modified = [
                    m.new_path for m in commit.modified_files 
                    if m.new_path and m.new_path.endswith('.java')
                ]
                
                # If no Java files were modified in this fix, skip it
                if not java_files_modified:
                    continue
                
                # Construct the dataset record matching the GenAI-SEBench schema
                record = {
                    "project": project_name,
                    "commit_hash": commit.hash,
                    "author_date": str(commit.author_date),
                    "message": commit.msg.strip(),
                    "modified_java_files": java_files_modified
                }
                
                f.write(json.dumps(record) + '\n')
                mined_commits += 1

    print(f"[+] Successfully extracted {mined_commits} Java bug-fix commits for {project_name}.")

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    if not os.path.exists(PROJECTS_FILE):
        print(f"Error: {PROJECTS_FILE} not found.")
        return
        
    df_projects = pd.read_csv(PROJECTS_FILE)
    
    for _, row in df_projects.iterrows():
        mine_repository(row['project_name'], row['repo_url'])

if __name__ == "__main__":
    main()