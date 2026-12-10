"""Supersampled original GD13MY icon art. Only final pixels enter the firmware."""

from functools import lru_cache
from math import cos, pi, sin

from PIL import Image, ImageDraw, ImageOps


MASTER = 240
SCALE = 10


class Icon:
    def __init__(self, dark, muted):
        self.dark = dark
        if dark:
            self.colors = ('#0e2c47', '#264e6e', '#37698e', '#769dbd')
        elif muted:
            self.colors = ('#354b61', '#697f94', '#8c9faf', '#a8b9c8')
        else:
            self.colors = ('#486f9b', '#7eadd8', '#b9dbf6', '#f3faff')
        self.image = Image.new('RGBA', (MASTER, MASTER))

    def shape(self, method, bounds, tone=3, **style):
        mask = Image.new('L', self.image.size)
        draw = ImageDraw.Draw(mask)
        if method in ('line', 'polygon'):
            bounds = [(round(x * SCALE), round(y * SCALE)) for x, y in bounds]
        else:
            bounds = tuple(round(a * SCALE) for a in bounds)
        if 'width' in style:
            style['width'] = round(style['width'] * SCALE)
        if 'radius' in style:
            style['radius'] = round(style['radius'] * SCALE)
        getattr(draw, method)(bounds, fill=255, **style)
        if tone is None:
            alpha = Image.composite(Image.new('L', mask.size), self.image.getchannel('A'), mask)
            self.image.putalpha(alpha)
            return
        color = self.colors[tone]
        if tone == 3:
            top, bottom = (self.colors[1], self.colors[0]) if self.dark else (color, self.colors[1])
            layer = ImageOps.colorize(Image.linear_gradient('L').resize(mask.size), top, bottom).convert('RGBA')
        else:
            layer = Image.new('RGBA', mask.size, color)
        layer.putalpha(mask)
        self.image.alpha_composite(layer)

    def box(self, bounds, radius, tone=3):
        self.shape('rounded_rectangle', bounds, tone, radius=radius)

    def dot(self, x, y, radius, tone=3):
        self.shape('ellipse', (x-radius, y-radius, x+radius, y+radius), tone)

    def path(self, points, width, tone=3):
        self.shape('line', points, tone, width=width, joint='curve')
        for x, y in (points[0], points[-1]):
            self.dot(x, y, width/2, tone)

    def fill(self, points, tone=3):
        self.shape('polygon', points, tone)


def search(art):
    art.path(((14.7, 14.8), (19.9, 20.1)), 3.8, 1)
    art.path(((14.7, 14.2), (18.7, 18.3)), 1.1, 2)
    art.dot(9.8, 9.8, 6.9)
    art.dot(9.8, 9.8, 4.35, None)
    art.shape('arc', (4.7, 4.7, 14.9, 14.9), 2, start=195, end=275, width=0.6)


def place(art):
    art.fill(((12, 22), (5.4, 13.1), (18.6, 13.1)), 1)
    art.dot(12, 10, 7.2)
    art.dot(12, 10, 3, None)


def save(art):
    art.box((4.5, 2.7, 19.5, 20.4), 2.4, 1)
    art.fill(((8, 3), (17.3, 3), (17.3, 21.8), (12.6, 18.7), (8, 21.8)))
    art.path(((10.5, 7), (14.9, 7)), 0.8, 2)


def settings(art):
    for tooth in range(8):
        angle = tooth*pi/4
        art.fill([(12+r*cos(angle+a), 12+r*sin(angle+a))
                  for r, a in ((7.2, -.23), (10, -.14), (10, .14), (7.2, .23))], 2)
    art.dot(12, 12, 8.1)
    art.dot(12, 12, 4.15, 0)
    art.dot(12, 12, 3, None)


def document(art):
    art.box((4.6, 2.8, 19, 21.4), 2)
    art.fill(((13.7, 2.8), (19, 8.05), (13.7, 8.05)), 1)
    for y, width in ((10, 7.3), (13.7, 7.3), (17.4, 4.3)):
        art.path(((8.2, y), (8.2+width, y)), 1.2, 0)


def satellite(art):
    art.fill(((4, 3), (20, 13.4), (18, 17), (14.3, 18.5), (10, 17.5), (6.5, 14.9), (4.5, 10.5)))
    art.path(((12.9, 14), (17.6, 7.15)), 1.45, 1)
    art.dot(18, 6.4, 1.75)
    art.path(((11.75, 17.5), (11, 20.8), (16.5, 20.8)), 1.4, 2)


def route(art):
    art.path(((6, 19), (8, 14), (16, 12), (17.8, 6)), 2.4, 2)
    for x, y in ((5.8, 19), (17.8, 5.5)):
        art.dot(x, y, 3.3)
        art.dot(x, y, 1.3, 0)


def cancel_route(art):
    art.fill(((3, 18), (8, 4), (19, 13), (11, 12)), 2)
    art.dot(17, 17.2, 4.5)
    art.path(((15.3, 15.5), (18.7, 18.9)), 0.95, 0)
    art.path(((15.3, 18.9), (18.7, 15.5)), 0.95, 0)


