"""
GenAI-SEBench: Data Joiner
Merges mined bug-fix JSONL records with CK static metrics CSVs 
to create the final ML-ready defect prediction dataset.
"""

import os
import json
import glob
import pandas as pd
from tqdm import tqdm

# Configuration
RAW_DATA_DIR = "data/raw"
METRICS_DIR = "data/metrics"
PROCESSED_DIR = "data/processed"

def setup_directories():
    os.makedirs(PROCESSED_DIR, exist_ok=True)

def match_file_paths(ck_file_path: str, modified_files: list) -> int:
    """
    Checks if the file analyzed by CK was one of the files modified in the bug fix.
    Returns 1 if it's a buggy file, 0 if it's clean.
    """
    # CK uses absolute paths, PyDriller uses relative paths.
    # We check if the PyDriller relative path exists within the CK absolute path.
    # We normalize slashes to ensure cross-platform compatibility.
    ck_normalized = ck_file_path.replace('\\', '/')
    
    for mod_file in modified_files:
        mod_normalized = mod_file.replace('\\', '/')
        if mod_normalized in ck_normalized:
            return 1
    return 0

def process_project(jsonl_file: str):
    """Merges metrics and labels for a single project."""
    project_name = os.path.basename(jsonl_file).replace("_bugfixes.jsonl", "")
    output_file = os.path.join(PROCESSED_DIR, f"{project_name}_defect_pred.csv")
    
    print(f"\n[*] Building dataset for {project_name}...")
    
    all_dataset_rows = []
    
    with open(jsonl_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()
        
    for line in tqdm(lines, desc=f"Processing {project_name}"):
        record = json.loads(line)
        commit_hash = record["commit_hash"]
        modified_java_files = record["modified_java_files"]
        
        # Locate the corresponding CK metrics file
        ck_csv_path = os.path.join(METRICS_DIR, f"{project_name}_{commit_hash}_class.csv")
        
        if not os.path.exists(ck_csv_path):
            continue # Skip if CK failed to generate metrics for this commit
            
        try:
            # Read the static metrics
            df_metrics = pd.read_csv(ck_csv_path)
            
            # Drop rows where 'file' path is missing
            df_metrics = df_metrics.dropna(subset=['file'])
            
            # Create the target label column
            df_metrics['defect'] = df_metrics['file'].apply(
                lambda x: match_file_paths(x, modified_java_files)
            )
            
            # Add metadata columns so we don't lose context
            df_metrics.insert(0, 'project', project_name)
            df_metrics.insert(1, 'commit_hash', commit_hash)
            
            all_dataset_rows.append(df_metrics)
            
        except pd.errors.EmptyDataError:
            continue # Skip empty CSVs
            
    if all_dataset_rows:
        # Combine all commits into one master dataframe for this project
        final_df = pd.concat(all_dataset_rows, ignore_index=True)
        final_df.to_csv(output_file, index=False)
        
        # Calculate some quick statistics
        total_files = len(final_df)
        defective_files = final_df['defect'].sum()
        clean_files = total_files - defective_files
        
        print(f"[+] Saved {output_file}")
        print(f"    Total Instances: {total_files}")
        print(f"    Clean (0): {clean_files} | Defective (1): {defective_files}")
    else:
        print(f"[-] No valid metrics found to merge for {project_name}.")

def main():
    setup_directories()
    
    jsonl_files = glob.glob(os.path.join(RAW_DATA_DIR, "*_bugfixes.jsonl"))
    if not jsonl_files:
        print("[-] No JSONL files found. Run mine_commits.py first.")
        return
        
    for jsonl_file in jsonl_files:
        process_project(jsonl_file)

if __name__ == "__main__":
    main()