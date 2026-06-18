import os
import sys
import shutil
import subprocess
from pathlib import Path

def print_banner():
    print("=" * 60)
    print("      AZRAX AI PRO v5.0 — AUTOMATED BUILD SYSTEM")
    print("=" * 60)

def main():
    print_banner()
    
    # 1. Clean previous build folders
    print("\n[1/4] Cleaning build artifacts...")
    for folder in ["build", "dist"]:
        if os.path.exists(folder):
            print(f"Removing {folder}/...")
            shutil.rmtree(folder)
            
    spec_file = Path("AzraxAI_Pro_v5.spec")
    if spec_file.exists():
        spec_file.unlink()
        
    # 2. Check dependencies
    print("\n[2/4] Verifying dependencies...")
    try:
        import PyInstaller
        print("  PyInstaller installed")
    except ImportError:
        print("  Installing PyInstaller...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])

    # 3. Compile using PyInstaller
    print("\n[3/4] Compiling to single executable using PyInstaller...")
    # Hide consoles and add data folders (like data/ database or models)
    # Include hidden imports for sklearn models and pandas/numpy
    cmd = [
        "pyinstaller",
        "--onefile",
        "--name=AzraxAI_Pro_v5",
        "--add-data=core;core", # bundle the core library
        "--hidden-import=sklearn",
        "--hidden-import=sklearn.ensemble",
        "--hidden-import=sklearn.utils._typedefs",
        "--hidden-import=scipy.special.cython_special",
        "--hidden-import=numpy",
        "--hidden-import=pandas",
        "--hidden-import=flask",
        "azrax.py"
    ]
    
    print(f"Running command: {' '.join(cmd)}")
    try:
        subprocess.check_call(cmd)
    except subprocess.CalledProcessError as e:
        print(f"\nPyInstaller compilation failed: {e}")
        return

    # 4. Packaging the distribution bundle
    print("\n[4/4] Finalizing build and creating buyer package...")
    dist_dir = Path("dist")
    package_dir = dist_dir / "AzraxAI_Pro_v5_Package"
    package_dir.mkdir(exist_ok=True)
    
    # Copy executable
    exe_name = "AzraxAI_Pro_v5.exe" if sys.platform.startswith("win") else "AzraxAI_Pro_v5"
    shutil.copy(dist_dir / exe_name, package_dir / exe_name)
    
    # Copy START.bat and GUIDE.txt
    for filename in ["START.bat", "GUIDE.txt"]:
        src = Path(filename)
        if src.exists():
            shutil.copy(src, package_dir / filename)
            
    # Create empty LICENSE.txt template in buyer package
    with open(package_dir / "LICENSE.txt", "w") as f:
        f.write("ENTER_YOUR_LICENSE_KEY_HERE")
        
    print("\n" + "=" * 60)
    print("  BUILD COMPLETED SUCCESSFULLY!")
    print("=" * 60)
    print(f"  Distribution package created at: {package_dir}")
    print(f"  Single executable at: {package_dir / exe_name}")
    print("=" * 60 + "\n")

if __name__ == "__main__":
    main()
