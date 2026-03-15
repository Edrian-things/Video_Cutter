import PySimpleGUI as sg
import pkgutil
import sys

print('module repr:', repr(sg))
print('module file:', getattr(sg, '__file__', None))
print('has Text:', hasattr(sg, 'Text'))
print('has Input:', hasattr(sg, 'Input'))
print('has FileBrowse:', hasattr(sg, 'FileBrowse'))
print('version:', getattr(sg, '__version__', None))
print('__path__:', getattr(sg, '__path__', None))
if getattr(sg, '__path__', None):
    print('submodules:', [m.name for m in pkgutil.iter_modules(sg.__path__)])
print('sys.path (head):', sys.path[:6])
