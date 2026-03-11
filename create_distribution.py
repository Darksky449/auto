#!/usr/bin/env python3
"""
CDR Analysis Platform - Distribution Package Creator
This script creates a protected distribution package.
"""

import os
import shutil
import zipfile
from datetime import datetime

def create_distribution():
    """Create distribution package"""
    
    print("📦 CDR Analysis Platform - Distribution Package Creator")
    print("=" * 60)
    print()
    
    # Define required files
    required_files = [
        "app.py",
        "protected_app.py", 
        "license_manager.py",
        "generate_license.py",
        "launch_protected.py",
        "analysis_single.py",
        "analysis_multi.py",
        "geo.py",
        "geo_enhanced_multi.py",
        "pdf.py",
        "docx_export.py",
        "docx_export_dashboard.py",
        "watchlist.py",
        "performance_monitor.py",
        "requirements.txt",
        "launch_offline.bat",
        "launch_offline.ps1",
        "setup_offline.ps1",
        "OFFLINE_README.md"
    ]
    
    # Check if all files exist
    missing_files = []
    for file in required_files:
        if not os.path.exists(file):
            missing_files.append(file)
    
    if missing_files:
        print("❌ Missing required files:")
        for file in missing_files:
            print(f"   - {file}")
        print()
        print("Please ensure all files are present before creating distribution.")
        return
    
    print("✅ All required files found")
    print()
    
    # Create distribution directory
    dist_dir = f"CDR_Analysis_Protected_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    if os.path.exists(dist_dir):
        shutil.rmtree(dist_dir)
    os.makedirs(dist_dir)
    
    print(f"📁 Creating distribution in: {dist_dir}")
    print()
    
    # Copy files
    for file in required_files:
        if os.path.exists(file):
            shutil.copy2(file, dist_dir)
            print(f"✅ Copied: {file}")
    
    # Create README for distribution
    readme_content = """# CDR Analysis Platform - Protected Version

## License Protection

This version includes hardware-bound license protection to prevent unauthorized distribution.

## Installation Instructions

### Step 1: First-Time Setup
1. Extract all files to a folder
2. Run: `python generate_license.py`
3. This creates a license bound to THIS machine only

### Step 2: Launch Application
1. Run: `python launch_protected.py`
2. The application will validate the license and start

## Important Notes

- **One License Per Machine**: Each license is bound to specific hardware
- **No Sharing**: Licenses cannot be transferred between machines
- **Hardware Changes**: New hardware requires a new license
- **Secure Storage**: Keep the license file secure

## Troubleshooting

### License Issues
- If license validation fails, run `python generate_license.py` again
- Ensure you're running on the same machine where license was generated

### Application Issues
- Check that all required files are present
- Ensure Python and dependencies are installed
- See OFFLINE_README.md for detailed setup instructions

## Support

For technical support or license issues, contact the administrator.

---
**Protected Version - Do Not Distribute**
"""
    
    with open(os.path.join(dist_dir, "README.md"), "w") as f:
        f.write(readme_content)
    
    print("✅ Created README.md")
    print()
    
    # Create ZIP file
    zip_name = f"{dist_dir}.zip"
    with zipfile.ZipFile(zip_name, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(dist_dir):
            for file in files:
                file_path = os.path.join(root, file)
                arcname = os.path.relpath(file_path, dist_dir)
                zipf.write(file_path, arcname)
    
    print(f"📦 Created distribution package: {zip_name}")
    print()
    print("🎉 Distribution package created successfully!")
    print()
    print("📋 Distribution includes:")
    print("   ✅ Protected application with license validation")
    print("   ✅ License generator for first-time setup")
    print("   ✅ Protected launcher")
    print("   ✅ All required analysis modules")
    print("   ✅ Offline installation scripts")
    print("   ✅ Complete documentation")
    print()
    print("📤 Ready for distribution!")
    print(f"📁 Package: {zip_name}")
    print(f"📁 Unpacked: {dist_dir}")
    print()
    print("⚠️  Distribution Notes:")
    print("   - Each user must run generate_license.py ONCE")
    print("   - Licenses are hardware-bound and non-transferable")
    print("   - No network connection required after activation")

if __name__ == "__main__":
    create_distribution() 