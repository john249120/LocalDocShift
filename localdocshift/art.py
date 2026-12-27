"""Small original vector illustrations and line icons, rendered at device scale."""
from functools import lru_cache
from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QPainter, QPixmap, QIcon
from PySide6.QtSvg import QSvgRenderer

INK = "#50627C"
BLUE = "#315CEA"
GREEN = "#058768"
RED = "#CA3645"
PATHS = {
    'plus':'M12 5v14M5 12h14',
    'folder':'M3 18V6a2 2 0 0 1 2-2h5l2.4 3H19a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2ZM3 10h18',
    'folders':'M2 18V6a2 2 0 0 1 2-2h5l3 3h6a2 2 0 0 1 2 2v1M2 19l3-8h17l-3 9H3Z',
    'settings':'M9 4l.8-2h4.4l.8 2 2.1 1.2 2.3-.2 2.1 3.7-1.3 2v2.6l1.3 2-2.1 3.7-2.3-.2L15 20l-.8 2H9.8L9 20l-2.1-1.2-2.3.2-2.1-3.7 1.3-2v-2.6l-1.3-2L4.6 5l2.3.2Z M15.4 12a3.4 3.4 0 1 1-6.8 0 3.4 3.4 0 1 1 6.8 0',
    'convert':'M4 7h16l-4-4M20 17H4l4 4',
    'check':'M4 12l5 5L20 6',
    'list':'M8 4h12v16H8zM4 7V4M4 13v-2M4 20v-3M11 9h6M11 13h4',
    'output':'M4 13v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5M12 3v12M7 10l5 5 5-5',
    'sliders':'M3 7h4m5 0h9M3 17h10m5 0h3M7 7a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0M13 17a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0',
    'up':'M12 20V4M5 11l7-7 7 7',
    'refresh':'M21 10A9 9 0 1 0 20 16M21 4v6h-6',
    'trash':'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7',
    'remove':'M5 5l14 14M5 19L19 5',
    'shield':'M12 2c3 2 6 3 9 4 0 8-2 12-9 16C5 18 3 14 3 6c3-1 6-2 9-4ZM8 12l3 3 5-6',
    'info':'M12 7v1m0 3v6M12 2a10 10 0 1 1 0 20 10 10 0 1 1 0-20',
    'down':'M6 9l6 6 6-6',
    'arrow':'M3 12h17m-6-6 6 6-6 6',
    'go':'M6 4l13 8-13 8Z',
    'pin':'M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0ZM15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
}
LOGO = """
<defs><linearGradient id="a" x2=".9" y2="1"><stop stop-color="#5486ff"/><stop offset="1" stop-color="#2645d2"/></linearGradient></defs>
<rect width="64" height="64" rx="17" fill="url(#a)"/>
<path fill="#98e5ff" d="M10 19L29 23 39 11 45 19 36 39 23 38Z"/>
<path fill="white" d="M9 28Q8 26 11 26L31 29 53 17Q57 15 55 20L42 49Q41 52 38 50L29 42 21 46 24 37Z"/>
<path fill="#3157e5" d="M24 37L47 24 29 42 21 46Z"/>
"""
INBOX = """
<ellipse cx="90" cy="100" rx="65" ry="7" fill="#edf2fc"/>
<path d="M24 59h132m-119-25H15m129-9h10" stroke="#c9d8fa" stroke-width="2" stroke-linecap="round" stroke-dasharray="4 6"/>
<g transform="rotate(-16 75 62)"><rect x="44" y="27" width="51" height="65" rx="7" fill="#dce7ff" stroke="#aec4f9" stroke-width="1.5"/><path d="M54 40h24M54 47h17" stroke="#a0b8f4" stroke-width="3" stroke-linecap="round"/></g>
<g transform="rotate(9 98 57)"><path d="M77 12h32l16 16v54q0 7-7 7H77q-7 0-7-7V19q0-7 7-7" fill="#fff" stroke="#86a5f0" stroke-width="2"/>
<path d="M109 12v10q0 6 6 6h10" fill="#e3eaff" stroke="#86a5f0" stroke-width="2"/><path d="M82 38h31M82 47h22M82 56h25" stroke="#bacffa" stroke-width="4" stroke-linecap="round"/></g>
<path d="M31 65h32l9 13h36l9-13h32l-7 27q-1 6-8 6H46q-7 0-8-6Z" fill="#648aff"/>
<path d="M79 70V48m-9 9 9-9 9 9" transform="translate(58 -1)" stroke="#335ed7" stroke-width="4" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
<circle cx="30" cy="25" r="4" fill="#8ecde9"/><path d="M151 33h10m-5-5v10" stroke="#7099ee" stroke-width="2.5" stroke-linecap="round"/>
"""
OUTBOX = """
<ellipse cx="90" cy="100" rx="63" ry="7" fill="#eaf4f6"/>
<path d="M34 90V32q0-7 7-7h32l10 11h52q8 0 8 8v46" fill="#9cc9cf"/>
<g transform="rotate(-7 95 60)"><rect x="56" y="15" width="73" height="68" rx="6" fill="white" stroke="#92bfc9" stroke-width="2"/>
<path d="M69 29h27m-27 9h45m-45 9h33" stroke="#c5e0e4" stroke-width="4" stroke-linecap="round"/></g>
<path d="M28 55q-1-5 6-5h111q6 0 5 6l-6 35q-1 6-8 6H44q-7 0-8-6Z" fill="#ccedef" stroke="#8bc5ce" stroke-width="1.5"/>
<circle cx="125" cy="79" r="20" fill="#18aa92" stroke="white" stroke-width="4"/><path d="M117 79l6 6 11-12" stroke="white" stroke-width="4" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
<path d="M27 15v12m-6-6h12m113 1v8m-4-4h8" stroke="#6cb1c1" stroke-width="2.5" stroke-linecap="round"/>
<circle cx="17" cy="68" r="3" fill="#88d5c6"/>
"""


def raster(body, w, h, vw=24, vh=24, ratio=2):
    xml = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw} {vh}">{body}</svg>'
    canvas = QPixmap(w * ratio, h * ratio)
    canvas.fill(Qt.transparent)
    painter = QPainter(canvas)
    QSvgRenderer(QByteArray(xml.encode())).render(painter)
    painter.end()
    canvas.setDevicePixelRatio(ratio)
    return canvas


@lru_cache(maxsize=96)
def icon(name, color=INK, size=18):
    body = f'<path d="{PATHS[name]}" fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'
    return QIcon(raster(body, size, size))


def logo(size):
    return raster(LOGO, size, size, 64, 64)
