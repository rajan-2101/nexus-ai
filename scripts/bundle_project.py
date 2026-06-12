# scripts/bundle_project.py
import os

# Directories and files to exclude from the bundle
EXCLUDE_DIRS = {'.git', 'venv', '.aws-sam', '__pycache__', '.pytest_cache', '.github', 'tests', 'sample_payloads'}
EXCLUDE_FILES = {'.DS_Store', 'bundle_project.py', 'project_code_bundle.txt'}
ALLOWED_EXTENSIONS = {'.py', '.sql', '.yaml', '.yml', '.json', '.toml', '.md', '.txt', '.sh'}

def build_bundle():
    """
    Traverses the directory, collects file contents, and formats them 
    into a single markdown text file for easy copy-pasting.
    """
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.abspath(os.path.join(script_dir, '..'))
    output_file = os.path.join(project_root, 'project_code_bundle.txt')
    
    print(f"Bundling project from: {project_root}")
    print(f"Output will be saved to: {output_file}\n")
    
    with open(output_file, 'w', encoding='utf-8') as out:
        out.write("# NEXUS-AI PROJECT CODEBASE BUNDLE\n")
        out.write(f"Generated on: {os.path.dirname(os.path.abspath(__file__))}\n")
        out.write("==================================================\n\n")
        
        for root, dirs, files in os.walk(project_root):
            # Prune directories in-place to prevent walking them
            dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
            
            for file in files:
                if file in EXCLUDE_FILES:
                    continue
                    
                _, ext = os.path.splitext(file)
                if ext not in ALLOWED_EXTENSIONS:
                    continue
                    
                file_path = os.path.join(root, file)
                rel_path = os.path.relpath(file_path, project_root)
                
                print(f" adding: {rel_path}")
                out.write(f"### FILE: {rel_path}\n")
                out.write("```" + (ext.lstrip('.') if ext else "") + "\n")
                
                try:
                    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                        out.write(f.read())
                except Exception as e:
                    out.write(f"// Error reading file: {str(e)}")
                    
                out.write("\n```\n\n")
                
    print(f"\n🎉 Bundle complete! You can open and copy contents from 'project_code_bundle.txt'")

if __name__ == "__main__":
    build_bundle()
