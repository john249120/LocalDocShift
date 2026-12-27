"""Build an original multi-resolution ICO from the same vector as the window."""
import io
import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"]="offscreen"
root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from PySide6.QtWidgets import QApplication
from PIL import Image
from localdocshift.art import logo

app=QApplication([])
png=root/".tmp/icon.png"
assert logo(256).save(str(png))
with Image.open(png) as img:
    img.save(root/".tmp/logo.ico",sizes=[(i,i) for i in (16,24,32,48,64,128,256)])
