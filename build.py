#!/usr/bin/env python3
"""
Build script for creating the Windows or Linux executable using PyInstaller.
Creates a standalone, optimized executable with all dependencies bundled.
On Linux it also packages a portable tar.gz and a Debian package.
"""

import os
import sys
import subprocess
import shutil
from pathlib import Path

# Configuration
APP_NAME = "OpenRouter Monitor"
APP_VERSION = "1.2.1"
MAIN_SCRIPT = "openrouter_monitor_gui.py"
ICON_FILE = "MEDIAS/openrouter-monitor.ico"
LOGO_FILE = "MEDIAS/Emblème néon doré sur badge sombre.png"
BANNER_FILE = "MEDIAS/Baniere OpenRouter Monitor avec planète orbitale lumineuse.png"
DIST_DIR = "dist"
BUILD_DIR = "build"
SPEC_FILE = f"{APP_NAME}.spec"
IS_WINDOWS = sys.platform == 'win32'
LINUX_APP_ID = "openrouter-monitor"
LINUX_ICON_FILE = Path(BUILD_DIR) / f"{LINUX_APP_ID}.png"

if sys.platform not in ('win32', 'linux'):
    print("This build script supports Windows and Linux only.")
    sys.exit(1)

def clean_build_dirs():
    """Clean previous build artifacts."""
    print("Cleaning previous build artifacts...")
    project_dir = Path(__file__).resolve().parent
    build_path = (project_dir / BUILD_DIR).resolve()
    if not build_path.is_relative_to(project_dir):
        raise ValueError("Build directory must stay inside the project")
    if build_path.exists():
        shutil.rmtree(build_path)
    # Keep previous release ZIPs in dist; PyInstaller replaces only the executable.
    print("[OK] Clean complete")