def home(art):
    art.fill(((2, 10.8), (11.9, 2.4), (22, 10.8), (20.4, 12.5), (12, 5.65), (3.5, 12.5)), 2)
    art.fill(((5.5, 11.25), (12, 6), (18.5, 11.25), (18.5, 20.6), (5.5, 20.6)))
    art.box((10.2, 13.8, 13.8, 20.7), .65, 0)


def buildings(art):
    art.box((2.8, 7.7, 12.4, 20.6), 1.3, 1)
    art.box((10, 3.65, 21.1, 20.6), 1.65)
    for x, y in ((6.4, 11.2), (6.4, 15), (13.7, 8.1), (17.4, 8.1), (13.7, 12), (17.4, 12)):
        art.box((x-.85, y-.85, x+.85, y+.85), .3, 0)
    art.box((15, 16, 17.7, 20.6), .6, 1)


def history(art):
    art.dot(12.7, 12.6, 8.4, 2)
    art.dot(12.7, 12.6, 6.6, None)
    art.path(((12.7, 8.25), (12.7, 13), (15.5, 14.65)), 1.7)
    art.fill(((2.4, 3.55), (2.4, 11.2), (9.5, 11.2)))


def map_tiles(art):
    art.fill(((2.4, 6), (8.6, 3.6), (8.6, 18.7), (2.4, 21.1)), 1)
    art.fill(((9.7, 3.7), (14.5, 5.2), (14.5, 20.4), (9.7, 18.9)))
    art.fill(((15.6, 5.25), (21.7, 2.9), (21.7, 18), (15.6, 20.4)), 2)
    art.path(((4, 16.7), (8.1, 13.4), (12.5, 15), (19.8, 9.9)), 1.05, 0)


def telephone(art):
    art.fill(((5.4, 2.8), (9.3, 5), (10.3, 8.7), (8, 10.8), (10.7, 14.2), (14, 16),
              (16, 13.7), (20.3, 15.7), (21.15, 19), (18, 21.3), (13.6, 20.45),
              (8.8, 17.8), (5.2, 14), (2.9, 9.2), (3, 5.2)))
    art.path(((5.5, 4.9), (7.8, 6.5)), 0.85, 2)


def grid(art):
    for x in (3.2, 9.5, 15.8):
        for y in (3.2, 9.5, 15.8):
            art.box((x, y, x+5, y+5), .9, 2 if x == y else 3)


def volume(art):
    art.fill(((2.8, 8), (6.5, 8), (11.7, 4.2), (11.7, 19.8), (6.5, 16), (2.8, 16)))
    art.shape('arc', (6.5, 2.2, 22.2, 21.8), 2, start=302, end=58, width=1.6)
    art.shape('arc', (7.8, 6.3, 17.8, 17.7), 3, start=307, end=53, width=1.6)


def antenna(art):
    art.fill(((3.9, 4.3), (20.1, 4.3), (13.1, 12.3), (13.1, 19.3), (17.2, 19.3),
              (17.2, 21), (6.8, 21), (6.8, 19.3), (10.9, 19.3), (10.9, 12.3)))
    art.fill(((8.1, 6.3), (15.9, 6.3), (12, 10.3)), 0)


def finish(art):
    art.path(((6, 6), (15.5, 6), (17.8, 9.8), (17.8, 17), (10.6, 17)), 2.2, 2)
    art.fill(((11.2, 12.25), (3.4, 17), (11.2, 21.75)))


def transport(art, name):
    if name == 'play':
        art.fill(((8, 4), (20.5, 12.2), (8, 20.4)))
    elif name == 'pause':
        art.box((5.8, 4, 10.8, 20), 1.2)
        art.box((13.2, 4, 18.2, 20), 1.2)
    elif name == 'previous':
        art.box((4.3, 4.3, 7.6, 19.7), .9, 2)
        art.fill(((9, 12), (19, 4), (19, 20)))
    else:
        art.box((16.4, 4.3, 19.7, 19.7), .9, 2)
        art.fill(((15, 12), (5, 4), (5, 20)))


ICONS = {
    'search': search, 'street-search': search, 'pin': place, 'locate': place,
    'street-address': place, 'flag': save, 'settings': settings, 'document': document,
    'route-info': document, 'device': document, 'satellite': satellite, 'route': route,
    'cancel-route': cancel_route, 'home': home, 'buildings': buildings, 'parcel': buildings,
    'history': history, 'recent': history, 'map': map_tiles, 'phone': telephone, 'grid': grid,
    'volume': volume, 'antenna': antenna, 'finish': finish,
    'previous': lambda art: transport(art, 'previous'), 'next': lambda art: transport(art, 'next'),
    'play': lambda art: transport(art, 'play'), 'pause': lambda art: transport(art, 'pause'),
}


@lru_cache(maxsize=96)
def rendered_icon(name, size, dark=False, muted=False):
    art = Icon(dark, muted)
    ICONS[name](art)
    return art.image.resize((size, size), Image.Resampling.LANCZOS)


def paste_icon(image, name, center, size, *, dark=False, muted=False):
    icon = rendered_icon(name, size, dark, muted)
    image.paste(icon, (center[0]-size//2, center[1]-size//2), icon)
