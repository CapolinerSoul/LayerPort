"""Build the Windows distribution from a clean source checkout."""
import subprocess,sys
from pathlib import Path
from version import check, windows_resource
root=Path(__file__).resolve().parent
check()
resource=root/'build'/'version.txt'
resource.parent.mkdir(exist_ok=True)
resource.write_text(windows_resource(),encoding='utf-8')
cmd=[sys.executable,'-m','PyInstaller','--onedir','--windowed','--noupx','--name','LayerPort','--version-file',str(resource)]
for pkg in ('scipy','matplotlib','pytest','pandas','cv2','IPython','pygame','PyQt5','PyQt6'):
    cmd+=['--exclude-module',pkg]
subprocess.run(cmd+['app.py'],cwd=root,check=True)
print('Keep dist/LayerPort/_internal with the executable. Include source and licenses when redistributing.')