def create_icon():
    """Convert the supplied logo to a Windows icon at all standard resolutions."""
    from PIL import Image
    with Image.open(LOGO_FILE) as source:
        image = source.convert('RGBA')
        bounds = image.getchannel('A').getbbox()
        if bounds:
            image = image.crop(bounds)
        canvas = Image.new('RGBA', (256, 256))
        image.thumbnail((240, 240), Image.Resampling.LANCZOS)
        canvas.alpha_composite(image, ((256 - image.width) // 2, (256 - image.height) // 2))
        canvas.save(ICON_FILE, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ICON_FILE

def create_linux_icon():
    """Render the supplied logo as the 256 px PNG used by the desktop entry."""
    from PIL import Image
    with Image.open(LOGO_FILE) as source:
        image = source.convert('RGBA')
        bounds = image.getchannel('A').getbbox()
        if bounds:
            image = image.crop(bounds)
        canvas = Image.new('RGBA', (256, 256))
        image.thumbnail((240, 240), Image.Resampling.LANCZOS)
        canvas.alpha_composite(image, ((256 - image.width) // 2, (256 - image.height) // 2))
        LINUX_ICON_FILE.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(LINUX_ICON_FILE)
    return LINUX_ICON_FILE

def linux_spec_command(cmd):
    """Write a spec that skips GTK icon themes and translations, then return the command that builds it.

    The tray menu only needs plain GTK widgets; the PyGObject hook would otherwise bundle about 100 MB
    of icons and locales. Hook options can only be set in a spec file.
    """
    build_options = ('--clean', '--noconfirm')
    makespec = [sys.executable, '-m', 'PyInstaller.utils.cliutils.makespec']
    makespec += [arg for arg in cmd[3:] if arg not in build_options]
    subprocess.run(makespec, check=True)
    spec = Path(f"{LINUX_APP_ID}.spec")
    text = spec.read_text(encoding='utf-8')
    if 'hooksconfig={}' not in text:
        raise RuntimeError("Unexpected spec layout: hooksconfig={} not found")
    gi_config = "hooksconfig={'gi': {'icons': [], 'themes': [], 'languages': []}}"
    spec.write_text(text.replace('hooksconfig={}', gi_config), encoding='utf-8')
    return cmd[:3] + list(build_options) + [str(spec)]

def executable_path():
    return Path(DIST_DIR) / (f"{APP_NAME}.exe" if IS_WINDOWS else LINUX_APP_ID)

def build_executable():
    """Build executable with PyInstaller."""
    print("Building executable with PyInstaller...")
    # PyInstaller separates --add-data source and destination with ';' on Windows and ':' elsewhere.
    sep = os.pathsep

    # PyInstaller command with optimizations
    cmd = [
        sys.executable, '-m', 'PyInstaller',
        '--onefile',                    # Single executable
        '--windowed',                   # No console window
        '--name', APP_NAME if IS_WINDOWS else LINUX_APP_ID,
        '--clean',                      # Clean cache
        '--noconfirm',                  # Overwrite without confirmation
    ]

    if IS_WINDOWS:
        # Add icon if exists
        icon = create_icon()
        if icon:
            cmd.extend(['--icon', icon])

        # Add version info
        version_file = 'version_info.txt'
        if Path(version_file).exists():
            cmd.extend(['--version-file', version_file])

    # Add data files (images, resources)
    data_files = []
    for img in ['opr.ico', 'OPR_ban_2.png', 'OPR_ICO.png']:
        if Path(img).exists():
            data_files.append(f'--add-data={img}{sep}.')
    for resource in [ICON_FILE, LOGO_FILE, BANNER_FILE]:
        data_files.append(f'--add-data={resource}{sep}MEDIAS')
    # Include .env.example for user reference
    if Path('.env.example').exists():
        data_files.append(f'--add-data=.env.example{sep}.')
    # Include README.md
    if Path('README.md').exists():
        data_files.append(f'--add-data=README.md{sep}.')

    cmd.extend(data_files)

    # Hidden imports (modules imported dynamically)
    cmd.extend(['--collect-data=customtkinter'])
    hidden_imports = [
        'customtkinter',
        'PIL',
        'PIL._tkinter_finder',
        'pystray',
        'requests',
        'dotenv',
    ]
    if IS_WINDOWS:
        hidden_imports.append('win10toast')
    else:
        # pystray chooses its backend at runtime; AppIndicator gives a tray menu on KDE and GNOME.
        hidden_imports.extend([
            'pystray._appindicator',
            'pystray._gtk',
            'pystray._xorg',
            'gi.repository.AyatanaAppIndicator3',
            'gi.repository.Gtk',
        ])
    for imp in hidden_imports:
        cmd.append(f'--hidden-import={imp}')

    # Exclude unnecessary modules to reduce size
    # Only exclude heavy scientific/ML libraries - keep stdlib intact
    excludes = [
        'matplotlib',
        'numpy',
        'pandas',
        'scipy',
        'tkinter.test',
        'lib2to3',
        'unittest',
        'urllib.tests',
    ]
    if not IS_WINDOWS:
        # Pulled in from the system site-packages through urllib3's optional pyOpenSSL support.
        excludes.extend(['cryptography', 'OpenSSL'])
    for exc in excludes:
        cmd.append(f'--exclude-module={exc}')

    # Optimization flags
    cmd.extend([
        '--optimize=2',                 # Python optimization level
        '--noupx',                      # Disable UPX (can be toggled)
    ])

    # Optionally enable UPX if available
    # UPX_PATH = r"C:\upx"  # Uncomment and set path if UPX installed
    # if Path(UPX_PATH).exists():
    #     cmd.extend(['--upx-dir', UPX_PATH])

    # Add the main script
    cmd.append(MAIN_SCRIPT)

    if not IS_WINDOWS:
        cmd = linux_spec_command(cmd)

    # Run PyInstaller
    print(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=False)

    if result.returncode == 0:
        print("\n[OK] Build successful!")
        exe_path = executable_path()
        if exe_path.exists():
            size_mb = exe_path.stat().st_size / 1024 / 1024
            print(f"Executable created: {exe_path.absolute()}")
            print(f"Size: {size_mb:.2f} MB")
            return True
    else:
        print(f"[FAIL] Build failed with code {result.returncode}")
        return False

    return False

def create_version_info():
    """Create version info resource file."""
    version_tuple = ', '.join([*APP_VERSION.split('.'), '0'])
    version_content = f"""
# UTF-8
#
# This file is used by the version resource compiler to embed version info.
# For more info, see:
# https://docs.microsoft.com/en-us/windows/win32/menurc/versioninfo-resource
#
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({version_tuple}),
    prodvers=({version_tuple}),
    mask=0x3f,
    flags=0x0,
    OS=0x4,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
      StringTable(
        '040904B0',
        [StringStruct('CompanyName', '{APP_NAME}'),
        StringStruct('FileDescription', 'OpenRouter AI Model Monitor'),
        StringStruct('FileVersion', '{APP_VERSION}'),
        StringStruct('InternalName', '{APP_NAME}'),
        StringStruct('LegalCopyright', 'Copyright (c) 2024 {APP_NAME}'),
        StringStruct('OriginalFilename', '{APP_NAME}.exe'),
        StringStruct('ProductName', '{APP_NAME}'),
        StringStruct('ProductVersion', '{APP_VERSION}')])
      ]
    ),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    with open('version_info.txt', 'w', encoding='utf-8') as f:
        f.write(version_content)
    print("[OK] Version info created")

def package_linux():
    """Create the portable tar.gz and the .deb from the built Linux executable."""
    import tarfile
    exe_path = executable_path()
    icon = create_linux_icon()
    packaging = Path('packaging/linux')
    stem = f"OpenRouter-Monitor-v{APP_VERSION}-linux-x86_64"

    stage = Path(BUILD_DIR) / stem
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    stage.chmod(0o755)
    shutil.copy2(exe_path, stage / LINUX_APP_ID)
    shutil.copy2(icon, stage / f"{LINUX_APP_ID}.png")
    shutil.copy2(packaging / f"{LINUX_APP_ID}.desktop", stage / f"{LINUX_APP_ID}.desktop")
    shutil.copy2(packaging / 'install.sh', stage / 'install.sh')
    for extra in ['README.md', '.env.example']:
        shutil.copy2(extra, stage / extra)
    for path in stage.iterdir():
        path.chmod(0o755 if path.name in (LINUX_APP_ID, 'install.sh') else 0o644)
    archive = Path(DIST_DIR) / f"{stem}.tar.gz"
    with tarfile.open(archive, 'w:gz') as tar:
        tar.add(stage, arcname=stem)
    print(f"[OK] Portable archive: {archive}")

    deb_root = Path(BUILD_DIR) / 'deb'
    if deb_root.exists():
        shutil.rmtree(deb_root)
    for folder in ['DEBIAN', 'usr/bin', 'usr/share/applications', 'usr/share/icons/hicolor/256x256/apps']:
        (deb_root / folder).mkdir(parents=True)
    deb_root.chmod(0o755)
    shutil.copy2(exe_path, deb_root / 'usr/bin' / LINUX_APP_ID)
    (deb_root / 'usr/bin' / LINUX_APP_ID).chmod(0o755)
    shutil.copy2(packaging / f"{LINUX_APP_ID}.desktop", deb_root / 'usr/share/applications' / f"{LINUX_APP_ID}.desktop")
    shutil.copy2(icon, deb_root / 'usr/share/icons/hicolor/256x256/apps' / f"{LINUX_APP_ID}.png")
    # dpkg-deb keeps on-disk modes, so normalize them regardless of the build user's umask.
    for path in deb_root.rglob('*'):
        path.chmod(0o755 if path.is_dir() or path.parent.name == 'bin' else 0o644)
    installed_kb = sum(f.stat().st_size for f in deb_root.rglob('*') if f.is_file()) // 1024
    (deb_root / 'DEBIAN/control').write_text(
        f"Package: {LINUX_APP_ID}\n"
        f"Version: {APP_VERSION}\n"
        "Section: utils\n"
        "Priority: optional\n"
        "Architecture: amd64\n"
        f"Installed-Size: {installed_kb}\n"
        "Maintainer: Arthur Reboul Salze <arthur.reboulsalze@gmail.com>\n"
        "Homepage: https://github.com/ArthurReboulSalze/OpenRouter-Monitor\n"
        "Description: Desktop browser for OpenRouter models, prices and credits\n"
        " Browse OpenRouter models by output category, compare prices, track\n"
        " account credits and copy model identifiers with one click.\n",
        encoding='utf-8')
    deb_path = Path(DIST_DIR) / f"{LINUX_APP_ID}_{APP_VERSION}_amd64.deb"
    result = subprocess.run(['dpkg-deb', '--build', '--root-owner-group', str(deb_root), str(deb_path)])
    if result.returncode != 0:
        print("[FAIL] dpkg-deb failed")
        return False
    print(f"[OK] Debian package: {deb_path}")
    return True

def main():
    """Main build process."""
    print(f"\n{'='*60}")
    print(f"  {APP_NAME} - Build Script")
    print(f"{'='*60}\n")

    # Check PyInstaller
    try:
        import PyInstaller
        print(f"PyInstaller version: {PyInstaller.__version__}")
    except ImportError:
        print("ERROR: PyInstaller not installed. Run: pip install pyinstaller")
        sys.exit(1)

    # Clean
    clean_build_dirs()

    # Create version info
    if IS_WINDOWS:
        create_version_info()

    # Build
    if build_executable():
        if not IS_WINDOWS:
            if not package_linux():
                return 1
            print("\nBuild complete!")
            return 0
        print("\nBuild complete!")
        print("\nTo create an installer, open installer.iss in Inno Setup and compile.")
        print("Or run: python build_installer.py")
        return 0
    else:
        print("\nBuild failed!")
        return 1

if __name__ == '__main__':
    sys.exit(main())
