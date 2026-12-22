"""Build the Windows distribution from a clean source checkout."""
import subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parent
cmd=[sys.executable,'-m','PyInstaller','--onedir','--console','--noupx','--name','LayerPort']
for pkg in ('scipy','matplotlib','pytest','pandas','cv2','IPython','pygame','PyQt5','PyQt6'):
    cmd+=['--exclude-module',pkg]
subprocess.run(cmd+['app.py'],cwd=root,check=True)
print('Keep dist/LayerPort/_internal with the executable. Include source and licenses when redistributing.')
