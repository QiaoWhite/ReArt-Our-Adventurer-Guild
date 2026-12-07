import UnityPy
from UnityPy.classes import Sprite, Texture2D
print('Sprite attrs:', [a for a in dir(Sprite) if not a.startswith('_')][:80])
from UnityPy.files.ObjectReader import ObjectReader
print('ObjectReader attrs:', [a for a in dir(ObjectReader) if not a.startswith('_')])
print('has read on Sprite:', hasattr(Sprite,'read'))
print('m_RD fields:')